"""Frozen public acceptance tests for M75 tariff version ratios and base levels."""

import json
import math
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from azoic import (
    AutoGrouper,
    DatasetSpec,
    ExperimentConfig,
    ModelSpec,
    RiskGBM,
    RiskGLM,
    TariffPlan,
    distill_gbm,
    evaluate_final,
    export_production,
    export_tariff_json,
    load_tariff_json,
    refit_production,
    revise_run,
    revise_tariff,
    run_experiment,
)
from azoic.tariff import _document_id

INT_TWO = {"type": "int", "value": "2"}
TEXT_TWO = {"type": "str", "value": "2"}
INT_NINE = {"type": "int", "value": "9"}
ZERO = {"type": "int", "value": "0"}
BUSINESS = {
    "name": "Private motor",
    "version": "1.0",
    "effective_date": "2027-01-01",
    "line_of_business": "motor",
}
UNITS = {"grade": "category", "area": "category"}
EXPORT_CASES = {"grade": [2, 9], "area": ["east", "west"]}
DEFAULT_REFERENCES = {"grade": INT_NINE, "area": {"type": "str", "value": "west"}}
AGREEMENT_TOLERANCE = {"rtol": 1e-12, "atol": 0}


def _write_json(path, document):
    path.write_text(json.dumps(document, allow_nan=False), encoding="utf-8")
    return path


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _categorical(feature, reference, levels):
    return {
        "feature": feature,
        "reference": reference,
        "levels": [{"level": label, "factor": factor} for label, factor in levels],
    }


def _plan_document(base, cases, *, numeric=None, categorical=(), version="1.0"):
    numeric = numeric or {}
    tariff = {
        "format": "azoic.tariff.1",
        "model": None,
        "features": [
            *({"name": feature, "input_kind": "numeric", "unit": "units"} for feature in numeric),
            *(
                {"name": term["feature"], "input_kind": "typed_category", "unit": "category"}
                for term in categorical
            ),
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
            {"feature": feature, "log_coefficient": value} for feature, value in numeric.items()
        ],
        "categorical_terms": list(categorical),
        "transformations": [],
    }
    document = {
        **BUSINESS,
        "format": "azoic.tariff-plan.1",
        "version": version,
        "tariff": tariff,
        "agreement": {
            "format": "azoic.tariff.1",
            "cases": [
                {
                    "case": f"synthetic-{index}",
                    "input": inputs,
                    "exposure_years": 0.5,
                    "outcome": "rate",
                    "expected_rate": rate,
                    "expected_period_cost": rate * 0.5,
                }
                for index, (inputs, rate) in enumerate(cases)
            ],
        },
    }
    _set_ids(document)
    return document


def _set_ids(document):
    tariff = document["tariff"]
    tariff["tariff_id"] = _document_id(tariff, "tariff_id")
    document["agreement"]["tariff_id"] = tariff["tariff_id"]
    document["plan_id"] = _document_id(document, "plan_id")


def _assert_change(row, before, after, status, ratio):
    assert row["before"] == before
    assert row["after"] == after
    assert row["status"] == status
    assert "difference" not in row
    assert row["ratio"] == ratio


@pytest.mark.parametrize(
    ("before", "after", "status", "ratio"),
    [
        (0.0, 32.0, "changed", None),
        (32.0, 0.0, "changed", 0.0),
        (0.0, 0.0, "unchanged", None),
        (1e-308, 1e308, "changed", None),
    ],
    ids=["from-zero", "to-zero", "unchanged-zero", "overflow"],
)
def test_base_rate_ratio_handles_zero_and_overflow(tmp_path, before, after, status, ratio):
    old, new = (
        TariffPlan.load(
            _write_json(
                tmp_path / f"{version}.json",
                _plan_document(base, [({"x": ZERO}, base)], numeric={"x": 0.0}, version=version),
            )
        )
        for version, base in (("1.0", before), ("2.0", after))
    )
    comparison = old.compare_versions(new)
    _assert_change(comparison["base_rate"], before, after, status, ratio)
    json.dumps(comparison, allow_nan=False)


def test_numeric_ratios_use_log_differences_and_serialize(tmp_path):
    before = {
        "small": 0.01,
        "from_zero": 0.0,
        "unchanged": 0.0,
        "large": 1000.0,
        "delta_overflow": -1e308,
        "exp_overflow": 0.0,
        "removed": 0.25,
    }
    after = {
        "small": 0.02,
        "from_zero": 0.01,
        "unchanged": 0.0,
        "large": 1000.5,
        "delta_overflow": 1e308,
        "exp_overflow": 800.0,
        "added": 0.25,
    }
    old = TariffPlan.load(
        _write_json(
            tmp_path / "old.json",
            _plan_document(0.0, [(dict.fromkeys(before, ZERO), 0.0)], numeric=before),
        )
    )
    new = TariffPlan.load(
        _write_json(
            tmp_path / "new.json",
            _plan_document(
                32.0, [(dict.fromkeys(after, ZERO), 32.0)], numeric=after, version="2.0"
            ),
        )
    )
    comparison = old.compare_versions(new)
    rows = {row["feature"]: row for row in comparison["terms"]}
    expected = {
        "small": ("changed", pytest.approx(math.exp(0.01))),
        "from_zero": ("changed", pytest.approx(math.exp(0.01))),
        "unchanged": ("unchanged", 1.0),
        "large": ("changed", pytest.approx(math.exp(0.5))),
        "delta_overflow": ("changed", None),
        "exp_overflow": ("changed", None),
        "removed": ("removed", None),
        "added": ("added", None),
    }
    assert rows.keys() == expected.keys()
    for feature, (status, ratio) in expected.items():
        _assert_change(rows[feature], before.get(feature), after.get(feature), status, ratio)
    assert comparison["references"] == []
    json.dumps(comparison, allow_nan=False)


def test_categorical_ratios_and_sorted_typed_references(tmp_path):
    before_terms = [
        _categorical("zone", INT_NINE, [(INT_NINE, 1.0), (INT_TWO, 1e-308)]),
        _categorical("grade", INT_TWO, [(INT_TWO, 0.5), (TEXT_TWO, 2.0), (INT_NINE, 1.0)]),
        _categorical("band", INT_TWO, [(INT_TWO, 1.0)]),
    ]
    after_terms = [
        _categorical("zone", INT_NINE, [(INT_NINE, 1.0), (INT_TWO, 1e308)]),
        _categorical("grade", TEXT_TWO, [(INT_TWO, 0.6), (TEXT_TWO, 2.1)]),
        _categorical("area", INT_NINE, [(INT_NINE, 1.0)]),
    ]
    quote = {"grade": INT_TWO, "zone": INT_NINE}
    before = _plan_document(
        32.0,
        [({**quote, "band": INT_TWO, "area": ZERO}, 16.0)],
        numeric={"area": 0.0},
        categorical=before_terms,
    )
    after = _plan_document(
        32.0,
        [({**quote, "area": INT_NINE, "band": ZERO}, 19.2)],
        numeric={"band": 0.0},
        categorical=after_terms,
        version="2.0",
    )
    old = TariffPlan.load(_write_json(tmp_path / "before.json", before))
    new = TariffPlan.load(_write_json(tmp_path / "after.json", after))

    comparison = old.compare_versions(new)
    assert comparison["references"] == [
        {"feature": "area", "before": None, "after": INT_NINE, "changed": True},
        {"feature": "band", "before": INT_TWO, "after": None, "changed": True},
        {"feature": "grade", "before": INT_TWO, "after": TEXT_TWO, "changed": True},
        {"feature": "zone", "before": INT_NINE, "after": INT_NINE, "changed": False},
    ]
    _assert_change(comparison["base_rate"], 32.0, 32.0, "unchanged", 1.0)
    rows = {
        (row["feature"], row["level"]["type"], row["level"]["value"]): row
        for row in comparison["terms"]
        if row["kind"] == "categorical"
    }
    expected = [
        ("grade", INT_TWO, 0.5, 0.6, "changed", 1.2),
        ("grade", TEXT_TWO, 2.0, 2.1, "changed", 1.05),
        ("grade", INT_NINE, 1.0, None, "removed", None),
        ("area", INT_NINE, None, 1.0, "added", None),
        ("band", INT_TWO, 1.0, None, "removed", None),
        ("zone", INT_TWO, 1e-308, 1e308, "changed", None),
        ("zone", INT_NINE, 1.0, 1.0, "unchanged", 1.0),
    ]
    assert len(rows) == len(expected)
    for feature, label, old_value, new_value, status, ratio in expected:
        _assert_change(
            rows[feature, label["type"], label["value"]], old_value, new_value, status, ratio
        )
    json.dumps(comparison, allow_nan=False)


@pytest.fixture
def grade_plan_document():
    return _plan_document(
        64.0,
        [({"grade": INT_TWO}, 64.0), ({"grade": INT_NINE}, 128.0)],
        categorical=[_categorical("grade", INT_TWO, [(INT_TWO, 1.0), (INT_NINE, 2.0)])],
    )


def test_rebased_versions_keep_prices_and_compare_stored_factors(tmp_path, grade_plan_document):
    old = TariffPlan.load(_write_json(tmp_path / "original.json", grade_plan_document))
    rebased = _plan_document(
        128.0,
        [({"grade": INT_TWO}, 64.0), ({"grade": INT_NINE}, 128.0)],
        categorical=[_categorical("grade", INT_NINE, [(INT_TWO, 0.5), (INT_NINE, 1.0)])],
        version="2.0",
    )
    new = TariffPlan.load(_write_json(tmp_path / "rebased.json", rebased))
    new = TariffPlan.load(new.save(tmp_path / "rebased.yaml"))
    assert new.to_dict() == rebased

    quotes = pd.DataFrame({"grade": [2, 9], "years": [0.5, 0.5]})
    old_scores = old.score(quotes, exposure_col="years")
    new_scores = new.score(quotes, exposure_col="years")
    columns = ["predicted_rate", "predicted_period_cost"]
    np.testing.assert_allclose(
        old_scores[columns], [[64.0, 32.0], [128.0, 64.0]], **AGREEMENT_TOLERANCE
    )
    np.testing.assert_allclose(new_scores[columns], old_scores[columns], **AGREEMENT_TOLERANCE)

    comparison = old.compare_versions(new)
    assert comparison["references"] == [
        {"feature": "grade", "before": INT_TWO, "after": INT_NINE, "changed": True}
    ]
    _assert_change(comparison["base_rate"], 64.0, 128.0, "changed", 2.0)
    rows = {row["level"]["value"]: row for row in comparison["terms"]}
    assert rows.keys() == {"2", "9"}
    _assert_change(rows["2"], 1.0, 0.5, "changed", 0.5)
    _assert_change(rows["9"], 2.0, 1.0, "changed", 0.5)


def _set_grade_reference(document, reference):
    term = document["tariff"]["categorical_terms"][0]
    if reference is None:
        del term["reference"]
    else:
        term["reference"] = reference
    _set_ids(document)


@pytest.mark.parametrize("reference", [None, ZERO, TEXT_TWO], ids=["missing", "outside", "type"])
@pytest.mark.parametrize("plan", [False, True], ids=["standalone", "plan"])
def test_python_loaders_reject_invalid_reference(tmp_path, grade_plan_document, reference, plan):
    _set_grade_reference(grade_plan_document, reference)
    loader = TariffPlan.load if plan else load_tariff_json
    document = grade_plan_document if plan else grade_plan_document["tariff"]
    path = _write_json(tmp_path / "invalid.json", document)
    with pytest.raises(ValueError):
        loader(path)


def test_reference_only_edit_changes_tariff_identity_but_not_scores(tmp_path, grade_plan_document):
    original = TariffPlan.load(_write_json(tmp_path / "before.json", grade_plan_document))
    changed = deepcopy(grade_plan_document)
    tariff = changed["tariff"]
    tariff["categorical_terms"][0]["reference"] = INT_NINE
    with pytest.raises(ValueError):
        load_tariff_json(_write_json(tmp_path / "stale.json", tariff))

    _set_ids(changed)
    new = TariffPlan.load(_write_json(tmp_path / "after.json", changed))
    assert new.tariff_id != original.tariff_id
    scorer = load_tariff_json(_write_json(tmp_path / "fresh.json", tariff))
    quotes = pd.DataFrame({"grade": [2, 9], "years": [0.5, 0.5]})
    expected = original.score(quotes, exposure_col="years")
    for version in (new, scorer):
        pd.testing.assert_frame_equal(
            version.score(quotes, exposure_col="years"), expected, **AGREEMENT_TOLERANCE
        )


def _verify_with_node(directory, document):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable")
    for name in ("tariff", "agreement"):
        _write_json(directory / f"{name}.json", document[name])
    script = Path(__file__).with_name("verify_tariff.mjs").resolve()
    return subprocess.run([node, str(script), str(directory)], capture_output=True, text=True)


def test_node_agrees_with_quotes_at_and_away_from_reference(tmp_path, grade_plan_document):
    _set_grade_reference(grade_plan_document, INT_NINE)
    result = _verify_with_node(tmp_path, grade_plan_document)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("reference", [None, ZERO, TEXT_TWO], ids=["missing", "outside", "type"])
def test_node_rejects_invalid_reference(tmp_path, grade_plan_document, reference):
    _set_grade_reference(grade_plan_document, reference)
    result = _verify_with_node(tmp_path, grade_plan_document)
    assert result.returncode != 0


@pytest.fixture
def portfolio():
    grade = pd.Categorical([2, 2, 2, 9] * 24, categories=[9, 2], ordered=True)
    area = pd.Categorical((["east"] * 4 + ["west"] * 4) * 12, ["west", "east"], ordered=True)
    return pd.DataFrame(
        {
            "grade": grade,
            "area": area,
            "years": 0.5,
            "claim_amount": np.where(grade == 9, 16.0, 32.0),
            "record_id": np.arange(len(grade)),
        }
    )


def _with_grouping(estimator):
    grouper = AutoGrouper(
        cols=["grade"],
        fixed={
            "grade": {
                "groups": [{"level": 9, "group": "zoned"}, {"level": 2, "group": "standard"}],
                "missing": "standard",
                "unseen": "standard",
            }
        },
    )
    return Pipeline([("group", grouper), ("rate", estimator)])


def _export(estimator, out):
    return export_tariff_json(estimator, out, cases=pd.DataFrame(EXPORT_CASES), feature_units=UNITS)


def _assert_exported_references(path, expected):
    tariff = _read_json(path)
    agreement = _read_json(path.with_name("agreement.json"))
    assert tariff["format"] == agreement["format"] == "azoic.tariff.1"
    assert agreement["tariff_id"] == tariff["tariff_id"]
    terms = {row["feature"]: row for row in tariff["categorical_terms"]}
    assert {feature: row["reference"] for feature, row in terms.items()} == expected
    return terms


@pytest.mark.parametrize("pipeline", [False, True], ids=["direct", "pipeline"])
@pytest.mark.parametrize("distilled", [False, True], ids=["fitted", "distilled"])
def test_export_writes_glums_first_model_levels(tmp_path, portfolio, pipeline, distilled):
    X = portfolio[[*UNITS, "years"]]
    train, validation = X.iloc[:72], X.iloc[72:]
    y = portfolio.claim_amount.iloc[:72] / train.years
    if distilled:
        model = RiskGBM(
            objective="poisson",
            exposure_col="years",
            n_estimators=5,
            min_child_samples=5,
            random_state=42,
        )
    else:
        model = RiskGLM(family="poisson", link="log", exposure_col="years")
    estimator = _with_grouping(model) if pipeline else model
    estimator.fit(train, y)
    if distilled:
        estimator = distill_gbm(estimator, train, validation)
    expected = DEFAULT_REFERENCES.copy()
    if pipeline:
        expected["grade"] = {"type": "str", "value": "zoned"}
    _assert_exported_references(_export(estimator, tmp_path / "typed"), expected)


def test_revision_keeps_changed_factor_at_the_exported_reference(tmp_path, portfolio):
    X = portfolio[[*UNITS, "years"]]
    fitted = RiskGLM(family="poisson", link="log", exposure_col="years").fit(
        X, portfolio.claim_amount / X.years
    )
    revised = revise_tariff(
        fitted,
        [{"feature": "grade", "level": 9, "factor": 4.0, "reason": "Approved"}],
        recalibrate=False,
    )
    old = TariffPlan.from_export(_export(fitted, tmp_path / "old"), **BUSINESS)
    path = _export(revised, tmp_path / "revised")
    term = _assert_exported_references(path, DEFAULT_REFERENCES)["grade"]
    assert next(row["factor"] for row in term["levels"] if row["level"] == INT_NINE) == 4.0
    new = TariffPlan.from_export(path, **{**BUSINESS, "version": "2.0"})
    comparison = old.compare_versions(new)
    base = old.to_dict()["tariff"]["base_rate"]
    _assert_change(comparison["base_rate"], base, base, "unchanged", 1.0)
    row = next(row for row in comparison["terms"] if row["level"] == INT_NINE)
    _assert_change(row, 1.0, 4.0, "changed", 4.0)
    quote = pd.DataFrame({"grade": [9], "area": ["west"], "years": [0.5]})
    price = new.score(quote, exposure_col="years")
    np.testing.assert_allclose(price.predicted_rate, [base * 4.0], **AGREEMENT_TOLERANCE)


@pytest.fixture(params=[False, True], ids=["fitted", "revised"])
def production_candidate(portfolio, request):
    development, final = portfolio.iloc[:72], portfolio.iloc[72:]
    config = ExperimentConfig(
        data_path="unused.parquet",
        spec=DatasetSpec(target="claim_amount", exposure="years", id_col="record_id"),
        features=list(UNITS),
        models={"glm": ModelSpec(params={"family": "poisson", "link": "log"})},
        random_state=42,
    )
    run, models = run_experiment(config, df=development, return_estimators=True)
    if request.param:
        run, models = revise_run(
            run,
            models,
            model="glm",
            df=development,
            replacements=[{"feature": "grade", "level": 9, "factor": 4.0, "reason": "Approved"}],
            recalibrate=False,
        )
    evaluated = evaluate_final(
        run,
        models,
        model="glm",
        df=final,
        final_test_ids=final.record_id.tolist(),
        rationale="Frozen selection",
    )
    return refit_production(evaluated, models, df=portfolio, rationale="Approved refit")


def test_production_json_writes_glums_first_levels(tmp_path, production_candidate):
    run, fitted = production_candidate
    path = export_production(
        run,
        fitted,
        cases=pd.DataFrame(EXPORT_CASES),
        feature_units=UNITS,
        out=tmp_path / "json",
        format="json",
    )
    _assert_exported_references(path, DEFAULT_REFERENCES)


def test_production_workbook_records_the_default_level(tmp_path, production_candidate):
    run, fitted = production_candidate
    path = export_production(
        run,
        fitted,
        cases=pd.DataFrame(EXPORT_CASES),
        feature_units=UNITS,
        out=tmp_path / "bundle",
    )
    mappings = pd.read_excel(
        path.with_name("tariff.xlsx"), sheet_name="mappings", dtype={"reference_level": str}
    )
    references = mappings.set_index("feature")["reference_level"].dropna()
    assert references.to_dict() == {"grade": "9", "area": "west"}


def test_tariff_and_plan_schemas_require_a_typed_reference(tmp_path, portfolio):
    validator = pytest.importorskip("jsonschema").Draft202012Validator
    X = portfolio[[*UNITS, "years"]]
    fitted = RiskGLM(family="poisson", link="log", exposure_col="years").fit(
        X, portfolio.claim_amount / X.years
    )
    path = _export(fitted, tmp_path / "typed")
    tariff = _read_json(path)
    plan = TariffPlan.from_export(path, **BUSINESS).to_dict()
    schemas = [
        (_read_json(path.with_name("tariff.schema.json")), tariff, tariff),
        (TariffPlan.json_schema(), plan, plan["tariff"]),
    ]
    for schema, document, embedded_tariff in schemas:
        check = validator(schema)
        check.validate(document)
        term = embedded_tariff["categorical_terms"][0]
        term.pop("reference", None)
        assert not check.is_valid(document)
        term["reference"] = 9
        assert not check.is_valid(document)
