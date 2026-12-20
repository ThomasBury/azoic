"""Multiplicative tariff export for a fitted ``RiskGLM``.

A log-link GLM (Tweedie / Poisson / Gamma) is a multiplicative model:

    predict(X) = exp(intercept + sum_numeric coef * x + sum_cat coef[level])
               = base * prod_numeric exp(coef * x) * prod_cat factor[level]

glum encodes categoricals as full one-hot (``drop_first=False``); the actuary
picks a reference level per categorical feature, folds its coefficient into
the base rate, and applies every other level as a relativity to that
reference. ``extract_tariff`` returns that structure; ``apply_tariff``
applies it back to data; ``export_tariff`` writes a 3-sheet xlsx.

The workbook contract has three sheets:
    * ``base_rate``        -- one row with the multiplicative base (intercept
      folded with reference-level factors) plus the GLM family / link and the
      recalibration flag and scoring-rule version. When ``(X, y, exposure_col)`` and
      ``recalibrate=True`` are given, the base is shifted so the tariff
      reproduces the observed portfolio total claim amount.
    * ``factors``          -- one row per (feature, level). Numeric features
      carry a single ``_per_unit`` row (apply as ``EXP(log_coefficient * value)``);
      categorical features carry one row per level (apply as the matching
      factor, reference level = ``1.0``).
    * ``mappings``         -- feature and preprocessing summaries plus ordered
      typed records for scoring raw inputs.
"""

from __future__ import annotations

import json
import os
import re
from bisect import bisect_left, bisect_right
from collections.abc import Hashable, Iterable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
from itertools import chain, groupby, pairwise
from math import exp, fsum, isfinite, log
from numbers import Integral, Real
from pathlib import Path
from stat import S_IMODE
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Annotated, Any, Literal

import numpy as np
import pandas as pd
import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from sklearn.utils.validation import check_array, check_consistent_length
from yaml.composer import ComposerError

import azoic
from azoic.data import EXPOSURE_FLOOR, DatasetSpec
from azoic.metrics import _change_bands, mean_tweedie_deviance
from azoic.models import RiskGBM, RiskGLM, _pop_weight
from azoic.preprocessing import AutoBinner, AutoGrouper, _category_codes, _category_key

__all__ = [
    "export_production",
    "RevisedTariff",
    "revise_tariff",
    "distill_gbm",
    "export_tariff",
    "export_tariff_json",
    "load_tariff_json",
    "TariffScorer",
    "TariffPlan",
    "extract_tariff",
    "most_exposed_levels",
    "apply_tariff",
    "recalibrate_for_total",
]

_WORKBOOK_SCORING_RULE_VERSION = 3
_CONTINUOUS_APPLICATION = "EXP(log_coefficient * value)"
_AGREEMENT_RTOL = 1e-12


class _StrictJSON(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class _BooleanLabel(_StrictJSON):
    type: Literal["bool"]
    value: bool


class _IntegerLabel(_StrictJSON):
    type: Literal["int"]
    value: Annotated[str, Field(pattern=r"^(0|-?[1-9][0-9]*)$")]


class _FloatLabel(_StrictJSON):
    type: Literal["float"]
    value: float


class _TextLabel(_StrictJSON):
    type: Literal["str"]
    value: str


class _NonfiniteInput(_StrictJSON):
    type: Literal["nonfinite"]
    value: Literal["inf", "-inf"]


_Label = Annotated[
    _BooleanLabel | _IntegerLabel | _FloatLabel | _TextLabel, Field(discriminator="type")
]
_QuoteValue = (
    Annotated[
        _BooleanLabel | _IntegerLabel | _FloatLabel | _TextLabel | _NonfiniteInput,
        Field(discriminator="type"),
    ]
    | None
)
_TariffID = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_Nonnegative = Annotated[float, Field(ge=0)]


class _BinMapping(_StrictJSON):
    edges: list[float]
    closure: Literal["left", "right"]
    labels: Annotated[list[_Label], Field(min_length=1)]
    missing: _Label


class _GroupEntry(_StrictJSON):
    level: _Label
    group: _Label


class _GroupMapping(_StrictJSON):
    groups: list[_GroupEntry]
    missing: _Label
    unseen: _Label


class _Bins(_StrictJSON):
    step: str
    type: Literal["bins"]
    features: dict[str, _BinMapping]


class _Groups(_StrictJSON):
    step: str
    type: Literal["groups"]
    features: dict[str, _GroupMapping]


class _Predictor(_StrictJSON):
    name: str
    input_kind: Literal["numeric", "typed_category"]
    unit: Annotated[str, Field(pattern=r"\S")]


class _NumericTerm(_StrictJSON):
    feature: str
    log_coefficient: float


class _LevelFactor(_StrictJSON):
    level: _Label
    factor: Annotated[float, Field(gt=0)]


class _CategoricalTerm(_StrictJSON):
    feature: str
    reference: _Label
    levels: Annotated[list[_LevelFactor], Field(min_length=1)]


class _LossBasis(_StrictJSON):
    currency: str | None
    observation_period: str | None
    claim_valuation_basis: str | None
    adjustments: list[str]


class _TariffJSON(_StrictJSON):
    format: Literal["azoic.tariff.1"]
    tariff_id: _TariffID
    model: str | None
    features: Annotated[list[_Predictor], Field(min_length=1)]
    loss_basis: _LossBasis
    prediction_unit: Literal["claim currency per exposure year"]
    base_rate: _Nonnegative
    numeric_terms: list[_NumericTerm]
    categorical_terms: list[_CategoricalTerm]
    transformations: list[Annotated[_Bins | _Groups, Field(discriminator="type")]]


class _AgreementCase(_StrictJSON):
    case: str
    input: dict[str, _QuoteValue]
    exposure_years: _Nonnegative


class _AcceptedQuote(_AgreementCase):
    outcome: Literal["rate"]
    expected_rate: _Nonnegative
    expected_period_cost: _Nonnegative


class _RejectedQuote(_AgreementCase):
    outcome: Literal["reject"]


class _AgreementJSON(_StrictJSON):
    format: Literal["azoic.tariff.1"]
    tariff_id: _TariffID
    cases: Annotated[
        list[Annotated[_AcceptedQuote | _RejectedQuote, Field(discriminator="outcome")]],
        Field(min_length=1),
    ]


_TARIFF_PLAN_FORMAT = "azoic.tariff-plan.1"
_Text = Annotated[str, Field(pattern=r"\S")]


def _calendar_date(value: str) -> str:
    date.fromisoformat(value)
    return value


class _TariffPlanJSON(_StrictJSON):
    format: Literal["azoic.tariff-plan.1"]
    plan_id: _TariffID
    name: _Text
    version: _Text
    effective_date: Annotated[
        str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_calendar_date)
    ]
    line_of_business: _Text
    tariff: _TariffJSON
    agreement: _AgreementJSON


def distill_gbm(
    teacher: RiskGBM | Pipeline,
    X_fit: pd.DataFrame,
    X_validation: pd.DataFrame,
) -> RiskGLM | Pipeline:
    """Fit a log-link GLM student to a fitted positive-objective GBM.

    Distillation is an optional way to express the teacher as a multiplicative
    tariff; it is not an accuracy method. The metrics measure agreement with
    the teacher, not with claims: compare the student with a direct GLM on the
    same held-out claims before using it. Exporting the student requires
    preprocessing that ``export_tariff`` supports.

    The student is a ``RiskGLM`` that inherits the teacher's objective as its
    family (tweedie, poisson, or gamma) and, for tweedie, the teacher's
    ``tweedie_variance_power``; it fits with the ``RiskGLM`` default
    ``alpha=0.001``. The fit frame teaches the student; the separate
    validation frame supplies only held-out fidelity metrics. Both use the
    teacher's exposure column as sample weight, and both frames must yield
    positive, finite exposure and teacher predictions. A pipeline result
    contains copied, already-fitted upstream preprocessing (bins and group
    mappings are not relearned) and exposes the metrics in
    ``distillation_metrics_``.

    Callers must supply disjoint observations for fitting and validation.
    The object-identity guard only rejects reuse of the same frame object;
    distinct frames (including copies) do not prove row independence. The CLI
    uses the run's stored training and test positions.
    """
    if not isinstance(X_fit, pd.DataFrame) or not isinstance(X_validation, pd.DataFrame):
        raise TypeError("distill_gbm requires pandas DataFrame fit and validation frames")
    if X_fit.empty or X_validation.empty or X_fit is X_validation:
        raise ValueError("distill_gbm requires non-empty, separate fit and validation frames")

    gbm = teacher.steps[-1][1] if isinstance(teacher, Pipeline) else teacher
    if not isinstance(gbm, RiskGBM):
        raise ValueError("distill_gbm requires a RiskGBM or a pipeline ending in RiskGBM")
    if not hasattr(gbm, "backend_"):
        raise ValueError("distill_gbm requires a fitted RiskGBM teacher")
    if gbm.objective not in {"tweedie", "poisson", "gamma"}:
        raise ValueError(
            "distill_gbm supports only tweedie, poisson, and gamma objectives; "
            f"got {gbm.objective!r}"
        )
    if gbm.exposure_col is None:
        raise ValueError("distill_gbm requires the teacher to define exposure_col")

    for name, frame in (("fit", X_fit), ("validation", X_validation)):
        if gbm.exposure_col not in frame:
            raise ValueError(f"distill_gbm {name} frame is missing {gbm.exposure_col!r}")
        exposure = frame[gbm.exposure_col].to_numpy(dtype=float)
        if not np.isfinite(exposure).all() or np.any(exposure <= 0):
            raise ValueError(f"distill_gbm {name} exposure must be positive and finite")

    fit_frame, validation_frame = X_fit, X_validation
    if isinstance(teacher, Pipeline) and len(teacher.steps) > 1:
        fit_frame = teacher[:-1].transform(X_fit)
        validation_frame = teacher[:-1].transform(X_validation)
    teacher_fit = np.asarray(gbm.predict(fit_frame), dtype=float)
    teacher_validation = np.asarray(gbm.predict(validation_frame), dtype=float)
    for name, prediction in (("fit", teacher_fit), ("validation", teacher_validation)):
        if not np.isfinite(prediction).all() or np.any(prediction <= 0):
            raise ValueError(f"distill_gbm teacher {name} predictions must be positive and finite")

    student = RiskGLM(
        family=gbm.objective,
        link="log",
        exposure_col=gbm.exposure_col,
        tweedie_power=(gbm.tweedie_variance_power if gbm.objective == "tweedie" else None),
    ).fit(fit_frame, teacher_fit)
    student_validation = np.asarray(student.predict(validation_frame), dtype=float)
    if not np.isfinite(student_validation).all() or np.any(student_validation <= 0):
        raise ValueError("distill_gbm student validation predictions must be positive and finite")

    exposure_validation = X_validation[gbm.exposure_col].to_numpy(dtype=float)
    power = {
        "poisson": 1.0,
        "gamma": 2.0,
        "tweedie": gbm.tweedie_variance_power,
    }[gbm.objective]
    metrics = {
        "teacher_student_deviance": float(
            mean_tweedie_deviance(
                teacher_validation,
                student_validation,
                sample_weight=exposure_validation,
                power=power,
            )
        ),
        "student_teacher_total_ratio": float(
            np.dot(student_validation, exposure_validation)
            / np.dot(teacher_validation, exposure_validation)
        ),
    }
    student.distillation_metrics_ = metrics
    if not isinstance(teacher, Pipeline):
        return student
    distilled = Pipeline(
        [*deepcopy(teacher.steps[:-1]), (teacher.steps[-1][0], student)],
        memory=teacher.memory,
        verbose=teacher.verbose,
    )
    vars(distilled)["distillation_metrics_"] = metrics
    return distilled


def _require_log_link(backend) -> None:
    """Multiplicative composition is exact only for a log link. Glum may keep
    ``backend.link == "auto"`` post-fit, so verify the resolved ``link_instance``
    class rather than the stored string."""
    inst = getattr(backend, "link_instance", None)
    cls = type(inst).__name__ if inst is not None else ""
    if cls.endswith("LogLink"):
        return
    link_str = getattr(backend, "link", "")
    raise ValueError(
        "export_tariff requires a log-link GLM (multiplicative tariff); "
        f"got backend.link={link_str!r} resolved to {cls!r}. "
        "Pass `link='log'` when constructing RiskGLM."
    )


def _positive_exp(log_value, name):
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        value = np.exp(log_value)
    if not np.isfinite(value).all() or np.any(value <= 0):
        raise ValueError(f"{name} must be representable as positive and finite values")
    return value


def extract_tariff(glm: RiskGLM, *, reference: Mapping[str, Hashable] | None = None) -> dict:
    """Decompose a fitted ``RiskGLM`` into a multiplicative tariff structure.

    Returns a dict with keys:
        ``base_rate``   -- structural base (intercept folded with the
            reference-level coefficients for each categorical feature).
        ``reference``   -- ``{categorical_feature: chosen_reference_level}``.
        ``numeric``      -- ``{numeric_feature: coefficient}``.
        ``categorical`` -- ``{categorical_feature: {level: multiplicative_factor
            relative to reference}}`` (reference level has factor ``1.0``).
        ``mapping``     -- ``pd.DataFrame`` describing the feature encoding.

    The returned ``base_rate`` is *structural* (intercept + ref levels only);
    pass the returned dict through ``recalibrate_for_total`` (or call
    ``export_tariff`` with the ``(X, y, exposure_col, recalibrate=True)``
    quadruple) to shift the base so the tariff reproduces an observed
    portfolio total.

    Coefficients must be finite; the structural base and categorical factors
    must be representable as positive, finite floats. Numeric coefficients
    remain in log space; workbook export additionally requires representable
    per-unit factors.
    """
    if not hasattr(glm, "backend_"):
        raise ValueError("extract_tariff: glm must be fitted (no `backend_` attr).")
    backend = glm.backend_
    _require_log_link(backend)

    coefs = np.asarray(backend.coef_, dtype=float)
    intercept = float(backend.intercept_)
    if not np.isfinite(coefs).all() or not np.isfinite(intercept):
        raise ValueError("extract_tariff: coefficients and intercept must be finite")
    term_names = list(getattr(backend, "term_names_", []) or [])
    cat_levels: dict[str, list[Hashable]] = dict(getattr(backend, "categorical_levels_", {}) or {})
    if len(term_names) != len(coefs):
        raise ValueError(
            "extract_tariff: glum metadata mismatch: "
            f"term_names_ has {len(term_names)} entries but coef_ has {len(coefs)}."
        )
    for feat, levels in cat_levels.items():
        if not levels:
            raise ValueError(
                "extract_tariff: glum metadata mismatch for categorical feature "
                f"{feat!r}: categorical_levels_ is empty."
            )
        count = term_names.count(feat)
        if count != len(levels):
            raise ValueError(
                "extract_tariff: glum metadata mismatch for categorical feature "
                f"{feat!r}: term_names_ has {count} entries but categorical_levels_ has "
                f"{len(levels)}."
            )

    numeric: dict[str, float] = {}
    raw_cat: dict[str, dict[Hashable, float]] = {feat: {} for feat in cat_levels}
    positions = dict.fromkeys(cat_levels, 0)
    for term, coef in zip(term_names, coefs, strict=True):
        if term not in cat_levels:
            if term in numeric:
                raise ValueError(
                    f"extract_tariff: glum metadata mismatch: duplicate numeric term {term!r}."
                )
            numeric[term] = float(coef)
            continue
        position = positions[term]
        raw_cat[term][cat_levels[term][position]] = float(coef)
        positions[term] += 1

    chosen_ref: dict[str, Hashable] = {}
    reference = dict(reference or {})
    unknown = [feature for feature in reference if feature not in cat_levels]
    if unknown:
        raise ValueError(
            f"reference features {unknown} are not categorical model inputs {list(cat_levels)}"
        )
    for feat, levels in cat_levels.items():
        if feat in reference:
            ref = reference[feat]
            if not any(type(ref) is type(level) and ref == level for level in levels):
                raise ValueError(
                    f"reference level {ref!r} not in feature {feat!r} levels {list(levels)}"
                )
            chosen_ref[feat] = ref
        else:
            chosen_ref[feat] = levels[0]

    base_rate = float(
        _positive_exp(
            fsum([intercept, *(raw_cat[feat][ref] for feat, ref in chosen_ref.items())]),
            "extract_tariff: structural base",
        )
    )

    categorical: dict[str, dict[Hashable, float]] = {}
    for feat, levels in cat_levels.items():
        level_coefs = raw_cat[feat]
        ref_coef = level_coefs[chosen_ref[feat]]
        categorical[feat] = {
            level: float(
                _positive_exp(
                    level_coefs[level] - ref_coef,
                    f"extract_tariff: categorical factor {feat!r}/{level!r}",
                )
            )
            for level in levels
        }

    return {
        "base_rate": base_rate,
        "reference": chosen_ref,
        "numeric": numeric,
        "categorical": categorical,
        "mapping": _mapping_frame(backend, cat_levels=cat_levels, reference=chosen_ref),
    }


def most_exposed_levels(
    estimator: RiskGLM | Pipeline, X: pd.DataFrame, exposure_col: str
) -> dict[str, Hashable]:
    """Return the typed level with the most exposure for each categorical model input.

    ``X`` passes through the fitted native preprocessing, so the levels are the
    model's bin and group labels. Keys follow the model's feature order, and
    ties go to the earlier level in glum's level order. Pass the result as
    ``reference=`` to an export or revision; exports never choose it
    implicitly. Every row needs at least one day of exposure, and every
    model-input level must be known to the model.
    """
    glm, _, _ = _workbook_parts(estimator)
    if not isinstance(glm, RiskGLM) or not hasattr(glm, "backend_"):
        raise ValueError("most_exposed_levels requires a fitted RiskGLM or supported GLM pipeline")
    if len(X) == 0:
        raise ValueError("most_exposed_levels requires at least one row")
    _, exposure = _pop_weight(X, exposure_col, None, require_exposure=True)
    inputs = _tariff_features(estimator, X[[c for c in estimator.feature_names_in_ if c in X]])
    cat_levels = dict(getattr(glm.backend_, "categorical_levels_", {}) or {})
    chosen = {}
    for feature in glm.feature_names_in_:
        if feature not in cat_levels:
            continue
        levels = list(cat_levels[feature])
        codes = _category_codes(inputs[feature], levels)
        if np.any(codes < 0):
            raise ValueError(
                f"most_exposed_levels: feature {feature!r} has missing or unseen model-input levels"
            )
        totals = np.bincount(codes, weights=exposure, minlength=len(levels))
        chosen[feature] = levels[int(np.argmax(totals))]
    return chosen


def _mapping_frame(backend, *, cat_levels, reference) -> pd.DataFrame:
    term_names = list(getattr(backend, "term_names_", []) or [])
    cat_set = set(cat_levels)
    rows: list[dict] = []
    seen: set[str] = set()
    for term in term_names:
        if term in seen:
            continue
        seen.add(term)
        if term in cat_set:
            levels = list(cat_levels[term])
            rows.append(
                {
                    "feature": term,
                    "role": "categorical",
                    "dtype": "category",
                    "levels": ", ".join(map(str, levels)),
                    "n_levels": len(levels),
                    "reference_level": str(reference[term]),
                }
            )
        else:
            rows.append(
                {
                    "feature": term,
                    "role": "numeric",
                    "dtype": "",
                    "levels": "",
                    "n_levels": 0,
                    "reference_level": "",
                }
            )
    return pd.DataFrame(
        rows,
        columns=pd.Index(["feature", "role", "dtype", "levels", "n_levels", "reference_level"]),
    )


def _factors_frame(tariff: dict) -> pd.DataFrame:
    """One row per (feature, level): numeric gets `_per_unit`, categorical
    gets one row per level."""
    rows: list[dict] = []
    for feat, coef in tariff["numeric"].items():
        rows.append(
            {
                "feature": feat,
                "level": "_per_unit",
                "multiplicative_factor": float(
                    _positive_exp(coef, f"export_tariff: per-unit factor {feat!r}")
                ),
                "application": _CONTINUOUS_APPLICATION,
                "log_coefficient": coef,
            }
        )
    for feat, lvl_factors in tariff["categorical"].items():
        for lvl, f in lvl_factors.items():
            if not np.isfinite(f) or f <= 0:
                raise ValueError("export_tariff: categorical factors must be positive and finite")
            rows.append(
                {
                    "feature": feat,
                    "level": lvl,
                    "multiplicative_factor": float(f),
                    "application": "multiply_by_factor_matching_level",
                }
            )
    return pd.DataFrame(
        rows,
        columns=pd.Index(
            ["feature", "level", "multiplicative_factor", "application", "log_coefficient"]
        ),
    ).assign(level=pd.Series([row["level"] for row in rows], dtype=object))


def apply_tariff(tariff: dict, X: pd.DataFrame) -> np.ndarray:
    """Per-row pure-premium rate under the multiplicative tariff on ``X``.

    Equivalent to ``RiskGLM.predict(X)`` when ``tariff`` has not been
    recalibrated. Numeric inputs must be finite and categorical levels must
    have been seen when the tariff was extracted. The linear predictor is
    summed before exponentiation. Invalid factors and unrepresentable rates
    raise ``ValueError``; a zero recalibrated base produces zero rates.
    """
    if not isinstance(X, pd.DataFrame):
        raise TypeError("apply_tariff requires a pandas DataFrame X.")
    base = float(tariff["base_rate"])
    if not np.isfinite(base) or base < 0:
        raise ValueError("apply_tariff: base rate must be non-negative and finite")
    linear = np.full(len(X), np.log(base) if base > 0 else 0.0, dtype=float)

    for feat, coef in tariff["numeric"].items():
        if feat not in X.columns:
            raise KeyError(f"apply_tariff: numeric feature {feat!r} not in X.columns")
        values = X[feat].to_numpy(dtype=float)
        if not np.isfinite(values).all():
            raise ValueError(f"apply_tariff: numeric feature {feat!r} must be finite")
        if not np.isfinite(coef):
            raise ValueError(f"apply_tariff: numeric coefficient {feat!r} must be finite")
        with np.errstate(over="ignore", invalid="ignore"):
            linear += coef * values

    for feat, lvl_factors in tariff["categorical"].items():
        if feat not in X.columns:
            raise KeyError(f"apply_tariff: categorical feature {feat!r} not in X.columns")
        level_values = np.asarray(list(lvl_factors.values()), dtype=float)
        if not np.isfinite(level_values).all() or np.any(level_values <= 0):
            raise ValueError(
                f"apply_tariff: categorical factors {feat!r} must be positive and finite"
            )
        codes = _category_codes(X[feat], lvl_factors)
        if (codes < 0).any():
            unknown = X.loc[codes < 0, feat].drop_duplicates().tolist()
            raise ValueError(
                f"apply_tariff: categorical feature {feat!r} has unknown levels: {unknown}"
            )
        with np.errstate(over="ignore", invalid="ignore"):
            linear += np.log(level_values[codes])

    if base == 0:
        return np.zeros(len(X), dtype=float)
    return _positive_exp(linear, "apply_tariff: rates")


def recalibrate_for_total(
    tariff: dict,
    *,
    predicted_total: float,
    observed_total: float,
) -> float:
    """Shift the tariff base so it reproduces an observed portfolio total.

    ``predicted_total`` is the sum of model-predicted pure premium times
    exposure; ``observed_total`` is the sum of observed aggregate claim amount.
    Returns the new base rate. A zero observed total returns zero; otherwise
    an unrepresentable adjusted base raises ``ValueError``.
    """
    if not np.isfinite(predicted_total) or predicted_total <= 0:
        raise ValueError("recalibrate: model predicted total must be positive and finite")
    if not np.isfinite(observed_total) or observed_total < 0:
        raise ValueError("recalibrate: observed total must be non-negative and finite")
    base = float(tariff["base_rate"])
    if not np.isfinite(base) or base < 0:
        raise ValueError("recalibrate: base rate must be non-negative and finite")
    if observed_total == 0 or base == 0:
        return 0.0
    return float(
        _positive_exp(
            fsum([np.log(base), np.log(observed_total), -np.log(predicted_total)]),
            "recalibrate: base rate",
        )
    )


def _workbook_parts(estimator):
    if not isinstance(estimator, Pipeline):
        return estimator, pd.DataFrame(), []

    from azoic.workflow import _drop_columns

    rows = []
    transforms: list[dict[str, Any]] = []
    for name, step in estimator.steps[:-1]:
        if step is None or (isinstance(step, str) and step == "passthrough"):
            continue
        if type(step) is AutoBinner:
            features = {}
            for feature, edges in step.mapping_.items():
                levels = list(step.category_dtypes_[feature].categories)
                missing = step.missing_[feature]
                closure = step.closure_[feature]
                features[feature] = {
                    "edges": edges.tolist(),
                    "closure": closure,
                    "missing_bin": missing,
                    "labels": levels,
                }
                rows.append(
                    {
                        "feature": feature,
                        "role": "binned",
                        "dtype": "category",
                        "levels": ", ".join(map(str, levels)),
                        "n_levels": len(levels),
                        "reference_level": "",
                        "mapping": ", ".join(map(str, edges)),
                        "interval_closure": closure,
                        "missing_destination": str(levels[missing]),
                        "missing_destination_type": _category_key(levels[missing])[0].__name__,
                    }
                )
            transforms.append({"step": name, "type": "bins", "features": features})
        elif type(step) is AutoGrouper:
            features = {}
            for feature, mapping in step.mapping_.items():
                levels = list(step.category_dtypes_[feature].categories)
                missing = step.missing_[feature]
                unseen = step.unseen_.get(feature, missing)
                features[feature] = {
                    "groups": [
                        {"level": level, "group": group} for level, group in mapping.items()
                    ],
                    "missing": missing,
                    "unseen": unseen,
                }
                rows.append(
                    {
                        "feature": feature,
                        "role": "grouped",
                        "dtype": "category",
                        "levels": ", ".join(map(str, levels)),
                        "n_levels": len(levels),
                        "reference_level": "",
                        "mapping": "; ".join(
                            f"{level!r} -> {group!r}"
                            for level, group in sorted(
                                mapping.items(),
                                key=lambda item: str(item[0]),
                            )
                        ),
                        "missing_destination": str(missing),
                        "missing_destination_type": _category_key(missing)[0].__name__,
                        "unseen_destination": str(unseen),
                        "unseen_destination_type": _category_key(unseen)[0].__name__,
                    }
                )
            transforms.append({"step": name, "type": "groups", "features": features})
        elif (
            type(step) is FunctionTransformer
            and step.func is _drop_columns
            and not step.validate
            and step.feature_names_out is None
        ):
            columns = step.kw_args["columns"]
            if isinstance(columns, str):
                columns = [columns]
            rows.extend({"feature": column, "role": "dropped"} for column in columns)
        else:
            raise ValueError(
                f"export_tariff: unsupported preprocessing step {name!r} "
                f"({type(step).__name__}); only AutoBinner, AutoGrouper, workflow "
                "column removal, None and 'passthrough' can be represented in a tariff"
            )
    return estimator.steps[-1][1], pd.DataFrame(rows), transforms


def _mapping_records(transforms) -> pd.DataFrame:
    def scalar(field, value):
        kind, value = _category_key(value)
        if kind not in (str, int, float, bool, type(None)):
            raise ValueError(f"export_tariff: unsupported mapping scalar type {kind.__name__!r}")
        return {f"{field}_type": kind.__name__, f"{field}_value": str(value)}

    rows = []
    for transform in transforms:
        for feature, mapping in transform["features"].items():
            key = {"step": transform["step"], "feature": feature}
            if transform["type"] == "bins":
                rows.extend(
                    {**key, "record_type": "bin_edge", **scalar("input", edge)}
                    for edge in mapping["edges"]
                )
                rows.extend(
                    {**key, "record_type": "bin_label", **scalar("destination", label)}
                    for label in mapping["labels"]
                )
                rows.append(
                    {
                        **key,
                        "record_type": "bin_missing",
                        "interval_closure": mapping["closure"],
                        **scalar("destination", mapping["labels"][mapping["missing_bin"]]),
                    }
                )
            else:
                rows.extend(
                    {
                        **key,
                        "record_type": "group",
                        **scalar("input", entry["level"]),
                        **scalar("destination", entry["group"]),
                    }
                    for entry in mapping["groups"]
                )
                rows.extend(
                    {
                        **key,
                        "record_type": f"group_{route}",
                        **scalar("destination", mapping[route]),
                    }
                    for route in ("missing", "unseen")
                )
    return pd.DataFrame(rows)


def _tariff_features(source, frame):
    if isinstance(source, Pipeline) and len(source.steps) > 1:
        return source[:-1].transform(frame)
    return frame


@dataclass(frozen=True)
class RevisedTariff:
    """A post-fit tariff, separate from its source model; created by ``revise_tariff``.

    This is a scoring artifact, not an estimator to fit or tune. Containers are
    caller-mutable, like Run containers. Use the factory to validate revisions.
    """

    source: RiskGLM | Pipeline
    tariff: dict
    revision: dict

    @property
    def feature_names_in_(self) -> np.ndarray:
        return self.source.feature_names_in_

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """Predict revised pure-premium rates on raw feature columns."""
        X = X[[column for column in self.feature_names_in_ if column in X]]
        return apply_tariff(self.tariff, _tariff_features(self.source, X))


def revise_tariff(
    model: RiskGLM | Pipeline | RevisedTariff,
    replacements: list[dict],
    *,
    X: pd.DataFrame | None = None,
    y: pd.Series | np.ndarray | None = None,
    exposure_col: str | None = None,
    recalibrate: bool = True,
    reference: Mapping[str, Hashable] | None = None,
) -> RevisedTariff:
    """Copy a fitted tariff, replace factors with reasons and optionally recalibrate.

    Each replacement has feature, level, factor and reason. Numeric per-unit
    factors use level ``_per_unit``. Category levels retain their scalar types.
    Callers must declare the training population with X/aggregate y/exposure_col;
    workflow.revise_run verifies it against saved identity and train positions.

    ``reference`` chooses typed base levels for categorical model inputs, as in
    ``extract_tariff``; replacement factors are relative to them. The revision
    records the full reference. Revising a revised tariff keeps its reference.
    """
    previous = model if isinstance(model, RevisedTariff) else None
    if previous is not None and reference is not None:
        raise ValueError("revised tariff reference is frozen; omit reference")
    source = deepcopy(model.source if isinstance(model, RevisedTariff) else model)
    glm, _, _ = _workbook_parts(source)
    if not isinstance(glm, RiskGLM):
        raise ValueError("revise_tariff requires a fitted RiskGLM or supported GLM pipeline")
    tariff = (
        deepcopy(previous.tariff)
        if previous is not None
        else extract_tariff(glm, reference=reference)
    )
    if previous is not None:
        tariff["base_rate"] = previous.revision["structural_base"]
    changes = deepcopy(previous.revision["changes"]) if previous is not None else []
    if not isinstance(replacements, list):
        raise ValueError("factor replacements must be a list of records")
    seen = set()
    for replacement in replacements:
        if not isinstance(replacement, dict) or set(replacement) != {
            "feature",
            "level",
            "factor",
            "reason",
        }:
            raise ValueError("factor replacements require feature, level, factor and reason")
        feature, level = replacement["feature"], replacement["level"]
        reason, factor = replacement["reason"], replacement["factor"]
        if not isinstance(feature, str) or not feature:
            raise ValueError("replacement feature must be a nonempty string")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("each factor replacement requires a nonempty reason")
        if (
            isinstance(factor, bool)
            or not isinstance(factor, Real)
            or not np.isfinite(factor)
            or factor <= 0
        ):
            raise ValueError("replacement factors must be positive finite numbers")
        key = (feature, type(level), level)
        if key in seen:
            raise ValueError("factor replacements must not repeat a feature/level")
        seen.add(key)
        if feature in tariff["numeric"]:
            if level != "_per_unit":
                raise ValueError("numeric replacement level must be '_per_unit'")
            original = float(_positive_exp(tariff["numeric"][feature], "original per-unit factor"))
            tariff["numeric"][feature] = float(np.log(factor))
        elif feature in tariff["categorical"]:
            levels = tariff["categorical"][feature]
            if not any(type(level) is type(known) and level == known for known in levels):
                raise ValueError(f"unknown typed replacement level for feature {feature!r}")
            original = levels[level]
            levels[level] = float(factor)
        else:
            raise ValueError(f"unknown replacement feature {feature!r}")
        changes.append({**deepcopy(replacement), "original_factor": original})
    structural_base = tariff["base_rate"]
    calibration = {"applied": False, "multiplier": 1.0}
    if recalibrate:
        if X is None or y is None or exposure_col is None:
            raise ValueError(
                "revision recalibration requires training X, aggregate y and exposure_col"
            )
        exposure, amounts = _calibration_arrays(X, y, exposure_col)
        predictors = X[[column for column in source.feature_names_in_ if column in X]]
        predicted_total = float(
            np.dot(apply_tariff(tariff, _tariff_features(source, predictors)), exposure)
        )
        observed_total = float(amounts.sum())
        tariff["base_rate"] = recalibrate_for_total(
            tariff, predicted_total=predicted_total, observed_total=observed_total
        )
        multiplier = observed_total / predicted_total
        if not np.isfinite(multiplier):
            raise ValueError("revision calibration multiplier must be finite")
        calibration = {
            "applied": True,
            "multiplier": multiplier,
            "predicted_total_before": predicted_total,
            "observed_total": observed_total,
            "n_rows": len(X),
            "exposure_total": float(exposure.sum()),
        }
    revision = {
        "changes": changes,
        "structural_base": structural_base,
        "calibration": calibration,
        "reference": deepcopy(tariff["reference"]),
    }
    return RevisedTariff(source, tariff, revision)


def _calibration_arrays(X, y, exposure_col):
    exposure = np.asarray(X[exposure_col].to_numpy(), dtype=float)
    amounts = check_array(y, dtype=float, ensure_2d=False, input_name="y")
    if amounts.ndim != 1:
        raise ValueError("recalibrate: y must be one-dimensional")
    check_consistent_length(X, amounts)
    if not np.isfinite(exposure).all() or np.any(exposure <= 0):
        raise ValueError("recalibrate: exposure must contain only positive finite values")
    if np.any(exposure < EXPOSURE_FLOOR):
        raise ValueError("recalibrate: exposure must be at least 1/366 (one day)")
    if np.any(amounts < 0):
        raise ValueError("recalibrate: y must contain only non-negative values")
    return exposure, amounts


def _validate_workbook_cells(sheets: dict[str, pd.DataFrame]) -> None:
    from openpyxl.compat import safe_string

    for name, sheet in sheets.items():
        rows = chain([sheet.columns], sheet.itertuples(index=False, name=None))
        for number, row in enumerate(rows, start=1):
            for column, value in zip(sheet.columns, row, strict=True):
                if isinstance(value, str) and len(value) > 32_767:
                    raise ValueError(
                        f"export_tariff: {name}.{column} row {number} exceeds "
                        "Excel's 32,767-character cell limit"
                    )
                if name == "factors" and column == "level":
                    if isinstance(value, Integral) and abs(int(value)) >= 10**15:
                        raise ValueError(
                            f"export_tariff: {name}.{column} row {number} has an integer "
                            "category label outside Excel's 15-digit range"
                        )
                    if isinstance(value, (float, np.floating)):
                        if value.is_integer():
                            raise ValueError(
                                f"export_tariff: {name}.{column} row {number} has an "
                                "integer-valued float category label that Excel stores "
                                "as an integer"
                            )
                        serialized = safe_string(value)
                        if not serialized or float(serialized) != value:
                            raise ValueError(
                                f"export_tariff: {name}.{column} row {number} has a "
                                "float category label that cannot round-trip exactly through Excel"
                            )


def export_tariff(
    glm: RiskGLM | Pipeline | RevisedTariff,
    path: str | Path,
    *,
    X: pd.DataFrame | None = None,
    y: pd.Series | np.ndarray | None = None,
    exposure_col: str | None = None,
    reference: Mapping[str, Hashable] | None = None,
    recalibrate: bool = True,
) -> Path:
    """Write a multiplicative-tariff xlsx from a fitted ``RiskGLM`` or pipeline.

    Three sheets: ``base_rate`` / ``factors`` / ``mappings``.
    By default ``recalibrate=True`` and an ``(X, y, exposure_col)`` triple is
    expected; the base is shifted so the tariff reproduces the observed
    portfolio total claim amount. Pass ``recalibrate=False`` for the structural
    tariff (intercept + reference levels only).

    ``y`` must be a finite, non-negative one-dimensional vector of aggregate
    claim amounts with one value per row of ``X``. Library callers choose this
    calibration frame explicitly; keep evaluation observations separate. The
    CLI recalibrates only on the run's stored training positions.

    Base and factors must be representable as finite floats (strictly positive
    except for a zero-total recalibrated base). User text is written as literal
    Excel strings; numeric and boolean level labels retain their types.
    Scoring rule 3 uses the exported log coefficient for continuous features
    and typed preprocessing records for raw inputs. The per-unit multiplier
    is retained for reference.

    Pipeline preprocessing is limited to native ``AutoBinner`` / ``AutoGrouper``
    steps, workflow column removal, ``None`` and ``"passthrough"``. Other
    transforms (including scalers, arbitrary functions and column transformers)
    raise ``ValueError`` before any workbook is opened. Preprocessing mapping
    rows retain pipeline order; removed columns have role ``"dropped"``. Text
    cells over 32,767 characters, integer category cells over 15 digits and
    float category cells that would change type or value are rejected before writing.

    A sibling temporary workbook is fully written and closed before replacing
    the destination, preserving an existing destination's permission bits.
    Serialization, save, permission or replacement failures leave an existing
    destination unchanged and remove the temporary file.
    """
    revised = glm if isinstance(glm, RevisedTariff) else None
    if revised is not None and recalibrate:
        raise ValueError(
            "revised tariffs already record calibration; export with recalibrate=False"
        )
    if recalibrate and (X is None or y is None or exposure_col is None):
        raise ValueError(
            "recalibrate=True requires X, y, and exposure_col; "
            "pass recalibrate=False for the structural (model-predictive) tariff."
        )

    source, glm, tariff, upstream_mappings, transforms = _tariff_export_parts(glm, reference)

    recalibrated = False
    if recalibrate and X is not None and y is not None and exposure_col is not None:
        transformed_X = _tariff_features(source, X)
        exposure, y_arr = _calibration_arrays(X, y, exposure_col)
        pred_total = float((np.asarray(glm.predict(transformed_X), dtype=float) * exposure).sum())
        obs_total = float(y_arr.sum())
        tariff["base_rate"] = recalibrate_for_total(
            tariff, predicted_total=pred_total, observed_total=obs_total
        )
        recalibrated = True

    sheets = _tariff_sheets(
        source, glm, tariff, upstream_mappings, transforms, revised, recalibrated
    )
    return _write_tariff_workbook(Path(path), sheets)


def _tariff_export_parts(estimator, reference=None):
    revised = estimator if isinstance(estimator, RevisedTariff) else None
    source = revised.source if revised is not None else estimator
    glm, upstream_mappings, transforms = _workbook_parts(source)
    if not isinstance(glm, RiskGLM):
        raise ValueError("tariff export requires a RiskGLM or a pipeline ending in RiskGLM")
    if revised is not None and reference is not None:
        raise ValueError("revised tariff reference is frozen; omit reference")
    tariff = (
        deepcopy(revised.tariff)
        if revised is not None
        else extract_tariff(glm, reference=reference)
    )
    return source, glm, tariff, upstream_mappings, transforms


def _tariff_sheets(source, glm, tariff, upstream_mappings, transforms, revised, recalibrated):
    distillation_metrics = getattr(source, "distillation_metrics_", None)
    backend = glm.backend_
    base_row = {
        "base_rate": float(tariff["base_rate"]),
        "family": str(getattr(glm, "family", "")),
        "link": str(getattr(backend, "link", "")),
        "intercept_": float(backend.intercept_),
        "recalibrated": bool(recalibrated),
        "scoring_rule_version": _WORKBOOK_SCORING_RULE_VERSION,
    }
    if revised is not None:
        base_row.update(
            {
                "candidate_type": "revised",
                "recalibrated": revised.revision["calibration"]["applied"],
                "calibration_multiplier": revised.revision["calibration"]["multiplier"],
            }
        )
    if distillation_metrics is not None:
        base_row.update(
            {
                "distilled_from": "RiskGBM",
                "teacher_objective": str(getattr(glm, "family", "")),
                **distillation_metrics,
            }
        )
    base_sheet = pd.DataFrame([base_row])

    if not np.isfinite(tariff["base_rate"]) or tariff["base_rate"] < 0:
        raise ValueError("export_tariff: base rate must be non-negative and finite")
    factors_sheet = _factors_frame(tariff)
    if revised is not None:
        factors_sheet["original_factor"] = factors_sheet["multiplicative_factor"]
        factors_sheet["reason"] = ""
        first_changes = set()
        for change in revised.revision["changes"]:
            key = (change["feature"], type(change["level"]), change["level"])
            mask = (factors_sheet.feature == change["feature"]) & factors_sheet.level.map(
                lambda value, level=change["level"]: type(value) is type(level) and value == level
            )
            if key not in first_changes:
                factors_sheet.loc[mask, "original_factor"] = change["original_factor"]
            previous_reason = factors_sheet.loc[mask, "reason"]
            factors_sheet.loc[mask, "reason"] = previous_reason.map(
                lambda value, reason=change["reason"]: f"{value}; {reason}" if value else reason
            )
            first_changes.add(key)
    mapping_sheet = pd.concat(
        [tariff["mapping"], upstream_mappings, _mapping_records(transforms)], ignore_index=True
    )
    return {"base_rate": base_sheet, "factors": factors_sheet, "mappings": mapping_sheet}


def _write_tariff_workbook(p: Path, sheets: dict[str, pd.DataFrame]) -> Path:
    _validate_workbook_cells(sheets)

    with NamedTemporaryFile(
        dir=p.parent, prefix=f".{p.stem}-", suffix=p.suffix, delete=False
    ) as temporary_file:
        temporary = Path(temporary_file.name)
    try:
        with (
            temporary.open("wb") as workbook,
            pd.ExcelWriter(workbook, engine="openpyxl") as writer,
        ):
            for name, sheet in sheets.items():
                sheet.to_excel(writer, sheet_name=name, index=False)
            for sheet in writer.sheets.values():
                for row in sheet:
                    for cell in row:
                        if isinstance(cell.value, str):
                            cell.data_type = "s"
        if p.exists():
            temporary.chmod(S_IMODE(p.stat().st_mode))
        temporary.replace(p)
    finally:
        temporary.unlink(missing_ok=True)
    return p


def _read_workbook_tariff(path: Path, sheets: dict[str, pd.DataFrame]):
    from openpyxl import load_workbook

    def read_rows(workbook, name):
        worksheet_rows = workbook[name].iter_rows()
        header = next(worksheet_rows, ())
        rows = list(worksheet_rows)
        if (
            tuple(cell.value for cell in header) != tuple(sheets[name].columns)
            or len(rows) != len(sheets[name])
            or any(cell.data_type in {"f", "e"} for row in chain([header], rows) for cell in row)
        ):
            raise ValueError(f"production workbook {name!r} layout changed on readback")
        # An empty literal string is an inline-string cell with no value.
        return [
            tuple(
                "" if cell.data_type == "inlineStr" and cell.value is None else cell.value
                for cell in row
            )
            for row in rows
        ]

    with path.open("rb") as stream:
        workbook = load_workbook(stream, read_only=True)
        try:
            if workbook.sheetnames != list(sheets):
                raise ValueError("production workbook sheet names changed on readback")
            (base_row,) = read_rows(workbook, "base_rate")
            factor_rows = read_rows(workbook, "factors")
            mappings = read_rows(workbook, "mappings")
        finally:
            workbook.close()

    for number, (actual, expected) in enumerate(
        zip(mappings, sheets["mappings"].itertuples(index=False, name=None), strict=True), start=2
    ):
        expected = tuple(
            "" if pd.isna(value) else int(value) if column == "n_levels" else value
            for column, value in zip(sheets["mappings"].columns, expected, strict=True)
        )
        actual = tuple("" if value is None else value for value in actual)
        if tuple(map(_category_key, actual)) != tuple(map(_category_key, expected)):
            raise ValueError(f"production workbook mappings row {number} changed on readback")

    base = dict(zip(sheets["base_rate"].columns, base_row, strict=True))
    if _category_key(base["scoring_rule_version"]) != _category_key(_WORKBOOK_SCORING_RULE_VERSION):
        raise ValueError("production workbook scoring rule version changed on readback")
    if type(base["base_rate"]) not in (int, float):
        raise ValueError("production workbook base_rate must be numeric")

    numeric = {}
    categorical = {}
    expected_keys = sheets["factors"][["feature", "level", "application"]]
    for values, (expected_feature, expected_level, expected_rule) in zip(
        factor_rows, expected_keys.itertuples(index=False, name=None), strict=True
    ):
        row = dict(zip(sheets["factors"].columns, values, strict=True))
        feature, level = row["feature"], row["level"]
        if (
            feature != expected_feature
            or _category_key(level) != _category_key(expected_level)
            or row["application"] != expected_rule
        ):
            raise ValueError(
                f"production workbook factor key or rule changed for {expected_feature!r}"
            )
        if row["application"] == _CONTINUOUS_APPLICATION:
            coefficient = row["log_coefficient"]
            if type(coefficient) not in (int, float):
                raise ValueError(
                    f"production workbook log coefficient for {feature!r} must be numeric"
                )
            numeric[feature] = coefficient
        else:
            factor = row["multiplicative_factor"]
            if type(factor) not in (int, float):
                raise ValueError(f"production workbook factor for {feature!r} must be numeric")
            categorical.setdefault(feature, {})[level] = factor
    tariff = {"base_rate": base["base_rate"], "numeric": numeric, "categorical": categorical}
    records = (dict(zip(sheets["mappings"].columns, row, strict=True)) for row in mappings)
    return tariff, _decode_mapping_records(records)


def _decode_mapping_records(records):
    def scalar(row, field):
        kind, value = row[f"{field}_type"], row[f"{field}_value"]
        if not isinstance(value, str):
            raise ValueError(f"production workbook mapping {field} value must be text")
        if kind == "bool":
            return {"True": True, "False": False}[value]
        if kind == "NoneType":
            return None
        return {"str": str, "int": int, "float": float}[kind](value)

    mappings = []
    records = (row for row in records if row.get("record_type"))
    for (_, feature), rows in groupby(records, lambda row: (row["step"], row["feature"])):
        by_type = {}
        for row in rows:
            by_type.setdefault(row["record_type"], []).append(row)
        if "bin_missing" in by_type:
            (missing,) = by_type["bin_missing"]
            mappings.append(
                (
                    feature,
                    {
                        "edges": [scalar(row, "input") for row in by_type.get("bin_edge", [])],
                        "labels": [scalar(row, "destination") for row in by_type["bin_label"]],
                        "closure": missing["interval_closure"],
                        "missing": scalar(missing, "destination"),
                    },
                )
            )
        else:
            mappings.append(
                (
                    feature,
                    {
                        "groups": {
                            _category_key(scalar(row, "input")): scalar(row, "destination")
                            for row in by_type.get("group", [])
                        },
                        "missing": scalar(by_type["group_missing"][0], "destination"),
                        "unseen": scalar(by_type["group_unseen"][0], "destination"),
                    },
                )
            )
    return mappings


def _score_workbook(values, tariff, mappings):
    values = values.copy()
    for feature, mapping in mappings:
        value = values[feature]
        if "edges" in mapping and not pd.isna(value):
            value = float(value)
        if pd.isna(value):
            values[feature] = mapping["missing"]
        elif "edges" in mapping:
            if not np.isfinite(value):
                raise ValueError(f"production workbook bin input {feature!r} must be finite")
            locate = bisect_left if mapping["closure"] == "right" else bisect_right
            values[feature] = mapping["labels"][locate(mapping["edges"], value)]
        else:
            values[feature] = mapping["groups"].get(_category_key(value), mapping["unseen"])
    return apply_tariff(tariff, pd.DataFrame([values], dtype=object))


def _restore_raw_categories(frame, dtypes) -> None:
    for feature, dtype in dtypes.items():
        values = frame[feature]
        codes = _category_codes(values, dtype.categories)
        if ((codes < 0) & values.notna().to_numpy()).any():
            raise ValueError(f"unknown raw category for {feature!r}")
        frame[feature] = pd.Categorical.from_codes(codes, dtype=dtype)


def _raw_category_dtypes(raw_categories):
    return {
        feature: pd.CategoricalDtype(
            pd.Index(schema["categories"], dtype=object), schema["ordered"]
        )
        for feature, schema in raw_categories.items()
    }


def _probe_frame(values, numeric_inputs, fit_names=None):
    # Fitted preprocessing may require columns that are dropped before scoring.
    row = values if fit_names is None else {name: values.get(name, 1.0) for name in fit_names}
    frame = pd.DataFrame([row], dtype=object)
    for feature in numeric_inputs:
        value = values[feature]
        frame[feature] = np.nan if pd.isna(value) else float(value)
    return frame


def _production_agreement(
    probes,
    estimator,
    glm,
    tariff,
    raw_categories,
    numeric_inputs,
    *,
    supplied_count,
    workbook=None,
    fit_names=None,
):
    dtypes = _raw_category_dtypes(raw_categories)
    revised = isinstance(estimator, RevisedTariff)
    source = estimator.source if revised else estimator
    agreement = []
    for index, (label, values) in enumerate(probes):
        workbook_error = None
        workbook_rate = None
        if workbook is not None:
            try:
                workbook_rate = _score_workbook(values, *workbook)
            except (ValueError, TypeError, OverflowError) as error:
                workbook_error = error
        try:
            frame = _probe_frame(values, numeric_inputs, fit_names)
            _restore_raw_categories(frame, dtypes)
            transformed = _tariff_features(source, frame)
            predicted = apply_tariff(tariff, transformed) if revised else glm.predict(transformed)
            expected = np.asarray(predicted, dtype=float)
            if expected.shape != (1,) or not np.isfinite(expected).all() or (expected < 0).any():
                raise ValueError("invalid predicted rate")
        except (ValueError, TypeError, OverflowError) as error:
            if workbook_rate is not None:
                raise ValueError(f"production workbook accepted rejected case {label!r}") from error
            if index < supplied_count:
                raise ValueError(f"supplied synthetic case cannot be scored: {label}") from error
            agreement.append(
                {"case": label, "input": values, "outcome": "reject", "error": type(error).__name__}
            )
        else:
            if not revised and not np.allclose(
                apply_tariff(tariff, transformed), expected, rtol=_AGREEMENT_RTOL, atol=0
            ):
                raise ValueError("tariff arithmetic disagrees with fitted synthetic rates")
            if workbook_error is not None:
                raise ValueError(
                    f"production workbook cannot score case {label!r}: {workbook_error}"
                ) from workbook_error
            if workbook_rate is not None and not np.allclose(
                workbook_rate, expected, rtol=_AGREEMENT_RTOL, atol=0
            ):
                raise ValueError(
                    f"production workbook rate disagrees for case {label!r}: "
                    f"{workbook_rate[0]!r}, expected {expected[0]!r}"
                )
            agreement.append(
                {
                    "case": label,
                    "input": values,
                    "outcome": "rate",
                    "expected_rate": float(expected[0]),
                }
            )
    return agreement


def _validate_export_cases(cases, feature_units, features):
    if set(feature_units) != set(features) or any(
        not isinstance(unit, str) or not unit.strip() for unit in feature_units.values()
    ):
        raise ValueError("declare a nonempty unit for every selected feature")
    if cases.empty or not cases.columns.is_unique or set(cases.columns) != set(features):
        raise ValueError("supply nonempty synthetic cases with exactly the selected predictors")


def _raw_mappings(transforms):
    mappings = {}
    for step in transforms:
        for feature, mapping in step["features"].items():
            mappings.setdefault(feature, mapping)
    return mappings


def _quote_probes(cases, features, tariff, raw_mappings):
    raw_categories: dict[str, dict[str, Any]] = {
        feature: {
            "categories": list(levels),
            "ordered": isinstance(cases[feature].dtype, pd.CategoricalDtype)
            and cases[feature].cat.ordered,
        }
        for feature, levels in tariff["categorical"].items()
        if feature not in raw_mappings
    }
    probes = [(f"synthetic-{i}", row) for i, row in enumerate(cases[features].to_dict("records"))]
    baseline = probes[0][1]
    numeric_inputs = set()
    for feature in features:
        mapping = raw_mappings.get(feature, {})
        if "edges" in mapping:
            for edge in mapping["edges"]:
                with np.errstate(over="ignore"):
                    neighbors = np.nextafter(edge, [-np.inf, np.inf])
                for label, value in zip(
                    ("below", "at", "above"), (neighbors[0], edge, neighbors[1]), strict=True
                ):
                    probes.append((f"{feature}-{edge}-{label}", {**baseline, feature: value}))
        groups = mapping.get("groups", [])
        for i, group in enumerate(groups):
            probes.append((f"{feature}-level-{i}", {**baseline, feature: group["level"]}))
        probes.append((f"{feature}-missing", {**baseline, feature: None}))
        if "edges" in mapping or (feature not in raw_mappings and feature in tariff["numeric"]):
            numeric_inputs.add(feature)
            probes.append((f"{feature}-nonfinite", {**baseline, feature: float("inf")}))
        else:
            unknown = "__azoic_unseen__"
            known = set(cases[feature].dropna())
            known.update(entry["level"] for entry in groups)
            known.update(tariff["categorical"].get(feature, {}))
            while unknown in known:
                unknown += "_"
            probes.append((f"{feature}-unseen", {**baseline, feature: unknown}))
            if feature in raw_categories:
                for i, level in enumerate(raw_categories[feature]["categories"]):
                    probes.append((f"{feature}-level-{i}", {**baseline, feature: level}))
    return probes, raw_categories, numeric_inputs


def _label_json(value):
    kind, scalar = _category_key(value)
    if kind is int:
        try:
            digits = str(scalar)
        except ValueError:
            # An unseen quote level can exceed Python's int-to-string digit limit.
            digits = format(Decimal(scalar), "f")
        return {"type": "int", "value": digits}
    if kind in (bool, float, str):
        return {"type": kind.__name__, "value": scalar}
    raise ValueError(f"typed tariff requires boolean, integer, float or text labels, got {kind}")


def _quote_value_json(value):
    if not pd.api.types.is_scalar(value):
        raise ValueError("typed tariff quote inputs must be scalar")
    if pd.isna(value):
        return None
    kind, scalar = _category_key(value)
    if kind is float and np.isinf(scalar):
        return {"type": "nonfinite", "value": str(scalar)}
    return _label_json(value)


def _transform_json(transform):
    features = {}
    for feature, mapping in transform["features"].items():
        if transform["type"] == "bins":
            labels = [_label_json(label) for label in mapping["labels"]]
            features[feature] = {
                "edges": mapping["edges"],
                "closure": mapping["closure"],
                "labels": labels,
                "missing": labels[mapping["missing_bin"]],
            }
        else:
            features[feature] = {
                "groups": [
                    {"level": _label_json(entry["level"]), "group": _label_json(entry["group"])}
                    for entry in mapping["groups"]
                ],
                "missing": _label_json(mapping["missing"]),
                "unseen": _label_json(mapping["unseen"]),
            }
    return {**transform, "features": features}


def _label_value(label: _Label) -> bool | int | float | str:
    return int(label.value) if isinstance(label, _IntegerLabel) else label.value


@dataclass(frozen=True)
class _BinRule:
    step: str
    feature: str
    edges: list[float]
    closure: Literal["left", "right"]
    labels: list[Hashable]
    missing: Hashable
    destination_numbers: dict[tuple[type, Hashable], float] | None


@dataclass(frozen=True)
class _GroupRule:
    step: str
    feature: str
    groups: dict[tuple[type, Hashable], Hashable]
    missing: Hashable
    unseen: Hashable


def _quote_number(value, name: str, *, allow_bool: bool = True) -> float:
    if type(value) in (int, float) or (allow_bool and type(value) is bool):
        try:
            number = float(value)
        except OverflowError:
            pass
        else:
            if isfinite(number):
                return number
    raise ValueError(f"{name} must be a finite number; got {value!r}")


def _bin_destination_number(value, context: str) -> float:
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError as error:
            raise ValueError(
                f"{context} destination must be a finite number; got {value!r}"
            ) from error
    return _quote_number(value, f"{context} destination")


def _trace_exp(value: float) -> float | None:
    try:
        result = exp(value)
    except OverflowError:
        return None
    return result if isfinite(result) and result > 0 else None


def _quote_exposure(value, exposure_col: str) -> float:
    name = f"exposure column {exposure_col!r}"
    exposure = _quote_number(_category_key(value)[1], name, allow_bool=False)
    if exposure < 0:
        raise ValueError(f"{name} must be nonnegative")
    return exposure


def _check_quote_frame(
    quotes: pd.DataFrame,
    features: Iterable[str],
    exposure_col: str,
    extra: Iterable[Hashable] = (),
) -> None:
    if not isinstance(quotes, pd.DataFrame):
        raise TypeError("tariff scoring requires a pandas DataFrame")
    if not quotes.columns.is_unique:
        raise ValueError("quote column names must be unique")
    features = list(features)
    if exposure_col in features:
        raise ValueError("exposure_col must be separate from the tariff predictors")
    required = dict.fromkeys([*features, exposure_col, *extra])
    missing = [name for name in required if name not in quotes.columns]
    if missing:
        raise ValueError(f"quotes are missing required columns: {missing}")


class TariffScorer:
    """A portable tariff loaded by :func:`load_tariff_json` for repeated scoring."""

    def __init__(self, tariff: _TariffJSON) -> None:
        self._document = tariff
        self._base_rate = tariff.base_rate
        self._log_base = log(tariff.base_rate) if tariff.base_rate else 0.0
        kinds = {feature.name: feature.input_kind for feature in tariff.features}
        self._features = tuple(kinds)
        if len(kinds) != len(tariff.features):
            raise ValueError("predictor names must be unique")

        self._rules: list[_BinRule | _GroupRule] = []
        destinations: dict[str, set[tuple[type, Hashable]]] = {}
        for step in tariff.transformations:
            for name, mapping in step.features.items():
                context = f"transformation {step.step!r} for {name!r}"
                if name not in kinds:
                    raise ValueError(f"{context} refers to an undeclared predictor")
                if isinstance(mapping, _BinMapping):
                    previous = destinations.get(name)
                    numbers = (
                        {key: _bin_destination_number(key[1], context) for key in previous}
                        if previous is not None
                        else None
                    )
                    if any(left >= right for left, right in pairwise(mapping.edges)):
                        raise ValueError(f"{context} requires strictly increasing bin edges")
                    labels: list[Hashable] = [_label_value(label) for label in mapping.labels]
                    missing = _label_value(mapping.missing)
                    keys = {_category_key(label) for label in labels}
                    regular = len(mapping.edges) + 1
                    if (
                        len(keys) != len(labels)
                        or len(labels) not in (regular, regular + 1)
                        or _category_key(missing) not in keys
                        or (
                            len(labels) > regular
                            and _category_key(missing) != _category_key(labels[-1])
                        )
                    ):
                        raise ValueError(f"{context} has invalid bin labels or missing destination")
                    self._rules.append(
                        _BinRule(
                            step.step,
                            name,
                            mapping.edges,
                            mapping.closure,
                            labels,
                            missing,
                            numbers,
                        )
                    )
                else:
                    groups: dict[tuple[type, Hashable], Hashable] = {
                        _category_key(_label_value(row.level)): _label_value(row.group)
                        for row in mapping.groups
                    }
                    if len(groups) != len(mapping.groups):
                        raise ValueError(f"{context} has duplicate typed group keys")
                    missing, unseen = _label_value(mapping.missing), _label_value(mapping.unseen)
                    keys = {_category_key(label) for label in (*groups.values(), missing, unseen)}
                    self._rules.append(_GroupRule(step.step, name, groups, missing, unseen))
                expected_kind = "numeric" if isinstance(mapping, _BinMapping) else "typed_category"
                if name not in destinations and kinds[name] != expected_kind:
                    raise ValueError(f"{context} requires predictor input_kind {expected_kind!r}")
                destinations[name] = keys

        self._numeric = {term.feature: term.log_coefficient for term in tariff.numeric_terms}
        self._categorical = {
            term.feature: {
                _category_key(_label_value(row.level)): (log(row.factor), row.factor)
                for row in term.levels
            }
            for term in tariff.categorical_terms
        }
        terms = self._numeric.keys() | self._categorical.keys()
        if len(terms) != len(tariff.numeric_terms) + len(tariff.categorical_terms):
            raise ValueError("scoring terms must use unique predictor names")
        if terms | destinations.keys() != kinds.keys():
            raise ValueError("scoring terms and transformations must match the declared predictors")
        for name in self._numeric:
            if name in destinations or kinds[name] != "numeric":
                raise ValueError(
                    f"numeric term {name!r} requires an untransformed numeric predictor"
                )
        for term in tariff.categorical_terms:
            name, factors = term.feature, self._categorical[term.feature]
            if len(factors) != len(term.levels):
                raise ValueError(f"categorical term {name!r} has duplicate typed levels")
            if _category_key(_label_value(term.reference)) not in factors:
                raise ValueError(f"categorical term {name!r} reference must be one of its levels")
            if name in destinations:
                if destinations[name] - factors.keys():
                    raise ValueError(
                        f"transformation for {name!r} routes to a level without a factor"
                    )
            elif kinds[name] != "typed_category":
                raise ValueError(f"categorical term {name!r} requires a typed category predictor")

    def _score_row(
        self, values: dict[str, Any], exposure: float, trace: dict[str, Any] | None = None
    ) -> tuple[float, float]:
        for name, value in values.items():
            kind, value = _category_key(value)
            if kind not in (int, float, str, bool):
                if not pd.api.types.is_scalar(value) or not pd.isna(value):
                    raise ValueError(
                        f"predictor {name!r} requires a number, boolean, text or missing value"
                    )
                value = None
            elif kind is float and value != value:
                value = None
            values[name] = value
        for rule in self._rules:
            name = rule.feature
            value = values[name]
            bin_number = None
            if value is None:
                destination = rule.missing
                route = "missing"
            elif isinstance(rule, _BinRule):
                number = (
                    _quote_number(value, f"bin input {name!r}")
                    if rule.destination_numbers is None
                    else rule.destination_numbers[_category_key(value)]
                )
                locate = bisect_left if rule.closure == "right" else bisect_right
                bin_number = locate(rule.edges, number)
                destination = rule.labels[bin_number]
                route = "edge"
            else:
                destination = rule.groups.get(_category_key(value))
                route = "group"
                if destination is None:
                    destination = rule.unseen
                    route = "unseen"
            values[name] = destination
            if trace is not None:
                trace["routing"].append(
                    {
                        "step": rule.step,
                        "feature": name,
                        "input": _quote_value_json(value),
                        "bin_number": bin_number,
                        "destination": _label_json(destination),
                        "route": route,
                    }
                )

        linear = self._log_base
        for name, coefficient in self._numeric.items():
            value = values[name]
            contribution = coefficient * _quote_number(value, f"numeric predictor {name!r}")
            linear += contribution
            if trace is not None:
                trace["terms"].append(
                    {
                        "kind": "numeric",
                        "feature": name,
                        "input": _quote_value_json(value),
                        "log_coefficient": coefficient,
                        "contribution": contribution if isfinite(contribution) else None,
                        "factor": _trace_exp(contribution),
                        "running_rate": _trace_exp(linear) if self._base_rate else 0.0,
                    }
                )
        for name, factors in self._categorical.items():
            value = values[name]
            key = _category_key(value)
            if key not in factors:
                raise ValueError(
                    f"categorical predictor {name!r} has no factor for "
                    f"{value!r} ({key[0].__name__})"
                )
            log_factor, factor = factors[key]
            linear += log_factor
            if trace is not None:
                trace["terms"].append(
                    {
                        "kind": "categorical",
                        "feature": name,
                        "level": _label_json(value),
                        "factor": factor,
                        "running_rate": _trace_exp(linear) if self._base_rate else 0.0,
                    }
                )
        try:
            rate = exp(linear) if self._base_rate else 0.0
        except OverflowError as error:
            raise ValueError("annual rate exceeds the finite floating-point range") from error
        if self._base_rate and (not isfinite(rate) or rate <= 0):
            raise ValueError("annual rate must be positive and finite for a positive base")
        cost = rate * exposure
        if not isfinite(cost):
            raise ValueError("period cost must be finite")
        if trace is not None:
            trace.update(exposure_years=exposure, predicted_rate=rate, predicted_period_cost=cost)
        return rate, cost

    def score(self, quotes: pd.DataFrame, *, exposure_col: str) -> pd.DataFrame:
        """Return unrounded `predicted_rate` and `predicted_period_cost` on the quote index.

        Supply the raw predictors and a separate column of finite, nonnegative
        exposure years. Extra columns are ignored. Preserve mixed scalar types
        with object columns. A bad quote raises with its row position and index.
        """
        return self._score(quotes, exposure_col, None)

    def score_with_trace(
        self, quotes: pd.DataFrame, *, exposure_col: str
    ) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
        """Return scores and one JSON-compatible trace per zero-based quote row.

        Each trace records the tariff ID, base rate, routing decisions, term
        factors and running rates, exposure in years and exact scored prices.
        See :meth:`score` for input validation and error behavior.
        """
        traces: list[dict[str, Any]] = []
        return self._score(quotes, exposure_col, traces), traces

    def _quote_rows(self, quotes: pd.DataFrame, exposure_col: str):
        return quotes[[*self._features, exposure_col]].itertuples(index=False, name=None)

    def _score_quote(
        self, row: tuple[Any, ...], exposure_col: str, trace: dict[str, Any] | None = None
    ) -> tuple[float, float]:
        exposure = _quote_exposure(row[-1], exposure_col)
        return self._score_row(dict(zip(self._features, row[:-1], strict=True)), exposure, trace)

    def _score(
        self, quotes: pd.DataFrame, exposure_col: str, traces: list[dict[str, Any]] | None
    ) -> pd.DataFrame:
        _check_quote_frame(quotes, self._features, exposure_col)
        scores = np.empty((len(quotes), 2), dtype=float)
        for position, row in enumerate(self._quote_rows(quotes, exposure_col)):
            trace = None
            if traces is not None:
                trace = {
                    "row": position,
                    "tariff_id": self._document.tariff_id,
                    "base_rate": self._base_rate,
                    "routing": [],
                    "terms": [],
                }
                traces.append(trace)
            try:
                scores[position] = self._score_quote(row, exposure_col, trace)
            except ValueError as error:
                raise ValueError(
                    f"quote row {position} (index {quotes.index[position]!r}): {error}"
                ) from error
        return pd.DataFrame(
            scores,
            index=quotes.index,
            columns=pd.Index(["predicted_rate", "predicted_period_cost"]),
        )


def load_tariff_json(path: str | Path) -> TariffScorer:
    """Load and validate standalone `azoic.tariff.1` JSON regardless of filename."""
    file = Path(path)
    try:
        document = _validate_plain(_TariffJSON, _read_strict_json(file))
        scorer = TariffScorer(document)
        _verify_document_id(document, "tariff_id")
    except ValueError as error:
        raise ValueError(f"invalid typed tariff {file}: {error}") from error
    return scorer


def _verify_tariff_agreement(scorer: TariffScorer, agreement: _AgreementJSON) -> None:
    if scorer._document.tariff_id != agreement.tariff_id:
        raise ValueError("staged tariff and agreement have different tariff IDs")
    for case in agreement.cases:
        if case.input.keys() != set(scorer._features):
            raise ValueError(f"staged agreement case {case.case!r} must supply every predictor")
        values = {
            name: (
                None
                if value is None
                else float(value.value)
                if isinstance(value, _NonfiniteInput)
                else _label_value(value)
            )
            for name, value in case.input.items()
        }
        label = f"staged tariff agreement case {case.case!r}"
        try:
            rate, cost = scorer._score_row(values, case.exposure_years)
        except ValueError as error:
            if isinstance(case, _AcceptedQuote):
                raise ValueError(f"{label} was rejected: {error}") from error
            continue
        if isinstance(case, _RejectedQuote):
            raise ValueError(f"{label} was accepted but should be rejected")
        for name, actual, expected in (
            ("annual rate", rate, case.expected_rate),
            ("period cost", cost, case.expected_period_cost),
        ):
            if abs(actual - expected) > _AGREEMENT_RTOL * abs(expected):
                raise ValueError(f"{label} {name} disagrees: got {actual!r}, expected {expected!r}")


def _document_id(document: Mapping[str, Any], field: str) -> str:
    content = {key: value for key, value in document.items() if key != field}
    return sha256(
        json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()


def _verify_document_id(document: BaseModel, field: str) -> None:
    if getattr(document, field) != _document_id(document.model_dump(mode="json"), field):
        raise ValueError(f"{field} does not match the document content")


def _unique_object(pairs: list[tuple[Any, Any]]) -> dict[Any, Any]:
    data: dict[Any, Any] = {}
    for key, value in pairs:
        if not isinstance(key, str):
            raise ValueError(f"object keys must be text, got {key!r}")
        if key in data:
            raise ValueError(f"duplicate key {key!r}")
        data[key] = value
    return data


def _reject_constant(name: str) -> None:
    raise ValueError(f"nonfinite number {name} is not allowed")


class _PlainYAMLLoader(yaml.SafeLoader):
    """Safe YAML restricted to JSON data: no tags, aliases, merges or YAML 1.1 scalars."""

    yaml_implicit_resolvers: dict = {}

    def compose_node(self, parent, index):
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent):
            raise ComposerError(None, None, "YAML aliases are not allowed", event.start_mark)
        if getattr(event, "tag", None) is not None:
            raise ComposerError(
                None, None, f"YAML tag {event.tag!r} is not allowed", event.start_mark
            )
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        _unique_object([(self.construct_object(key, deep=deep), None) for key, _ in node.value])
        return super().construct_mapping(node, deep=deep)


class _PlainYAMLDumper(yaml.SafeDumper):
    yaml_implicit_resolvers: dict = {}

    def represent_str(self, data: str):
        # PyYAML folds a literal NEXT LINE to a space unless it is escaped.
        style = '"' if "\x85" in data else None
        return self.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_PlainYAMLDumper.add_representer(str, _PlainYAMLDumper.represent_str)


for _cls in (_PlainYAMLLoader, _PlainYAMLDumper):
    _cls.add_implicit_resolver(
        "tag:yaml.org,2002:null", re.compile(r"^(?:null|~|)$"), ["n", "~", ""]
    )
    _cls.add_implicit_resolver(
        "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$"), ["t", "f"]
    )
    _cls.add_implicit_resolver(
        "tag:yaml.org,2002:int", re.compile(r"^-?(?:0|[1-9][0-9]*)$"), list("-0123456789")
    )
    _cls.add_implicit_resolver(
        "tag:yaml.org,2002:float",
        re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+(?:[eE][-+]?[0-9]+)?|[eE][-+]?[0-9]+)$"),
        list("-0123456789"),
    )


def _read_strict_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
    )


def _read_tariff_plan_data(path: Path) -> Any:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return _read_strict_json(path)
    if suffix not in (".yaml", ".yml"):
        raise ValueError(f"unsupported file format {path.suffix!r}; use .json, .yaml or .yml")
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=_PlainYAMLLoader)
    except yaml.YAMLError as error:
        raise ValueError(str(error)) from error


def _validate_plain[Document: BaseModel](model: type[Document], data: Any) -> Document:
    try:
        payload = json.dumps(data, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError(f"document must contain only finite JSON data: {error}") from error
    return model.model_validate_json(payload)


type _TariffTermKey = tuple[str, str, tuple[str, bool | int | float | str], str]


def _tariff_terms(tariff: _TariffJSON) -> dict[_TariffTermKey, float]:
    kinds = {feature.name: feature.input_kind for feature in tariff.features}
    terms: dict[_TariffTermKey, float] = {
        (term.feature, "numeric", ("", ""), kinds[term.feature]): term.log_coefficient
        for term in tariff.numeric_terms
    }
    for term in tariff.categorical_terms:
        for row in term.levels:
            level = (row.level.type, _label_value(row.level))
            terms[term.feature, "categorical", level, kinds[term.feature]] = row.factor
    return terms


def _compare_tariff_values(
    before: float | None, after: float | None, *, log_scale: bool = False
) -> dict[str, Any]:
    ratio = None
    if before is None:
        status = "added"
    elif after is None:
        status = "removed"
    else:
        status = "unchanged" if before == after else "changed"
        try:
            ratio = exp(after - before) if log_scale else after / before
        except (OverflowError, ZeroDivisionError):
            ratio = None
        # Only a base rate that falls to zero has a true ratio of zero; other zeros underflowed.
        if ratio is not None and (
            not isfinite(ratio) or (ratio == 0 and (log_scale or after != 0))
        ):
            ratio = None
    return {"before": before, "after": after, "ratio": ratio, "status": status}


def _tariff_routes(tariff: _TariffJSON) -> dict[str, list[dict[str, Any]]]:
    routes: dict[str, list[dict[str, Any]]] = {}
    for step in tariff.transformations:
        for feature, mapping in step.features.items():
            data = mapping.model_dump(mode="json")
            if isinstance(mapping, _GroupMapping):
                data["groups"].sort(key=lambda row: (row["level"]["type"], row["level"]["value"]))
            routes.setdefault(feature, []).append(
                {"step": step.step, "type": step.type, "mapping": data}
            )
    return routes


_PREMIUM_COLUMNS = (
    "before_rate",
    "before_period_cost",
    "before_outcome",
    "before_reason",
    "after_rate",
    "after_period_cost",
    "after_outcome",
    "after_reason",
    "ratio",
    "change_band",
)


def _typed_levels(values: pd.Series) -> tuple[np.ndarray, list[Any]]:
    codes = np.empty(len(values), dtype=np.intp)
    keys: dict[tuple[type, Any] | None, int] = {}
    levels: list[Any] = []
    for position, value in enumerate(values):
        missing = pd.api.types.is_scalar(value) and pd.isna(value)
        key = None if missing else _category_key(value)
        if key not in keys:
            keys[key] = len(levels)
            levels.append(value)
        codes[position] = keys[key]
    return codes, levels


def _tariff_plan_metadata(plan: _TariffPlanJSON) -> dict[str, Any]:
    return {
        "plan_id": plan.plan_id,
        "tariff_id": plan.tariff.tariff_id,
        "name": plan.name,
        "version": plan.version,
        "effective_date": plan.effective_date,
        "line_of_business": plan.line_of_business,
        "prediction_unit": plan.tariff.prediction_unit,
        "loss_basis": plan.tariff.loss_basis.model_dump(mode="json"),
    }


class TariffPlan:
    """A named, dated business version of a verified ``azoic.tariff.1`` tariff.

    Build one with :meth:`from_export` or :meth:`load`. The plan is read-only.
    ``plan_id`` and ``tariff_id`` are SHA-256 identities of the validated
    content; Azoic recomputes both, and replays the embedded agreement cases,
    whenever a plan is built or loaded.
    """

    def __init__(self, document: _TariffPlanJSON) -> None:
        _verify_document_id(document.tariff, "tariff_id")
        _verify_document_id(document, "plan_id")
        scorer = TariffScorer(document.tariff)
        _verify_tariff_agreement(scorer, document.agreement)
        self._document = document
        self._scorer = scorer

    @classmethod
    def from_export(
        cls,
        tariff_path: str | Path,
        *,
        name: str,
        version: str,
        effective_date: str,
        line_of_business: str,
    ) -> TariffPlan:
        """Wrap an exported ``tariff.json`` and its sibling ``agreement.json`` as a plan.

        ``version`` is the insurer's label for this business version and
        ``effective_date`` a ``YYYY-MM-DD`` calendar date. The tariff and
        agreement are verified before wrapping.
        """
        file = Path(tariff_path)
        tariff = load_tariff_json(file)._document
        agreement_file = file.with_name("agreement.json")
        try:
            agreement = _validate_plain(_AgreementJSON, _read_strict_json(agreement_file))
        except ValueError as error:
            raise ValueError(f"invalid tariff agreement {agreement_file}: {error}") from error
        document = {
            "format": _TARIFF_PLAN_FORMAT,
            "name": name,
            "version": version,
            "effective_date": effective_date,
            "line_of_business": line_of_business,
            "tariff": tariff.model_dump(mode="json"),
            "agreement": agreement.model_dump(mode="json"),
        }
        document["plan_id"] = _document_id(document, "plan_id")
        return cls(_validate_plain(_TariffPlanJSON, document))

    @classmethod
    def load(cls, path: str | Path) -> TariffPlan:
        """Load and verify a plan saved as ``.json``, ``.yaml`` or ``.yml``."""
        file = Path(path)
        try:
            return cls(_validate_plain(_TariffPlanJSON, _read_tariff_plan_data(file)))
        except ValueError as error:
            raise ValueError(f"invalid tariff plan {file}: {error}") from error

    def save(self, path: str | Path) -> Path:
        """Write the plan to a new ``.json``, ``.yaml`` or ``.yml`` file and return its path.

        The file is staged, reloaded and verified, then published without
        replacing an existing file.
        """
        file = Path(path)
        data = self.to_dict()
        suffix = file.suffix.lower()
        if suffix == ".json":
            text = json.dumps(data, indent=2, allow_nan=False) + "\n"
        elif suffix in (".yaml", ".yml"):
            text = yaml.dump(data, Dumper=_PlainYAMLDumper, sort_keys=False, allow_unicode=True)
        else:
            raise ValueError(f"unsupported file format {file.suffix!r}; use .json, .yaml or .yml")
        if file.exists() or file.is_symlink():
            raise FileExistsError(f"tariff plan already exists: {file}")
        with TemporaryDirectory(dir=file.parent, prefix=".azoic-plan-") as temporary:
            staged = Path(temporary) / file.name
            staged.write_text(text, encoding="utf-8")
            if TariffPlan.load(staged)._document != self._document:
                raise ValueError("staged tariff plan differs from the plan being saved")
            os.link(staged, file)
        return file

    def to_dict(self) -> dict[str, Any]:
        """Return the plan as plain JSON data."""
        return self._document.model_dump(mode="json")

    @staticmethod
    def json_schema() -> dict[str, Any]:
        """Return the Draft 2020-12 JSON Schema for ``azoic.tariff-plan.1``."""
        return {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            **_TariffPlanJSON.model_json_schema(),
        }

    def score(self, quotes: pd.DataFrame, *, exposure_col: str) -> pd.DataFrame:
        """Return unrounded annual rates and period costs; see :meth:`TariffScorer.score`."""
        return self._scorer.score(quotes, exposure_col=exposure_col)

    def score_with_trace(
        self, quotes: pd.DataFrame, *, exposure_col: str
    ) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
        """Return scores and quote traces with the plan ID and business version.

        See :meth:`TariffScorer.score_with_trace` for the trace contents.
        """
        scores, traces = self._scorer.score_with_trace(quotes, exposure_col=exposure_col)
        for trace in traces:
            trace.update(plan_id=self.plan_id, version=self.version)
        return scores, traces

    def compare_versions(self, other: TariffPlan) -> dict[str, Any]:
        """Compare stored tariff values and routing with this plan as the before version.

        The JSON-compatible result includes metadata for both plans, the base
        rate, each categorical feature's base level, the terms, and ordered
        routing for every transformed feature. ``ratio`` is the multiplicative
        effect of a change on price: after over before for the base rate and
        categorical factors, and ``exp(after - before)`` for numeric log
        coefficients. Use :meth:`compare_premiums` to measure the effect on quote prices.
        """
        before, after = self._document.tariff, other._document.tariff
        before_terms, after_terms = _tariff_terms(before), _tariff_terms(after)
        terms = []
        for key in sorted(before_terms.keys() | after_terms.keys()):
            feature, kind, (tag, level), input_kind = key
            terms.append(
                {
                    "feature": feature,
                    "kind": kind,
                    "input_kind": input_kind,
                    "level": _label_json(level) if tag else None,
                    **_compare_tariff_values(
                        before_terms.get(key), after_terms.get(key), log_scale=kind == "numeric"
                    ),
                }
            )

        before_references = {term.feature: term.reference for term in before.categorical_terms}
        after_references = {term.feature: term.reference for term in after.categorical_terms}
        references = []
        for feature in sorted(before_references.keys() | after_references.keys()):
            old, new = before_references.get(feature), after_references.get(feature)
            references.append(
                {
                    "feature": feature,
                    "before": None if old is None else old.model_dump(mode="json"),
                    "after": None if new is None else new.model_dump(mode="json"),
                    "changed": old != new,
                }
            )

        before_routes, after_routes = _tariff_routes(before), _tariff_routes(after)
        routing = []
        for feature in sorted(before_routes.keys() | after_routes.keys()):
            old_rules, new_rules = before_routes.get(feature, []), after_routes.get(feature, [])
            routing.append(
                {
                    "feature": feature,
                    "before": old_rules,
                    "after": new_rules,
                    "changed": [(rule["type"], rule["mapping"]) for rule in old_rules]
                    != [(rule["type"], rule["mapping"]) for rule in new_rules],
                }
            )

        return {
            "before": _tariff_plan_metadata(self._document),
            "after": _tariff_plan_metadata(other._document),
            "loss_basis_changed": before.loss_basis != after.loss_basis,
            "base_rate": _compare_tariff_values(before.base_rate, after.base_rate),
            "references": references,
            "terms": terms,
            "routing": routing,
        }

    def compare_premiums(
        self,
        other: TariffPlan,
        quotes: pd.DataFrame,
        *,
        exposure_col: str,
        by: str | Sequence[str] = (),
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Price the same quotes with this plan (before) and ``other`` (after).

        Nothing is fitted and no claims data are needed. Each version scores
        each row as :meth:`score` does, but records a rejection instead of
        raising. ``per_quote`` keeps the quote index. For each version it holds
        the annual rate, period cost, outcome (``"rate"`` or ``"reject"``) and
        rejection reason, then the ratio of period costs (after over before),
        its change band and the ``by`` columns. The ratio is ``NaN`` unless both
        versions price the quote and the before cost is positive. Bands are
        the tariff review's; a zero before cost is ``"undefined (zero before)"``.

        ``summary`` has an overall row, then one row per typed level of each
        ``by`` column in order of first appearance. Its costs, exposure years
        and quote count cover quotes priced by both versions, and its premium
        change is Σ after ÷ Σ before − 1 on those quotes, at the pure-premium
        level. It also counts quotes newly rejected, newly accepted and
        rejected by both. Missing columns, a repeated or clashing ``by`` name
        and plans in different currencies raise ``ValueError`` before scoring.
        """
        names = [by] if isinstance(by, str) else list(by)
        scorers = (self._scorer, other._scorer)
        features = dict.fromkeys(chain.from_iterable(scorer._features for scorer in scorers))
        _check_quote_frame(quotes, features, exposure_col, names)
        if len(set(names)) != len(names) or not set(names).isdisjoint(_PREMIUM_COLUMNS):
            raise ValueError(f"by must name distinct columns other than {list(_PREMIUM_COLUMNS)}")
        currencies = [plan._document.tariff.loss_basis.currency for plan in (self, other)]
        if currencies[0] != currencies[1]:
            raise ValueError(
                "premium comparison requires one loss-basis currency; "
                f"got {currencies[0]!r} and {currencies[1]!r}"
            )
        groups = [(None, np.zeros(len(quotes), dtype=np.intp), [None])]
        groups += [(name, *_typed_levels(quotes[name])) for name in names]

        index = quotes.index
        columns: dict[Hashable, pd.Series] = {}
        priced = np.ones(len(quotes), dtype=bool)
        rejected = []
        for side, scorer in zip(("before", "after"), scorers, strict=True):
            scores = np.full((len(quotes), 2), np.nan)
            reasons: list[str | None] = [None] * len(quotes)
            for position, row in enumerate(scorer._quote_rows(quotes, exposure_col)):
                try:
                    scores[position] = scorer._score_quote(row, exposure_col)
                except ValueError as error:
                    reasons[position] = str(error)
            rejects = np.array([reason is not None for reason in reasons], dtype=bool)
            priced &= ~rejects
            rejected.append(rejects)
            columns[f"{side}_rate"] = pd.Series(scores[:, 0], index=index)
            columns[f"{side}_period_cost"] = pd.Series(scores[:, 1], index=index)
            columns[f"{side}_outcome"] = pd.Series(
                np.where(rejects, "reject", "rate"), index=index, dtype=object
            )
            columns[f"{side}_reason"] = pd.Series(reasons, index=index, dtype=object)

        before = columns["before_period_cost"].to_numpy()
        after = columns["after_period_cost"].to_numpy()
        defined = priced & (before > 0)
        ratio, percentage = np.full(len(quotes), np.nan), np.full(len(quotes), np.nan)
        with np.errstate(over="ignore"):
            np.divide(after, before, out=ratio, where=defined)
            np.divide(after - before, before, out=percentage, where=defined)
            percentage *= 100
        bands = _change_bands(pd.Series(percentage, index=index), "undefined (zero before)")
        columns["ratio"] = pd.Series(ratio, index=index)
        columns["change_band"] = bands.where(priced, None)
        for name in names:
            columns[name] = quotes[name]
        per_quote = pd.DataFrame(columns, index=index)

        exposure = np.array(
            [
                _quote_exposure(value, exposure_col) if both else 0.0
                for value, both in zip(quotes[exposure_col], priced, strict=True)
            ],
            dtype=float,
        )
        before, after = np.where(priced, before, 0.0), np.where(priced, after, 0.0)
        outcomes = {
            "newly_rejected": ~rejected[0] & rejected[1],
            "newly_accepted": rejected[0] & ~rejected[1],
            "rejected_by_both": rejected[0] & rejected[1],
        }
        summary: dict[str, list[Any]] = {}
        for name, codes, levels in groups:
            size = len(levels)
            # NumPy returns integer sums for empty weighted input.
            exposure_total, before_total, after_total = (
                np.bincount(codes, weights=values, minlength=size).astype(float)
                for values in (exposure, before, after)
            )
            change = np.full(size, np.nan)
            with np.errstate(over="ignore"):
                np.divide(after_total, before_total, out=change, where=before_total > 0)
            group = {
                "by": [name] * size,
                "level": levels,
                "premium_level": ["pure premium"] * size,
                "priced_by_both": np.bincount(codes[priced], minlength=size),
                "exposure_years": exposure_total,
                "before_period_cost": before_total,
                "after_period_cost": after_total,
                "premium_change": change - 1,
                **{key: np.bincount(codes[mask], minlength=size) for key, mask in outcomes.items()},
            }
            for key, values in group.items():
                summary.setdefault(key, []).extend(values)
        labels = {"by", "level"}
        return per_quote, pd.DataFrame(
            {
                key: pd.Series(values, dtype=object if key in labels else None)
                for key, values in summary.items()
            }
        )

    @property
    def plan_id(self) -> str:
        return self._document.plan_id

    @property
    def tariff_id(self) -> str:
        return self._document.tariff.tariff_id

    @property
    def name(self) -> str:
        return self._document.name

    @property
    def version(self) -> str:
        return self._document.version

    @property
    def effective_date(self) -> str:
        return self._document.effective_date

    @property
    def line_of_business(self) -> str:
        return self._document.line_of_business


def export_tariff_json(
    estimator: RiskGLM | Pipeline | RevisedTariff,
    out: str | Path,
    *,
    cases: pd.DataFrame,
    feature_units: Mapping[str, str],
    spec: DatasetSpec | None = None,
    model: str | None = None,
    reference: Mapping[str, Hashable] | None = None,
) -> Path:
    """Write a standalone ``azoic.tariff.1`` bundle and return its tariff.json path.

    Export a fitted log-link GLM, its native preprocessing pipeline, or a
    revised tariff. The base is structural for an unamended fit and includes
    the recorded calibration for a revision. Export never fits or calibrates.

    Give every predictor a unit and supply scoreable synthetic predictor rows
    to seed the boundary and routing probes. Keep mixed categorical scalars
    in object-typed columns to preserve their types. ``spec`` supplies only
    descriptive loss-basis fields. ``model`` is an optional delivery label.
    ``reference`` chooses typed base levels, as in ``extract_tariff``; prices
    do not depend on it. A revised tariff keeps its recorded reference.
    ``out`` must be a new directory with an existing parent.
    """
    destination = Path(out)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"tariff output already exists: {destination}")
    source, glm, tariff, _, transforms = _tariff_export_parts(estimator, reference)
    raw_mappings = _raw_mappings(transforms)
    required = tariff["numeric"].keys() | tariff["categorical"].keys() | raw_mappings.keys()
    fit_names = getattr(source, "feature_names_in_", getattr(glm, "feature_names_in_", None))
    names = tariff["mapping"]["feature"] if fit_names is None else fit_names
    features = [str(name) for name in names if name in required]
    _validate_export_cases(cases, feature_units, features)
    probes, raw_categories, numeric_inputs = _quote_probes(cases, features, tariff, raw_mappings)
    for feature in numeric_inputs:
        if any(
            _category_key(value)[0] not in (int, float, bool) for value in cases[feature].dropna()
        ):
            raise ValueError(
                f"synthetic numeric feature {feature!r} must contain numbers or booleans"
            )

    document = {
        "format": "azoic.tariff.1",
        "model": model,
        "features": [
            {
                "name": name,
                "unit": feature_units[name],
                "input_kind": "numeric" if name in numeric_inputs else "typed_category",
            }
            for name in features
        ],
        "loss_basis": {
            "currency": spec.currency if spec else None,
            "observation_period": spec.observation_period if spec else None,
            "claim_valuation_basis": spec.claim_valuation_basis if spec else None,
            "adjustments": spec.adjustments if spec else [],
        },
        "prediction_unit": "claim currency per exposure year",
        "base_rate": tariff["base_rate"],
        "numeric_terms": [
            {"feature": feature, "log_coefficient": coefficient}
            for feature, coefficient in tariff["numeric"].items()
        ],
        "categorical_terms": [
            {
                "feature": feature,
                "reference": _label_json(tariff["reference"][feature]),
                "levels": [
                    {"level": _label_json(level), "factor": factor}
                    for level, factor in levels.items()
                ],
            }
            for feature, levels in tariff["categorical"].items()
        ],
        "transformations": [_transform_json(transform) for transform in transforms],
    }
    # Hash after validation normalizes the numeric fields written to the file.
    tariff_json = _TariffJSON.model_validate({**document, "tariff_id": "0" * 64})
    tariff_json.tariff_id = _document_id(tariff_json.model_dump(mode="json"), "tariff_id")
    expected_cases = _production_agreement(
        probes,
        estimator,
        glm,
        tariff,
        raw_categories,
        numeric_inputs,
        supplied_count=len(cases),
        fit_names=fit_names,
    )
    exposure_years = 0.5
    agreement = []
    for row in expected_cases:
        case = {
            "case": row["case"],
            "input": {name: _quote_value_json(value) for name, value in row["input"].items()},
            "exposure_years": exposure_years,
            "outcome": row["outcome"],
        }
        if row["outcome"] == "rate":
            case["expected_rate"] = row["expected_rate"]
            case["expected_period_cost"] = row["expected_rate"] * exposure_years
        agreement.append(case)
    agreement_json = _AgreementJSON.model_validate(
        {"format": tariff_json.format, "tariff_id": tariff_json.tariff_id, "cases": agreement}
    )
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **_TariffJSON.model_json_schema(),
    }

    with TemporaryDirectory(dir=destination.parent, prefix=".azoic-tariff-") as temporary:
        staging = Path(temporary) / "bundle"
        staging.mkdir()
        files = {
            "tariff.json": tariff_json.model_dump(mode="json"),
            "tariff.schema.json": schema,
            "agreement.json": agreement_json.model_dump(mode="json"),
        }
        for name, payload in files.items():
            (staging / name).write_text(
                json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
            )
        tariff_path = staging / "tariff.json"
        scorer = load_tariff_json(tariff_path)
        reopened = _AgreementJSON.model_validate_json((staging / "agreement.json").read_bytes())
        _verify_tariff_agreement(scorer, reopened)
        if reopened != agreement_json:
            raise ValueError("staged agreement.json differs from the exported document")
        if scorer._document != tariff_json:
            raise ValueError("staged tariff.json differs from the exported document")
        if json.loads((staging / "tariff.schema.json").read_bytes()) != schema:
            raise ValueError("staged tariff.schema.json differs from the generated schema")
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"tariff output already exists: {destination}")
        staging.rename(destination)
    return destination / "tariff.json"


def export_production(
    run: azoic.Run,
    estimators: Mapping[str, Any],
    *,
    cases: pd.DataFrame,
    feature_units: Mapping[str, str],
    out: str | Path,
    format: Literal["bundle", "json"] = "bundle",
    reference: Mapping[str, Hashable] | None = None,
) -> Path:
    """Deliver a frozen production GLM to a new directory.

    With ``format="bundle"`` (the default), write the audit and workbook handoff
    and return the path to ``specification.json``. With ``format="json"``, write
    the standalone typed tariff and return the path to ``tariff.json``.
    ``cases`` must contain synthetic predictors only. Declare a unit for every
    predictor, including 'category' or 'dimensionless' where appropriate.
    ``reference`` chooses typed base levels, as in ``extract_tariff``; a
    revised candidate keeps its recorded reference.
    """
    from azoic.workflow import _validate_candidates, save_run

    if format not in ("bundle", "json"):
        raise ValueError("production export format must be 'bundle' or 'json'")
    destination = Path(out)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"production output already exists: {destination}")
    _validate_candidates(run, estimators)
    if not run.production or run.final_evaluation or len(estimators) != 1:
        raise ValueError("handoff requires one explicit production-refit candidate")
    model, estimator = next(iter(estimators.items()))
    if run._fitted_fingerprints[model] != run.production["fitted_fingerprint"]:
        raise ValueError("production fitted state changed after refit")
    _validate_export_cases(cases, feature_units, run.feature_names)
    if format == "json":
        return export_tariff_json(
            estimator,
            destination,
            cases=cases,
            feature_units=feature_units,
            spec=run.config.spec,
            model=model,
            reference=reference,
        )

    revised = estimator if isinstance(estimator, RevisedTariff) else None
    source, glm, tariff, upstream_mappings, transforms = _tariff_export_parts(estimator, reference)
    probes, raw_categories, numeric_inputs = _quote_probes(
        cases, run.feature_names, tariff, _raw_mappings(transforms)
    )
    specification = {
        "format": "azoic.production.1",
        "workbook_scoring_rule_version": _WORKBOOK_SCORING_RULE_VERSION,
        "model": model,
        "evidence": "production_refit; no independent final-test score for this fit",
        "features": [
            {
                "name": feature,
                "input_kind": "numeric" if feature in numeric_inputs else "typed_category",
                "synthetic_dtype": str(cases[feature].dtype),
                "unit": feature_units[feature],
                **raw_categories.get(feature, {}),
            }
            for feature in run.feature_names
        ],
        "portfolio_basis": run.config.spec.model_dump(),
        "prediction_unit": "claim currency per exposure year",
        "period_cost": "predicted_rate * exposure_years; no rounding",
        "numeric_terms": [
            {"feature": feature, "log_coefficient": coefficient}
            for feature, coefficient in tariff["numeric"].items()
        ],
        "categorical_terms": [
            {
                "feature": feature,
                "reference": tariff["reference"][feature],
                "levels": [{"level": level, "factor": factor} for level, factor in levels.items()],
            }
            for feature, levels in tariff["categorical"].items()
        ],
        "base_rate": tariff["base_rate"],
        "transformations": transforms,
        "formula": "base_rate * exp(sum(log_coefficient * value)) * product(category factors)",
        "input_rules": (
            "ordered transformations first; categories match by scalar type and value; "
            "reject unseen raw GLM levels and nonfinite numerics; use explicit native "
            "missing/unseen routes above"
        ),
        "calibration_application": "already included in base_rate; do not multiply again",
        "interval_rules": "right: upper-inclusive <=; left: lower-inclusive >=",
        "calibration": run.models[model].revision.get(
            "calibration", {"applied": False, "multiplier": 1.0}
        ),
        "revisions": run.models[model].revision,
        "production": run.production,
        "training_metrics": run.models[model].metrics,
        "runtime_versions": run.runtime_versions,
        "config": run.config.model_dump(),
        "resolved_params": run.models[model].resolved_params,
        "comparison_tolerance": {"rtol": _AGREEMENT_RTOL, "atol": 0.0},
        "special_values": (
            "JSON {$float: inf|-inf|nan} means that IEEE floating value; null means missing"
        ),
        "ownership": (
            "Receiving engine validation, deployment, release and rollback belong downstream."
        ),
    }

    def encode(value):
        if isinstance(value, np.generic):
            value = value.item()
        if isinstance(value, float) and not np.isfinite(value):
            return {"$float": str(value)}
        if isinstance(value, Mapping):
            return {str(key): encode(item) for key, item in value.items()}
        if isinstance(value, (list, tuple, np.ndarray)):
            return [encode(item) for item in value]
        return value

    with TemporaryDirectory(dir=destination.parent, prefix=".azoic-production-") as temporary:
        staging = Path(temporary) / "bundle"
        staging.mkdir()
        sheets = _tariff_sheets(
            source, glm, tariff, upstream_mappings, transforms, revised, recalibrated=False
        )
        workbook_path = _write_tariff_workbook(staging / "tariff.xlsx", sheets)
        workbook = _read_workbook_tariff(workbook_path, sheets)
        agreement = _production_agreement(
            probes,
            estimator,
            glm,
            tariff,
            raw_categories,
            numeric_inputs,
            supplied_count=len(cases),
            workbook=workbook,
        )
        save_run(run, estimators, staging / "production.pkl")
        (staging / "agreement.json").write_text(
            json.dumps(encode(agreement), indent=2, allow_nan=False), encoding="utf-8"
        )
        (staging / "score.py").write_text(_BATCH_SCORING_RECIPE, encoding="utf-8")
        specification["files_sha256"] = {
            path.name: sha256(path.read_bytes()).hexdigest() for path in staging.iterdir()
        }
        (staging / "specification.json").write_text(
            json.dumps(encode(specification), indent=2, allow_nan=False), encoding="utf-8"
        )
        staging.rename(destination)
    return destination / "specification.json"


_BATCH_SCORING_RECIPE = '''"""Trusted matching-environment scoring.
Usage: python score.py input.parquet output.csv.
With no arguments, verify the synthetic agreement cases. Rates remain unrounded.
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from azoic import load_run
from azoic.tariff import _restore_raw_categories

root = Path(__file__).resolve().parent
run, estimators = load_run(root / "production.pkl")
model = next(iter(estimators.values()))
specification = json.loads((root / "specification.json").read_text())
categories = {feature["name"]: pd.CategoricalDtype(
                  pd.Index(feature["categories"], dtype=object), feature["ordered"])
              for feature in specification["features"] if "categories" in feature}

def predict(frame):
    frame = frame[run.feature_names].copy()
    _restore_raw_categories(frame, categories)
    return model.predict(frame)

if len(sys.argv) == 1:
    def decode(value):
        return float(value["$float"]) if isinstance(value, dict) and "$float" in value else value
    for case in json.loads((root / "agreement.json").read_text()):
        values = {key: decode(value) for key, value in case["input"].items()}
        frame = pd.DataFrame([values], dtype=object)
        for feature in specification["features"]:
            name = feature["name"]
            if feature["input_kind"] == "numeric":
                frame[name] = frame[name].astype(float)
        try:
            rate = predict(frame)
        except (ValueError, TypeError):
            assert case["outcome"] == "reject", case["case"]
        else:
            assert case["outcome"] == "rate", case["case"]
            np.testing.assert_allclose(rate, [case["expected_rate"]], rtol=1e-12, atol=0)
    print("Synthetic agreement cases passed; receiving-engine agreement remains downstream.")
else:
    if len(sys.argv) != 3:
        raise SystemExit("usage: python score.py [input.parquet output.csv]")
    frame = pd.read_parquet(sys.argv[1])
    rates = np.asarray(predict(frame), dtype=float)
    if rates.shape != (len(frame),) or not np.isfinite(rates).all() or (rates < 0).any():
        raise ValueError("expected one finite nonnegative rate per row")
    output = pd.DataFrame({"predicted_rate": rates})
    id_col = run.config.spec.id_col
    if id_col and id_col in frame:
        output.insert(0, id_col, frame[id_col].to_numpy())
    exposure_col = run.config.spec.exposure
    if exposure_col in frame:
        exposure = frame[exposure_col].to_numpy(dtype=float)
        if not np.isfinite(exposure).all() or (exposure < 0).any():
            raise ValueError("period exposure must be finite and nonnegative")
        output["predicted_period_cost"] = rates * exposure
    output.to_csv(sys.argv[2], index=False)
'''
