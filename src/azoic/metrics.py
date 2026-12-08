"""Actuarial diagnostics: ranking, calibration, stability, one-way, and double-lift.

Pure-premium convention (see AGENTS.md actuarial rules):
    y_true  = claim_amount (aggregate)
    y_pred  = predicted pure premium (rate per exposure unit)
    sample_weight = exposure

Deviances are re-exported from sklearn (never reimplemented) -- they already
accept `sample_weight`.

Concentration curves order policies by ascending predicted rate. Gini is twice
the signed area from the curve to the diagonal: positive when claims tend to
concentrate at higher predictions, negative for the reverse. Tied-score blocks
are integrated, equivalently the Frees-Meyers-Cummings midrank formula. This is
a prediction-ordered measure. Observed-rate ordering recovers the corresponding
exposure-weighted pairwise inequality Gini.
"""

from __future__ import annotations

from typing import NamedTuple

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike
from sklearn.metrics import (
    auc,
    mean_gamma_deviance,
    mean_poisson_deviance,
    mean_tweedie_deviance,
)
from sklearn.utils.validation import check_array, check_consistent_length

from azoic.data import EXPOSURE_FLOOR
from azoic.validation import make_strata

__all__ = [
    "gini",
    "lorenz",
    "Lorenz",
    "calibration_table",
    "stability_table",
    "one_way_table",
    "double_lift_table",
    "op_ratio",
    "mean_tweedie_deviance",
    "mean_poisson_deviance",
    "mean_gamma_deviance",
]


def _as_arrays(y_true, y_pred, sample_weight=None):
    """Convert to float arrays and reject silent-corruption payloads.

    ``y_pred`` is sign-permissive: Poisson GBMs legitimately emit exact zeros
    (``double_lift_table`` floors them at ``_RATIO_EPS``). NaN/inf in any input
    must raise here -- pandas groupby sums and the ratio-strata filter would
    otherwise drop or misattribute rows without a word.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if sample_weight is None:
        sample_weight = np.ones_like(y_true)
    else:
        sample_weight = np.asarray(sample_weight, dtype=float)
    if any(values.ndim != 1 for values in (y_true, y_pred, sample_weight)):
        raise ValueError("inputs must be one-dimensional")
    y_true, y_pred, sample_weight = (
        check_array(values, dtype=float, ensure_2d=False, ensure_min_samples=0, input_name=name)
        for name, values in (
            ("y_true", y_true),
            ("y_pred", y_pred),
            ("sample_weight", sample_weight),
        )
    )
    check_consistent_length(y_true, y_pred, sample_weight)
    if np.any(y_true < 0):
        raise ValueError("y_true must contain only non-negative finite claim amounts")
    if np.any(sample_weight < 0):
        raise ValueError("sample_weight must contain only finite non-negative exposures")
    return y_true, y_pred, sample_weight


def _concentration_curve(y_true, y_pred, sample_weight):
    """Low-to-high (safest-to-riskiest) actuary concentration curve.

    Policies are ordered by ascending ``y_pred``; tied scores are aggregated
    into a single block before integration so the curve is permutation
    invariant. The curve starts at (0, 0) and ends at (1, 1); it can cross
    the diagonal even when its overall concentration Gini is positive.
    """
    total_w = sample_weight.sum()
    total_o = y_true.sum()
    if total_w <= 0 or total_o <= 0:
        return np.array([0.0, 1.0]), np.array([0.0, 1.0])
    order = np.argsort(y_pred, kind="stable")
    scores = y_pred[order]
    starts = np.r_[0, np.flatnonzero(scores[1:] != scores[:-1]) + 1]
    block_w = np.add.reduceat(sample_weight[order], starts)
    block_o = np.add.reduceat(y_true[order], starts)
    return (
        np.r_[0.0, np.cumsum(block_w) / total_w],
        np.r_[0.0, np.cumsum(block_o) / total_o],
    )


def gini(y_true: ArrayLike, y_pred: ArrayLike, sample_weight: ArrayLike | None = None) -> float:
    """Exposure-weighted concentration Gini (actuarial low-to-high convention).

    ``y_true`` is aggregate claim amount, ``y_pred`` is predicted rate, and
    ``sample_weight`` is exposure (unit exposure when omitted). Order by
    ascending prediction and integrate cumulative claim share ``C(u)`` against
    cumulative exposure share ``u``: ``G = 1 - 2 * integral(C(u), u=0..1)``.
    This is twice the signed area from the curve to the diagonal, within
    [-1, 1] for non-negative claims and positive exposure. Negative values
    indicate claims concentrated toward lower predictions; zero need not
    imply random predictions. Observed-rate ordering gives a hindsight upper
    bound, generally below one, equal to exposure-weighted inequality Gini.

    Pairwise absolute-difference inequality Gini measures observed-rate
    dispersion independently of predictions. This implementation instead
    integrates tied-score blocks, equivalently the Frees-Meyers-Cummings
    midrank formula. Ties are independent of row order; positive scaling
    preserves Gini. Returns 0 when total claims or total exposure is 0.
    """
    y_true, y_pred, w = _as_arrays(y_true, y_pred, sample_weight)
    cum_w, cum_o = _concentration_curve(y_true, y_pred, w)
    return float(1.0 - 2.0 * auc(cum_w, cum_o))


class Lorenz(NamedTuple):
    """Exposure-vs-claims concentration curve (actuarial ascending y_pred)."""

    exposure_pct: np.ndarray
    claims_pct: np.ndarray
    gini: float


def lorenz(y_true: ArrayLike, y_pred: ArrayLike, sample_weight: ArrayLike | None = None) -> Lorenz:
    """Return the ascending concentration curve plus the Gini.

    ``exposure_pct`` and ``claims_pct`` both start at 0.0 and end at 1.0,
    suitable for direct plotting. Policies are ordered by predicted rate,
    with equal scores aggregated before integration. The curve may cross the
    diagonal; Gini is twice its signed area to that diagonal. A lower curve
    dominates another only when it is nowhere above it.
    """
    y_true, y_pred, w = _as_arrays(y_true, y_pred, sample_weight)
    cum_w, cum_o = _concentration_curve(y_true, y_pred, w)
    return Lorenz(
        exposure_pct=cum_w,
        claims_pct=cum_o,
        gini=float(1.0 - 2.0 * auc(cum_w, cum_o)),
    )


def op_ratio(y_true: ArrayLike, y_pred: ArrayLike, sample_weight: ArrayLike | None = None) -> float:
    """Portfolio observed/predicted pure-premium ratio (1.0 = perfect level).

    observed  = sum(claim_amount) / sum(exposure)
    predicted = sum(pure_premium * exposure) / sum(exposure)
    """
    y_true, y_pred, w = _as_arrays(y_true, y_pred, sample_weight)
    total_w = w.sum()
    if total_w <= 0:
        return float("nan")
    observed_pp = y_true.sum() / total_w
    pred_pp = (y_pred * w).sum() / total_w
    if pred_pp <= 0:
        return float("nan")
    return float(observed_pp / pred_pp)


def _change_bands(percentage: pd.Series, undefined: str) -> pd.Series:
    """Band percentage changes at -50, -20, -5, 0, 5, 20 and 50, right-closed.

    A change within 1e-10 % (a relative 1e-12, the tariff agreement tolerance)
    is ``"unchanged"``, so rounding in log-space scoring, such as a rebased
    plan's, never shows as a move. A missing percentage is ``undefined``. The
    tariff review and the tariff plan premium comparison share these bands.
    """
    bands = pd.cut(percentage, [-np.inf, -50, -20, -5, 0, 5, 20, 50, np.inf]).astype(object)
    bands = bands.where(percentage.abs() > 1e-10, "unchanged")
    return bands.where(percentage.notna(), undefined)


def _tweedie_scores(
    claim_amount: np.ndarray, prediction: np.ndarray, exposure: np.ndarray
) -> tuple[float, float]:
    """Fixed-power rate deviance and D² against this partition's observed mean.

    Callers own input validation and the policy for nonpositive predictions.
    """
    observed_rate = claim_amount / exposure
    deviance = float(
        mean_tweedie_deviance(observed_rate, prediction, sample_weight=exposure, power=1.5)
    )
    null_deviance = 0.0
    if claim_amount.sum() > 0:
        null_prediction = np.full_like(prediction, claim_amount.sum() / exposure.sum())
        null_deviance = float(
            mean_tweedie_deviance(observed_rate, null_prediction, sample_weight=exposure, power=1.5)
        )
    return deviance, 1.0 - deviance / null_deviance if null_deviance > 0 else float("nan")


def stability_table(
    y_true: ArrayLike, y_pred: ArrayLike, sample_weight: ArrayLike | None, *, periods: ArrayLike
) -> pd.DataFrame:
    """Return exposure-weighted diagnostics for each naturally sorted period.

    ``y_true`` is aggregate claim amount, ``y_pred`` is predicted pure premium,
    and ``sample_weight`` is exposure. The fixed-power Tweedie deviance and
    period-relative :math:`D^2` use ``power=1.5``. ``D^2`` is ``NaN`` when the
    period's exposure-weighted observed-mean prediction has zero deviance.

    All inputs must be non-empty, one-dimensional, equal-length arrays without
    missing periods. Claim amounts must be non-negative and finite; predictions
    and exposures must be positive and finite.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    sample_weight = np.asarray(sample_weight, dtype=float)
    periods_dtype = getattr(periods, "dtype", None)
    if isinstance(periods_dtype, pd.CategoricalDtype) and periods_dtype.ordered:
        periods = pd.Categorical(periods, dtype=periods_dtype)
    else:
        periods = np.asarray(periods)

    if any(values.ndim != 1 for values in (y_true, y_pred, sample_weight, periods)):
        raise ValueError("stability_table inputs must be one-dimensional")
    if len(y_true) == 0:
        raise ValueError("stability_table inputs must be non-empty")
    if len({len(y_true), len(y_pred), len(sample_weight), len(periods)}) != 1:
        raise ValueError("stability_table inputs must have the same length")
    if pd.isna(periods).any():
        raise ValueError("periods must not contain missing values")
    periods_arr = np.asarray(periods)
    if pd.api.types.is_numeric_dtype(periods_arr) and not np.isfinite(periods_arr).all():
        raise ValueError("numeric periods must contain only finite values")
    if not np.isfinite(y_true).all() or np.any(y_true < 0):
        raise ValueError("y_true must contain only non-negative finite claim amounts")
    if not np.isfinite(y_pred).all() or np.any(y_pred <= 0):
        raise ValueError("y_pred must contain only positive finite predictions")
    if not np.isfinite(sample_weight).all() or np.any(sample_weight <= 0):
        raise ValueError("sample_weight must contain only positive finite exposures")
    if np.any(sample_weight < EXPOSURE_FLOOR):
        raise ValueError("sample_weight must be at least 1/366 (one day of exposure)")

    frame = pd.DataFrame(
        {
            "period": periods,
            "claim_amount": y_true,
            "prediction": y_pred,
            "exposure": sample_weight,
        }
    )
    rows = []
    for period, group in frame.groupby("period", observed=True, sort=True):
        claims = group["claim_amount"].to_numpy()
        predictions = group["prediction"].to_numpy()
        exposure = group["exposure"].to_numpy()
        exposure_total = float(exposure.sum())
        claim_total = float(claims.sum())
        predicted_total = float(np.dot(predictions, exposure))
        deviance, d2 = _tweedie_scores(claims, predictions, exposure)
        rows.append(
            {
                "period": period,
                "exposure": exposure_total,
                "claim_amount": claim_total,
                "predicted_claim_amount": predicted_total,
                "o_p_ratio": op_ratio(claims, predictions, exposure),
                "gini": gini(claims, predictions, exposure),
                "deviance": deviance,
                "d2": d2,
            }
        )

    out = pd.DataFrame.from_records(
        rows,
        columns=[
            "period",
            "exposure",
            "claim_amount",
            "predicted_claim_amount",
            "o_p_ratio",
            "gini",
            "deviance",
            "d2",
        ],
    )
    totals = out[["exposure", "claim_amount", "predicted_claim_amount"]].sum().to_numpy()
    expected = np.array([sample_weight.sum(), y_true.sum(), np.dot(y_pred, sample_weight)])
    if not np.allclose(totals, expected):
        raise RuntimeError("period totals do not reconcile with the complete input")
    return out


def calibration_table(
    y_true: ArrayLike,
    y_pred: ArrayLike,
    sample_weight: ArrayLike | None = None,
    *,
    groups: ArrayLike | None = None,
    n_bins: int = 10,
    claim_count: ArrayLike | None = None,
) -> pd.DataFrame:
    """Per-segment observed vs predicted pure premium, exposure, and O/P ratio.

    `y_true` = claim_amount, `y_pred` = predicted pure premium, `sample_weight` =
    exposure. When `groups` is None, segments are deciles of predicted risk,
    exposure-weighted when `sample_weight` is supplied. Otherwise `groups` is an
    array-like of one segment label per row; NaN labels form their own segment
    (``dropna=False``). Columns: group, exposure, claim_amount,
    predicted_claim_amount, observed_pure_premium, predicted_pure_premium,
    o_p_ratio; plus `claim_count` when provided as a finite, non-negative 1D
    vector with one value per input row.
    Constant predictions form one real group, including without weights.
    """
    weighted = sample_weight is not None
    y_true, y_pred, w = _as_arrays(y_true, y_pred, sample_weight)
    if claim_count is not None:
        claim_count = np.asarray(claim_count, dtype=float)
        if claim_count.ndim != 1:
            raise ValueError("claim_count must be one-dimensional")
        check_consistent_length(y_true, claim_count)
        if not np.isfinite(claim_count).all() or np.any(claim_count < 0):
            raise ValueError("claim_count must contain only non-negative finite values")
    if groups is None:
        groups = make_strata(y_pred, w if weighted else None, n_strata=n_bins)
    else:
        groups_dtype = getattr(groups, "dtype", None)
        if isinstance(groups_dtype, pd.CategoricalDtype) and groups_dtype.ordered:
            groups = pd.Categorical(groups, dtype=groups_dtype)
        else:
            groups = np.asarray(groups)
    df = pd.DataFrame({"y_true": y_true, "y_pred": y_pred, "exposure": w, "group": groups})
    df["predicted_claim_amount"] = df["y_pred"] * df["exposure"]
    grouped = df.groupby("group", observed=True, dropna=False)
    out = grouped.agg(
        exposure=("exposure", "sum"),
        claim_amount=("y_true", "sum"),
        predicted_claim_amount=("predicted_claim_amount", "sum"),
    )
    if claim_count is not None:
        df["claim_count"] = claim_count
        out["claim_count"] = grouped["claim_count"].sum()
    if (out["exposure"] < EXPOSURE_FLOOR).any():
        bad = out.index[out["exposure"] < EXPOSURE_FLOOR].tolist()
        raise ValueError(
            "calibration_table: segment exposure must sum to at least 1/366 "
            f"(one day); degenerate segments: {bad}"
        )
    out["observed_pure_premium"] = out["claim_amount"] / out["exposure"]
    out["predicted_pure_premium"] = out["predicted_claim_amount"] / out["exposure"]
    out["o_p_ratio"] = out["observed_pure_premium"] / out["predicted_pure_premium"]
    return out.reset_index()


def one_way_table(
    X: pd.DataFrame,
    feature: str,
    y_true: ArrayLike,
    y_pred: ArrayLike,
    sample_weight: ArrayLike | None = None,
    *,
    n_bins: int | None = 10,
) -> pd.DataFrame:
    """Per-level observed vs predicted pure premium for one feature.

    Buckets rows by ``feature``. Categorical / low-cardinality features are
    kept at their actual level (grouped levels from ``AutoGrouper`` are
    preserved as-is, including declared ordered-category order). Numeric features
    with ``n_bins=None`` get one level
    per unique raw value (natural-value one-way on test rows: driver age
    has as many points as distinct values); an integer ``n_bins`` exposure-
    weight quantiles numeric features into ``n_bins`` bins for near-
    continuous features like density.

    ``y_true`` = claim_amount, ``y_pred`` = predicted pure premium (rate),
    ``sample_weight`` = exposure. Output columns:

    level, level_label, level_center, exposure, claim_amount,
    predicted_claim_amount, observed_pure_premium, predicted_pure_premium,
    o_p_ratio.

    ``level`` is the grouping key (integer code for numeric binned, raw value
    for numeric unique-value mode and categorical). ``level_label`` is a
    human-readable label (bin interval ``[a, b]`` for quantiled numeric, the
    actual level otherwise). ``level_center`` is the exposure-weighted mean
    of the raw feature within the bin (quantiled numeric only); the raw
    value itself in unique-value mode; ``NaN`` for categorical or missing
    values. Numeric missing rows retain their totals as ``Missing`` with
    an undefined centre, and their exposure does not affect bin boundaries.
    """
    if feature not in X.columns:
        raise ValueError(f"feature {feature!r} not in X.columns")
    y_true, y_pred, w = _as_arrays(y_true, y_pred, sample_weight)
    values = X[feature]
    is_numeric = pd.api.types.is_numeric_dtype(values)
    if is_numeric and n_bins is not None and values.nunique(dropna=True) > n_bins:
        raw = values.to_numpy(dtype=float)
        codes = make_strata(raw, w, n_strata=n_bins)
        valid = codes >= 0
        labels = _format_numeric_labels(raw, codes)
        centers = np.full(len(codes), np.nan, dtype=float)
        valid_codes = np.unique(codes[valid])
        for code in valid_codes:
            mask = codes == code
            total_w = w[mask].sum()
            centers[codes == code] = (
                np.average(raw[mask], weights=w[mask]) if total_w > 0 else np.nan
            )
        levels = codes
    elif is_numeric:
        raw = values.to_numpy(dtype=float)
        levels = raw
        labels = np.array(["Missing" if np.isnan(v) else f"{v:g}" for v in raw], dtype=object)
        centers = raw
    else:
        raw = values.astype(object).to_numpy()
        levels = raw
        labels = np.where(pd.isna(raw), "nan", raw.astype(str))
        centers = np.full(len(raw), np.nan, dtype=float)
    df = pd.DataFrame(
        {
            "y_true": y_true,
            "y_pred": y_pred,
            "exposure": w,
            "level": levels,
            "level_label": labels,
            "level_center": centers,
        }
    )
    if isinstance(values.dtype, pd.CategoricalDtype) and values.dtype.ordered:
        df["level"] = pd.Categorical(values, dtype=values.dtype)
    df["predicted_claim_amount"] = df["y_pred"] * df["exposure"]
    grouped = df.groupby("level", observed=True, sort=True, dropna=False)
    out = grouped.agg(
        level_label=("level_label", "first"),
        level_center=("level_center", "first"),
        exposure=("exposure", "sum"),
        claim_amount=("y_true", "sum"),
        predicted_claim_amount=("predicted_claim_amount", "sum"),
    )
    if (out["exposure"] < EXPOSURE_FLOOR).any():
        bad = out.index[out["exposure"] < EXPOSURE_FLOOR].tolist()
        raise ValueError(
            "one_way_table: level exposure must sum to at least 1/366 "
            f"(one day); degenerate levels: {bad}"
        )
    out["observed_pure_premium"] = out["claim_amount"] / out["exposure"]
    out["predicted_pure_premium"] = out["predicted_claim_amount"] / out["exposure"]
    out["o_p_ratio"] = out["observed_pure_premium"] / out["predicted_pure_premium"]
    out = out.reset_index()
    out["level_center"] = out["level_center"].astype(float)
    return out[
        [
            "level",
            "level_label",
            "level_center",
            "exposure",
            "claim_amount",
            "predicted_claim_amount",
            "observed_pure_premium",
            "predicted_pure_premium",
            "o_p_ratio",
        ]
    ]


def _format_numeric_labels(raw: np.ndarray, codes: np.ndarray) -> np.ndarray:
    """Return a per-row interval label ``[lo, hi]`` for the bin each row belongs to."""
    labels = np.full(len(raw), "Missing", dtype=object)
    for code in np.unique(codes[codes >= 0]):
        mask = codes == code
        values = raw[mask]
        labels[mask] = f"[{values.min():g}, {values.max():g}]"
    return labels


_RATIO_EPS = 1e-12


def double_lift_table(
    y_true: ArrayLike,
    pred_a: ArrayLike,
    pred_b: ArrayLike,
    sample_weight: ArrayLike | None = None,
    *,
    n_bins: int = 10,
    label_a: str = "model A",
    label_b: str = "model B",
) -> pd.DataFrame:
    """Per-decile observed pure premium ordered by the ``pred_a / pred_b`` ratio.

    Policies are bucketed into exposure-weighted deciles of the ratio (high
    ratio = A predicts a higher rate relative to B), and per decile the table reports
    exposure-weighted mean ratio, exposure, observed pure premium, and predicted
    pure premium for both A and B. Compare each predicted rate with observations within
    each ratio group; rising observations alone cannot select a model. Extreme
    ratio groups contain the largest relative disagreements, whose credibility
    depends on exposure and claims. Rates are absolute, not normalized by
    portfolio means. Use ``azoic.plots.plot_double_lift`` to render.

    Both predictions are floored at ``_RATIO_EPS`` to avoid division-by-zero
    when a GBM objective returns exact zeros (Poisson on never-claimed rows).
    Generated model columns must be distinct and must not match reserved output
    columns (for example, ``label_a="observed"`` is invalid). Each segment must
    sum to at least one day of exposure, as in calibration and one-way tables.
    """
    rate_columns = [f"{label_a}_pure_premium", f"{label_b}_pure_premium"]
    reserved = {
        "group",
        "mean_ratio",
        "exposure",
        "claim_amount",
        "predicted_claim_amount_a",
        "predicted_claim_amount_b",
        "observed_pure_premium",
    }
    if len(set(rate_columns)) != 2 or reserved.intersection(rate_columns):
        raise ValueError("double_lift_table: model column names must be distinct and unreserved")
    y_true, pred_a, w = _as_arrays(y_true, pred_a, sample_weight)
    pred_b = np.asarray(pred_b, dtype=float)
    if pred_b.shape != pred_a.shape:
        raise ValueError(f"pred_b shape {pred_b.shape} does not match pred_a shape {pred_a.shape}")
    if not np.isfinite(pred_b).all():
        raise ValueError("pred_b must contain only finite predictions")
    a = np.maximum(pred_a, _RATIO_EPS)
    b = np.maximum(pred_b, _RATIO_EPS)
    ratio = a / b
    strata = make_strata(ratio, w, n_strata=n_bins)
    df = pd.DataFrame(
        {
            "y_true": y_true,
            "pred_a": pred_a,
            "pred_b": pred_b,
            "exposure": w,
            "ratio": ratio,
            "group": strata,
        }
    )
    df = df.loc[df["group"] >= 0]
    if df.empty:
        raise ValueError("no rows with finite ratio strata")
    df["weighted_ratio"] = df["ratio"] * df["exposure"]
    df["predicted_claim_amount_a"] = df["pred_a"] * df["exposure"]
    df["predicted_claim_amount_b"] = df["pred_b"] * df["exposure"]
    grouped = df.groupby("group", observed=True)
    out = grouped.agg(
        mean_ratio=("weighted_ratio", "sum"),
        exposure=("exposure", "sum"),
        claim_amount=("y_true", "sum"),
        predicted_claim_amount_a=("predicted_claim_amount_a", "sum"),
        predicted_claim_amount_b=("predicted_claim_amount_b", "sum"),
    )
    if (out["exposure"] < EXPOSURE_FLOOR).any():
        bad = out.index[out["exposure"] < EXPOSURE_FLOOR].tolist()
        raise ValueError(
            "double_lift_table: segment exposure must sum to at least 1/366 "
            f"(one day); degenerate segments: {bad}"
        )
    out["mean_ratio"] = out["mean_ratio"] / out["exposure"]
    out["observed_pure_premium"] = out["claim_amount"] / out["exposure"]
    out[rate_columns[0]] = out["predicted_claim_amount_a"] / out["exposure"]
    out[rate_columns[1]] = out["predicted_claim_amount_b"] / out["exposure"]
    return out.reset_index()
