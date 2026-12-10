"""Tests for azoic.tariff: multiplicative-tariff export for a fitted RiskGLM.

M6 acceptance: the tariff's recalibrated base reproduces the portfolio total
observed claim amount exactly, and the structural (non-recalibrated) tariff's
``apply_tariff`` reproduces ``RiskGLM.predict`` up to float round-off.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from stat import S_IMODE

import numpy as np
import pandas as pd
import pytest

from azoic.metrics import mean_tweedie_deviance
from azoic.models import RiskGBM, RiskGLM
from azoic.tariff import (
    _document_id,
    apply_tariff,
    distill_gbm,
    export_tariff,
    export_tariff_json,
    extract_tariff,
    load_tariff_json,
    recalibrate_for_total,
    revise_tariff,
)
from tests.conftest import make_synthetic_portfolio


def _check_node_tariff(directory):
    node = shutil.which("node")
    if node is not None:
        subprocess.run(
            [node, str(Path(__file__).with_name("verify_tariff.mjs").resolve()), str(directory)],
            cwd=directory,
            check=True,
        )


def _assert_traced_scores(scorer, quotes):
    actual, traces = scorer.score_with_trace(quotes, exposure_col="years")
    pd.testing.assert_frame_equal(
        actual, scorer.score(quotes, exposure_col="years"), rtol=0, atol=0
    )
    assert len(traces) == len(quotes)
    for row, trace in enumerate(traces):
        assert trace["row"] == row
        assert trace["predicted_rate"] == actual.predicted_rate.iloc[row]
        assert trace["predicted_period_cost"] == actual.predicted_period_cost.iloc[row]
        assert trace["exposure_years"] == quotes.years.iloc[row]
        json.dumps(trace, allow_nan=False)
    return traces


def test_typed_tariff_preserves_raw_probe_types_and_order(tmp_path, monkeypatch):
    from itertools import product

    from sklearn.pipeline import Pipeline

    from azoic.preprocessing import AutoBinner, AutoGrouper

    large_int = 2**53
    labels = [True, 2, "2", large_int, large_int + 1]
    routes = [2, "int", "2", "large-a", "large-b"]
    training = pd.DataFrame(
        product(labels, [29.0, 30.0, 31.0], [24.0, 25.0, 26.0], [1e9, 2e9]),
        columns=["zone", "age_left", "age_right", "insured_cents"],
    )
    targets = (
        training.zone.map(dict(zip(labels, [1.0, 2.0, 3.0, 4.0, 5.0], strict=True)))
        * np.where(training.age_left < 30, 55.0, 70.0)
        * np.where(training.age_right <= 25, 1.0, 1.2)
        * np.exp(training.insured_cents * 1e-10)
    )
    fitted = Pipeline(
        [
            (
                "bins",
                AutoBinner(
                    cols=["age_left", "age_right"],
                    fixed={
                        "age_left": {"edges": [30.0], "closure": "left", "missing": 0},
                        "age_right": {"edges": [25.0], "closure": "right", "missing": 1},
                    },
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
                                for label, route in zip(labels, routes, strict=True)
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
    raw = pd.DataFrame({"zone": pd.Series([*labels, 2.0, None], dtype=object)})
    raw = raw.assign(age_left=29.0, age_right=25.0, insured_cents=1e10)
    path = export_tariff_json(
        fitted,
        tmp_path / "typed",
        cases=raw,
        feature_units={
            "zone": "category",
            "age_left": "years",
            "age_right": "years",
            "insured_cents": "cents",
        },
    )
    tariff = json.loads(path.read_text())
    bundle = json.loads((path.parent / "agreement.json").read_text())
    assert tariff["format"] == bundle["format"] == "azoic.tariff.1"
    assert tariff["tariff_id"] == bundle["tariff_id"]
    assert [step["step"] for step in tariff["transformations"]] == ["bins", "groups"]
    numeric_index = fitted[-1].backend_.term_names_.index("insured_cents")
    assert tariff["numeric_terms"] == [
        {"feature": "insured_cents", "log_coefficient": fitted[-1].coef_[numeric_index]}
    ]
    mappings = tariff["transformations"][0]["features"]
    assert (mappings["age_left"]["closure"], mappings["age_right"]["closure"]) == ("left", "right")
    group = tariff["transformations"][1]["features"]["zone"]
    assert group["missing"] == {"type": "int", "value": "2"}
    assert group["unseen"] == {"type": "str", "value": "2"}
    expected_labels = [
        {"type": "bool", "value": True},
        {"type": "int", "value": "2"},
        {"type": "str", "value": "2"},
        {"type": "int", "value": str(large_int)},
        {"type": "int", "value": str(large_int + 1)},
    ]
    assert [entry["level"] for entry in group["groups"]] == expected_labels
    assert [case["input"]["zone"] for case in bundle["cases"][: len(raw)]] == [
        *expected_labels,
        {"type": "float", "value": 2.0},
        None,
    ]
    assert bundle["cases"][3]["expected_rate"] != bundle["cases"][4]["expected_rate"]
    assert bundle["cases"][1]["expected_rate"] != bundle["cases"][5]["expected_rate"]
    assert bundle["cases"][2]["expected_rate"] == bundle["cases"][5]["expected_rate"]
    _check_node_tariff(path.parent)

    scorer = load_tariff_json(path)
    accepted = []
    for case in bundle["cases"]:
        values = {
            key: (
                int(value["value"])
                if value["type"] == "int"
                else float(value["value"])
                if value["type"] == "nonfinite"
                else value["value"]
            )
            if value is not None
            else None
            for key, value in case["input"].items()
        }
        frame = pd.DataFrame([values], dtype=object)
        frame[list(raw.columns[1:])] = frame[list(raw.columns[1:])].astype(float)
        if case["outcome"] == "reject":
            assert case["case"] in {
                "age_left-nonfinite",
                "age_right-nonfinite",
                "insured_cents-missing",
                "insured_cents-nonfinite",
            }
            rejected = frame.assign(years=case["exposure_years"])
            with pytest.raises(ValueError, match=r"quote row 0 .*must be a finite number") as error:
                scorer.score(rejected, exposure_col="years")
            with pytest.raises(ValueError) as traced_error:
                scorer.score_with_trace(rejected, exposure_col="years")
            assert str(traced_error.value) == str(error.value)
        else:
            rate = fitted.predict(frame)[0]
            assert case["expected_rate"] == pytest.approx(rate, rel=1e-12, abs=0)
            assert case["expected_period_cost"] == case["expected_rate"] * 0.5
            accepted.append((frame, rate))
    frames, rates = zip(*accepted, strict=True)
    np.testing.assert_allclose(fitted.predict(pd.concat(frames)), rates, rtol=1e-12, atol=0)
    quotes = pd.concat(frames).assign(years=np.linspace(0, 1, len(frames)))
    scores = scorer.score(quotes, exposure_col="years")
    pd.testing.assert_index_equal(scores.index, quotes.index)
    np.testing.assert_allclose(scores.predicted_rate, rates, rtol=1e-12, atol=0)
    np.testing.assert_allclose(
        scores.predicted_period_cost, np.asarray(rates) * quotes.years, rtol=1e-12, atol=0
    )
    traces = _assert_traced_scores(scorer, quotes)
    assert all(trace["tariff_id"] == tariff["tariff_id"] for trace in traces)
    assert traces[0]["base_rate"] == tariff["base_rate"]
    assert "plan_id" not in traces[0] and "version" not in traces[0] and "index" not in traces[0]
    typed_inputs = [trace["routing"][2]["input"] for trace in traces[: len(raw)]]
    assert typed_inputs == [*expected_labels, {"type": "float", "value": 2.0}, None]
    assert [trace["routing"][2]["route"] for trace in traces[: len(raw)]] == [
        *["group"] * 5,
        "unseen",
        "missing",
    ]
    terms = traces[0]["terms"]
    assert [(term["kind"], term["feature"]) for term in terms] == [
        ("numeric", "insured_cents"),
        *(("categorical", term["feature"]) for term in tariff["categorical_terms"]),
    ]
    expected_contribution = fitted[-1].coef_[numeric_index] * 1e10
    assert terms[0]["input"] == {"type": "float", "value": 1e10}
    assert terms[0]["log_coefficient"] == fitted[-1].coef_[numeric_index]
    assert terms[0]["contribution"] == expected_contribution
    assert terms[0]["factor"] == pytest.approx(np.exp(expected_contribution), rel=1e-12, abs=0)
    running_rate = tariff["base_rate"] * np.exp(expected_contribution)
    assert terms[0]["running_rate"] == pytest.approx(running_rate, rel=1e-12, abs=0)
    for term, stored in zip(terms[1:], tariff["categorical_terms"], strict=True):
        factor = next(row["factor"] for row in stored["levels"] if row["level"] == term["level"])
        assert term["factor"] == factor
        running_rate *= factor
        assert term["running_rate"] == pytest.approx(running_rate, rel=1e-12, abs=0)
    assert terms[-1]["running_rate"] == traces[0]["predicted_rate"]

    unseen = raw.iloc[[0, 0, 0]].copy()
    unseen["zone"] = np.array([np.inf, -np.inf, 10**5000], dtype=object)
    unseen_traces = _assert_traced_scores(scorer, unseen.assign(years=0.5))
    decisions = [trace["routing"][2] for trace in unseen_traces]
    assert all(decision["route"] == "unseen" for decision in decisions)
    assert [decision["input"] for decision in decisions] == [
        {"type": "nonfinite", "value": "inf"},
        {"type": "nonfinite", "value": "-inf"},
        {"type": "int", "value": "1" + "0" * 5000},
    ]

    before = {item.name: item.read_bytes() for item in path.parent.iterdir()}
    write = Path.write_text

    for damage, message in (
        ("agreement", "validation errors"),
        ("coefficient", "tariff_id does not match the document content"),
        ("route", "tariff_id does not match the document content"),
    ):

        def damage_staged_file(file, content, *args, damage=damage, **kwargs):
            if damage == "agreement" and file.name == "agreement.json":
                content = '{"format": "azoic.tariff.1", "cases": []}'
            elif damage != "agreement" and file.name == "tariff.json":
                document = json.loads(content)
                if damage == "coefficient":
                    document["numeric_terms"][0]["log_coefficient"] *= 2
                else:
                    mapping = document["transformations"][1]["features"]["zone"]
                    mapping["missing"] = mapping["unseen"]
                content = json.dumps(document)
            return write(file, content, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, "write_text", damage_staged_file)
            with pytest.raises(ValueError, match=message):
                export_tariff_json(
                    fitted,
                    tmp_path / "failed",
                    cases=raw,
                    feature_units={
                        feature["name"]: feature["unit"] for feature in tariff["features"]
                    },
                )
        assert list(tmp_path.iterdir()) == [path.parent]
        assert {item.name: item.read_bytes() for item in path.parent.iterdir()} == before

    integer_cases = raw.iloc[[1, 3, 4, 6]].copy()
    integer_cases["zone"] = pd.Categorical(integer_cases["zone"].tolist())
    assert integer_cases["zone"].cat.categories.dtype == np.dtype("int64")
    expected_rates = fitted.predict(integer_cases)
    assert len(set(expected_rates)) == len(integer_cases)
    integer_scores = scorer.score(integer_cases.assign(years=0.5), exposure_col="years")
    np.testing.assert_allclose(integer_scores.predicted_rate, expected_rates, rtol=1e-12, atol=0)
    integer_tariff = export_tariff_json(
        fitted,
        tmp_path / "integer-categories",
        cases=integer_cases,
        feature_units={feature["name"]: feature["unit"] for feature in tariff["features"]},
    )
    integer_agreement = json.loads((integer_tariff.parent / "agreement.json").read_text())
    assert [case["input"]["zone"] for case in integer_agreement["cases"][: len(integer_cases)]] == [
        expected_labels[1],
        expected_labels[3],
        expected_labels[4],
        None,
    ]


@pytest.mark.parametrize("scale", [0.0, 2.0])
def test_typed_tariff_exports_integral_floats_and_frozen_revision(tmp_path, monkeypatch, scale):
    training = pd.DataFrame({"grade": pd.Categorical([2.0, 4.0] * 8)})
    observed = np.tile([123.0, 317.0], len(training) // 2)
    fitted = RiskGLM(family="poisson", link="log").fit(training, observed)
    revised = revise_tariff(
        fitted,
        [{"feature": "grade", "level": 4.0, "factor": 4.0, "reason": "Approved"}],
        X=training.assign(years=0.5),
        y=observed * scale,
        exposure_col="years",
    )

    def reject(*args, **kwargs):
        pytest.fail("tariff export unexpectedly fit or recalibrated")

    monkeypatch.setattr(RiskGLM, "fit", reject)
    monkeypatch.setattr("azoic.tariff.recalibrate_for_total", reject)
    with pytest.raises(ValueError, match="integer-valued float category label"):
        export_tariff(revised, tmp_path / "rejected.xlsx", recalibrate=False)

    path = export_tariff_json(
        revised, tmp_path / "typed", cases=training.iloc[:2], feature_units={"grade": "category"}
    )
    tariff = json.loads(path.read_text())
    cases = json.loads((path.parent / "agreement.json").read_text())["cases"]
    assert tariff["base_rate"] == revised.tariff["base_rate"]
    assert tariff["categorical_terms"][0]["levels"][1] == {
        "level": {"type": "float", "value": 4.0},
        "factor": 4.0,
    }
    rates = [case["expected_rate"] for case in cases[:2]]
    np.testing.assert_allclose(rates, revised.predict(training.iloc[:2]), rtol=1e-12, atol=0)
    assert sum(rates) * 0.5 * (len(training) // 2) == pytest.approx(sum(observed) * scale)
    assert {case["case"] for case in cases if case["outcome"] == "reject"} == {
        "grade-missing",
        "grade-unseen",
    }
    _check_node_tariff(path.parent)
    scorer = load_tariff_json(path)
    scores = scorer.score(training.assign(years=0.5), exposure_col="years")
    np.testing.assert_allclose(scores.predicted_rate, revised.predict(training), rtol=1e-12, atol=0)
    assert scores.predicted_period_cost.sum() == pytest.approx(sum(observed) * scale)
    with pytest.raises(ValueError, match=r"row 0 .*'grade' has no factor for 2 \(int\)"):
        scorer.score(pd.DataFrame({"grade": [2], "years": [0.5]}), exposure_col="years")
    with pytest.raises(ValueError, match=r"row 0 .*'grade' has no factor for None"):
        scorer.score(pd.DataFrame({"grade": [None], "years": [0.5]}), exposure_col="years")


@pytest.mark.parametrize("base_rate", [0, 100])
def test_typed_tariff_hashes_validated_revision_values(tmp_path, base_rate):
    training = pd.DataFrame({"grade": pd.Categorical(["a", "b"] * 8)})
    fitted = RiskGLM(link="log", family="poisson").fit(training, np.tile([10.0, 30.0], 8))
    revised = revise_tariff(fitted, [], recalibrate=False)
    revised.tariff["base_rate"] = base_rate
    cases = training.iloc[:2]
    units = {"grade": "category"}

    path = export_tariff_json(revised, tmp_path / "integer", cases=cases, feature_units=units)
    scorer = load_tariff_json(path)
    scores = scorer.score(cases.assign(years=0.5), exposure_col="years")
    np.testing.assert_allclose(scores.predicted_rate, revised.predict(cases), rtol=1e-12, atol=0)

    revised.tariff["base_rate"] = float(base_rate)
    normalized = export_tariff_json(revised, tmp_path / "float", cases=cases, feature_units=units)
    assert path.read_text(encoding="utf-8") == normalized.read_text(encoding="utf-8")


@pytest.mark.parametrize("drop_audit", [False, True])
def test_typed_tariff_verifies_ordered_pipeline_with_numeric_text_destinations(
    tmp_path, drop_audit
):
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer

    from azoic.preprocessing import AutoBinner, AutoGrouper
    from azoic.workflow import _drop_columns

    training = pd.DataFrame({"grade": ["a", "b"] * 16, "years": 0.5})
    steps = [
        (
            "group",
            AutoGrouper(
                cols=["grade"],
                exposure_col="years",
                fixed={
                    "grade": {
                        "groups": [
                            {"level": "a", "group": "١_٠٠٠"},
                            {"level": "b", "group": "2e3"},
                        ],
                        "missing": "١_٠٠٠",
                        "unseen": "2e3",
                    },
                },
            ),
        ),
        (
            "bin",
            AutoBinner(
                cols=["grade"],
                exposure_col="years",
                fixed={"grade": {"edges": [1500.0], "closure": "left", "missing": 0}},
            ),
        ),
    ]
    if drop_audit:
        training.insert(0, "audit", "internal-metadata")
        steps.append(("drop", FunctionTransformer(_drop_columns, kw_args={"columns": ["audit"]})))
    steps.append(("glm", RiskGLM(link="log", family="poisson", exposure_col="years")))
    fitted = Pipeline(steps).fit(training, np.tile([100.0, 330.0], len(training) // 2))
    full_quotes = training.iloc[:4].assign(grade=["a", "b", None, "unknown"])
    quotes = full_quotes[["grade"]]
    path = export_tariff_json(
        fitted, tmp_path / "typed", cases=quotes, feature_units={"grade": "category"}
    )
    document = json.loads(path.read_text())
    agreement = json.loads((path.parent / "agreement.json").read_text())
    assert [feature["name"] for feature in document["features"]] == ["grade"]
    assert all(case["input"].keys() == {"grade"} for case in agreement["cases"])
    scorer = load_tariff_json(path)
    quotes = quotes.assign(years=0.5)
    scores = scorer.score(quotes, exposure_col="years")
    expected = fitted.predict(full_quotes)
    assert expected[0] != expected[1]
    np.testing.assert_allclose(scores.predicted_rate, expected, rtol=1e-12, atol=0)
    traces = _assert_traced_scores(scorer, quotes)
    for trace, route, raw_input, intermediate, bin_number in zip(
        traces,
        ["group", "group", "missing", "unseen"],
        ["a", "b", None, "unknown"],
        ["١_٠٠٠", "2e3", "١_٠٠٠", "2e3"],
        [0, 1, 0, 1],
        strict=True,
    ):
        destination = {"type": "str", "value": intermediate}
        assert trace["routing"] == [
            {
                "step": "group",
                "feature": "grade",
                "input": None if raw_input is None else {"type": "str", "value": raw_input},
                "bin_number": None,
                "destination": destination,
                "route": route,
            },
            {
                "step": "bin",
                "feature": "grade",
                "input": destination,
                "bin_number": bin_number,
                "destination": document["transformations"][1]["features"]["grade"]["labels"][
                    bin_number
                ],
                "route": "edge",
            },
        ]
        assert trace["terms"][0]["level"] == trace["routing"][-1]["destination"]
    _check_node_tariff(path.parent)

    document["transformations"][0]["features"]["grade"]["missing"]["value"] = "1e999"
    invalid = tmp_path / "invalid.json"
    invalid.write_text(json.dumps(document))
    with pytest.raises(ValueError, match=r"'bin'.*destination must be a finite number"):
        load_tariff_json(invalid)


def test_typed_tariff_schema_validates_with_draft_2020_12(tmp_path):
    validator = pytest.importorskip("jsonschema").Draft202012Validator
    training = pd.DataFrame(
        {"grade": pd.Categorical([2.0, 4.0] * 8), "flag": [True, True, False, False] * 4}
    )
    fitted = RiskGLM(family="poisson", link="log").fit(
        training, np.tile([10.0, 30.0, 5.0, 15.0], 4)
    )
    path = export_tariff_json(
        fitted,
        tmp_path / "typed",
        cases=training.iloc[:4],
        feature_units={"grade": "category", "flag": "dimensionless"},
    )
    schema = json.loads((path.parent / "tariff.schema.json").read_text())
    document = json.loads(path.read_text())
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    validator.check_schema(schema)
    validator(schema).validate(document)
    assert not validator(schema).is_valid({**document, "base_rate": "10.0"})
    assert not validator(schema).is_valid({**document, "unexpected": True})
    cases = json.loads((path.parent / "agreement.json").read_text())["cases"]
    assert cases[0]["input"]["flag"] == {"type": "bool", "value": True}
    np.testing.assert_allclose(
        [case["expected_rate"] for case in cases[:4]],
        fitted.predict(training.iloc[:4]),
        rtol=1e-12,
        atol=0,
    )


def test_typed_tariff_loader_checks_schema_and_routing_invariants(tmp_path):
    low = {"type": "str", "value": "low"}
    high = {"type": "str", "value": "high"}
    usual = {"type": "str", "value": "usual"}
    special = {"type": "int", "value": "2"}
    bins = {"edges": [30.0], "closure": "right", "labels": [low, high], "missing": high}
    entry = {"level": high, "group": special}
    groups = {"groups": [entry], "missing": usual, "unseen": usual}
    predictor = {"name": "age", "input_kind": "numeric", "unit": "years"}
    term = {
        "feature": "age",
        "reference": usual,
        "levels": [{"level": usual, "factor": 1.0}, {"level": special, "factor": 2.0}],
    }

    def transformations(bin_mapping, group_mapping):
        return [
            {"step": "bin_age", "type": "bins", "features": {"age": bin_mapping}},
            {"step": "group_age", "type": "groups", "features": {"age": group_mapping}},
        ]

    document = {
        "format": "azoic.tariff.1",
        "model": None,
        "features": [predictor],
        "loss_basis": {
            "currency": "EUR",
            "observation_period": None,
            "claim_valuation_basis": None,
            "adjustments": [],
        },
        "prediction_unit": "claim currency per exposure year",
        "base_rate": 100.0,
        "numeric_terms": [],
        "categorical_terms": [term],
        "transformations": transformations(bins, groups),
    }
    document["tariff_id"] = _document_id(document, "tariff_id")
    path = tmp_path / "tariff.json"
    path.write_text(json.dumps(document))
    scorer = load_tariff_json(path)
    quotes = pd.DataFrame(
        {"age": [30.0, np.nextafter(30.0, np.inf), np.nan], "years": [0.5, 0.125, 0.0]},
        index=["edge", "above", "missing"],
    )
    scores = scorer.score(quotes, exposure_col="years")
    np.testing.assert_allclose(scores.predicted_rate, [100, 200, 200], rtol=1e-12, atol=0)
    np.testing.assert_allclose(scores.predicted_period_cost, [50, 25, 0], rtol=1e-12, atol=0)
    pd.testing.assert_index_equal(scores.index, quotes.index)
    traces = _assert_traced_scores(scorer, quotes)
    assert [
        (trace["routing"][0]["bin_number"], trace["routing"][0]["route"]) for trace in traces
    ] == [
        (0, "edge"),
        (1, "edge"),
        (None, "missing"),
    ]
    assert traces[2]["routing"][0]["input"] is None
    assert traces[2]["routing"][0]["destination"] == high
    assert traces[2]["predicted_period_cost"] == 0
    assert _assert_traced_scores(scorer, quotes.iloc[:0]) == []
    with pytest.raises(ValueError, match=r"missing required columns: \['age'\]"):
        scorer.score(quotes.drop(columns="age"), exposure_col="years")
    for exposure in (-1.0, np.inf, "0.5", True):
        rejected = quotes.assign(years=exposure)
        with pytest.raises(
            ValueError, match=r"row 0 \(index 'edge'\): exposure column 'years'"
        ) as error:
            scorer.score(rejected, exposure_col="years")
        with pytest.raises(ValueError) as traced_error:
            scorer.score_with_trace(rejected, exposure_col="years")
        assert str(traced_error.value) == str(error.value)
    with pytest.raises(ValueError, match=r"index 'edge'.*'age' must be a finite number"):
        scorer.score(quotes.assign(age="30"), exposure_col="years")

    for updates, message in (
        ({"format": "azoic.tariff.2"}, "azoic.tariff.1"),
        ({"base_rate": "100"}, "base_rate"),
        ({"features": [predictor, predictor]}, "predictor names must be unique"),
        ({"categorical_terms": [term, term]}, "terms must use unique predictor names"),
        (
            {"categorical_terms": [{**term, "levels": term["levels"] * 2}]},
            "duplicate typed levels",
        ),
        (
            {"categorical_terms": [{**term, "reference": low}]},
            "reference must be one of its levels",
        ),
        (
            {"categorical_terms": [{**term, "reference": {"type": "str", "value": "2"}}]},
            "reference must be one of its levels",
        ),
        (
            {"transformations": transformations({**bins, "edges": [30.0, 29.0]}, groups)},
            "strictly increasing bin edges",
        ),
        (
            {"transformations": transformations({**bins, "missing": usual}, groups)},
            "invalid bin labels or missing destination",
        ),
        (
            {"transformations": transformations(bins, {**groups, "groups": [entry, entry]})},
            "duplicate typed group keys",
        ),
        (
            {"transformations": transformations(bins, {**groups, "unseen": high})},
            "routes to a level without a factor",
        ),
    ):
        path.write_text(json.dumps(document | updates))
        with pytest.raises(ValueError, match=message):
            load_tariff_json(path)


@pytest.mark.parametrize(
    ("base", "x", "factor", "contribution", "expected"),
    [
        (1.0, 400.0, 1e-300, 800.0, 2.7263745721125666e47),
        (1.0, -400.0, 1e300, -800.0, 3.667874584177687e-48),
        (0.0, 1e308, 1.0, None, 0.0),
    ],
)
def test_quote_trace_preserves_final_rate_when_an_intermediate_cannot_be_represented(
    tmp_path, base, x, factor, contribution, expected
):
    level = {"type": "str", "value": "known"}
    document = {
        "format": "azoic.tariff.1",
        "model": None,
        "features": [
            {"name": "x", "input_kind": "numeric", "unit": "units"},
            {"name": "category", "input_kind": "typed_category", "unit": "category"},
        ],
        "loss_basis": {
            "currency": "EUR",
            "observation_period": None,
            "claim_valuation_basis": None,
            "adjustments": [],
        },
        "prediction_unit": "claim currency per exposure year",
        "base_rate": base,
        "numeric_terms": [{"feature": "x", "log_coefficient": 2.0}],
        "categorical_terms": [
            {
                "feature": "category",
                "reference": level,
                "levels": [{"level": level, "factor": factor}],
            }
        ],
        "transformations": [],
    }
    document["tariff_id"] = _document_id(document, "tariff_id")
    path = tmp_path / "tariff.json"
    path.write_text(json.dumps(document))
    scorer = load_tariff_json(path)
    quotes = pd.DataFrame({"x": [x], "category": ["known"], "years": [0.5]})
    (trace,) = _assert_traced_scores(scorer, quotes)
    assert trace["routing"] == []
    assert trace["terms"][0] == {
        "kind": "numeric",
        "feature": "x",
        "input": {"type": "float", "value": x},
        "log_coefficient": 2.0,
        "contribution": contribution,
        "factor": None,
        "running_rate": None if base else 0.0,
    }
    assert trace["terms"][1] == {
        "kind": "categorical",
        "feature": "category",
        "level": level,
        "factor": factor,
        "running_rate": trace["predicted_rate"],
    }
    assert trace["predicted_rate"] == pytest.approx(expected, rel=1e-12, abs=0)
    assert trace["predicted_period_cost"] == pytest.approx(expected * 0.5, rel=1e-12, abs=0)


def _fit_glm(n: int = 2000, seed: int = 42, **glm_kwargs) -> tuple[RiskGLM, pd.DataFrame]:
    df = make_synthetic_portfolio(n=n, seed=seed)
    features = ["driver_age", "vehicle_age", "region", "vehicle_brand"]
    X = df[features + ["exposure"]]
    y = (df["claim_amount"] / df["exposure"]).to_numpy(dtype=float)
    kwargs = {
        "family": "tweedie",
        "link": "log",
        "exposure_col": "exposure",
        "tweedie_power": 1.5,
        **glm_kwargs,
    }
    glm = RiskGLM(**kwargs)
    glm.fit(X, y)
    return glm, df


def _fit_gbm(n: int = 3000) -> tuple[RiskGBM, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df = make_synthetic_portfolio(n=n, seed=42)
    X = df[["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]]
    X_fit, X_validation = X.iloc[: 4 * n // 5], X.iloc[4 * n // 5 :]
    y_fit = (df["claim_amount"].iloc[: len(X_fit)] / df["exposure"].iloc[: len(X_fit)]).to_numpy(
        dtype=float
    )
    teacher = RiskGBM(
        objective="tweedie",
        exposure_col="exposure",
        tweedie_variance_power=1.5,
        n_estimators=80,
        num_leaves=15,
        learning_rate=0.05,
        random_state=42,
    ).fit(X_fit, y_fit)
    return teacher, df, X_fit, X_validation


def test_distill_gbm_beats_constant_and_preserves_teacher_total() -> None:
    teacher, _, X_fit, X_validation = _fit_gbm()

    student = distill_gbm(teacher, X_fit, X_validation)
    teacher_fit = teacher.predict(X_fit)
    teacher_validation = teacher.predict(X_validation)
    student_validation = student.predict(X_validation)
    exposure_fit = X_fit["exposure"].to_numpy(dtype=float)
    exposure_validation = X_validation["exposure"].to_numpy(dtype=float)
    constant = np.full(
        len(X_validation),
        np.average(teacher_fit, weights=exposure_fit),
    )
    student_deviance = mean_tweedie_deviance(
        teacher_validation,
        student_validation,
        sample_weight=exposure_validation,
        power=1.5,
    )
    constant_deviance = mean_tweedie_deviance(
        teacher_validation,
        constant,
        sample_weight=exposure_validation,
        power=1.5,
    )

    assert student.family == "tweedie"
    assert student.link == "log"
    assert student.tweedie_power == 1.5
    assert student_deviance < constant_deviance
    assert student.distillation_metrics_["teacher_student_deviance"] == pytest.approx(
        student_deviance
    )
    assert student.distillation_metrics_["student_teacher_total_ratio"] == pytest.approx(
        1.0, rel=0.05
    )
    assert np.allclose(
        apply_tariff(extract_tariff(student), X_validation),
        student_validation,
    )


@pytest.mark.parametrize("objective", ["tweedie", "poisson", "gamma"])
def test_distill_gbm_maps_positive_objectives(objective: str) -> None:
    rng = np.random.default_rng(42)
    X = pd.DataFrame(
        {
            "x": rng.normal(size=500),
            "exposure": rng.uniform(0.1, 1.0, size=500),
        }
    )
    y = np.exp(1.0 + 0.2 * X["x"].to_numpy())
    teacher = RiskGBM(
        objective=objective,
        exposure_col="exposure",
        tweedie_variance_power=1.3,
        n_estimators=20,
        random_state=42,
    ).fit(X.iloc[:400], y[:400])

    student = distill_gbm(teacher, X.iloc[:400], X.iloc[400:])

    assert student.family == objective
    assert student.link == "log"
    assert student.tweedie_power == (1.3 if objective == "tweedie" else None)


def test_distill_gbm_rejects_invalid_teacher_inputs(monkeypatch) -> None:
    _, _, X_fit, X_validation = _fit_gbm(n=1000)
    with pytest.raises(ValueError, match="fitted"):
        distill_gbm(RiskGBM(exposure_col="exposure"), X_fit, X_validation)

    y_fit = np.ones(len(X_fit))
    unsupported = RiskGBM(
        objective="regression",
        exposure_col="exposure",
        n_estimators=5,
    ).fit(X_fit, y_fit)
    with pytest.raises(ValueError, match="supports only"):
        distill_gbm(unsupported, X_fit, X_validation)

    teacher, _, X_fit, X_validation = _fit_gbm(n=1000)
    for invalid in (0.0, np.nan):
        invalid_exposure = X_validation.copy()
        invalid_exposure.iloc[0, invalid_exposure.columns.get_loc("exposure")] = invalid
        with pytest.raises(ValueError, match="positive and finite"):
            distill_gbm(teacher, X_fit, invalid_exposure)
    with pytest.raises(ValueError, match="separate"):
        distill_gbm(teacher, X_fit, X_fit)

    for invalid in (0.0, np.inf):
        monkeypatch.setattr(teacher, "predict", lambda X, value=invalid: np.full(len(X), value))
        with pytest.raises(ValueError, match="predictions must be positive and finite"):
            distill_gbm(teacher, X_fit, X_validation)


# ---------------------------------------------------------------------------
# extract_tariff
# ---------------------------------------------------------------------------


def test_extract_tariff_unfitted_raises() -> None:
    with pytest.raises(ValueError, match="fitted"):
        extract_tariff(RiskGLM(family="tweedie", link="log"))


def test_extract_tariff_non_log_link_raises(tmp_path: Path) -> None:
    glm, _ = _fit_glm(link="identity", family="normal")
    with pytest.raises(ValueError, match="log-link"):
        extract_tariff(glm)


def test_extract_tariff_structure_numeric_and_categorical() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    assert set(t.keys()) == {"base_rate", "reference", "numeric", "categorical", "mapping"}
    # Numeric features carry their raw coefficient.
    assert "driver_age" in t["numeric"] and "vehicle_age" in t["numeric"]
    # Categorical features carry one entry per observed level.
    assert set(t["categorical"]["region"].keys()) == {"rural", "suburban", "urban"}
    assert set(t["categorical"]["vehicle_brand"].keys()) == {"A", "B", "C", "D"}
    # Every reference level has factor exactly 1.0.
    for feat, ref in t["reference"].items():
        assert t["categorical"][feat][ref] == pytest.approx(1.0)


def test_extract_tariff_default_reference_is_first_fitted_level() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    assert t["reference"]["region"] == "rural"
    assert t["reference"]["vehicle_brand"] == "A"


def test_extract_tariff_reference_override_respected() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm, reference={"region": "urban", "vehicle_brand": "D"})
    assert t["reference"]["region"] == "urban"
    assert t["reference"]["vehicle_brand"] == "D"
    assert t["categorical"]["region"]["urban"] == pytest.approx(1.0)
    assert t["categorical"]["vehicle_brand"]["D"] == pytest.approx(1.0)


def test_extract_tariff_reference_unknown_level_raises() -> None:
    glm, _ = _fit_glm()
    with pytest.raises(ValueError, match="not in feature"):
        extract_tariff(glm, reference={"region": "atlantis"})


def test_extract_tariff_mapping_frame_lists_features_and_roles() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    m = t["mapping"]
    assert list(m.columns) == ["feature", "role", "dtype", "levels", "n_levels", "reference_level"]
    # Each input feature appears exactly once (deduplicated across levels).
    assert sorted(m["feature"]) == ["driver_age", "region", "vehicle_age", "vehicle_brand"]
    roles = dict(zip(m["feature"], m["role"], strict=True))
    assert roles["driver_age"] == "numeric"
    assert roles["region"] == "categorical"
    # Categorical rows expose their levels + the chosen reference.
    region_row = m[m["feature"] == "region"].iloc[0]
    assert "rural" in str(region_row["levels"]) and "urban" in str(region_row["levels"])
    assert region_row["reference_level"] == "rural"
    assert int(region_row["n_levels"]) == 3


# ---------------------------------------------------------------------------
# apply_tariff roundtrip to glm.predict (no recalibration)
# ---------------------------------------------------------------------------


def test_apply_tariff_roundtrips_to_glm_predict() -> None:
    glm, df = _fit_glm()
    t = extract_tariff(glm)
    feats = ["driver_age", "vehicle_age", "region", "vehicle_brand"]
    applied = apply_tariff(t, df[feats])
    predicted = np.asarray(glm.predict(df[feats]), dtype=float)
    assert np.allclose(applied, predicted, rtol=1e-6, atol=1e-3)


@pytest.mark.parametrize(
    ("numeric", "values", "expected"),
    [
        ({"x": 1000.0}, {"x": [0.001]}, np.e),
        ({"x": 1000.0, "z": -1000.0}, {"x": [1.0], "z": [1.0]}, 1.0),
    ],
)
def test_apply_tariff_sums_before_exponentiating(numeric, values, expected) -> None:
    tariff = {"base_rate": 1.0, "numeric": numeric, "categorical": {}}
    assert apply_tariff(tariff, pd.DataFrame(values)) == pytest.approx([expected])


def test_extract_tariff_folds_reference_before_exponentiating() -> None:
    X = pd.DataFrame({"cat": pd.Categorical(["a", "b"] * 10)})
    glm = RiskGLM(family="poisson", link="log").fit(X, np.tile([1.0, 2.0], 10))
    glm.backend_.intercept_ = 1000.0
    glm.backend_.coef_[:] = [-1000.0, -999.0]
    tariff = extract_tariff(glm)
    assert tariff["base_rate"] == pytest.approx(1.0)
    np.testing.assert_allclose(apply_tariff(tariff, X), glm.predict(X))


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_extract_tariff_rejects_nonfinite_coefficients(bad) -> None:
    glm, _ = _fit_glm(n=100)
    glm.backend_.coef_[0] = bad
    with pytest.raises(ValueError, match="finite"):
        extract_tariff(glm)


@pytest.mark.parametrize("coefficient", [-1000.0, 1000.0])
@pytest.mark.parametrize("part", ["base", "categorical", "workbook"])
def test_tariff_rejects_unrepresentable_factors(tmp_path, coefficient, part) -> None:
    X = pd.DataFrame({"x": [0.001] * 20, "cat": pd.Categorical(["a", "b"] * 10)})
    glm = RiskGLM(family="poisson", link="log").fit(X, np.tile([1.0, 2.0], 10))
    glm.backend_.intercept_ = coefficient if part == "base" else 0.0
    glm.backend_.coef_[:] = 0.0
    glm.backend_.coef_[0 if part == "workbook" else 2] = coefficient if part != "base" else 0.0
    out = tmp_path / "invalid.xlsx"
    if part == "workbook":
        tariff = extract_tariff(glm)
        np.testing.assert_allclose(apply_tariff(tariff, X), glm.predict(X))
    with pytest.raises(ValueError, match="positive and finite"):
        if part == "workbook":
            export_tariff(glm, out, recalibrate=False)
        else:
            extract_tariff(glm)
    assert not out.exists()


@pytest.mark.parametrize(
    "part, bad",
    [(part, bad) for part in ["base", "numeric", "categorical"] for bad in [np.nan, np.inf]]
    + [("base", -1.0), ("categorical", -1.0), ("categorical", 0.0)],
)
def test_apply_tariff_rejects_invalid_parameters(bad, part) -> None:
    tariff = {"base_rate": 1.0, "numeric": {"x": 0.0}, "categorical": {"cat": {"a": 1.0}}}
    if part == "base":
        tariff["base_rate"] = bad
    elif part == "numeric":
        tariff["numeric"]["x"] = bad
    else:
        tariff["categorical"]["cat"]["a"] = bad
    with pytest.raises(ValueError, match="finite"):
        apply_tariff(tariff, pd.DataFrame({"x": [0.001], "cat": ["a"]}))


@pytest.mark.parametrize("coefficient", [-1000.0, 1000.0])
def test_apply_tariff_rejects_unrepresentable_rates(coefficient) -> None:
    tariff = {"base_rate": 1.0, "numeric": {"x": coefficient}, "categorical": {}}
    with pytest.raises(ValueError, match="positive and finite"):
        apply_tariff(tariff, pd.DataFrame({"x": [1.0]}))


def test_zero_total_recalibration_keeps_zero_rates(tmp_path) -> None:
    glm, df = _fit_glm(n=100)
    X = df[list(glm.feature_names_in_)]
    out = export_tariff(
        glm, tmp_path / "zero.xlsx", X=X, y=np.zeros(len(X)), exposure_col="exposure"
    )
    tariff = extract_tariff(glm)
    tariff["base_rate"] = pd.read_excel(out, sheet_name="base_rate").loc[0, "base_rate"]
    np.testing.assert_array_equal(apply_tariff(tariff, X), np.zeros(len(X)))
    with pytest.raises(ValueError, match="unknown levels"):
        apply_tariff(tariff, X.assign(region="unknown"))


@pytest.mark.parametrize(
    "base, predicted, observed, expected",
    [
        (1e300, 1e300, 1e-300, 1e-300),
        (1e-300, 1e-300, 1e300, 1e300),
    ],
)
def test_recalibration_avoids_intermediate_overflow(base, predicted, observed, expected) -> None:
    result = recalibrate_for_total(
        {"base_rate": base}, predicted_total=predicted, observed_total=observed
    )
    assert result / expected == pytest.approx(1.0)


@pytest.mark.parametrize("base, predicted, observed", [(1e300, 1e-300, 1.0), (1e-300, 1e300, 1.0)])
def test_recalibration_rejects_unrepresentable_base(base, predicted, observed) -> None:
    with pytest.raises(ValueError, match="positive and finite"):
        recalibrate_for_total(
            {"base_rate": base}, predicted_total=predicted, observed_total=observed
        )


@pytest.mark.parametrize("pipeline", [False, True])
def test_export_tariff_preserves_literal_text_and_typed_labels(tmp_path, pipeline) -> None:
    from openpyxl import load_workbook
    from sklearn.pipeline import Pipeline

    from azoic.preprocessing import AutoGrouper

    X = pd.DataFrame(
        {
            "=feature": pd.Categorical(
                ["=1+1", "#N/A"] * 20, categories=["=1+1", "#N/A"], ordered=True
            ),
            "number": pd.Categorical([2, 1] * 20),
        }
    )
    model = RiskGLM(family="poisson", link="log")
    if pipeline:
        model = Pipeline(
            [("grouper", AutoGrouper(cols=["=feature"], strategy="rare")), ("model", model)]
        )
    else:
        X["flag"] = pd.Categorical([True, False] * 20)
    model.fit(X, np.tile([1.0, 2.0], 20))
    out = export_tariff(
        model, tmp_path / "literal.xlsx", reference={"=feature": "=1+1"}, recalibrate=False
    )
    workbook = load_workbook(out)
    assert workbook.sheetnames == ["base_rate", "factors", "mappings"]
    rows = list(workbook["factors"].iter_rows(min_row=2))
    for row in rows:
        feature, level = row[:2]
        if feature.value == "=feature":
            assert feature.data_type == "s"
            assert level.value in {"=1+1", "#N/A", "Other"}
            assert level.data_type == "s"
        elif feature.value == "flag":
            assert type(level.value) is bool and level.data_type == "b"
        else:
            assert type(level.value) is int and level.data_type == "n"
    assert any(cell.value == "=1+1" for row in rows for cell in row)
    mapping_rows = list(workbook["mappings"].iter_rows(min_row=2))
    assert any(row[1].value == "grouped" for row in mapping_rows) == pipeline
    assert any(row[5].value == "=1+1" for row in mapping_rows)
    for sheet in workbook:
        for row in sheet:
            for cell in row:
                if isinstance(cell.value, str):
                    assert cell.data_type == "s"


def test_extract_tariff_preserves_typed_ordered_levels() -> None:
    rng = np.random.default_rng(42)
    intervals = [pd.Interval(0, 1), pd.Interval(1, 2)]
    X = pd.DataFrame(
        {
            "ordered_int": pd.Categorical(
                rng.choice([2, 1, 3], 300), categories=[2, 1, 3], ordered=True
            ),
            "flag": pd.Categorical(
                rng.choice([True, False], 300), categories=[True, False], ordered=True
            ),
            "band": pd.Categorical(rng.choice(intervals, 300), categories=intervals, ordered=True),
            "x": rng.normal(size=300),
        }
    )
    y = np.exp(0.1 + 0.2 * X["x"].to_numpy() + rng.normal(scale=0.1, size=len(X)))
    glm = RiskGLM(family="gamma", link="log", alpha=0.1).fit(X, y)

    tariff = extract_tariff(glm, reference={"ordered_int": 1})

    assert list(tariff["categorical"]["ordered_int"]) == [2, 1, 3]
    assert list(tariff["categorical"]["flag"]) == [True, False]
    assert list(tariff["categorical"]["band"]) == intervals
    assert {type(level) for level in tariff["categorical"]["ordered_int"]} == {int}
    assert {type(level) for level in tariff["categorical"]["flag"]} == {bool}
    assert {type(level) for level in tariff["categorical"]["band"]} == {pd.Interval}
    assert tariff["reference"] == {"ordered_int": 1, "flag": True, "band": intervals[0]}
    assert tariff["categorical"]["ordered_int"][1] == pytest.approx(1.0)
    assert np.allclose(apply_tariff(tariff, X), glm.predict(X))
    with pytest.raises(ValueError, match="not in feature"):
        extract_tariff(glm, reference={"flag": 1})


def test_apply_tariff_requires_dataframe() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    with pytest.raises(TypeError, match="DataFrame"):
        apply_tariff(t, np.zeros((3, 4)))


def test_apply_tariff_missing_numeric_column_raises() -> None:
    glm, df = _fit_glm()
    t = extract_tariff(glm)
    X = df.drop(columns=["driver_age"])
    with pytest.raises(KeyError, match="driver_age"):
        apply_tariff(t, X[["vehicle_age", "region", "vehicle_brand"]])


def test_apply_tariff_missing_categorical_column_raises() -> None:
    glm, df = _fit_glm()
    t = extract_tariff(glm)
    X = df.drop(columns=["region"])
    with pytest.raises(KeyError, match="region"):
        apply_tariff(t, X[["driver_age", "vehicle_age", "vehicle_brand"]])


def test_apply_tariff_unknown_categorical_level_raises() -> None:
    glm, df = _fit_glm()
    tariff = extract_tariff(glm)
    X = df.head(3).copy()
    X.loc[:, "region"] = "atlantis"
    with pytest.raises(ValueError, match="unknown levels"):
        apply_tariff(tariff, X)


def test_apply_tariff_matches_category_scalar_types():
    levels = {"integer": {1: 2.0}, "boolean": {True: 3.0}, "float": {1.0: 5.0}}
    tariff = {"base_rate": 1.0, "numeric": {}, "categorical": levels}
    frame = pd.DataFrame(
        {"integer": [np.int64(1)], "boolean": [np.bool_(True)], "float": [np.float64(1.0)]}
    )
    assert apply_tariff(tariff, frame) == pytest.approx([30.0])
    for feature, value in [
        ("integer", True),
        ("integer", 1.0),
        ("integer", "1"),
        ("integer", None),
        ("boolean", 1),
        ("float", 1),
    ]:
        with pytest.raises(ValueError, match=f"{feature}.*unknown levels"):
            apply_tariff(tariff, frame.assign(**{feature: pd.Categorical([value])}))


# ---------------------------------------------------------------------------
# recalibrate_for_total
# ---------------------------------------------------------------------------


def test_recalibrate_for_total_reproduces_observed_total() -> None:
    glm, df = _fit_glm()
    t = extract_tariff(glm)
    feats = ["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]
    exp = df["exposure"].to_numpy(float)
    cam = df["claim_amount"].to_numpy(float)
    pred = np.asarray(glm.predict(df[feats]), dtype=float)
    pred_total = float((pred * exp).sum())
    obs_total = float(cam.sum())

    new_base = recalibrate_for_total(t, predicted_total=pred_total, observed_total=obs_total)
    t2 = dict(t)
    t2["base_rate"] = new_base
    recal = apply_tariff(t2, df[["driver_age", "vehicle_age", "region", "vehicle_brand"]])
    recal_total = float((recal * exp).sum())
    assert recal_total == pytest.approx(obs_total, rel=1e-7)


def test_recalibrate_for_total_nonpositive_predicted_raises() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    with pytest.raises(ValueError, match="positive"):
        recalibrate_for_total(t, predicted_total=0.0, observed_total=100.0)


def test_recalibrate_for_total_negative_observed_raises() -> None:
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    with pytest.raises(ValueError, match="non-negative"):
        recalibrate_for_total(t, predicted_total=100.0, observed_total=-1.0)


@pytest.mark.parametrize(
    ("pred", "obs"), [(np.nan, 100.0), (np.inf, 100.0), (100.0, np.nan), (100.0, np.inf)]
)
def test_recalibrate_for_total_nonfinite_totals_raise(pred, obs) -> None:
    """NaN/inf slip past the <= 0 / < 0 comparisons and silently wrote a NaN
    (or zero, for inf exposure) base rate into the workbook (M33 F2)."""
    glm, _ = _fit_glm()
    t = extract_tariff(glm)
    with pytest.raises(ValueError, match="finite"):
        recalibrate_for_total(t, predicted_total=pred, observed_total=obs)


@pytest.mark.parametrize("bad", [np.nan, np.inf, -1.0, 0.001])
def test_export_tariff_recalibration_rejects_invalid_exposure(tmp_path, bad) -> None:
    glm, df = _fit_glm()
    feats = ["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]
    X = df[feats].copy()
    X.loc[df.index[0], "exposure"] = bad
    match = "1/366" if bad == 0.001 else "finite|non-negative"
    with pytest.raises(ValueError, match=match):
        export_tariff(glm, tmp_path / "t.xlsx", X=X, y=df["claim_amount"], exposure_col="exposure")


@pytest.mark.parametrize("bad", [np.nan, np.inf, -1.0])
def test_export_tariff_recalibration_rejects_invalid_y(tmp_path, bad) -> None:
    glm, df = _fit_glm()
    feats = ["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]
    y = df["claim_amount"].astype(float).copy()
    y.iloc[0] = bad
    with pytest.raises(ValueError, match="NaN|infinity|finite|non-negative"):
        export_tariff(glm, tmp_path / "t.xlsx", X=df[feats], y=y, exposure_col="exposure")


def test_export_tariff_recalibration_rejects_mismatched_y_length(tmp_path) -> None:
    glm, df = _fit_glm()
    feats = ["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]
    with pytest.raises(ValueError, match="inconsistent numbers of samples"):
        export_tariff(
            glm,
            tmp_path / "t.xlsx",
            X=df[feats],
            y=df["claim_amount"].iloc[:10],
            exposure_col="exposure",
        )


@pytest.mark.parametrize("n_columns", [1, 2])
@pytest.mark.parametrize("as_frame", [False, True])
def test_export_tariff_recalibration_rejects_2d_outcomes(
    tmp_path: Path, n_columns: int, as_frame: bool
) -> None:
    glm, df = _fit_glm(n=500)
    y = np.tile(df["claim_amount"].to_numpy()[:, None], (1, n_columns))
    if as_frame:
        y = pd.DataFrame(y)
    out = tmp_path / "invalid.xlsx"
    with pytest.raises(ValueError, match="one-dimensional"):
        export_tariff(glm, out, X=df[list(glm.feature_names_in_)], y=y, exposure_col="exposure")
    assert not out.exists()


# ---------------------------------------------------------------------------
# export_tariff (xlsx IO)
# ---------------------------------------------------------------------------


def test_export_tariff_writes_three_sheets(tmp_path: Path) -> None:
    glm, df = _fit_glm()
    out = tmp_path / "tariff.xlsx"
    p = export_tariff(
        glm,
        out,
        X=df[["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]],
        y=df["claim_amount"],
        exposure_col="exposure",
    )
    assert p == out and p.exists() and p.stat().st_size > 0
    xl = pd.read_excel(p, sheet_name=None)
    assert list(xl.keys()) == ["base_rate", "factors", "mappings"]


def test_export_tariff_recalibrated_reproduces_portfolio_total(tmp_path: Path) -> None:
    glm, df = _fit_glm()
    out = tmp_path / "tariff.xlsx"
    export_tariff(
        glm,
        out,
        X=df[["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]],
        y=df["claim_amount"],
        exposure_col="exposure",
        recalibrate=True,
    )
    xl = pd.read_excel(out, sheet_name=None)
    base = float(xl["base_rate"].iloc[0]["base_rate"])
    assert bool(xl["base_rate"].iloc[0]["recalibrated"]) is True

    # Rebuild the tariff dict from the sheets and verify it reproduces the total.
    factors = xl["factors"]
    numeric = {}
    categorical = {}
    for _, r in factors.iterrows():
        feat, lvl, f = r["feature"], r["level"], float(r["multiplicative_factor"])
        if lvl == "_per_unit":
            numeric[feat] = float(r["log_coefficient"])
        else:
            categorical.setdefault(feat, {})[lvl] = f
    tariff = {
        "base_rate": base,
        "reference": {
            f: next(lvl for lvl, fac in fs.items() if fac == 1.0) for f, fs in categorical.items()
        },
        "numeric": numeric,
        "categorical": categorical,
    }
    X = df[["driver_age", "vehicle_age", "region", "vehicle_brand"]]
    rate = apply_tariff(tariff, X)
    exp = df["exposure"].to_numpy(float)
    cam = df["claim_amount"].to_numpy(float)
    assert (rate * exp).sum() == pytest.approx(cam.sum(), rel=1e-6)


def test_reopened_workbook_prices_large_continuous_input(tmp_path):
    X = pd.DataFrame({"insured_cents": np.linspace(1e7, 1e8, 20)})
    glm = RiskGLM(family="poisson", link="log").fit(X, np.linspace(1e5, 1.4e5, len(X)))
    glm.backend_.intercept_ = np.log(100_000.0)
    glm.backend_.coef_[0] = 3.183e-9

    path = export_tariff(glm, tmp_path / "tariff.xlsx", recalibrate=False)
    sheets = pd.read_excel(path, sheet_name=None)
    base_row = sheets["base_rate"].iloc[0]
    assert base_row.scoring_rule_version == 3
    term = sheets["factors"].iloc[0]
    probe = X.iloc[[-1]]
    value = probe.insured_cents.iloc[0]
    assert term.application == "EXP(log_coefficient * value)"
    factor = np.exp(term.log_coefficient * value)
    np.testing.assert_allclose(
        [base_row.base_rate * factor], glm.predict(probe), rtol=1e-12, atol=0
    )


def test_export_tariff_no_recalibrate_stays_structural(tmp_path: Path) -> None:
    glm, df = _fit_glm()
    out = tmp_path / "tariff.xlsx"
    export_tariff(
        glm,
        out,
        X=df[["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]],
        y=df["claim_amount"],
        exposure_col="exposure",
        recalibrate=False,
    )
    xl = pd.read_excel(out, sheet_name=None)
    assert bool(xl["base_rate"].iloc[0]["recalibrated"]) is False
    # Structural base == extract_tariff base_rate.
    t = extract_tariff(glm)
    assert float(xl["base_rate"].iloc[0]["base_rate"]) == pytest.approx(t["base_rate"])


def test_export_tariff_recalibrate_requires_X_y_exposure(tmp_path: Path) -> None:
    glm, df = _fit_glm()
    out = tmp_path / "tariff.xlsx"
    with pytest.raises(ValueError, match="recalibrate=True requires"):
        export_tariff(glm, out, recalibrate=True)


def test_export_tariff_custom_reference_applied(tmp_path: Path) -> None:
    glm, df = _fit_glm()
    out = tmp_path / "tariff.xlsx"
    export_tariff(
        glm,
        out,
        X=df[["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]],
        y=df["claim_amount"],
        exposure_col="exposure",
        reference={"region": "urban", "vehicle_brand": "D"},
    )
    xl = pd.read_excel(out, sheet_name=None)
    m = xl["mappings"]
    assert str(m[m["feature"] == "region"].iloc[0]["reference_level"]) == "urban"
    assert str(m[m["feature"] == "vehicle_brand"].iloc[0]["reference_level"]) == "D"
    # And the chosen references have factor 1.0 in factors sheet.
    f = xl["factors"]
    urban = f[(f["feature"] == "region") & (f["level"] == "urban")].iloc[0]
    brandD = f[(f["feature"] == "vehicle_brand") & (f["level"] == "D")].iloc[0]
    assert float(urban["multiplicative_factor"]) == pytest.approx(1.0)
    assert float(brandD["multiplicative_factor"]) == pytest.approx(1.0)


# ---------------------------------------------------------------------------


def test_apply_tariff_rejects_nonfinite_numeric_input() -> None:
    glm, df = _fit_glm()
    tariff = extract_tariff(glm)
    X = df.head(3).copy()
    X.loc[X.index[0], "driver_age"] = np.nan
    with pytest.raises(ValueError, match="finite"):
        apply_tariff(tariff, X)


@pytest.mark.parametrize("strategy", ["quantile", "tree"])
def test_exported_intervals_independently_reproduce_boundary_premiums(
    tmp_path: Path, strategy
) -> None:
    from sklearn.pipeline import Pipeline

    from azoic.preprocessing import AutoBinner

    training = pd.DataFrame({"age": [0.0, 30.0, 60.0, 90.0] * 10, "exposure": 1.0})
    model = Pipeline(
        [
            ("binner", AutoBinner(cols=["age"], strategy=strategy, max_bins=3)),
            ("model", RiskGLM(family="poisson", link="log", alpha=0.01, exposure_col="exposure")),
        ]
    ).fit(training, np.tile([1.0, 10.0, 100.0, 100.0], 10))
    out = export_tariff(model, tmp_path / "boundaries.xlsx", recalibrate=False)
    sheets = pd.read_excel(out, sheet_name=None)
    factors = sheets["factors"]
    assert factors["feature"].unique().tolist() == ["age"]
    assert not sheets["base_rate"].loc[0, "recalibrated"]
    base_rate = float(sheets["base_rate"].loc[0, "base_rate"])
    bins = sheets["mappings"].query("role == 'binned'").iloc[0]
    edges = [float(value) for value in bins["mapping"].split(", ")]
    values = np.array(
        [-1e6]
        + [
            value
            for edge in edges
            for value in (np.nextafter(edge, -np.inf), edge, np.nextafter(edge, np.inf))
        ]
        + [1e6, np.nan]
    )
    rates = np.zeros(len(values))
    matches = np.zeros(len(values), dtype=int)
    assert bins["interval_closure"] == ("right" if strategy == "tree" else "left")
    interval_factors = sorted(
        [row for row in factors.itertuples() if row.level != "Missing"],
        key=lambda row: float(row.level[1:-1].split(", ")[0]),
    )
    bounds = [-np.inf, *edges, np.inf]
    for i, row in enumerate(interval_factors):
        assert row.level in bins["levels"]
        if bins["interval_closure"] == "right":
            mask = (values > bounds[i]) & (values <= bounds[i + 1])
        else:
            mask = (values >= bounds[i]) & (values < bounds[i + 1])
        if row.level == bins["missing_destination"]:
            mask |= np.isnan(values)
        matches += mask
        rates[mask] = base_rate * row.multiplicative_factor
    for row in factors.itertuples():
        if row.level == "Missing":
            mask = np.isnan(values)
            matches += mask
            rates[mask] = base_rate * row.multiplicative_factor

    np.testing.assert_array_equal(matches, np.ones(len(values), dtype=int))
    predictions = model.predict(pd.DataFrame({"age": values, "exposure": 1.0}))
    assert np.unique(np.round(predictions[np.isfinite(values)], 5)).size == 3
    np.testing.assert_allclose(rates, predictions, rtol=1e-10)


def test_export_tariff_unwraps_preprocessing_pipeline(tmp_path: Path) -> None:
    from azoic.workflow import ExperimentConfig, ModelSpec, run_experiment

    df = make_synthetic_portfolio(n=3000, seed=42)
    data = tmp_path / "portfolio.parquet"
    df.to_parquet(data)
    cfg = ExperimentConfig(
        data_path=str(data),
        spec={
            "target": "claim_amount",
            "exposure": "exposure",
            "claim_count": "claim_count",
        },
        features=["driver_age", "vehicle_age", "region", "vehicle_brand"],
        preprocessing={
            "binner": {"cols": ["driver_age", "vehicle_age"], "max_bins": 4},
            "grouper": {"cols": ["region", "vehicle_brand"], "strategy": "rare"},
        },
        models={
            "glm": ModelSpec(
                kind="glm",
                params={"family": "tweedie", "link": "log", "tweedie_power": 1.5},
            )
        },
    )
    _, estimators = run_experiment(cfg, return_estimators=True)
    pipeline = estimators["glm"]
    X = df[list(pipeline.feature_names_in_)]
    out = tmp_path / "pipeline-tariff.xlsx"

    export_tariff(
        pipeline,
        out,
        X=X,
        y=df["claim_amount"],
        exposure_col="exposure",
    )

    mappings = pd.read_excel(out, sheet_name="mappings")
    assert {"binned", "grouped"}.issubset(set(mappings["role"]))
    numeric = mappings.query("feature == 'driver_age' and role == 'binned'").iloc[0]
    assert numeric["interval_closure"] == "right"
    assert numeric["missing_destination"] in numeric["levels"]
    assert "Other" in mappings.loc[mappings["feature"] == "region", "levels"].iloc[0]

    transformed = X
    for _, step in pipeline.steps[:-1]:
        transformed = step.transform(transformed)
    tariff = extract_tariff(pipeline.named_steps["model"])
    tariff["base_rate"] = pd.read_excel(out, sheet_name="base_rate").loc[0, "base_rate"]
    predicted_total = float((apply_tariff(tariff, transformed) * df["exposure"]).sum())
    assert predicted_total == pytest.approx(df["claim_amount"].sum())


def test_distilled_pipeline_preserves_preprocessing_and_export_provenance(tmp_path: Path) -> None:
    from sklearn.pipeline import Pipeline

    from azoic.workflow import ExperimentConfig, ModelSpec, _split_indices, run_experiment

    df = make_synthetic_portfolio(n=3000, seed=42)
    data = tmp_path / "portfolio.parquet"
    df.to_parquet(data)
    cfg = ExperimentConfig(
        data_path=str(data),
        spec={
            "target": "claim_amount",
            "exposure": "exposure",
            "claim_count": "claim_count",
        },
        features=["driver_age", "vehicle_age", "region", "vehicle_brand"],
        preprocessing={
            "binner": {"cols": ["driver_age", "vehicle_age"], "max_bins": 4},
            "grouper": {"cols": ["region", "vehicle_brand"], "strategy": "rare"},
        },
        models={
            "gbm": ModelSpec(
                kind="gbm",
                params={
                    "objective": "tweedie",
                    "tweedie_variance_power": 1.5,
                    "n_estimators": 40,
                    "random_state": 42,
                },
            )
        },
    )
    _, estimators = run_experiment(cfg, return_estimators=True)
    teacher = estimators["gbm"]
    X = df[list(teacher.feature_names_in_)]
    train_idx, test_idx = _split_indices(cfg, df)

    student = distill_gbm(teacher, X.iloc[train_idx], X.iloc[test_idx])

    assert isinstance(student, Pipeline)
    assert student.steps[0][1] is not teacher.steps[0][1]
    out = tmp_path / "distilled.xlsx"
    export_tariff(student, out, X=X, recalibrate=False)
    sheets = pd.read_excel(out, sheet_name=None)
    base = sheets["base_rate"].iloc[0]
    assert list(sheets) == ["base_rate", "factors", "mappings"]
    assert base["distilled_from"] == "RiskGBM"
    assert base["teacher_objective"] == "tweedie"
    assert float(base["teacher_student_deviance"]) >= 0
    assert float(base["student_teacher_total_ratio"]) == pytest.approx(
        student.distillation_metrics_["student_teacher_total_ratio"]
    )
    assert {"binned", "grouped"}.issubset(set(sheets["mappings"]["role"]))

    transformed = student[:-1].transform(X.iloc[test_idx])
    tariff = extract_tariff(student.named_steps["model"])
    assert np.allclose(
        apply_tariff(tariff, transformed),
        student.predict(X.iloc[test_idx]),
    )


def test_m6_acceptance_tariff_reproduces_portfolio_total(tmp_path: Path) -> None:
    glm, df = _fit_glm(n=4000)
    out = tmp_path / "m6.xlsx"
    export_tariff(
        glm,
        out,
        X=df[["driver_age", "vehicle_age", "region", "vehicle_brand", "exposure"]],
        y=df["claim_amount"],
        exposure_col="exposure",
        recalibrate=True,
    )
    sheets = pd.read_excel(out, sheet_name=None)
    assert bool(sheets["base_rate"].iloc[0]["recalibrated"]) is True
    factors = sheets["factors"]
    assert set(factors["feature"]) == {
        "driver_age",
        "vehicle_age",
        "region",
        "vehicle_brand",
    }
    assert (factors["level"] == "_per_unit").sum() == 2
    assert len(factors[factors["level"] != "_per_unit"]) == 7
    mappings = sheets["mappings"]
    assert sorted(mappings["feature"]) == [
        "driver_age",
        "region",
        "vehicle_age",
        "vehicle_brand",
    ]


@pytest.mark.parametrize("with_frame", [False, True])
@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("kind", ["scaler", "function", "columns"])
def test_export_rejects_unsupported_preprocessing_before_writing(
    tmp_path, monkeypatch, kind, existing, with_frame
):
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    X = pd.DataFrame({"x": np.arange(12, dtype=float)})
    steps = {
        "scaler": StandardScaler().set_output(transform="pandas"),
        "function": FunctionTransformer(lambda frame: frame + 1),
        "columns": ColumnTransformer(
            [("x", "passthrough", ["x"])], verbose_feature_names_out=False
        ).set_output(transform="pandas"),
    }
    model = Pipeline(
        [("unsupported", steps[kind]), ("model", RiskGLM(family="poisson", link="log"))]
    ).fit(X, np.exp(X["x"] / 12))
    out = tmp_path / "tariff.xlsx"
    if existing:
        pd.DataFrame({"previous": [42]}).to_excel(out, index=False)
    before = out.read_bytes() if existing else None
    files = set(tmp_path.iterdir())

    def unexpected_writer(*args, **kwargs):
        raise AssertionError("unsupported preprocessing must fail before opening a workbook")

    monkeypatch.setattr(pd, "ExcelWriter", unexpected_writer)
    with pytest.raises(ValueError, match="unsupported preprocessing step 'unsupported'"):
        export_tariff(model, out, X=X if with_frame else None, recalibrate=False)
    assert set(tmp_path.iterdir()) == files
    assert (out.read_bytes() if out.exists() else None) == before


@pytest.mark.parametrize("recalibrate", [False, True])
def test_export_supported_pipeline_has_independent_workbook_prices(tmp_path, recalibrate):
    from ast import literal_eval

    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer

    from azoic.preprocessing import AutoBinner, AutoGrouper
    from azoic.workflow import _drop_columns

    X = pd.DataFrame(
        {
            "age": np.tile([20.0, 40.0, 60.0, 80.0, 90.0], 12),
            "segment": ["a", "a", "b", "c", "b"] * 12,
            "x": np.linspace(0, 1, 60),
            "exposure": 1.0,
            "claim_count": 1.0,
        }
    )
    y = np.exp(X["age"] / 100 + X["x"] / 10) * np.where(X["segment"] == "a", 2, 1)
    X["amount"] = y
    specials = {
        "exposure_col": "exposure",
        "claim_count_col": "claim_count",
        "target_col": "amount",
    }
    model = Pipeline(
        [
            ("skip", None),
            ("bins", AutoBinner(cols=["age"], strategy="quantile", max_bins=2, **specials)),
            ("pass", "passthrough"),
            ("groups", AutoGrouper(cols=["segment"], strategy="rare", min_exposure=20, **specials)),
            (
                "drop",
                FunctionTransformer(_drop_columns, kw_args={"columns": ["amount", "claim_count"]}),
            ),
            ("model", RiskGLM(family="poisson", link="log", exposure_col="exposure")),
        ]
    ).fit(X, y)
    original = X.copy(deep=True)
    out = tmp_path / "tariff.xlsx"
    pd.DataFrame({"previous": [42]}).to_excel(out, index=False)
    assert (
        export_tariff(
            model, out, X=X, y=X["amount"], exposure_col="exposure", recalibrate=recalibrate
        )
        == out
    )
    pd.testing.assert_frame_equal(X, original)
    assert list(tmp_path.iterdir()) == [out]
    sheets = pd.read_excel(out, sheet_name=None)
    assert list(sheets) == ["base_rate", "factors", "mappings"]
    factors, mappings = sheets["factors"], sheets["mappings"]
    assert set(factors["feature"]) == {"age", "segment", "x"}
    assert mappings.query("role == 'dropped'")["feature"].tolist() == ["amount", "claim_count"]
    bins = mappings.query("role == 'binned'").iloc[0]
    groups = mappings.query("role == 'grouped'").iloc[0]
    group_map = {
        literal_eval(source): literal_eval(destination)
        for item in groups["mapping"].split("; ")
        for source, destination in [item.split(" -> ")]
    }
    assert group_map["a"] == "a" and group_map["c"] == "Other"
    edge = float(bins["mapping"])
    probe = X.iloc[:5].copy()
    probe["age"] = [np.nextafter(edge, -np.inf), edge, np.nextafter(edge, np.inf), np.nan, 100.0]
    probe["segment"] = ["a", "c", "unseen", None, "b"]
    intervals = sorted(
        [level for level in factors.query("feature == 'age'")["level"] if level != "Missing"],
        key=lambda level: float(level[1:-1].split(", ")[0]),
    )
    assert bins["interval_closure"] == "left"
    age_levels = [
        intervals[0],
        intervals[1],
        intervals[1],
        bins["missing_destination"],
        intervals[1],
    ]
    prices = np.full(len(probe), float(sheets["base_rate"].loc[0, "base_rate"]))
    for row in factors.itertuples():
        if row.feature == "x":
            prices *= np.exp(row.log_coefficient * probe["x"].to_numpy())
        else:
            levels = (
                age_levels
                if row.feature == "age"
                else [
                    group_map.get(value, groups["unseen_destination"]) for value in probe["segment"]
                ]
            )
            prices[np.asarray(levels) == row.level] *= row.multiplicative_factor
    scale = X["amount"].sum() / np.dot(model.predict(X), X["exposure"]) if recalibrate else 1
    with pytest.warns(UserWarning, match="unseen levels"):
        expected = model.predict(probe) * scale
    np.testing.assert_allclose(prices, expected, rtol=1e-10)


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("failure", ["serialization", "save", "replace"])
def test_export_failures_preserve_destination_and_remove_temporary_files(
    tmp_path, monkeypatch, existing, failure
):
    from openpyxl import Workbook

    model = RiskGLM(family="poisson", link="log").fit(
        pd.DataFrame({"x": np.arange(12, dtype=float)}), np.arange(1, 13, dtype=float)
    )
    out = tmp_path / "tariff.xlsx"
    if existing:
        pd.DataFrame({"previous": [42]}).to_excel(out, index=False)
    before = out.read_bytes() if existing else None
    files = set(tmp_path.iterdir())

    if failure == "serialization":
        to_excel = pd.DataFrame.to_excel

        def fail_serialization(self, *args, **kwargs):
            to_excel(self, *args, **kwargs)
            if kwargs["sheet_name"] == "factors":
                raise OSError("injected serialization failure")

        monkeypatch.setattr(pd.DataFrame, "to_excel", fail_serialization)
    elif failure == "save":

        def fail_save(self, filename):
            filename.write(b"incomplete workbook")
            raise OSError("injected save failure")

        monkeypatch.setattr(Workbook, "save", fail_save)
    else:

        def fail_replace(self, target):
            assert self.parent == out.parent and self != out
            assert pd.ExcelFile(self).sheet_names == ["base_rate", "factors", "mappings"]
            raise OSError("injected replace failure")

        monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match=f"injected {failure} failure"):
        export_tariff(model, out, recalibrate=False)
    assert set(tmp_path.iterdir()) == files
    assert (out.read_bytes() if out.exists() else None) == before


def test_export_records_scalar_column_removal_once(tmp_path):
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer

    from azoic.workflow import _drop_columns

    X = pd.DataFrame({"x": np.arange(12, dtype=float), "amount": np.arange(1, 13, dtype=float)})
    model = Pipeline(
        [
            ("drop", FunctionTransformer(_drop_columns, kw_args={"columns": "amount"})),
            ("model", RiskGLM(family="poisson", link="log")),
        ]
    ).fit(X, X["amount"])
    out = export_tariff(model, tmp_path / "scalar.xlsx", recalibrate=False)
    mappings = pd.read_excel(out, sheet_name="mappings")
    assert mappings.query("role == 'dropped'")["feature"].tolist() == ["amount"]


def test_workbook_text_and_integer_limit_readback(tmp_path):
    from openpyxl import load_workbook
    from sklearn.pipeline import Pipeline

    from azoic.preprocessing import AutoGrouper

    raw_level = "a" * (32_767 - len("'' -> 'group'"))
    limit = 10**15 - 1
    frame = pd.DataFrame({"region": [raw_level] * 20, "code": pd.Categorical([limit, -limit] * 10)})
    grouper = AutoGrouper(
        cols=["region"],
        fixed={
            "region": {
                "groups": [{"level": raw_level, "group": "group"}],
                "missing": "group",
                "unseen": "group",
            }
        },
    )
    model = Pipeline([("group", grouper), ("model", RiskGLM(family="poisson", link="log"))])
    model.fit(frame, np.tile([1.0, 2.0], 10))
    out = export_tariff(model, tmp_path / "limit.xlsx", recalibrate=False)
    workbook = load_workbook(out, read_only=True)
    try:
        assert workbook.sheetnames == ["base_rate", "factors", "mappings"]
        header, *mappings = workbook["mappings"].values
        rows = [dict(zip(header, row, strict=True)) for row in mappings]
        (summary,) = [row for row in rows if row["role"] == "grouped"]
        (group,) = [row for row in rows if row["record_type"] == "group"]
        assert summary["mapping"] == f"{raw_level!r} -> 'group'"
        assert group["input_type"] == "str" and group["input_value"] == raw_level
        factors = list(workbook["factors"].values)
        assert {level for feature, level, *_ in factors[1:] if feature == "code"} == {-limit, limit}
    finally:
        workbook.close()


@pytest.mark.parametrize(
    "problem",
    ["oversized_mapping", "large_integer_labels", "integer_valued_float_labels", "rounded_float"],
)
def test_unsafe_workbook_cells_fail_before_opening_destination(tmp_path, monkeypatch, problem):
    from sklearn.pipeline import Pipeline

    from azoic.preprocessing import AutoGrouper

    model = RiskGLM(family="poisson", link="log")
    if problem == "oversized_mapping":
        levels = [f"region_code_{i:05}" for i in range(2_400)]
        group = AutoGrouper(
            cols=["code"],
            fixed={
                "code": {
                    "groups": [{"level": level, "group": "same"} for level in levels],
                    "missing": "same",
                    "unseen": "same",
                }
            },
        )
        model = Pipeline([("group", group), ("model", model)])
        error = r"mappings\.mapping .*32,767"
    elif problem == "large_integer_labels":
        levels = pd.Categorical([10**16 + 1, 10**16 + 2] * 10)
        error = r"factors\.level .*15-digit"
    elif problem == "integer_valued_float_labels":
        levels = pd.Categorical([1.0, 2.5] * 10)
        error = r"factors\.level .*integer-valued float"
    else:
        levels = pd.Categorical([1.2345678901234567, 2.5] * 10)
        error = r"factors\.level .*float category label.*cannot round-trip exactly"
    model.fit(pd.DataFrame({"code": levels}), np.linspace(1, 2, len(levels)))
    out = tmp_path / "existing.xlsx"
    out.write_bytes(b"previous workbook")
    out.chmod(0o640)
    before = S_IMODE(out.stat().st_mode)

    def fail_if_opened(*args, **kwargs):
        pytest.fail("the workbook must be validated before opening the temporary file")

    monkeypatch.setattr("azoic.tariff.NamedTemporaryFile", fail_if_opened)
    with pytest.raises(ValueError, match=error):
        export_tariff(model, out, recalibrate=False)
    assert list(tmp_path.iterdir()) == [out]
    assert out.read_bytes() == b"previous workbook"
    assert S_IMODE(out.stat().st_mode) == before


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
@pytest.mark.parametrize("fail_chmod", [False, True])
def test_export_preserves_existing_workbook_permissions(tmp_path, monkeypatch, fail_chmod):
    model = RiskGLM(family="poisson", link="log").fit(
        pd.DataFrame({"x": np.arange(12, dtype=float)}), np.arange(1, 13, dtype=float)
    )
    out = tmp_path / "shared.xlsx"
    pd.DataFrame({"previous": [42]}).to_excel(out, index=False)
    out.chmod(0o664)
    before = out.read_bytes()
    if fail_chmod:

        def reject_permissions(self, mode):
            assert self != out and mode == 0o664
            raise OSError("injected chmod failure")

        monkeypatch.setattr(Path, "chmod", reject_permissions)
        with pytest.raises(OSError, match="injected chmod failure"):
            export_tariff(model, out, recalibrate=False)
        assert out.read_bytes() == before
    else:
        export_tariff(model, out, recalibrate=False)
        with pd.ExcelFile(out) as workbook:
            assert workbook.sheet_names == ["base_rate", "factors", "mappings"]
    assert S_IMODE(out.stat().st_mode) == 0o664
    assert list(tmp_path.iterdir()) == [out]


def test_distillation_preserves_generic_transforms_and_passthrough(tmp_path):
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import FunctionTransformer

    X = pd.DataFrame({"x": np.linspace(0, 10, 80), "exposure": 1.0})
    teacher = Pipeline(
        [
            ("skip", None),
            ("scale", FunctionTransformer(lambda frame: frame.assign(x=2 * frame["x"]))),
            ("pass", "passthrough"),
            ("model", RiskGBM(exposure_col="exposure", n_estimators=10, n_jobs=1)),
        ]
    ).fit(X.iloc[:60], np.exp(X["x"].iloc[:60] / 10))
    original = X.copy(deep=True)
    student = distill_gbm(teacher, X.iloc[:60], X.iloc[60:])
    pd.testing.assert_frame_equal(X, original)
    assert student.named_steps["scale"] is not teacher.named_steps["scale"]
    np.testing.assert_allclose(student[:-1].transform(X)["x"], 2 * X["x"])
    rates = student.predict(X.iloc[60:])
    assert rates.shape == (20,) and np.isfinite(rates).all() and (rates > 0).all()
    assert student.distillation_metrics_["student_teacher_total_ratio"] == pytest.approx(
        np.dot(rates, X["exposure"].iloc[60:])
        / np.dot(teacher.predict(X.iloc[60:]), X["exposure"].iloc[60:])
    )
    with pytest.raises(ValueError, match="unsupported preprocessing step 'scale'"):
        export_tariff(student, tmp_path / "unsupported.xlsx", recalibrate=False)
    assert not list(tmp_path.iterdir())


def test_most_exposed_levels_requires_the_exposure_column():
    from azoic.tariff import most_exposed_levels

    frame = make_synthetic_portfolio(n=300, seed=7)
    X = frame[["driver_age", "region", "exposure"]]
    glm = RiskGLM(family="poisson", link="log", exposure_col="exposure").fit(
        X, frame.claim_count / frame.exposure
    )
    assert set(most_exposed_levels(glm, X, "exposure")) == {"region"}
    with pytest.raises(ValueError, match="exposure"):
        most_exposed_levels(glm, X.drop(columns="exposure"), "exposure")
