"""Frozen public acceptance tests for M76 premium changes between two tariff versions."""

import json
import math
import re
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from azoic import (
    DatasetSpec,
    ExperimentConfig,
    ModelSpec,
    TariffPlan,
    run_experiment,
    tariff_review,
)
from azoic.tariff import _document_id
from tests.conftest import make_synthetic_portfolio

BUSINESS = {"name": "Private motor", "effective_date": "2027-01-01", "line_of_business": "motor"}
TOLERANCE = {"rtol": 1e-12, "atol": 0}
PER_QUOTE_COLUMNS = [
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
]
SUMMARY_COLUMNS = [
    "by",
    "level",
    "premium_level",
    "priced_by_both",
    "exposure_years",
    "before_period_cost",
    "after_period_cost",
    "premium_change",
    "newly_rejected",
    "newly_accepted",
    "rejected_by_both",
]
UNCHANGED = "unchanged"
UNDEFINED = "undefined (zero before)"


def _typed(value):
    if isinstance(value, bool):
        return {"type": "bool", "value": value}
    if isinstance(value, int):
        return {"type": "int", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "str", "value": value}


def _plan(
    path,
    *,
    base,
    case,
    rate,
    categorical=None,
    numeric=None,
    bins=None,
    version="1.0",
    currency="EUR",
):
    categorical, numeric, bins = categorical or {}, numeric or {}, bins or {}
    tariff = {
        "format": "azoic.tariff.1",
        "model": None,
        "features": [
            *({"name": name, "input_kind": "numeric", "unit": "units"} for name in numeric),
            *(
                {
                    "name": name,
                    "input_kind": "numeric" if name in bins else "typed_category",
                    "unit": "units",
                }
                for name in categorical
            ),
        ],
        "loss_basis": {
            "currency": currency,
            "observation_period": None,
            "claim_valuation_basis": None,
            "adjustments": [],
        },
        "prediction_unit": "claim currency per exposure year",
        "base_rate": base,
        "numeric_terms": [
            {"feature": name, "log_coefficient": value} for name, value in numeric.items()
        ],
        "categorical_terms": [
            {
                "feature": name,
                "reference": _typed(next(iter(levels))),
                "levels": [
                    {"level": _typed(level), "factor": factor} for level, factor in levels.items()
                ],
            }
            for name, levels in categorical.items()
        ],
        "transformations": [{"step": "bands", "type": "bins", "features": bins}] if bins else [],
    }
    tariff["tariff_id"] = _document_id(tariff, "tariff_id")
    document = {
        "format": "azoic.tariff-plan.1",
        **BUSINESS,
        "version": version,
        "tariff": tariff,
        "agreement": {
            "format": "azoic.tariff.1",
            "tariff_id": tariff["tariff_id"],
            "cases": [
                {
                    "case": "synthetic",
                    "input": {name: _typed(value) for name, value in case.items()},
                    "exposure_years": 0.5,
                    "outcome": "rate",
                    "expected_rate": rate,
                    "expected_period_cost": rate * 0.5,
                }
            ],
        },
    }
    document["plan_id"] = _document_id(document, "plan_id")
    path.write_text(json.dumps(document, allow_nan=False), encoding="utf-8")
    return TariffPlan.load(path)


def _level_key(value):
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ("missing",)
    return (type(value).__name__, value)


def _close(actual, expected):
    if expected is None:
        return math.isnan(actual)
    return math.isclose(actual, expected, rel_tol=1e-12, abs_tol=0)


@pytest.fixture
def zone_plans(tmp_path):
    before = _plan(
        tmp_path / "before.json",
        base=100.0,
        categorical={"zone": {"north": 1.0, "south": 2.0, "east": 0.5}},
        case={"zone": "north"},
        rate=100.0,
    )
    after = _plan(
        tmp_path / "after.json",
        base=100.0,
        categorical={"zone": {"north": 1.0, "south": 2.5, "west": 3.0}},
        case={"zone": "north"},
        rate=100.0,
        version="2.0",
    )
    return before, after


@pytest.fixture
def quotes():
    return pd.DataFrame(
        {
            "zone": ["north", "south", "east", "west", "mars", "south", "north", "south"],
            "years": [1.0, 0.5, 1.0, 0.5, 1.0, 0.0, 2.0, 1.0],
            "channel": pd.Series(["1", 1, True, 1, "1", True, None, np.nan], dtype=object).values,
        },
        index=list("abcdefgh"),
    )


def test_per_quote_columns_index_outcomes_and_hand_prices(zone_plans, quotes):
    before, after = zone_plans
    per_quote, _ = before.compare_premiums(after, quotes, exposure_col="years")

    assert list(per_quote.columns) == PER_QUOTE_COLUMNS
    pd.testing.assert_index_equal(per_quote.index, quotes.index)
    assert per_quote.before_outcome.tolist() == [
        "rate",
        "rate",
        "rate",
        "reject",
        "reject",
        "rate",
        "rate",
        "rate",
    ]
    assert per_quote.after_outcome.tolist() == [
        "rate",
        "rate",
        "reject",
        "rate",
        "reject",
        "rate",
        "rate",
        "rate",
    ]
    nan = np.nan
    expected = {
        "before_rate": [100, 200, 50, nan, nan, 200, 100, 200],
        "before_period_cost": [100, 100, 50, nan, nan, 0, 200, 200],
        "after_rate": [100, 250, nan, 300, nan, 250, 100, 250],
        "after_period_cost": [100, 125, nan, 150, nan, 0, 200, 250],
        "ratio": [1, 1.25, nan, nan, nan, nan, 1, 1.25],
    }
    for column, values in expected.items():
        np.testing.assert_allclose(
            per_quote[column].to_numpy(dtype=float), values, equal_nan=True, **TOLERANCE
        )
    for side in ("before", "after"):
        rated = per_quote[f"{side}_outcome"] == "rate"
        assert all(reason is None for reason in per_quote.loc[rated, f"{side}_reason"])
        assert all(isinstance(reason, str) for reason in per_quote.loc[~rated, f"{side}_reason"])


def test_accepted_rows_equal_score(zone_plans, quotes):
    before, after = zone_plans
    per_quote, _ = before.compare_premiums(after, quotes, exposure_col="years")
    for side, plan in (("before", before), ("after", after)):
        rated = per_quote.index[per_quote[f"{side}_outcome"] == "rate"]
        scores = plan.score(quotes.loc[rated], exposure_col="years")
        np.testing.assert_allclose(
            per_quote.loc[rated, f"{side}_rate"], scores.predicted_rate, **TOLERANCE
        )
        np.testing.assert_allclose(
            per_quote.loc[rated, f"{side}_period_cost"], scores.predicted_period_cost, **TOLERANCE
        )


def test_rejection_reasons_are_the_row_scorer_messages(zone_plans, quotes):
    before, after = zone_plans
    per_quote, _ = before.compare_premiums(after, quotes, exposure_col="years")
    for plan, side, index, level in (
        (after, "after", "c", "east"),
        (before, "before", "d", "west"),
    ):
        reason = per_quote.at[index, f"{side}_reason"]
        assert f"categorical predictor 'zone' has no factor for '{level}' (str)" in reason
        with pytest.raises(ValueError) as error:
            plan.score(quotes, exposure_col="years")
        assert reason in str(error.value)
    for side in ("before", "after"):
        assert "has no factor for 'mars' (str)" in per_quote.at["e", f"{side}_reason"]


def test_ratio_and_change_band_rules(zone_plans, quotes):
    before, after = zone_plans
    per_quote, _ = before.compare_premiums(after, quotes, exposure_col="years")
    bands = per_quote.change_band
    assert bands["a"] == bands["g"] == UNCHANGED
    assert bands["f"] == UNDEFINED
    assert math.isnan(per_quote.ratio["f"])
    for index in "cde":
        assert bands[index] is None
        assert math.isnan(per_quote.ratio[index])
    assert bands["b"] == bands["h"]
    assert bands["b"] not in (None, UNCHANGED, UNDEFINED)
    assert per_quote.ratio["a"] == per_quote.ratio["g"] == 1.0


def test_summary_overall_and_typed_by_levels(zone_plans, quotes):
    before, after = zone_plans
    _, summary = before.compare_premiums(
        after, quotes, exposure_col="years", by=["channel", "zone"]
    )
    assert list(summary.columns) == SUMMARY_COLUMNS
    assert (summary.premium_level == "pure premium").all()
    expected = [
        (None, None, 5, 4.5, 600.0, 675.0, 0.125, 1, 1, 1),
        ("channel", ("str", "1"), 1, 1.0, 100.0, 100.0, 0.0, 0, 0, 1),
        ("channel", ("int", 1), 1, 0.5, 100.0, 125.0, 0.25, 0, 1, 0),
        ("channel", ("bool", True), 1, 0.0, 0.0, 0.0, None, 1, 0, 0),
        ("channel", ("missing",), 2, 3.0, 400.0, 450.0, 0.125, 0, 0, 0),
        ("zone", ("str", "north"), 2, 3.0, 300.0, 300.0, 0.0, 0, 0, 0),
        ("zone", ("str", "south"), 3, 1.5, 300.0, 375.0, 0.25, 0, 0, 0),
        ("zone", ("str", "east"), 0, 0.0, 0.0, 0.0, None, 1, 0, 0),
        ("zone", ("str", "west"), 0, 0.0, 0.0, 0.0, None, 0, 1, 0),
        ("zone", ("str", "mars"), 0, 0.0, 0.0, 0.0, None, 0, 0, 1),
    ]
    assert len(summary) == len(expected)
    for (_, row), values in zip(summary.iterrows(), expected, strict=True):
        by, level, priced, years, old, new, change, rejected, accepted, both = values
        if by is None:
            assert row["by"] is None and row["level"] is None
        else:
            assert row["by"] == by
            assert _level_key(row["level"]) == level
        assert row["priced_by_both"] == priced
        assert row["exposure_years"] == years
        assert _close(row["before_period_cost"], old)
        assert _close(row["after_period_cost"], new)
        assert _close(row["premium_change"], change)
        counts = (row["newly_rejected"], row["newly_accepted"], row["rejected_by_both"])
        assert counts == (rejected, accepted, both)


def test_four_counts_partition_each_summary_row(zone_plans, quotes):
    before, after = zone_plans
    _, summary = before.compare_premiums(
        after, quotes, exposure_col="years", by=["channel", "zone"]
    )
    counts = ["priced_by_both", "newly_rejected", "newly_accepted", "rejected_by_both"]
    assert summary[counts].sum(axis=1).tolist() == [8, 2, 2, 2, 2, 2, 3, 1, 1, 1]


def test_premium_change_is_ratio_of_sums_minus_one(zone_plans, quotes):
    before, after = zone_plans
    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    both = per_quote[(per_quote.before_outcome == "rate") & (per_quote.after_outcome == "rate")]
    overall = summary.iloc[0]
    np.testing.assert_allclose(
        [overall.before_period_cost, overall.after_period_cost],
        [both.before_period_cost.sum(), both.after_period_cost.sum()],
        **TOLERANCE,
    )
    np.testing.assert_allclose(overall.premium_change, 675.0 / 600.0 - 1, **TOLERANCE)


def test_by_accepts_one_name_or_a_sequence(zone_plans, quotes):
    before, after = zone_plans
    single = before.compare_premiums(after, quotes, exposure_col="years", by="channel")
    listed = before.compare_premiums(after, quotes, exposure_col="years", by=["channel"])
    for left, right in zip(single, listed, strict=True):
        pd.testing.assert_frame_equal(left, right)
    per_quote, summary = single
    assert list(per_quote.columns) == [*PER_QUOTE_COLUMNS, "channel"]
    assert [type(value) for value in per_quote.channel] == [type(v) for v in quotes.channel]
    assert per_quote.channel.iloc[:6].tolist() == quotes.channel.iloc[:6].tolist()
    assert len(summary) == 5

    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    assert list(per_quote.columns) == PER_QUOTE_COLUMNS
    assert len(summary) == 1
    assert summary.iloc[0]["by"] is None and summary.iloc[0]["level"] is None


def test_by_levels_keep_types_apart_and_missing_together(zone_plans):
    before, after = zone_plans
    quotes = pd.DataFrame(
        {
            "zone": ["north"] * 7,
            "years": [1.0] * 7,
            "flag": pd.Series([True, 1, "1", 1, True, np.nan, None], dtype=object).values,
        }
    )
    _, summary = before.compare_premiums(after, quotes, exposure_col="years", by="flag")
    levels = summary.iloc[1:]
    assert [_level_key(level) for level in levels.level] == [
        ("bool", True),
        ("int", 1),
        ("str", "1"),
        ("missing",),
    ]
    assert levels.priced_by_both.tolist() == [2, 2, 1, 2]
    assert (levels["by"] == "flag").all()


def test_quote_index_is_kept_even_when_repeated(zone_plans, quotes):
    before, after = zone_plans
    repeated = quotes.set_axis([7, 7, 3, 3, 3, 0, 7, -1])
    per_quote, _ = before.compare_premiums(after, repeated, exposure_col="years")
    pd.testing.assert_index_equal(per_quote.index, repeated.index)
    np.testing.assert_allclose(
        per_quote.before_period_cost.to_numpy(dtype=float),
        [100, 100, 50, np.nan, np.nan, 0, 200, 200],
        equal_nan=True,
        **TOLERANCE,
    )


def test_level_known_only_to_earlier_version_is_newly_rejected(zone_plans, quotes):
    before, after = zone_plans
    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    assert per_quote.loc["c", ["before_outcome", "after_outcome"]].tolist() == ["rate", "reject"]
    assert summary.iloc[0].newly_rejected == 1

    others, _ = before.compare_premiums(after, quotes.drop(index="c"), exposure_col="years")
    columns = [column for column in PER_QUOTE_COLUMNS if not column.endswith("_reason")]
    pd.testing.assert_frame_equal(
        per_quote.drop(index="c")[columns], others[columns], check_exact=True
    )


def test_operations_guide_age_30_quote(tmp_path):
    lower, upper = _typed("lower"), _typed("upper")
    plans = [
        _plan(
            tmp_path / f"{version}.json",
            base=100.0,
            categorical={"driver_age": {"lower": 1.0, "upper": 1.5}},
            bins={
                "driver_age": {
                    "edges": [30.0],
                    "closure": closure,
                    "labels": [lower, upper],
                    "missing": lower,
                }
            },
            case={"driver_age": 25.0},
            rate=100.0,
            version=version,
        )
        for version, closure in (("2027.1", "left"), ("2027.2", "right"))
    ]
    quotes = pd.DataFrame({"driver_age": [30.0], "exposure_years": [0.5]})
    per_quote, summary = plans[0].compare_premiums(plans[1], quotes, exposure_col="exposure_years")
    row = per_quote.iloc[0]
    np.testing.assert_allclose(
        [row.before_period_cost, row.after_period_cost, row.ratio], [75.0, 50.0, 2 / 3], **TOLERANCE
    )
    np.testing.assert_allclose(summary.iloc[0].premium_change, -1 / 3, **TOLERANCE)
    assert round(100 * summary.iloc[0].premium_change, 1) == -33.3
    assert summary.iloc[0].premium_level == "pure premium"


def test_rebased_versions_report_no_premium_change(tmp_path):
    before = _plan(
        tmp_path / "original.json",
        base=64.0,
        categorical={"grade": {2: 1.0, 9: 2.0}},
        case={"grade": 2},
        rate=64.0,
    )
    after = _plan(
        tmp_path / "rebased.json",
        base=128.0,
        categorical={"grade": {9: 1.0, 2: 0.5}},
        case={"grade": 2},
        rate=64.0,
        version="2.0",
    )
    quotes = pd.DataFrame({"grade": [2, 9, 2], "years": [0.5, 1.0, 0.25]})
    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    assert (per_quote.before_outcome == "rate").all() and (per_quote.after_outcome == "rate").all()
    np.testing.assert_allclose(per_quote.ratio, 1.0, **TOLERANCE)
    assert math.isclose(summary.iloc[0].premium_change, 0.0, rel_tol=0, abs_tol=1e-12)
    assert summary.iloc[0].priced_by_both == 3


def test_zero_before_cost_is_undefined(tmp_path):
    before = _plan(
        tmp_path / "zero.json",
        base=0.0,
        categorical={"zone": {"north": 1.0}},
        case={"zone": "north"},
        rate=0.0,
    )
    after = _plan(
        tmp_path / "positive.json",
        base=50.0,
        categorical={"zone": {"north": 1.0}},
        case={"zone": "north"},
        rate=50.0,
        version="2.0",
    )
    quotes = pd.DataFrame({"zone": ["north", "north"], "years": [1.0, 0.5]})
    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    assert (per_quote.before_outcome == "rate").all()
    assert per_quote.before_period_cost.tolist() == [0.0, 0.0]
    assert per_quote.ratio.isna().all()
    assert per_quote.change_band.tolist() == [UNDEFINED, UNDEFINED]
    overall = summary.iloc[0]
    assert overall.priced_by_both == 2
    assert overall.before_period_cost == 0.0
    np.testing.assert_allclose(overall.after_period_cost, 75.0, **TOLERANCE)
    assert math.isnan(overall.premium_change)


BAND_FACTORS = {
    "edge_low": [0.4, 0.4999],
    "minus_50_20": [0.5001, 0.7999],
    "minus_20_5": [0.8001, 0.9499],
    "minus_5_0": [0.9501, 0.9999],
    "plus_0_5": [1.0001, 1.0499],
    "plus_5_20": [1.0501, 1.1999],
    "plus_20_50": [1.2001, 1.4999],
    "edge_high": [1.5001, 2.0],
}


def test_change_bands_follow_the_review_edges(tmp_path):
    factors = [factor for pair in BAND_FACTORS.values() for factor in pair]
    levels = {f"s{i}": factor for i, factor in enumerate([1.0, *factors])}
    before = _plan(
        tmp_path / "flat.json",
        base=100.0,
        categorical={"step": dict.fromkeys(levels, 1.0)},
        case={"step": "s0"},
        rate=100.0,
    )
    after = _plan(
        tmp_path / "stepped.json",
        base=100.0,
        categorical={"step": levels},
        case={"step": "s0"},
        rate=100.0,
        version="2.0",
    )
    quotes = pd.DataFrame({"step": [*levels, "s1"], "years": [1.0] * len(levels) + [0.0]})
    per_quote, _ = before.compare_premiums(after, quotes, exposure_col="years")
    bands = per_quote.change_band.tolist()
    assert bands[0] == UNCHANGED
    assert bands[-1] == UNDEFINED
    numeric = bands[1:-1]
    assert all(band not in (None, UNCHANGED, UNDEFINED) for band in numeric)
    grouped = [numeric[i : i + 2] for i in range(0, len(numeric), 2)]
    assert all(first == second for first, second in grouped)
    assert len({first for first, _ in grouped}) == len(BAND_FACTORS)
    np.testing.assert_allclose(per_quote.ratio.iloc[1:-1], factors, **TOLERANCE)


REVIEW_BANDS = [
    (-60.0, "(-inf, -50.0]"),
    (-50.0, "(-inf, -50.0]"),
    (-49.99, "(-50.0, -20.0]"),
    (-20.01, "(-50.0, -20.0]"),
    (-19.99, "(-20.0, -5.0]"),
    (-5.01, "(-20.0, -5.0]"),
    (-4.99, "(-5.0, 0.0]"),
    (-0.01, "(-5.0, 0.0]"),
    (0.0, "unchanged"),
    (0.01, "(0.0, 5.0]"),
    (4.99, "(0.0, 5.0]"),
    (5.01, "(5.0, 20.0]"),
    (19.99, "(5.0, 20.0]"),
    (20.01, "(20.0, 50.0]"),
    (49.99, "(20.0, 50.0]"),
    (50.01, "(50.0, inf]"),
    (60.0, "(50.0, inf]"),
    (None, "undefined (zero incumbent)"),
]


def test_review_change_band_edges_are_unchanged(tmp_path):
    frame = make_synthetic_portfolio(n=360).assign(id=[f"policy-{i}" for i in range(360)])
    config = ExperimentConfig(
        data_path="not-read.parquet",
        features=["region"],
        spec=DatasetSpec(target="claim_amount", exposure="exposure", id_col="id"),
        models={"glm": ModelSpec(params={"family": "tweedie", "link": "log"})},
    )
    run, fitted = run_experiment(config, df=frame, return_estimators=True)
    glm = fitted["glm"]
    rates = np.asarray(glm.predict(frame[list(glm.feature_names_in_)]), dtype=float)
    incumbent, expected = [], Counter()
    for position, rate in enumerate(rates):
        change, label = REVIEW_BANDS[position % len(REVIEW_BANDS)]
        incumbent.append(0.0 if change is None else rate / (1 + change / 100))
        expected[label] += 1
    path = tariff_review(
        {"fit": (run, fitted)},
        df=frame,
        incumbent=frame[["id"]].assign(old_rate=incumbent),
        incumbent_rate="old_rate",
        out=tmp_path / "review",
        segments=["region"],
    )
    table = pd.read_csv(path.parent / "rate_changes.csv")
    rows = table[(table.candidate == "fit/glm") & (table.partition == "development")]
    assert dict(zip(rows.change_band, rows.n_records, strict=True)) == expected


@pytest.fixture
def predictor_plans(tmp_path):
    before = _plan(
        tmp_path / "legacy.json",
        base=100.0,
        numeric={"legacy_score": 0.0},
        categorical={"zone": {"north": 1.0}},
        case={"legacy_score": 0.0, "zone": "north"},
        rate=100.0,
    )
    after = _plan(
        tmp_path / "telematics.json",
        base=100.0,
        numeric={"telematics_score": 0.0},
        categorical={"zone": {"north": 1.0}},
        case={"telematics_score": 0.0, "zone": "north"},
        rate=100.0,
        version="2.0",
    )
    return before, after


@pytest.fixture
def full_quotes():
    return pd.DataFrame(
        {
            "legacy_score": [0.0],
            "telematics_score": [0.0],
            "zone": ["north"],
            "years": [1.0],
            "channel": ["web"],
            "ratio": [1.0],
            "before_rate": [1.0],
        }
    )


def test_full_quotes_compare_without_error(predictor_plans, full_quotes):
    before, after = predictor_plans
    per_quote, summary = before.compare_premiums(
        after, full_quotes, exposure_col="years", by="channel"
    )
    assert per_quote.before_outcome.tolist() == per_quote.after_outcome.tolist() == ["rate"]
    assert len(summary) == 2


@pytest.mark.parametrize("column", ["legacy_score", "telematics_score", "years", "channel"])
def test_missing_columns_are_frame_errors_naming_them(predictor_plans, full_quotes, column):
    before, after = predictor_plans
    with pytest.raises(ValueError, match=re.escape(column)):
        before.compare_premiums(
            after, full_quotes.drop(columns=column), exposure_col="years", by="channel"
        )


@pytest.mark.parametrize(
    "by",
    [["channel", "channel"], "ratio", "before_rate", ["channel", "before_rate"]],
    ids=["repeated", "ratio", "before_rate", "mixed"],
)
def test_repeated_or_clashing_by_names_are_rejected(predictor_plans, full_quotes, by):
    before, after = predictor_plans
    with pytest.raises(ValueError):
        before.compare_premiums(after, full_quotes, exposure_col="years", by=by)


@pytest.mark.parametrize("exposure_col", ["legacy_score", "telematics_score", "zone"])
def test_exposure_column_must_not_be_a_predictor(predictor_plans, full_quotes, exposure_col):
    before, after = predictor_plans
    with pytest.raises(ValueError):
        before.compare_premiums(after, full_quotes, exposure_col=exposure_col)


def test_different_loss_basis_currencies_are_rejected(tmp_path, zone_plans, quotes):
    before, _ = zone_plans
    dollars = _plan(
        tmp_path / "usd.json",
        base=100.0,
        categorical={"zone": {"north": 1.0, "south": 2.0, "east": 0.5}},
        case={"zone": "north"},
        rate=100.0,
        version="2.0",
        currency="USD",
    )
    with pytest.raises(ValueError):
        before.compare_premiums(dollars, quotes, exposure_col="years")


def test_score_and_trace_keep_their_behaviour_and_messages(zone_plans, quotes):
    before, after = zone_plans
    for method in (after.score, after.score_with_trace):
        with pytest.raises(ValueError) as error:
            method(quotes, exposure_col="years")
        assert str(error.value) == (
            "quote row 2 (index 'c'): categorical predictor 'zone' has no factor for 'east' (str)"
        )
    for method in (before.score, before.score_with_trace):
        with pytest.raises(ValueError) as error:
            method(quotes, exposure_col="years")
        assert str(error.value) == (
            "quote row 3 (index 'd'): categorical predictor 'zone' has no factor for 'west' (str)"
        )
        with pytest.raises(ValueError) as error:
            method(quotes.drop(columns="years"), exposure_col="years")
        assert str(error.value) == "quotes are missing required columns: ['years']"
        with pytest.raises(ValueError) as error:
            method(quotes, exposure_col="zone")
        assert str(error.value) == "exposure_col must be separate from the tariff predictors"
    rated = quotes.loc[["a", "b", "g"]]
    scores = before.score(rated, exposure_col="years")
    traced, traces = before.score_with_trace(rated, exposure_col="years")
    pd.testing.assert_frame_equal(traced, scores, rtol=0, atol=0)
    assert len(traces) == 3
    np.testing.assert_allclose(scores.predicted_rate, [100.0, 200.0, 100.0], **TOLERANCE)
    np.testing.assert_allclose(scores.predicted_period_cost, [100.0, 100.0, 200.0], **TOLERANCE)
