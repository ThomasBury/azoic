"""Tests for TariffPlan: a named, dated business version of a typed tariff."""

from __future__ import annotations

import json
import os
import re
import shutil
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
