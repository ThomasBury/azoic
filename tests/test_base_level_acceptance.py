"""Frozen public acceptance tests for M77: choose base levels on every export path."""

import json
import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

import azoic
from azoic import (
    AutoGrouper,
    DatasetSpec,
    ExperimentConfig,
    ModelSpec,
    PreprocessingSpec,
    RevisedTariff,
    RiskGLM,
    evaluate_final,
    export_production,
    export_tariff,
    export_tariff_json,
    extract_tariff,
    load_tariff_json,
    refit_production,
    revise_run,
    revise_tariff,
    run_experiment,
)
from tests.conftest import make_synthetic_portfolio

N_ROWS = 1200
DEVELOPMENT = 960
FEATURES = ["driver_age", "vehicle_age", "region", "vehicle_brand", "zone", "code", "garage"]
UNITS = {
    "driver_age": "years",
    "vehicle_age": "years",
    **dict.fromkeys(["region", "vehicle_brand", "zone", "code", "garage"], "category"),
}
# Each choice equals (==) a level of another feature's type: 1, "1" and True.
TYPED_CHOICE = {"zone": 1, "code": "1", "garage": True}
TOLERANCE = {"rtol": 1e-12, "atol": 0}
CONFIG = ExperimentConfig(
    data_path="unused.parquet",
    spec=DatasetSpec(
        target="claim_amount",
        exposure="exposure",
        claim_count="claim_count",
        id_col="record_id",
        currency="EUR",
    ),
    features=FEATURES,
    preprocessing=PreprocessingSpec(
        binner={"cols": ["driver_age"], "max_bins": 3},
        grouper={"cols": ["vehicle_brand"], "max_groups": 2},
    ),
    models={"glm": ModelSpec(params={"family": "tweedie", "link": "log"})},
    random_state=42,
)


# --------------------------------------------------------------------------- fixtures


@pytest.fixture(scope="module")
def portfolio():
    frame = make_synthetic_portfolio(n=N_ROWS, seed=42)
    rng = np.random.default_rng(42)
    return frame.assign(
        zone=pd.Categorical(rng.choice([2, 1, 3], N_ROWS).tolist(), categories=[2, 1, 3]),
        code=pd.Categorical(rng.choice(["0", "1"], N_ROWS).tolist(), categories=["0", "1"]),
        garage=pd.Categorical(rng.choice([False, True], N_ROWS).tolist(), categories=[False, True]),
        record_id=np.arange(N_ROWS),
    )


@pytest.fixture(scope="module")
def development(portfolio):
    return portfolio.iloc[:DEVELOPMENT]


@pytest.fixture(scope="module")
def quotes(portfolio):
    return portfolio.iloc[DEVELOPMENT : DEVELOPMENT + 60]


@pytest.fixture(scope="module")
def direct(development):
    glm = RiskGLM(family="tweedie", link="log", exposure_col="exposure", tweedie_power=1.5)
    y = (development.claim_amount / development.exposure).to_numpy(dtype=float)
    return glm.fit(development[[*FEATURES, "exposure"]], y)


@pytest.fixture(scope="module")
def developed(development):
    return run_experiment(CONFIG, df=development, return_estimators=True)


@pytest.fixture(scope="module")
def pipeline(developed):
    return developed[1]["glm"]


def _to_production(portfolio, run, models):
    final = portfolio.iloc[DEVELOPMENT:]
    evaluated = evaluate_final(
        run,
        models,
        model="glm",
        df=final,
        final_test_ids=final.record_id.tolist(),
        rationale="Frozen selection",
    )
    return refit_production(evaluated, models, df=portfolio, rationale="Approved refit")


@pytest.fixture(scope="module")
def production(portfolio, developed):
    return _to_production(portfolio, *developed)


@pytest.fixture(scope="module")
def revised_development(development, developed, pipeline):
    run, models = developed
    return revise_run(
        run,
        models,
        model="glm",
        df=development,
        replacements=[_replacement(pipeline)],
        recalibrate=False,
    )


@pytest.fixture(scope="module")
def revised_production(portfolio, revised_development):
    return _to_production(portfolio, *revised_development)


@pytest.fixture(scope="module")
def rebased_development(development, developed, pipeline):
    run, models = developed
    return revise_run(
        run,
        models,
        model="glm",
        df=development,
        replacements=[_replacement(pipeline)],
        reference=_partial(pipeline),
    )


@pytest.fixture(scope="module")
def rebased_production(portfolio, rebased_development):
    return _to_production(portfolio, *rebased_development)


# --------------------------------------------------------------------------- helpers


def _glm(estimator):
    if isinstance(estimator, RevisedTariff):
        estimator = estimator.source
    return estimator[-1] if isinstance(estimator, Pipeline) else estimator


def _levels(estimator):
    return {
        feature: list(levels)
        for feature, levels in extract_tariff(_glm(estimator))["categorical"].items()
    }


def _first_levels(estimator):
    return {feature: levels[0] for feature, levels in _levels(estimator).items()}


def _alternate(estimator):
    """A non-default level for every categorical model input."""
    return {
        feature: TYPED_CHOICE.get(feature, levels[1])
        for feature, levels in _levels(estimator).items()
    }


def _partial(estimator):
    """A non-default level for some categorical model inputs only."""
    return {"region": _levels(estimator)["region"][1], "zone": 1}


def _replacement(estimator):
    level = _levels(estimator)["region"][2]
    return {"feature": "region", "level": level, "factor": 1.5, "reason": "Approved"}


def _typed(mapping):
    return {key: (type(value), value) for key, value in mapping.items()}


def _with_reference(reference):
    return {} if reference is None else {"reference": reference}


def _cases(portfolio):
    return portfolio[FEATURES].iloc[:4]


def _rates(estimator, frame):
    return np.asarray(estimator.predict(frame[list(estimator.feature_names_in_)]), dtype=float)


def _model_inputs(estimator, frame):
    source = estimator.source if isinstance(estimator, RevisedTariff) else estimator
    if isinstance(source, Pipeline):
        return source[:-1].transform(frame[list(source.feature_names_in_)])
    return frame


def _region_quotes(quotes, level):
    return quotes.assign(region=pd.Series([level] * len(quotes), index=quotes.index, dtype=object))


def _export_json(estimator, out, portfolio, reference=None):
    return export_tariff_json(
        estimator,
        out,
        cases=_cases(portfolio),
        feature_units=UNITS,
        **_with_reference(reference),
    )


def _export_production(candidate, out, portfolio, *, format, reference=None):
    run, models = candidate
    return export_production(
        run,
        models,
        cases=_cases(portfolio),
        feature_units=UNITS,
        out=out,
        format=format,
        **_with_reference(reference),
    )


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _label(value):
    """Decode a typed `{"type", "value"}` label, or a plain JSON scalar."""
    if not isinstance(value, dict):
        return value
    return {"int": int, "float": float, "str": str, "bool": bool}[value["type"]](value["value"])


def _json_references(path):
    terms = _read_json(path)["categorical_terms"]
    return {term["feature"]: _label(term["reference"]) for term in terms}


def _json_rates(path, quotes):
    scores = load_tariff_json(path).score(quotes, exposure_col="exposure")
    return scores["predicted_rate"].to_numpy()


def _agreement_rates(path):
    cases = _read_json(Path(path).with_name("agreement.json"))["cases"]
    return {case["case"]: case["expected_rate"] for case in cases if case["outcome"] == "rate"}


def _sheets(path):
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True)
    try:
        sheets = {}
        for name in ("base_rate", "factors", "mappings"):
            header, *rows = book[name].iter_rows(values_only=True)
            sheets[name] = [dict(zip(header, row, strict=True)) for row in rows]
    finally:
        book.close()
    return sheets


def _workbook_references(path):
    return {
        row["feature"]: row["reference_level"]
        for row in _sheets(path)["mappings"]
        if row["role"] == "categorical"
    }


def _workbook_rates(path, inputs):
    """Price model-input rows from the workbook's base rate and typed factor cells."""
    sheets = _sheets(path)
    base = sheets["base_rate"][0]["base_rate"]
    factors = sheets["factors"]
    categorical = {row["feature"] for row in factors if row["level"] != "_per_unit"}
    rates = []
    for values in inputs.astype(object).to_dict("records"):
        rate, matched = base, set()
        for row in factors:
            value = values[row["feature"]]
            if isinstance(value, np.generic):
                value = value.item()
            if row["level"] == "_per_unit":
                rate *= math.exp(row["log_coefficient"] * float(value))
            elif type(value) is type(row["level"]) and value == row["level"]:
                rate *= row["multiplicative_factor"]
                matched.add(row["feature"])
        assert matched == categorical
        rates.append(rate)
    return np.asarray(rates)


def _node_verifies(directory):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable")
    script = Path(__file__).with_name("verify_tariff.mjs").resolve()
    result = subprocess.run(
        [node, str(script), str(directory)], cwd=directory, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


# --------------------------------------------------------------------------- export paths


@pytest.mark.parametrize("source", ["direct", "pipeline"])
def test_typed_tariff_prices_do_not_depend_on_reference(
    tmp_path, portfolio, quotes, direct, pipeline, source
):
    estimator = direct if source == "direct" else pipeline
    expected = _rates(estimator, quotes)
    default = _export_json(estimator, tmp_path / "default", portfolio)
    assert _typed(_json_references(default)) == _typed(_first_levels(estimator))
    np.testing.assert_allclose(_json_rates(default, quotes), expected, **TOLERANCE)

    reference = _alternate(estimator)
    rebased = _export_json(estimator, tmp_path / "rebased", portfolio, reference)
    assert _typed(_json_references(rebased)) == _typed(reference)
    assert _read_json(default)["base_rate"] != _read_json(rebased)["base_rate"]
    np.testing.assert_allclose(_json_rates(rebased, quotes), expected, **TOLERANCE)


@pytest.mark.parametrize("recalibrate", [False, True], ids=["structural", "recalibrated"])
@pytest.mark.parametrize("source", ["direct", "pipeline"])
def test_workbook_prices_do_not_depend_on_reference(
    tmp_path, development, quotes, direct, pipeline, source, recalibrate
):
    estimator = direct if source == "direct" else pipeline
    reference = _alternate(estimator)
    calibration = {}
    if recalibrate:
        calibration = {
            "X": development[list(estimator.feature_names_in_)],
            "y": development.claim_amount,
            "exposure_col": "exposure",
        }
    paths = [tmp_path / "default.xlsx", tmp_path / "rebased.xlsx"]
    export_tariff(estimator, paths[0], recalibrate=recalibrate, **calibration)
    export_tariff(estimator, paths[1], recalibrate=recalibrate, reference=reference, **calibration)

    assert _workbook_references(paths[1]) == {f: str(level) for f, level in reference.items()}
    inputs = _model_inputs(estimator, quotes)
    np.testing.assert_allclose(
        _workbook_rates(paths[1], inputs), _workbook_rates(paths[0], inputs), **TOLERANCE
    )


def test_production_json_prices_do_not_depend_on_reference(tmp_path, portfolio, quotes, production):
    _, models = production
    expected = _rates(models["glm"], quotes)
    default = _export_production(production, tmp_path / "default", portfolio, format="json")
    assert _typed(_json_references(default)) == _typed(_first_levels(models["glm"]))
    np.testing.assert_allclose(_json_rates(default, quotes), expected, **TOLERANCE)

    reference = _alternate(models["glm"])
    rebased = _export_production(
        production, tmp_path / "rebased", portfolio, format="json", reference=reference
    )
    assert _typed(_json_references(rebased)) == _typed(reference)
    np.testing.assert_allclose(_json_rates(rebased, quotes), expected, **TOLERANCE)


@pytest.mark.parametrize("choice", ["default", "rebased"])
def test_production_bundle_json_reference_equals_workbook_reference_level(
    tmp_path, portfolio, quotes, production, choice
):
    _, models = production
    reference = None if choice == "default" else _alternate(models["glm"])
    path = _export_production(
        production, tmp_path / "bundle", portfolio, format="bundle", reference=reference
    )

    workbook = path.with_name("tariff.xlsx")
    np.testing.assert_allclose(
        _workbook_rates(workbook, _model_inputs(models["glm"], quotes)),
        _rates(models["glm"], quotes),
        **TOLERANCE,
    )
    recorded = {
        term["feature"]: _label(term["reference"]) for term in _read_json(path)["categorical_terms"]
    }
    assert _typed(recorded) == _typed(reference or _first_levels(models["glm"]))
    assert _workbook_references(workbook) == {f: str(level) for f, level in recorded.items()}


# --------------------------------------------------------------------------- invalid references

BAD_REFERENCES = {
    "numeric-input": {"vehicle_age": 1.0},
    "unknown-feature": {"postcode": "1000"},
    "raw-value-of-binned-input": {"driver_age": 40},
    "absent-level": {"region": "atlantis"},
    "int-as-text": {"zone": "1"},
    "int-as-bool": {"zone": True},
    "int-as-float": {"zone": 1.0},
    "text-as-int": {"code": 1},
    "text-as-bool": {"code": True},
    "bool-as-int": {"garage": 1},
    "bool-as-text": {"garage": "True"},
}
PATHS = [
    "extract_tariff",
    "export_tariff",
    "export_tariff_json",
    "production-bundle",
    "production-json",
    "revise_tariff",
    "revise_run",
]


def _attempt(path, reference, *, tmp_path, portfolio, candidate, production):
    run, models = candidate
    estimator = models["glm"]
    if path == "extract_tariff":
        extract_tariff(_glm(estimator), reference=reference)
    elif path == "export_tariff":
        export_tariff(estimator, tmp_path / "tariff.xlsx", recalibrate=False, reference=reference)
    elif path == "export_tariff_json":
        _export_json(estimator, tmp_path / "typed", portfolio, reference)
    elif path.startswith("production-"):
        _export_production(
            production,
            tmp_path / "handoff",
            portfolio,
            format=path.removeprefix("production-"),
            reference=reference,
        )
    elif path == "revise_tariff":
        revise_tariff(estimator, [], recalibrate=False, reference=reference)
    else:
        revise_run(
            run,
            models,
            model="glm",
            df=portfolio.iloc[:DEVELOPMENT],
            replacements=[],
            recalibrate=False,
            reference=reference,
        )


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("reference", BAD_REFERENCES.values(), ids=BAD_REFERENCES)
def test_invalid_reference_is_rejected_before_writing(
    tmp_path, portfolio, developed, production, path, reference
):
    with pytest.raises(ValueError):
        _attempt(
            path,
            reference,
            tmp_path=tmp_path,
            portfolio=portfolio,
            candidate=developed,
            production=production,
        )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("path", [p for p in PATHS if p != "extract_tariff"])
def test_revised_tariff_rejects_a_new_reference_before_writing(
    tmp_path, portfolio, pipeline, revised_development, revised_production, path
):
    with pytest.raises(ValueError):
        _attempt(
            path,
            _alternate(pipeline),
            tmp_path=tmp_path,
            portfolio=portfolio,
            candidate=revised_development,
            production=revised_production,
        )
    assert list(tmp_path.iterdir()) == []


# --------------------------------------------------------------------------- revisions


def test_revision_records_glums_first_levels_by_default(pipeline):
    revised = revise_tariff(pipeline, [], recalibrate=False)
    assert _typed(revised.revision["reference"]) == _typed(_first_levels(pipeline))


@pytest.mark.parametrize("recalibrate", [False, True], ids=["structural", "recalibrated"])
def test_revision_without_replacements_keeps_prices_across_references(
    development, quotes, pipeline, recalibrate
):
    calibration = {}
    if recalibrate:
        calibration = {"X": development, "y": development.claim_amount, "exposure_col": "exposure"}
    default = revise_tariff(pipeline, [], recalibrate=recalibrate, **calibration)
    rebased = revise_tariff(
        pipeline, [], recalibrate=recalibrate, reference=_alternate(pipeline), **calibration
    )

    np.testing.assert_allclose(rebased.predict(quotes), default.predict(quotes), **TOLERANCE)
    if not recalibrate:
        np.testing.assert_allclose(rebased.predict(quotes), _rates(pipeline, quotes), **TOLERANCE)


def test_revision_records_full_reference_and_exports_it(tmp_path, portfolio, quotes, pipeline):
    revised = revise_tariff(pipeline, [], recalibrate=False, reference=_partial(pipeline))
    expected = {**_first_levels(pipeline), **_partial(pipeline)}
    assert _typed(revised.revision["reference"]) == _typed(expected)

    path = _export_json(revised, tmp_path / "revised", portfolio)
    assert _typed(_json_references(path)) == _typed(expected)
    np.testing.assert_allclose(_json_rates(path, quotes), revised.predict(quotes), **TOLERANCE)


def test_same_replacement_under_two_references_prices_differently(quotes, pipeline):
    levels = _levels(pipeline)["region"]
    replacement = _replacement(pipeline)
    first = revise_tariff(pipeline, [replacement], recalibrate=False)
    np.testing.assert_allclose(
        first.predict(_region_quotes(quotes, levels[2])),
        1.5 * first.predict(_region_quotes(quotes, levels[0])),
        **TOLERANCE,
    )
    second = revise_tariff(
        pipeline, [replacement], recalibrate=False, reference={"region": levels[1]}
    )
    assert second.revision["reference"]["region"] == levels[1]
    assert second.revision["changes"][0]["factor"] == 1.5
    np.testing.assert_allclose(
        second.predict(_region_quotes(quotes, levels[2])),
        1.5 * second.predict(_region_quotes(quotes, levels[1])),
        **TOLERANCE,
    )
    for level in levels[:2]:
        np.testing.assert_allclose(
            second.predict(_region_quotes(quotes, level)),
            first.predict(_region_quotes(quotes, level)),
            **TOLERANCE,
        )
    replaced = [revised.predict(_region_quotes(quotes, levels[2])) for revised in (first, second)]
    assert not np.allclose(*replaced, rtol=1e-6, atol=0)


def test_revising_again_keeps_the_earlier_reference(pipeline):
    rebased = revise_tariff(pipeline, [], recalibrate=False, reference=_partial(pipeline))
    again = revise_tariff(rebased, [_replacement(pipeline)], recalibrate=False)
    assert _typed(again.revision["reference"]) == _typed(rebased.revision["reference"])


def test_revise_run_records_reference_and_keeps_prices(development, quotes, developed, pipeline):
    run, models = developed
    revised_run, revised = revise_run(
        run,
        models,
        model="glm",
        df=development,
        replacements=[],
        recalibrate=False,
        reference=_partial(pipeline),
    )
    expected = _typed({**_first_levels(pipeline), **_partial(pipeline)})
    assert _typed(revised["glm"].revision["reference"]) == expected
    assert _typed(revised_run.models["glm"].revision["reference"]) == expected
    np.testing.assert_allclose(
        revised["glm"].predict(quotes), _rates(pipeline, quotes), **TOLERANCE
    )


def test_refit_keeps_the_revision_reference(
    tmp_path, portfolio, quotes, pipeline, rebased_production
):
    run, models = rebased_production
    expected = _typed({**_first_levels(pipeline), **_partial(pipeline)})
    assert _typed(models["glm"].revision["reference"]) == expected
    assert _typed(run.models["glm"].revision["reference"]) == expected

    levels = _levels(pipeline)["region"]
    np.testing.assert_allclose(
        models["glm"].predict(_region_quotes(quotes, levels[2])),
        1.5 * models["glm"].predict(_region_quotes(quotes, levels[1])),
        **TOLERANCE,
    )
    path = _export_production(rebased_production, tmp_path / "handoff", portfolio, format="json")
    assert _typed(_json_references(path)) == expected


# --------------------------------------------------------------------------- Node reader


@pytest.mark.parametrize("source", ["direct", "pipeline", "revised", "production"])
def test_node_reader_agrees_with_rebased_exports(
    tmp_path, portfolio, direct, pipeline, production, source
):
    def export(name, reference):
        out = tmp_path / name
        if source == "production":
            return _export_production(
                production, out, portfolio, format="json", reference=reference
            )
        if source == "revised":
            revised = revise_tariff(pipeline, [], recalibrate=False, **_with_reference(reference))
            return _export_json(revised, out, portfolio)
        return _export_json(direct if source == "direct" else pipeline, out, portfolio, reference)

    estimator = {"direct": direct, "production": production[1]["glm"]}.get(source, pipeline)
    default = export("default", None)
    if shutil.which("node") is not None:
        _node_verifies(default.parent)
    rebased = export("rebased", _alternate(estimator))
    expected = _agreement_rates(default)
    actual = _agreement_rates(rebased)
    assert actual.keys() == expected.keys()
    np.testing.assert_allclose(
        [actual[case] for case in expected], list(expected.values()), **TOLERANCE
    )
    _node_verifies(rebased.parent)


# --------------------------------------------------------------------------- most_exposed_levels


@pytest.fixture(scope="module")
def exposure_frame():
    """Grade 9 has the fewest rows but the most raw exposure; the areas tie."""
    rng = np.random.default_rng(42)
    blocks = [(9, 0.75, 4), (2, 0.25, 8), (5, 0.25, 8)] * 3
    rows = [
        (area, grade, exposure)
        for grade, exposure, count in blocks
        for area in ("west", "east")
        for _ in range(count // 2)
    ]
    area, grade, exposure = map(list, zip(*rows, strict=True))
    frame = pd.DataFrame(
        {
            "area": pd.Categorical(area, categories=["west", "east"]),
            "x": rng.normal(size=len(rows)),
            "grade": pd.Categorical(grade, categories=[9, 2, 5]),
            "exposure": exposure,
        }
    )
    rates = rng.poisson(2.0 * frame.exposure) / frame.exposure
    return frame, rates.to_numpy(dtype=float)


def _grouped(estimator):
    grouper = AutoGrouper(
        cols=["grade"],
        fixed={
            "grade": {
                "groups": [
                    {"level": 9, "group": "zoned"},
                    {"level": 2, "group": "standard"},
                    {"level": 5, "group": "standard"},
                ],
                "missing": "standard",
                "unseen": "standard",
            }
        },
    )
    return Pipeline([("group", grouper), ("rate", estimator)])


@pytest.mark.parametrize(
    ("grouped", "expected"),
    [(False, [("area", "west"), ("grade", 9)]), (True, [("area", "west"), ("grade", "standard")])],
    ids=["direct", "grouped-pipeline"],
)
def test_most_exposed_levels_matches_hand_computed_fixture(exposure_frame, grouped, expected):
    frame, rates = exposure_frame
    estimator = RiskGLM(family="poisson", link="log", exposure_col="exposure")
    if grouped:
        estimator = _grouped(estimator)
    estimator.fit(frame, rates)
    assert list(extract_tariff(_glm(estimator))["categorical"]["area"]) == ["west", "east"]

    levels = azoic.most_exposed_levels(estimator, frame, "exposure")
    assert [(feature, (type(level), level)) for feature, level in levels.items()] == [
        (feature, (type(level), level)) for feature, level in expected
    ]


def test_most_exposed_levels_follows_fitted_preprocessing(
    tmp_path, portfolio, development, pipeline
):
    X = development[list(pipeline.feature_names_in_)]
    inputs = _model_inputs(pipeline, X)
    expected = {}
    for feature, levels in _levels(pipeline).items():
        values = inputs[feature].astype(object).tolist()
        totals = [
            math.fsum(
                e
                for v, e in zip(values, X.exposure, strict=True)
                if type(v) is type(level) and v == level
            )
            for level in levels
        ]
        expected[feature] = levels[max(range(len(levels)), key=lambda i: (totals[i], -i))]
    order = [feature for feature in _glm(pipeline).feature_names_in_ if feature in expected]
    assert set(order) == set(expected)

    from azoic.tariff import most_exposed_levels

    assert azoic.most_exposed_levels is most_exposed_levels
    levels = most_exposed_levels(pipeline, X, "exposure")
    assert list(levels) == order
    assert _typed(levels) == _typed(expected)
    path = _export_json(pipeline, tmp_path / "most-exposed", portfolio, levels)
    assert _typed(_json_references(path)) == _typed(levels)


@pytest.mark.parametrize(
    "problem",
    ["unseen-level", "unseen-type", "empty", "zero", "below-one-day", "missing", "negative"],
)
def test_most_exposed_levels_rejects_invalid_portfolios(exposure_frame, problem):
    frame, rates = exposure_frame
    estimator = RiskGLM(family="poisson", link="log", exposure_col="exposure").fit(frame, rates)
    X = frame.copy()
    if problem.startswith("unseen"):
        level = 7 if problem == "unseen-level" else "9"
        X["grade"] = pd.Series([level, *frame.grade.iloc[1:]], index=frame.index, dtype=object)
    elif problem == "empty":
        X = frame.iloc[:0]
    else:
        value = {"zero": 0.0, "below-one-day": 0.5 / 366, "missing": np.nan, "negative": -1.0}
        X.loc[X.index[0], "exposure"] = value[problem]
    with pytest.raises(ValueError):
        azoic.most_exposed_levels(estimator, X, "exposure")
