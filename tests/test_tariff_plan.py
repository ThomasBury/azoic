"""Tests for TariffPlan: a named, dated business version of a typed tariff."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
from copy import deepcopy
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

import azoic.tariff
from azoic.models import RiskGLM
from azoic.preprocessing import AutoBinner, AutoGrouper
from azoic.tariff import TariffPlan, export_tariff_json, load_tariff_json, revise_tariff
from tests.test_tariff import _check_node_tariff

LABELS = [True, 2, "2", 2**53, 2**53 + 1]
BUSINESS = {
    "name": "Motor private car",
    "version": "1.10",
    "effective_date": "2027-01-01",
    "line_of_business": "motor",
}


def _quotes() -> pd.DataFrame:
    zone = pd.Series([*LABELS, 2.0, "unseen", None], dtype=object)
    age = [
        np.nextafter(30.0, -np.inf),
        30.0,
        np.nextafter(30.0, np.inf),
        31.0,
        30.0,
        np.nan,
        25.0,
        40.0,
    ]
    return pd.DataFrame(
        {"zone": zone, "age": age, "years": [0.5, 1.0, 0.25, 0.0, 1.0, 0.5, 2.0, 0.1]}
    )


@pytest.fixture
def fitted_motor():
    training = pd.DataFrame(product(LABELS, [29.0, 30.0, 31.0]), columns=["zone", "age"])
    targets = training.zone.map(dict(zip(LABELS, [1.0, 2.0, 3.0, 4.0, 5.0], strict=True))) * (
        np.where(training.age < 30, 55.0, 70.0)
    )
    return Pipeline(
        [
            (
                "bins",
                AutoBinner(
                    cols=["age"], fixed={"age": {"edges": [30.0], "closure": "left", "missing": 0}}
                ),
            ),
            (
                "groups",
                AutoGrouper(
                    cols=["zone"],
                    fixed={
                        "zone": {
                            "groups": [
                                {"level": label, "group": route}
                                for label, route in zip(
                                    LABELS, [2, "int", "2", "large-a", "large-b"], strict=True
                                )
                            ],
                            "missing": 2,
                            "unseen": "2",
                        }
                    },
                ),
            ),
            ("glm", RiskGLM(link="log", family="poisson")),
        ]
    ).fit(training, targets)


@pytest.fixture
def exported(fitted_motor, tmp_path) -> Path:
    cases = pd.DataFrame({"zone": pd.Series([*LABELS, 2.0, None], dtype=object)}).assign(age=29.0)
    return export_tariff_json(
        fitted_motor,
        tmp_path / "typed",
        cases=cases,
        feature_units={"zone": "category", "age": "years"},
    )


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("name", [BUSINESS["name"], "Moteur privé\x85Deuxième ligne"])
def test_plan_round_trips_json_and_yaml_without_the_source_bundle(exported, tmp_path, name):
    business = {**BUSINESS, "name": name}
    source_tariff = json.loads(exported.read_text())
    expected = load_tariff_json(exported).score(_quotes(), exposure_col="years")
    plan = TariffPlan.from_export(exported, **business)
    assert plan.tariff_id == source_tariff["tariff_id"]
    assert (plan.name, plan.version, plan.effective_date, plan.line_of_business) == tuple(
        business.values()
    )
    json_path = plan.save(tmp_path / "plan.json")
    yaml_path = plan.save(tmp_path / "plan.yaml")
    assert "version: '1.10'" in yaml_path.read_text()
    shutil.rmtree(exported.parent)

    loaded = [TariffPlan.load(json_path), TariffPlan.load(yaml_path)]
    quotes = _quotes().set_axis(["repeated"] * len(expected))
    original_scores, original_traces = plan.score_with_trace(quotes, exposure_col="years")
    for reopened in loaded:
        assert reopened.plan_id == plan.plan_id
        assert reopened.to_dict() == plan.to_dict()
        assert reopened.to_dict()["tariff"] == source_tariff
        pd.testing.assert_frame_equal(
            reopened.score(_quotes(), exposure_col="years"), expected, rtol=0, atol=0
        )
        scores, traces = reopened.score_with_trace(quotes, exposure_col="years")
        pd.testing.assert_frame_equal(
            scores, reopened.score(quotes, exposure_col="years"), rtol=0, atol=0
        )
        pd.testing.assert_frame_equal(scores, original_scores, rtol=0, atol=0)
        assert traces == original_traces
        assert len(traces) == len(quotes)
        assert [trace["routing"][0]["bin_number"] for trace in traces[:3]] == [0, 1, 1]
        for i, trace in enumerate(traces):
            assert (trace["row"], trace["tariff_id"], trace["plan_id"], trace["version"]) == (
                i,
                reopened.tariff_id,
                reopened.plan_id,
                reopened.version,
            )
            assert "index" not in trace
            assert trace["predicted_rate"] == scores.predicted_rate.iloc[i]
            assert trace["predicted_period_cost"] == scores.predicted_period_cost.iloc[i]
            json.dumps(trace, allow_nan=False)
    np.testing.assert_array_equal(
        expected.predicted_period_cost, expected.predicted_rate * _quotes().years
    )
    rejected = quotes.assign(age=np.inf)
    with pytest.raises(ValueError, match=r"row 0 .*'age' must be a finite number") as error:
        loaded[1].score(rejected, exposure_col="years")
    with pytest.raises(ValueError) as traced_error:
        loaded[1].score_with_trace(rejected, exposure_col="years")
    assert str(error.value) == str(traced_error.value)


def test_operations_quote_trace_example(fitted_motor, tmp_path, monkeypatch, capsys):
    cases = pd.DataFrame({"zone": [2], "age": [30.0]})
    revised = revise_tariff(fitted_motor, [], recalibrate=False)
    revised.tariff["base_rate"] = 100.0
    binned = fitted_motor.named_steps["bins"].transform(cases)
    upper_age = binned["age"].iloc[0]
    for feature, levels in revised.tariff["categorical"].items():
        for level in levels:
            levels[level] = 1.5 if feature == "age" and level == upper_age else 1.0
    path = export_tariff_json(
        revised, tmp_path / "typed", cases=cases, feature_units={"zone": "category", "age": "years"}
    )
    plan = TariffPlan.from_export(path, **{**BUSINESS, "version": "2027.1"})
    plan.save(tmp_path / "private-motor-2027.1.json")
    cases.to_parquet(tmp_path / "synthetic-cases.parquet", index=False)
    guide = (Path(__file__).parents[1] / "docs" / "guide" / "operations.md").read_text()
    section = guide.split("### Trace how a quote was rated", 1)[1]
    snippet = re.search(r"```python\n(.*?)\n```", section, flags=re.DOTALL).group(1)
    monkeypatch.chdir(tmp_path)
    namespace = {}
    exec(snippet, namespace)

    (trace,) = namespace["traces"]
    assert json.loads(capsys.readouterr().out) == trace
    quotes = cases.assign(exposure_years=0.5)
    pd.testing.assert_frame_equal(
        namespace["scores"], plan.score(quotes, exposure_col="exposure_years"), rtol=0, atol=0
    )
    assert trace["routing"][0]["route"] == "edge"
    assert trace["routing"][0]["bin_number"] == 1
    assert trace["base_rate"] == 100.0
    age = next(term for term in trace["terms"] if term["feature"] == "age")
    assert age["factor"] == 1.5
    assert trace["predicted_rate"] == pytest.approx(150, rel=1e-12, abs=0)
    assert trace["exposure_years"] == 0.5
    assert trace["predicted_period_cost"] == pytest.approx(75, rel=1e-12, abs=0)


def _saved_plan(path, tariff, quote, rate, **business):
    tariff["tariff_id"] = azoic.tariff._document_id(tariff, "tariff_id")
    agreement = {
        "format": tariff["format"],
        "tariff_id": tariff["tariff_id"],
        "cases": [
            {
                "case": "synthetic",
                "input": {
                    name: azoic.tariff._quote_value_json(value) for name, value in quote.items()
                },
                "exposure_years": 0.5,
                "outcome": "rate",
                "expected_rate": rate,
                "expected_period_cost": rate * 0.5,
            }
        ],
    }
    document = {
        "format": "azoic.tariff-plan.1",
        **(BUSINESS | business),
        "tariff": tariff,
        "agreement": agreement,
    }
    document["plan_id"] = azoic.tariff._document_id(document, "plan_id")
    return TariffPlan.load(_write(path, json.dumps(document, allow_nan=False)))


def _tariff_document(base, numeric, categorical, *, transformations=(), numeric_inputs=()):
    return {
        "format": "azoic.tariff.1",
        "model": None,
        "features": [
            {"name": name, "input_kind": kind, "unit": "units"}
            for kind, names in (
                ("numeric", [*numeric, *numeric_inputs]),
                ("typed_category", [name for name in categorical if name not in numeric_inputs]),
            )
            for name in names
        ],
        "loss_basis": {
            "currency": "EUR",
            "observation_period": None,
            "claim_valuation_basis": None,
            "adjustments": [],
        },
        "prediction_unit": "claim currency per exposure year",
        "base_rate": base,
        "numeric_terms": [
            {"feature": name, "log_coefficient": coefficient}
            for name, coefficient in numeric.items()
        ],
        "categorical_terms": [
            {
                "feature": name,
                "reference": azoic.tariff._label_json(levels[0][0]),
                "levels": [
                    {"level": azoic.tariff._label_json(level), "factor": factor}
                    for level, factor in levels
                ],
            }
            for name, levels in categorical.items()
        ],
        "transformations": list(transformations),
    }


def test_compare_versions_reports_typed_terms_and_predictor_kind_changes(tmp_path):
    low = {"type": "str", "value": "low"}
    bins = {"edges": [], "closure": "left", "labels": [low], "missing": low}
    before_doc = _tariff_document(
        100.0,
        {"x": 0.25, "wide": -1e308, "switch": 0.5, "removed": 0.0},
        {
            "segment": [("2", 2.0), (2.0, 1.5), (True, 1.0), (2, 1.25), (2**53, 1.25)],
            "morph": [("low", 1.0)],
        },
        transformations=[{"step": "bin", "type": "bins", "features": {"morph": bins}}],
        numeric_inputs=["morph"],
    )
    after_doc = _tariff_document(
        120.0,
        {"wide": 1e308, "x": 0.75, "added": 0.0},
        {
            "switch": [("known", 1.0)],
            "morph": [("low", 1.0)],
            "segment": [(2**53 + 1, 1.75), (2, 1.25), (True, 1.0), (2.0, 2.0), (2**53, 1.25)],
        },
    )
    after_doc["loss_basis"]["adjustments"] = ["2027 price level"]
    before = _saved_plan(
        tmp_path / "before.json",
        before_doc,
        {"x": 0.0, "wide": 0.0, "switch": 0.0, "removed": 0.0, "segment": True, "morph": 0.0},
        100.0,
    )
    after = _saved_plan(
        tmp_path / "after.json",
        after_doc,
        {"x": 0.0, "wide": 0.0, "added": 0.0, "switch": "known", "segment": True, "morph": "low"},
        120.0,
        version="1.11",
    )
    comparison = before.compare_versions(after)
    assert comparison["base_rate"] == {
        "before": 100.0,
        "after": 120.0,
        "ratio": 1.2,
        "status": "changed",
    }
    assert comparison["references"] == [
        {"feature": "morph", "before": low, "after": low, "changed": False},
        {
            "feature": "segment",
            "before": {"type": "str", "value": "2"},
            "after": {"type": "int", "value": str(2**53 + 1)},
            "changed": True,
        },
        {
            "feature": "switch",
            "before": None,
            "after": {"type": "str", "value": "known"},
            "changed": True,
        },
    ]
    assert comparison["loss_basis_changed"] is True
    assert comparison["before"]["loss_basis"] == before_doc["loss_basis"]
    assert comparison["after"]["loss_basis"] == after_doc["loss_basis"]
    assert comparison["routing"] == [
        {
            "feature": "morph",
            "before": [{"step": "bin", "type": "bins", "mapping": bins}],
            "after": [],
            "changed": True,
        }
    ]
    terms = comparison["terms"]
    assert [row["feature"] for row in terms] == [
        "added",
        "morph",
        "morph",
        "removed",
        *["segment"] * 6,
        "switch",
        "switch",
        "wide",
        "x",
    ]
    assert [
        (row["kind"], row["input_kind"], row["status"])
        for row in terms
        if row["feature"] == "morph"
    ] == [("categorical", "numeric", "removed"), ("categorical", "typed_category", "added")]
    assert [
        (row["kind"], row["input_kind"], row["status"])
        for row in terms
        if row["feature"] == "switch"
    ] == [("categorical", "typed_category", "added"), ("numeric", "numeric", "removed")]
    assert [
        (row["level"]["type"], row["level"]["value"])
        for row in terms
        if row["feature"] == "segment"
    ] == [
        ("bool", True),
        ("float", 2.0),
        ("int", "2"),
        ("int", str(2**53)),
        ("int", str(2**53 + 1)),
        ("str", "2"),
    ]
    assert [(row["status"], row["before"], row["after"], row["ratio"]) for row in terms] == [
        ("added", None, 0.0, None),
        ("removed", 1.0, None, None),
        ("added", None, 1.0, None),
        ("removed", 0.0, None, None),
        ("unchanged", 1.0, 1.0, 1.0),
        ("changed", 1.5, 2.0, 2.0 / 1.5),
        ("unchanged", 1.25, 1.25, 1.0),
        ("unchanged", 1.25, 1.25, 1.0),
        ("added", None, 1.75, None),
        ("removed", 2.0, None, None),
        ("added", None, 1.0, None),
        ("removed", 0.5, None, None),
        ("changed", -1e308, 1e308, None),
        ("changed", 0.25, 0.75, math.exp(0.5)),
    ]
    assert json.dumps(comparison, sort_keys=False, allow_nan=False) == json.dumps(
        before.compare_versions(after), sort_keys=False, allow_nan=False
    )
    assert after.compare_versions(before)["base_rate"]["ratio"] == 100.0 / 120.0


def test_compare_versions_reports_null_when_a_positive_ratio_underflows(tmp_path):
    quote = {"x": 0.0, "grade": "usual"}
    before = _saved_plan(
        tmp_path / "before.json",
        _tariff_document(1e300, {"x": 400.0}, {"grade": [("usual", 1.0), ("rare", 1e300)]}),
        quote,
        1e300,
    )
    after = _saved_plan(
        tmp_path / "after.json",
        _tariff_document(1e-300, {"x": -400.0}, {"grade": [("usual", 1.0), ("rare", 1e-300)]}),
        quote,
        1e-300,
        version="1.11",
    )
    for comparison in (before.compare_versions(after), after.compare_versions(before)):
        assert comparison["base_rate"]["ratio"] is None
        assert [(row["status"], row["ratio"]) for row in comparison["terms"]] == [
            ("changed", None),
            ("unchanged", 1.0),
            ("changed", None),
        ]
        json.dumps(comparison, allow_nan=False)


def test_compare_versions_accepts_equivalent_formats_and_metadata_only_revisions(
    exported, tmp_path
):
    original = TariffPlan.from_export(exported, **BUSINESS)
    before = TariffPlan.load(original.save(tmp_path / "before.json"))
    yaml_plan = TariffPlan.load(original.save(tmp_path / "before.yaml"))
    identical = before.compare_versions(yaml_plan)
    assert identical == before.compare_versions(before)
    assert identical["before"] == identical["after"]
    revised_labels = {
        "name": "Private motor renewal",
        "version": "1.11",
        "effective_date": "2027-02-01",
        "line_of_business": "private motor",
    }
    revised = TariffPlan.from_export(exported, **revised_labels)
    comparison = before.compare_versions(revised)
    for label, plan, metadata in (("before", before, BUSINESS), ("after", revised, revised_labels)):
        assert comparison[label] == {
            "plan_id": plan.plan_id,
            "tariff_id": before.tariff_id,
            **metadata,
            "prediction_unit": "claim currency per exposure year",
            "loss_basis": before.to_dict()["tariff"]["loss_basis"],
        }
    assert comparison["before"]["plan_id"] != comparison["after"]["plan_id"]
    assert comparison["loss_basis_changed"] is False
    assert comparison["base_rate"]["status"] == "unchanged"
    assert all(row["status"] == "unchanged" for row in comparison["terms"])
    assert all(not row["changed"] for row in comparison["routing"])
    for key in ("loss_basis_changed", "base_rate", "terms", "routing"):
        assert comparison[key] == identical[key]


def test_compare_versions_compares_ordered_rules_and_typed_group_mappings(tmp_path):
    integer = {"type": "int", "value": "2"}
    floating = {"type": "float", "value": 2.0}
    first = {
        "groups": [{"level": integer, "group": floating}, {"level": floating, "group": integer}],
        "missing": integer,
        "unseen": floating,
    }
    second = {
        "groups": [{"level": integer, "group": integer}],
        "missing": floating,
        "unseen": integer,
    }
    document = _tariff_document(
        100.0,
        {},
        {"grade": [(2, 1.0), (2.0, 1.0)]},
        transformations=[
            {"step": "first group", "type": "groups", "features": {"grade": first}},
            {"step": "second group", "type": "groups", "features": {"grade": second}},
        ],
    )
    quote = {"grade": 2}
    original = _saved_plan(tmp_path / "original.json", document, quote, 100.0)
    renamed_doc = deepcopy(document)
    step = renamed_doc["transformations"][0]
    step["step"] = "renamed first group"
    step["features"]["grade"]["groups"].reverse()
    renamed = _saved_plan(tmp_path / "renamed.json", renamed_doc, quote, 100.0)
    (route,) = original.compare_versions(renamed)["routing"]
    assert original.tariff_id != renamed.tariff_id
    assert route["changed"] is False
    assert [rule["step"] for rule in route["before"]] == ["first group", "second group"]
    assert [rule["step"] for rule in route["after"]] == ["renamed first group", "second group"]
    assert route["before"][0]["mapping"] == route["after"][0]["mapping"]

    swapped = deepcopy(document)
    swapped["transformations"].reverse()
    reordered = _saved_plan(tmp_path / "reordered.json", swapped, quote, 100.0)
    (route,) = original.compare_versions(reordered)["routing"]
    assert route["changed"] is True
    assert [rule["step"] for rule in route["after"]] == ["second group", "first group"]

    for field, update in (
        ("missing", floating),
        ("unseen", integer),
        ("groups", [{"level": integer, "group": integer}, {"level": floating, "group": integer}]),
    ):
        changed_doc = deepcopy(document)
        changed_doc["transformations"][0]["features"]["grade"][field] = update
        changed = _saved_plan(tmp_path / f"{field}.json", changed_doc, quote, 100.0)
        assert original.compare_versions(changed)["routing"][0]["changed"] is True


def test_operations_compare_versions_example(tmp_path, monkeypatch, capsys):
    low, high = ({"type": "str", "value": label} for label in ("low", "high"))
    quote = {"driver_age": 30.0}
    bins = {"edges": [30.0], "closure": "left", "labels": [low, high], "missing": low}
    document = _tariff_document(
        100.0,
        {},
        {"driver_age": [("low", 1.0), ("high", 1.5)]},
        transformations=[{"step": "age bands", "type": "bins", "features": {"driver_age": bins}}],
        numeric_inputs=["driver_age"],
    )
    before = _saved_plan(
        tmp_path / "private-motor-2027.1.json", document, quote, 150.0, version="2027.1"
    )
    after_doc = deepcopy(document)
    after_doc["transformations"][0]["features"]["driver_age"]["closure"] = "right"
    after = _saved_plan(
        tmp_path / "private-motor-2027.2.json", after_doc, quote, 100.0, version="2027.2"
    )
    guide = (Path(__file__).parents[1] / "docs" / "guide" / "operations.md").read_text()
    section = guide.split("### Compare two saved tariff versions", 1)[1]
    snippet = re.search(r"```python\n(.*?)\n```", section, flags=re.DOTALL).group(1)
    monkeypatch.chdir(tmp_path)
    namespace = {}
    exec(snippet, namespace)

    comparison = namespace["comparison"]
    assert comparison == before.compare_versions(after)
    assert comparison["base_rate"]["status"] == "unchanged"
    assert all(term["status"] == "unchanged" for term in comparison["terms"])
    (route,) = comparison["routing"]
    assert route["changed"] is True
    assert route["before"][0]["mapping"]["closure"] == "left"
    assert route["after"][0]["mapping"]["closure"] == "right"
    row = namespace["per_quote"].iloc[0]
    np.testing.assert_allclose(
        [row.before_period_cost, row.after_period_cost, row.ratio], [75, 50, 2 / 3], rtol=1e-12
    )
    assert row.change_band == pd.Interval(-50.0, -20.0)
    overall = namespace["summary"].iloc[0]
    assert overall.priced_by_both == 1
    assert overall.premium_change == pytest.approx(-1 / 3, rel=1e-12, abs=0)
    assert '"changed": true' in capsys.readouterr().out


def test_compare_premiums_reports_a_rebase_with_inexact_factors_as_unchanged(tmp_path):
    before = _saved_plan(
        tmp_path / "before.json",
        _tariff_document(100.0, {}, {"grade": [("a", 1.0), ("b", 3.0)]}),
        {"grade": "a"},
        100.0,
    )
    after = _saved_plan(
        tmp_path / "after.json",
        _tariff_document(300.0, {}, {"grade": [("b", 1.0), ("a", 1 / 3)]}),
        {"grade": "b"},
        300.0,
        version="2",
    )
    quotes = pd.DataFrame({"grade": ["a", "b"], "years": [1.0, 0.5]})
    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    np.testing.assert_allclose(per_quote.ratio, 1, rtol=1e-12, atol=0)
    assert per_quote.change_band.tolist() == ["unchanged", "unchanged"]
    assert summary.premium_change.iloc[0] == pytest.approx(0, rel=0, abs=1e-12)


def test_compare_premiums_reports_rejected_exposure_and_float_totals_for_no_quotes(tmp_path):
    document = _tariff_document(100.0, {}, {"zone": [("north", 1.0)]})
    before = _saved_plan(tmp_path / "before.json", document, {"zone": "north"}, 100.0)
    after = _saved_plan(
        tmp_path / "after.json", deepcopy(document), {"zone": "north"}, 100.0, version="2"
    )
    quotes = pd.DataFrame(
        {"zone": ["north"] * 3, "years": pd.array([1.0, None, -1.0], dtype="Float64")}
    )
    per_quote, summary = before.compare_premiums(after, quotes, exposure_col="years")
    assert per_quote.before_outcome.tolist() == ["rate", "reject", "reject"]
    assert per_quote.before_reason.tolist() == per_quote.after_reason.tolist()
    assert per_quote.before_reason.iloc[2] == "exposure column 'years' must be nonnegative"
    assert summary.loc[0, ["priced_by_both", "rejected_by_both"]].tolist() == [1, 2]
    assert summary.exposure_years.iloc[0] == 1.0

    per_quote, summary = before.compare_premiums(after, quotes.iloc[:0], exposure_col="years")
    assert per_quote.empty
    costs = ["exposure_years", "before_period_cost", "after_period_cost", "premium_change"]
    assert summary[costs].dtypes.tolist() == [np.dtype(float)] * 4
    assert summary.loc[0, costs[:3]].tolist() == [0.0, 0.0, 0.0]
    assert np.isnan(summary.premium_change.iloc[0])


def test_standalone_tariff_reads_json_regardless_of_filename(exported, tmp_path):
    quotes = _quotes()
    expected = load_tariff_json(exported).score(quotes, exposure_col="years")
    for filename in ("tariff", "tariff.yaml"):
        path = shutil.copyfile(exported, tmp_path / filename)
        scores = load_tariff_json(path).score(quotes, exposure_col="years")
        pd.testing.assert_frame_equal(scores, expected, check_exact=True)

    text = exported.read_text(encoding="utf-8")
    duplicate = text.replace('"format":', '"format": "azoic.tariff.1", "format":', 1)
    with pytest.raises(ValueError, match="duplicate key 'format'"):
        load_tariff_json(_write(tmp_path / "tariff", duplicate))


def test_plan_schema_accepts_saved_plan_and_node_reads_the_embedded_tariff(exported, tmp_path):
    plan = TariffPlan.from_export(exported, **BUSINESS)
    shutil.rmtree(exported.parent)
    document = json.loads(plan.save(tmp_path / "plan.json").read_text())
    validator = pytest.importorskip("jsonschema").Draft202012Validator
    schema = TariffPlan.json_schema()
    validator.check_schema(schema)
    validator(schema).validate(document)
    assert not validator(schema).is_valid({**document, "unexpected": True})
    bundle = tmp_path / "embedded"
    bundle.mkdir()
    for name in ("tariff", "agreement"):
        (bundle / f"{name}.json").write_text(json.dumps(document[name]))
    _check_node_tariff(bundle)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", " ", "name"),
        ("version", "", "version"),
        ("line_of_business", "\t", "line_of_business"),
        ("effective_date", "2027-02-30", "effective_date"),
        ("effective_date", "2027-2-3", "effective_date"),
        ("effective_date", "20270101", "effective_date"),
    ],
)
def test_plan_requires_business_labels_and_a_calendar_date(exported, field, value, message):
    with pytest.raises(ValueError, match=message):
        TariffPlan.from_export(exported, **{**BUSINESS, field: value})


def test_plan_rejects_ambiguous_or_extended_files(exported, tmp_path):
    plan = TariffPlan.from_export(exported, **BUSINESS)
    text = plan.save(tmp_path / "plan.json").read_text()
    yaml_text = plan.save(tmp_path / "plan.yaml").read_text()
    document = json.loads(text)
    cases = [
        (
            ".json",
            text.replace('"name":', '"name": "other",\n  "name":', 1),
            "duplicate key 'name'",
        ),
        (
            ".json",
            text.replace('"base_rate": ', '"base_rate": NaN, "x": ', 1),
            "nonfinite number NaN",
        ),
        (
            ".json",
            json.dumps({**document, "tariff": {**document["tariff"], "base_rate": 1}}).replace(
                '"base_rate": 1', '"base_rate": 1e400'
            ),
            "only finite JSON data",
        ),
        (".json", json.dumps({**document, "unexpected": True}), "Extra inputs"),
        (
            ".json",
            json.dumps({**document, "format": "azoic.tariff-plan.2"}),
            "'azoic.tariff-plan.1'",
        ),
        (".txt", text, "unsupported file format '.txt'"),
        (".yaml", yaml_text.replace("name:", "name: other\nname:", 1), "duplicate key 'name'"),
        (".yaml", yaml_text.replace("version: '1.10'", "version: 1.10"), "valid string"),
        (".yaml", yaml_text.replace("name: ", "name: !!str ", 1), "YAML tag"),
        (".yaml", "a: &x 1\nb: *x\n", "YAML aliases"),
        (".yaml", "1: a\n", "keys must be text"),
    ]
    for number, (suffix, content, message) in enumerate(cases):
        with pytest.raises(ValueError, match=message):
            TariffPlan.load(_write(tmp_path / f"case-{number}{suffix}", content))


def test_plan_yaml_reads_scalars_by_json_rules(exported, tmp_path):
    plan = TariffPlan.from_export(exported, **{**BUSINESS, "line_of_business": "no"})
    text = plan.save(tmp_path / "plan.yml").read_text()
    assert "line_of_business: no\n" in text
    assert "effective_date: 2027-01-01\n" in text
    reopened = TariffPlan.load(tmp_path / "plan.yml")
    assert (reopened.line_of_business, reopened.effective_date) == ("no", "2027-01-01")
    assert reopened.plan_id == plan.plan_id


def test_plan_detects_modified_payloads_and_mismatched_agreements(exported, tmp_path):
    plan = TariffPlan.from_export(exported, **BUSINESS)
    document = plan.to_dict()
    factor = document["tariff"]["categorical_terms"][0]["levels"][0]
    factor["factor"] *= 1.5
    with pytest.raises(ValueError, match="tariff_id does not match"):
        TariffPlan.load(_write(tmp_path / "factor.json", json.dumps(document)))

    renamed = {**plan.to_dict(), "version": "1.11"}
    with pytest.raises(ValueError, match="plan_id does not match"):
        TariffPlan.load(_write(tmp_path / "version.json", json.dumps(renamed)))

    agreement_path = exported.with_name("agreement.json")
    agreement = json.loads(agreement_path.read_text())
    accepted = next(case for case in agreement["cases"] if case["outcome"] == "rate")
    accepted["expected_rate"] *= 2
    agreement_path.write_text(json.dumps(agreement))
    with pytest.raises(ValueError, match="annual rate disagrees"):
        TariffPlan.from_export(exported, **BUSINESS)
    agreement["tariff_id"] = "b" * 64
    agreement_path.write_text(json.dumps(agreement))
    with pytest.raises(ValueError, match="different tariff IDs"):
        TariffPlan.from_export(exported, **BUSINESS)

    tariff = json.loads(exported.read_text())
    tariff["base_rate"] *= 2
    exported.write_text(json.dumps(tariff))
    with pytest.raises(ValueError, match="tariff_id does not match"):
        load_tariff_json(exported)


def test_plan_save_never_replaces_an_existing_file(exported, tmp_path, monkeypatch):
    plan = TariffPlan.from_export(exported, **BUSINESS)
    existing = _write(tmp_path / "plan.json", "earlier version\n")
    with pytest.raises(FileExistsError):
        plan.save(existing)
    assert existing.read_text() == "earlier version\n"

    raced = tmp_path / "raced.yaml"
    link = os.link

    def arrive_first(source, target):
        _write(Path(target), "concurrent version\n")
        link(source, target)

    monkeypatch.setattr(azoic.tariff.os, "link", arrive_first)
    with pytest.raises(FileExistsError):
        plan.save(raced)
    assert raced.read_text() == "concurrent version\n"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["plan.json", "raced.yaml", "typed"]
