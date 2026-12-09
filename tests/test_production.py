"""Final evidence belongs to the evaluated fit; production fits get fresh evidence."""

import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from azoic import (
    DatasetSpec,
    ExperimentConfig,
    ModelSpec,
    PreprocessingSpec,
    evaluate_final,
    export_production,
    export_tariff,
    load_run,
    refit_production,
    revise_run,
    run_experiment,
    save_run,
    split_portfolio,
    tariff_review,
)
from azoic.models import RiskGLM
from azoic.preprocessing import AutoBinner, AutoGrouper
from tests.conftest import make_synthetic_portfolio


@pytest.fixture
def journey():
    full = make_synthetic_portfolio(n=600).assign(record_id=np.arange(600))
    development, final = full.iloc[:480].copy(), full.iloc[480:].copy()
    config = ExperimentConfig(
        data_path="unused.parquet",
        spec=DatasetSpec(
            target="claim_amount",
            exposure="exposure",
            claim_count="claim_count",
            id_col="record_id",
            currency="EUR",
        ),
        features=["driver_age", "region"],
        preprocessing=PreprocessingSpec(
            binner={"cols": ["driver_age"], "max_bins": 3},
            grouper={"cols": ["region"], "max_groups": 2},
        ),
        models={"glm": ModelSpec(params={"family": "tweedie", "link": "log"})},
    )
    run, models = run_experiment(config, df=development, return_estimators=True)
    return full, development, final, run, models


def evaluated(journey):
    _, _, final, run, models = journey
    result = evaluate_final(
        run,
        models,
        model="glm",
        df=final,
        final_test_ids=final.record_id.tolist(),
        rationale="Frozen selection",
    )
    return result, models


def reject(*args, **kwargs):
    raise AssertionError("this operation must not fit or recalibrate")


def workbook_scorer(path):
    """Reconstruct prices from typed cells, independently of Azoic scorers."""
    from openpyxl import load_workbook

    def records(sheet):
        header, *rows = sheet.iter_rows()
        return [
            {
                name.value: ""
                if cell.data_type == "inlineStr" and cell.value is None
                else cell.value
                for name, cell in zip(header, row, strict=True)
            }
            for row in rows
        ]

    def scalar(row, field):
        value = row[f"{field}_value"]
        assert isinstance(value, str)
        kind = row[f"{field}_type"]
        if kind == "bool":
            return {"True": True, "False": False}[value]
        return {"str": str, "int": int, "float": float}[kind](value)

    workbook = load_workbook(path, read_only=True)
    try:
        (base,) = records(workbook["base_rate"])
        factors = records(workbook["factors"])
        mappings = records(workbook["mappings"])
    finally:
        workbook.close()
    assert base["scoring_rule_version"] == 3
    steps = {}
    for row in mappings:
        if row.get("record_type"):
            steps.setdefault((row["step"], row["feature"]), []).append(row)

    def score(values):
        values = values.copy()
        for (_, feature), rows in steps.items():
            routes = {}
            for row in rows:
                routes.setdefault(row["record_type"], []).append(row)
            if "bin_missing" in routes:
                missing = routes["bin_missing"][0]
                raw = values[feature]
                value = np.nan if pd.isna(raw) else float(raw)
                if np.isnan(value):
                    values[feature] = scalar(missing, "destination")
                else:
                    if not np.isfinite(value):
                        raise ValueError("nonfinite bin input")
                    edges = [scalar(row, "input") for row in routes.get("bin_edge", [])]
                    index = sum(
                        value > edge if missing["interval_closure"] == "right" else value >= edge
                        for edge in edges
                    )
                    values[feature] = scalar(routes["bin_label"][index], "destination")
            else:
                value = values[feature]
                destination = routes["group_missing" if pd.isna(value) else "group_unseen"][0]
                for row in routes.get("group", []):
                    level = scalar(row, "input")
                    if type(value) is type(level) and value == level:
                        destination = row
                        break
                values[feature] = scalar(destination, "destination")

        rate = base["base_rate"]
        for feature in dict.fromkeys(row["feature"] for row in factors):
            value = values[feature]
            rows = [row for row in factors if row["feature"] == feature]
            if rows[0]["application"] == "EXP(log_coefficient * value)":
                if pd.isna(value) or not np.isfinite(float(value)):
                    raise ValueError("nonfinite continuous input")
                rate *= np.exp(rows[0]["log_coefficient"] * float(value))
            else:
                for row in rows:
                    if type(value) is type(row["level"]) and value == row["level"]:
                        rate *= row["multiplicative_factor"]
                        break
                else:
                    raise ValueError("unknown categorical level")
        return rate

    return score


@pytest.mark.parametrize("handoff", ["standalone", "production"])
def test_workbooks_distinguish_typed_levels_and_swapped_fallbacks(
    journey, tmp_path, monkeypatch, handoff
):
    full, _, _, original, _ = journey
    level = np.resize([0, 1], len(full))
    full = full.assign(
        region=pd.Categorical.from_codes(level, categories=[2, "2"]),
        exposure=1.0,
        claim_count=1,
        claim_amount=np.where(level == 0, 100.0, 300.0),
    )
    development, final = full.iloc[:480], full.iloc[480:]
    exact_level = 3.123456789012345
    quotes = [
        {"region": value}
        for value in (2, "2", None, "unknown", 2.0, True, exact_level, False, "", "=ABC; X -> Y")
    ]
    frozen, workbooks = [], []
    candidates = {}
    for i, (missing, unseen) in enumerate([(2, "2"), ("2", 2)]):
        config = original.config.model_copy(deep=True)
        config.features = ["region"]
        config.preprocessing.binner = None
        config.preprocessing.grouper = {
            "cols": ["region"],
            "fixed": {
                "region": {
                    "groups": [
                        {"level": 2, "group": 2},
                        {"level": "2", "group": "2"},
                        {"level": exact_level, "group": 2},
                        {"level": False, "group": "2"},
                        {"level": "", "group": 2},
                        {"level": "=ABC; X -> Y", "group": "2"},
                    ],
                    "missing": missing,
                    "unseen": unseen,
                }
            },
        }
        run, models = run_experiment(config, df=development, return_estimators=True)
        candidates[str(i)] = (run, models)
        if handoff == "standalone":
            path = export_tariff(models["glm"], tmp_path / f"{i}.xlsx", recalibrate=False)
        else:
            run, models = evaluated((full, development, final, run, models))
            run, models = refit_production(run, models, df=full, rationale="Approved")
            spec = export_production(
                run,
                models,
                cases=pd.DataFrame(quotes),
                feature_units={"region": "category"},
                out=tmp_path / str(i),
            )
            path = spec.parent / "tariff.xlsx"
        frozen.append(models["glm"].predict(pd.DataFrame(quotes)))
        workbooks.append(path)

    assert frozen[0][1] > 2 * frozen[0][0]
    np.testing.assert_allclose(frozen[0][:2], frozen[1][:2], rtol=1e-12, atol=0)
    np.testing.assert_allclose(frozen[0][2:4], frozen[1][[3, 2]], rtol=1e-12, atol=0)
    assert frozen[0][2] != pytest.approx(frozen[1][2])
    for path, expected in zip(workbooks, frozen, strict=True):
        score = workbook_scorer(path)
        np.testing.assert_allclose(list(map(score, quotes)), expected, rtol=1e-12, atol=0)
    if handoff == "standalone":
        review = tariff_review(
            candidates,
            df=development,
            incumbent=development[["record_id"]].assign(rate=200.0),
            incumbent_rate="rate",
            out=tmp_path / "review",
        )
        mappings = pd.read_csv(review.parent / "mappings.csv").query("role == 'grouped'")
        assert mappings.set_index("candidate").missing_destination_type.to_dict() == {
            "0/glm": "int",
            "1/glm": "str",
        }
        assert mappings.set_index("candidate").unseen_destination_type.to_dict() == {
            "0/glm": "str",
            "1/glm": "int",
        }
    else:
        from azoic import tariff

        writer = tariff._write_tariff_workbook

        def swap_missing_type(path, sheets):
            mappings = sheets["mappings"]
            mappings.loc[mappings.record_type == "group_missing", "destination_type"] = "int"
            return writer(path, sheets)

        monkeypatch.setattr(tariff, "_write_tariff_workbook", swap_missing_type)
        before = {path: path.read_bytes() for path in tmp_path.glob("*/*")}
        with pytest.raises(ValueError, match="workbook rate disagrees for case 'synthetic-2'"):
            export_production(
                run,
                models,
                cases=pd.DataFrame(quotes),
                feature_units={"region": "category"},
                out=tmp_path / "corrupted",
            )
        assert {path.name for path in tmp_path.iterdir()} == {"0", "1"}
        assert {path: path.read_bytes() for path in before} == before


def test_final_evaluation_no_fit_or_recalibration_and_independent_metrics(journey, monkeypatch):
    import azoic.tariff
    from azoic.metrics import mean_tweedie_deviance

    _, _, final, run, models = journey
    for cls in (RiskGLM, AutoBinner, AutoGrouper):
        monkeypatch.setattr(cls, "fit", reject)
    monkeypatch.setattr(azoic.tariff, "recalibrate_for_total", reject)
    result, _ = evaluated(journey)
    assert not run.final_evaluation
    assert not result.production
    assert result.models["glm"].metrics == run.models["glm"].metrics
    rates = models["glm"].predict(final[list(models["glm"].feature_names_in_)])
    metrics = result.final_evaluation["metrics"]
    assert metrics["predicted_total"] == pytest.approx(np.dot(rates, final.exposure))
    assert metrics["op_ratio"] == pytest.approx(
        final.claim_amount.sum() / np.dot(rates, final.exposure)
    )
    assert metrics["deviance"] == pytest.approx(
        mean_tweedie_deviance(
            final.claim_amount / final.exposure, rates, sample_weight=final.exposure, power=1.5
        )
    )
    with pytest.raises(ValueError, match="unevaluated"):
        evaluate_final(
            result,
            models,
            model="glm",
            df=final,
            final_test_ids=final.record_id.tolist(),
            rationale="Again",
        )


@pytest.mark.parametrize("problem", ["overlap", "missing", "duplicate", "extra", "invalid"])
def test_final_membership_and_outcomes(journey, problem):
    _, _, final, run, models = journey
    final = final.copy()
    ids = final.record_id.tolist()
    if problem == "overlap":
        final.loc[final.index[0], "record_id"] = 0
        ids = final.record_id.tolist()
    elif problem == "missing":
        ids = ids[:-1]
    elif problem == "duplicate":
        ids.append(ids[0])
    elif problem == "extra":
        ids.append(999)
    else:
        final.loc[final.index[0], "exposure"] = 0
    with pytest.raises(ValueError):
        evaluate_final(run, models, model="glm", df=final, final_test_ids=ids, rationale="Selected")


def test_refit_freezes_mappings_and_keeps_holdout_with_predecessor(journey, monkeypatch):
    full, _, _, original, models = journey
    run, models = evaluated(journey)
    before = models["glm"].predict(full[list(models["glm"].feature_names_in_)])
    monkeypatch.setattr(AutoBinner, "fit", reject)
    monkeypatch.setattr(AutoGrouper, "fit", reject)
    production, fitted = refit_production(
        run, models, df=full.sample(frac=1, random_state=7), rationale="Approved full fit"
    )
    assert not production.final_evaluation
    assert production.production["predecessor_final_evaluation"] == run.final_evaluation
    assert production.n_test == 0 and production.n_train == len(full)
    assert all(key.endswith("_full") for key in production.models["glm"].metrics)
    for name in ("binner", "grouper"):
        old, new = models["glm"].named_steps[name], fitted["glm"].named_steps[name]
        pd.testing.assert_frame_equal(
            old.transform(full[list(old.feature_names_in_)]),
            new.transform(full[list(new.feature_names_in_)]),
        )
    np.testing.assert_array_equal(
        before, models["glm"].predict(full[list(models["glm"].feature_names_in_)])
    )
    assert not original.final_evaluation
    assert not np.array_equal(
        before, fitted["glm"].predict(full[list(fitted["glm"].feature_names_in_)])
    )


def test_refit_restores_saved_partition_categories_without_rounding(journey, tmp_path, monkeypatch):
    full, _, _, original, _ = journey
    full.index = pd.Index(np.arange(len(full)) * 7 + 11, name="policy_row")
    final_mask = full.record_id % 5 == 0
    full["region"] = pd.Categorical(
        np.where(final_mask, np.where(full.record_id % 2, "coastal", "rural"), "urban"),
        categories=["urban", "rural", "coastal", "unused"],
        ordered=True,
    )
    large = 2**63 + 1
    full["excluded_code"] = pd.Categorical.from_codes(
        np.where(full.record_id % 3 == 0, -1, final_mask.astype(int)),
        categories=pd.Index([large, large + 2], dtype="uint64"),
        ordered=True,
    )
    final_ids = full.loc[final_mask, "record_id"].tolist()
    development, final = split_portfolio(full, final_ids, id_col="record_id")
    final["region"] = final.region.cat.reorder_categories(["coastal", "rural"])
    assert development.region.cat.categories.tolist() == ["urban"]
    assert final.region.cat.categories.tolist() == ["coastal", "rural"]

    config = original.config.model_copy(deep=True)
    config.spec.excluded_cols = ["excluded_code"]
    config.preprocessing.grouper["fixed"] = {
        "region": {
            "groups": [{"level": level, "group": level} for level in ("urban", "rural", "coastal")],
            "missing": "rural",
            "unseen": "coastal",
        }
    }
    for name, frame in [("development", development), ("final", final)]:
        frame.to_pickle(tmp_path / f"{name}.pkl")
    development = pd.read_pickle(tmp_path / "development.pkl")
    final = pd.read_pickle(tmp_path / "final.pkl")
    artifact = tmp_path / "candidates.pkl"
    run, models = run_experiment(config, df=development, return_estimators=True)
    save_run(run, models, artifact)
    run, models = load_run(artifact)
    run, models = evaluated((full, development, final, run, models))
    save_run(run, models, artifact)
    run, models = load_run(artifact)

    production, fitted = refit_production(run, models, df=full, rationale="Approved")
    parts = [
        frame.assign(excluded_code=frame.excluded_code.astype(object).astype("UInt64"))
        for frame in (development, final)
    ]
    union = pd.concat(parts).loc[full.index]
    union.to_parquet(tmp_path / "lossless.parquet", index=True)
    restored, restored_models = refit_production(
        run, models, df=pd.read_parquet(tmp_path / "lossless.parquet"), rationale="Approved"
    )
    assert restored.data_fingerprint == production.data_fingerprint
    X = full[list(fitted["glm"].feature_names_in_)]
    np.testing.assert_allclose(
        fitted["glm"].predict(X), restored_models["glm"].predict(X), rtol=1e-12, atol=0
    )

    full.to_parquet(tmp_path / "rounded.parquet", index=True)
    monkeypatch.setattr("azoic.workflow._score_portfolio", reject)
    for lossy in (pd.concat([development, final]), pd.read_parquet(tmp_path / "rounded.parquet")):
        with pytest.raises(ValueError, match="categorical schema.*excluded_code"):
            refit_production(run, models, df=lossy, rationale="Approved")
    for changed in (
        full.reset_index(drop=True),
        full.iloc[:-1],
        full.assign(claim_amount=full.claim_amount * 2),
        full.assign(excluded_code=full.excluded_code.cat.remove_categories([large])),
    ):
        with pytest.raises(ValueError):
            refit_production(run, models, df=changed, rationale="Approved")


def test_refit_preserves_typed_values_when_categories_cannot_be_combined(journey):
    from azoic.workflow import _data_fingerprint

    full, development, final, original, _ = journey
    development["excluded_code"] = pd.Categorical([1] * len(development))
    final["excluded_code"] = pd.Categorical([1.0] * len(final))
    labels = pd.concat([frame.excluded_code.astype(object) for frame in (development, final)])
    assert set(map(type, labels)) == {int, float}
    full = full.assign(excluded_code=labels)
    config = original.config.model_copy(deep=True)
    config.spec.excluded_cols = ["excluded_code"]
    run, models = run_experiment(config, df=development, return_estimators=True)
    run, models = evaluated((full, development, final, run, models))

    production, _ = refit_production(run, models, df=full, rationale="Approved")

    assert production.data_fingerprint == _data_fingerprint(full)


def test_refit_rejects_object_label_type_change_with_same_fixed_group(journey, monkeypatch):
    full, _, _, previous, _ = journey
    full["region"] = np.resize(np.array([1, "1", "other"], dtype=object), len(full))
    config = previous.config.model_copy(deep=True)
    config.preprocessing.grouper["fixed"] = {
        "region": {
            "groups": [
                {"level": 1, "group": "one"},
                {"level": "1", "group": "one"},
                {"level": "other", "group": "other"},
            ],
            "missing": "other",
            "unseen": "other",
        }
    }
    development, final = full.iloc[:480], full.iloc[480:]
    run, models = run_experiment(config, df=development, return_estimators=True)
    run, models = evaluated((full, development, final, run, models))
    changed = full.copy()
    changed.loc[0, "region"] = "1"
    grouper = models["glm"].named_steps["grouper"]
    grouper_input = list(grouper.feature_names_in_)
    pd.testing.assert_frame_equal(
        grouper.transform(full[grouper_input]), grouper.transform(changed[grouper_input])
    )
    monkeypatch.setattr("azoic.workflow._score_portfolio", reject)
    with pytest.raises(ValueError, match="development rows must match the original fingerprint"):
        refit_production(run, models, df=changed, rationale="Approved")


@pytest.mark.parametrize(
    "problem",
    [
        "no_evaluation",
        "changed_fit",
        "missing_row",
        "changed_development",
        "changed_final",
        "changed_basis",
        "changed_settings",
    ],
)
def test_refit_rejects_changed_identity(journey, problem):
    full, _, _, original, _ = journey
    run, models = evaluated(journey)
    full = full.copy()
    if problem == "no_evaluation":
        run = original
    elif problem == "changed_fit":
        models["glm"].named_steps["model"].backend_.intercept_ += 1
    elif problem == "missing_row":
        full = full.iloc[:-1]
    elif problem == "changed_basis":
        run.config.spec.currency = "GBP"
    elif problem == "changed_settings":
        run.config.models["glm"].params["alpha"] = 0.5
    else:
        row = 0 if problem == "changed_development" else 599
        full.loc[row, "claim_amount"] += 1
    with pytest.raises(ValueError):
        refit_production(run, models, df=full, rationale="Approved")


def test_revisions_reapply_latest_factor_and_calibrate_once(journey):
    full, development, _, run, models = journey
    from azoic.tariff import extract_tariff

    tariff = extract_tariff(models["glm"].named_steps["model"])
    feature = "region"
    level = next(iter(tariff["categorical"][feature]))
    for factor in (1.1, 1.3):
        run, models = revise_run(
            run,
            models,
            model="glm",
            df=development,
            replacements=[
                {"feature": feature, "level": level, "factor": factor, "reason": "Approved"}
            ],
        )
    updated = (*journey[:3], run, models)
    run, models = evaluated(updated)
    production, fitted = refit_production(run, models, df=full, rationale="Approved")
    revision = fitted["glm"].revision
    assert len(revision["changes"]) == 1
    assert revision["changes"][0]["factor"] == 1.3
    assert fitted["glm"].tariff["categorical"][feature][level] == 1.3
    assert np.dot(fitted["glm"].predict(full), full.exposure) == pytest.approx(
        full.claim_amount.sum()
    )
    assert production.models["glm"].revision["calibration"]["n_rows"] == len(full)
    with pytest.raises(ValueError, match="before final"):
        revise_run(production, fitted, model="glm", df=full, replacements=[])


def test_refit_of_a_revision_without_recorded_reference_keeps_first_levels(journey, monkeypatch):
    import azoic.workflow
    from azoic.tariff import extract_tariff

    full, development, _, run, models = journey
    first = extract_tariff(models["glm"].named_steps["model"])["reference"]
    level = list(extract_tariff(models["glm"].named_steps["model"])["categorical"]["region"])[1]
    revise = azoic.workflow.revise_tariff

    def revise_as_in_080(*args, **kwargs):
        revised = revise(*args, **kwargs)
        del revised.revision["reference"]
        return revised

    monkeypatch.setattr(azoic.workflow, "revise_tariff", revise_as_in_080)
    run, models = revise_run(
        run,
        models,
        model="glm",
        df=development,
        replacements=[{"feature": "region", "level": level, "factor": 1.2, "reason": "Approved"}],
    )
    monkeypatch.undo()
    assert "reference" not in run.models["glm"].revision

    run, models = evaluated((*journey[:3], run, models))
    production, fitted = refit_production(run, models, df=full, rationale="Approved")
    recorded = production.models["glm"].revision["reference"]
    assert recorded == fitted["glm"].revision["reference"]
    assert {key: (type(value), value) for key, value in recorded.items()} == {
        key: (type(value), value) for key, value in first.items()
    }
    assert fitted["glm"].tariff["categorical"]["region"][level] == 1.2


def test_saved_evaluation_refit_and_handoff_fresh_process(journey, tmp_path):
    full, _, _, _, _ = journey
    run, models = evaluated(journey)
    save_run(run, models, tmp_path / "evaluated.pkl")
    run, models = load_run(tmp_path / "evaluated.pkl")
    production, fitted = refit_production(run, models, df=full, rationale="Approved")
    cases = pd.DataFrame({"driver_age": [25.0, 60.0], "region": ["urban", "rural"]})
    path = export_production(
        production,
        fitted,
        cases=cases,
        feature_units={"driver_age": "years", "region": "category"},
        out=tmp_path / "bundle",
    )
    spec = json.loads(path.read_text())
    assert spec["format"] == "azoic.production.1"
    assert spec["production"]["predecessor_final_evaluation"]["metrics"]
    assert len(spec["transformations"]) == 2
    import hashlib

    for filename, digest in spec["files_sha256"].items():
        assert hashlib.sha256((path.parent / filename).read_bytes()).hexdigest() == digest
    with pd.ExcelFile(path.parent / "tariff.xlsx") as workbook:
        assert workbook.sheet_names == ["base_rate", "factors", "mappings"]
    agreement = json.loads((path.parent / "agreement.json").read_text())
    assert any("-at" in row["case"] for row in agreement)
    assert any(row["outcome"] == "reject" for row in agreement)
    result = subprocess.run(
        [sys.executable, str(path.parent / "score.py")], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    with pytest.raises(FileExistsError):
        export_production(
            production,
            fitted,
            cases=cases,
            feature_units={"driver_age": "years", "region": "category"},
            out=path.parent,
        )


@pytest.mark.parametrize("problem", ["save", "mappings", "route", "rate"])
def test_failed_handoff_preserves_previous_and_cleans_staging(
    journey, tmp_path, monkeypatch, problem
):
    from openpyxl import load_workbook

    from azoic import tariff

    full, _, _, _, _ = journey
    run, models = evaluated(journey)
    production, fitted = refit_production(run, models, df=full, rationale="Approved")

    cases = pd.DataFrame({"driver_age": [25.0], "region": ["urban"]})
    units = {"driver_age": "years", "region": "category"}
    earlier = tmp_path / "earlier"
    export_production(production, fitted, cases=cases, feature_units=units, out=earlier)
    before = {path.name: path.read_bytes() for path in earlier.iterdir()}
    write_workbook = tariff._write_tariff_workbook

    def damage_workbook(path, sheets):
        if problem == "save":
            raise OSError("save failed")
        if problem == "route":
            mappings = sheets["mappings"]
            mappings.loc[mappings.record_type == "group_missing", "destination_value"] = (
                "unknown destination"
            )
            # The workbook matches the writer's rows, so raw-input scoring must catch this.
            return write_workbook(path, sheets)
        write_workbook(path, sheets)
        workbook = load_workbook(path)
        if problem == "mappings":
            sheet = workbook["mappings"]
            column = next(cell.column for cell in sheet[1] if cell.value == "mapping")
            row = next(row for row in sheet.iter_rows(min_row=2) if row[1].value == "binned")
            row[column - 1].value = "altered edges"
        else:
            workbook["base_rate"]["A2"].value *= 1.01
        workbook.save(path)
        workbook.close()
        return path

    monkeypatch.setattr(tariff, "_write_tariff_workbook", damage_workbook)
    error, message = {
        "save": (OSError, "save failed"),
        "mappings": (ValueError, "workbook mappings row .* changed"),
        "route": (ValueError, "workbook cannot score case 'region-missing'"),
        "rate": (ValueError, "workbook rate disagrees for case 'synthetic-0'"),
    }[problem]
    with pytest.raises(error, match=message):
        export_production(
            production, fitted, cases=cases, feature_units=units, out=tmp_path / "bundle"
        )
    assert list(tmp_path.iterdir()) == [earlier]
    assert {path.name: path.read_bytes() for path in earlier.iterdir()} == before


@pytest.mark.parametrize("kind", ["glm", "gbm", "frequency_severity"])
def test_final_and_refit_support_all_existing_model_kinds(journey, tmp_path, kind):
    full, development, final, run, _ = journey
    config = run.config.model_copy(deep=True)
    config.preprocessing = None
    config.features = ["driver_age", "vehicle_age"]
    if kind == "frequency_severity":
        spec = ModelSpec(
            kind=kind,
            frequency=ModelSpec(params={"family": "poisson", "link": "log"}),
            severity=ModelSpec(params={"family": "gamma", "link": "log"}),
        )
    else:
        spec = ModelSpec(
            kind=kind,
            params={"n_estimators": 3, "n_jobs": 1}
            if kind == "gbm"
            else {"family": "tweedie", "link": "log"},
        )
    config.models = {kind: spec}
    run, models = run_experiment(config, df=development, return_estimators=True)
    result = evaluate_final(
        run,
        models,
        model=kind,
        df=final,
        final_test_ids=final.record_id.tolist(),
        rationale="Selected",
    )
    save_run(result, models, tmp_path / "evaluated.pkl")
    result, models = load_run(tmp_path / "evaluated.pkl")
    production, fitted = refit_production(result, models, df=full, rationale="Approved")
    assert set(fitted) == {kind}
    assert np.isfinite(fitted[kind].predict(full[list(fitted[kind].feature_names_in_)])).all()
    assert not production.final_evaluation
    save_run(production, fitted, tmp_path / "production.pkl")
    production, fitted = load_run(tmp_path / "production.pkl")
    if kind == "glm":
        export_production(
            production,
            fitted,
            cases=pd.DataFrame({"driver_age": [30.0], "vehicle_age": [4.0]}),
            feature_units={"driver_age": "years", "vehicle_age": "years"},
            out=tmp_path / "bundle",
        )


def test_production_reports_do_not_claim_holdout_scores(journey):
    from azoic import comparison_dashboard, comparison_table, model_card

    full, _, _, _, _ = journey
    run, models = evaluated(journey)
    assert "Frozen final evaluation" in model_card(run)
    production, _ = refit_production(run, models, df=full, rationale="Approved")
    card = model_card(production)
    assert "full training evidence only" in card
    assert "Full training evidence only" in card
    assert "gini (test)" not in card
    assert "Calibration table (full training" in card
    table = comparison_table([production])
    assert table.evidence.tolist() == ["production_refit (full training)"]
    with pytest.raises(ValueError, match="full-training"):
        comparison_dashboard([production])


def test_cli_final_refit_and_handoff(journey, tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from azoic.cli import app

    full, _, final, run, models = journey
    runner = CliRunner()
    source = tmp_path / "source.pkl"
    save_run(run, models, source)
    full.to_parquet(tmp_path / "full.parquet")
    final.to_parquet(tmp_path / "final.parquet")
    (tmp_path / "membership.json").write_text(json.dumps({"final_test": final.record_id.tolist()}))
    evaluated_path = tmp_path / "evaluated.pkl"
    with monkeypatch.context() as blocked:
        blocked.setattr(RiskGLM, "fit", reject)
        result = runner.invoke(
            app,
            [
                "evaluate-final",
                "--run",
                str(source),
                "--model",
                "glm",
                "--data",
                str(tmp_path / "final.parquet"),
                "--membership",
                str(tmp_path / "membership.json"),
                "--rationale",
                "Selected",
                "--out",
                str(evaluated_path),
            ],
        )
    assert result.exit_code == 0, result.output
    assert "Frozen final evaluation" in result.output
    production_path = tmp_path / "production.pkl"
    result = runner.invoke(
        app,
        [
            "refit-production",
            "--run",
            str(evaluated_path),
            "--data",
            str(tmp_path / "full.parquet"),
            "--rationale",
            "Approved",
            "--out",
            str(production_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "full training evidence only" in result.output
    pd.DataFrame({"driver_age": [30.0], "region": ["urban"]}).to_parquet(tmp_path / "cases.parquet")
    (tmp_path / "units.json").write_text(json.dumps({"driver_age": "years", "region": "category"}))
    with monkeypatch.context() as blocked:
        blocked.setattr(RiskGLM, "fit", reject)
        for folder, options, filename in (
            ("bundle", [], "specification.json"),
            ("typed", ["--format", "json"], "tariff.json"),
        ):
            result = runner.invoke(
                app,
                [
                    "export-production",
                    "--run",
                    str(production_path),
                    "--cases",
                    str(tmp_path / "cases.parquet"),
                    "--units",
                    str(tmp_path / "units.json"),
                    "--out",
                    str(tmp_path / folder),
                    *options,
                ],
            )
            assert result.exit_code == 0, result.output
            assert (tmp_path / folder / filename).is_file()
            assert result.output.strip().endswith(filename)
    assert not load_run(source)[0].final_evaluation


def test_typed_production_bundle_omits_audit_metadata(journey, tmp_path, monkeypatch):
    full, _, _, original, _ = journey
    full = full.assign(record_id=[f"private-member-marker-{i}" for i in range(len(full))])
    development, final = full.iloc[:480], full.iloc[480:]
    config = original.config.model_copy(deep=True)
    config.data_path = "/internal/private-path-marker/portfolio.parquet"
    config.spec.claim_valuation_basis = "Recorded paid loss"
    config.spec.adjustments = ["Capped per individual claim"]
    config.spec.observation_period = "Synthetic policy year"
    run, models = run_experiment(config, df=development, return_estimators=True)
    run, models = evaluated((full, development, final, run, models))
    production, fitted = refit_production(
        run, models, df=full, rationale="private-rationale-marker"
    )
    cases = pd.DataFrame({"driver_age": [30.0], "region": ["urban"]})
    units = {"driver_age": "years", "region": "category"}

    monkeypatch.setattr(RiskGLM, "fit", reject)
    monkeypatch.setattr("azoic.tariff.recalibrate_for_total", reject)
    monkeypatch.setattr("azoic.tariff._write_tariff_workbook", reject)
    monkeypatch.setattr("azoic.workflow.save_run", reject)
    with pytest.raises(ValueError, match="explicit production-refit"):
        export_production(
            run, models, cases=cases, feature_units=units, out=tmp_path / "bad", format="json"
        )
    path = export_production(
        production, fitted, cases=cases, feature_units=units, out=tmp_path / "typed", format="json"
    )
    assert {file.name for file in path.parent.iterdir()} == {
        "tariff.json",
        "tariff.schema.json",
        "agreement.json",
    }
    for file in path.parent.iterdir():
        payload = file.read_text()
        for marker in ("private-member-marker", "private-path-marker", "private-rationale-marker"):
            assert marker not in payload
    tariff = json.loads(path.read_text())
    assert tariff["model"] == "glm"
    assert tariff["loss_basis"] == {
        "currency": "EUR",
        "observation_period": "Synthetic policy year",
        "claim_valuation_basis": "Recorded paid loss",
        "adjustments": ["Capped per individual claim"],
    }
    assert {field["name"]: field["unit"] for field in tariff["features"]} == units
    agreement = json.loads((path.parent / "agreement.json").read_text())
    assert agreement["cases"][0]["expected_rate"] == pytest.approx(
        fitted["glm"].predict(cases)[0], rel=1e-12, abs=0
    )


@pytest.mark.parametrize("command", ["evaluate-final", "refit-production", "export-production"])
def test_new_cli_input_errors_are_actionable(tmp_path, command):
    from typer.testing import CliRunner

    from azoic.cli import app

    arguments = {
        "evaluate-final": [
            "--model",
            "glm",
            "--data",
            "missing",
            "--membership",
            "missing",
            "--rationale",
            "Selected",
        ],
        "refit-production": ["--data", "missing", "--rationale", "Approved"],
        "export-production": ["--cases", "missing", "--units", "missing"],
    }
    result = CliRunner().invoke(
        app,
        [
            command,
            "--run",
            str(tmp_path / "missing.pkl"),
            "--out",
            str(tmp_path / "out"),
            *arguments[command],
        ],
    )
    assert result.exit_code == 2, result.output
    assert "No such file" in result.output
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("revised", [False, True])
def test_workbook_specification_and_batch_recipe_agree(journey, tmp_path, monkeypatch, revised):
    from azoic import tariff

    full, development, _, original, candidates = journey
    cases = pd.DataFrame({"driver_age": [30.0, 60.0], "region": ["urban", "rural"]})
    units = {"driver_age": "years", "region": "category"}
    numeric_feature = "synthetic-age"
    if revised:
        full = full.rename(columns={"vehicle_age": numeric_feature}).assign(
            region=pd.Categorical.from_codes(
                np.resize([0, 1, -1, 2], len(full)), categories=[1, 2, 3]
            )
        )
        development, final = full.iloc[:480], full.iloc[480:]
        config = original.config.model_copy(deep=True)
        config.features.append(numeric_feature)
        config.preprocessing.binner["fixed"] = {
            "driver_age": {"edges": [40.123456789012345], "closure": "left", "missing": 2}
        }
        config.preprocessing.grouper["fixed"] = {
            "region": {
                "groups": [
                    {"level": 1, "group": "one"},
                    {"level": 2, "group": "two"},
                    {"level": 3, "group": "unseen"},
                ],
                "missing": "missing",
                "unseen": "unseen",
            }
        }
        original, candidates = run_experiment(config, df=development, return_estimators=True)
        original, candidates = revise_run(
            original,
            candidates,
            model="glm",
            df=development,
            replacements=[
                {"feature": "region", "level": "unseen", "factor": 1.3, "reason": "Review"},
                {
                    "feature": numeric_feature,
                    "level": "_per_unit",
                    "factor": np.exp(3.183e-9),
                    "reason": "Review continuous effect",
                },
            ],
        )
        journey = (full, development, final, original, candidates)
        cases = cases.assign(region=[1.0, np.nan], **{numeric_feature: [4.1, 100_000_000.0]})
        units[numeric_feature] = "years"
    run, models = evaluated(journey)
    production, fitted = refit_production(run, models, df=full, rationale="Approved")

    workbook_parts = tariff._workbook_parts
    mapping_calls = []

    def describe_mappings(estimator):
        mapping_calls.append(estimator)
        return workbook_parts(estimator)

    monkeypatch.setattr(tariff, "_workbook_parts", describe_mappings)
    monkeypatch.setattr(tariff, "recalibrate_for_total", reject)
    for cls in (RiskGLM, AutoBinner, AutoGrouper):
        monkeypatch.setattr(cls, "fit", reject)
    missing_age = {**cases.iloc[0].to_dict(), "driver_age": "NaN"}
    handoff_cases = pd.DataFrame([*cases.to_dict("records"), missing_age])
    path = export_production(
        production,
        fitted,
        cases=handoff_cases,
        feature_units=units,
        out=tmp_path / "bundle",
    )
    spec = json.loads(path.read_text())
    agreements = json.loads((path.parent / "agreement.json").read_text())
    assert len(agreements) > len(cases) and len(mapping_calls) == 1
    assert any("-at" in case["case"] for case in agreements)
    assert any("-below" in case["case"] for case in agreements)
    assert any("-above" in case["case"] for case in agreements)
    if revised:
        outcomes = {case["case"]: case["outcome"] for case in agreements}
        assert outcomes[f"{numeric_feature}-missing"] == "reject"
        assert outcomes[f"{numeric_feature}-nonfinite"] == "reject"
    sheets = pd.read_excel(path.parent / "tariff.xlsx", sheet_name=None)
    factors = sheets["factors"]
    base_row = sheets["base_rate"].iloc[0]
    assert base_row.scoring_rule_version == spec["workbook_scoring_rule_version"] == 3
    bin_spec = spec["transformations"][0]["features"]["driver_age"]
    assert bin_spec["closure"] == ("left" if revised else "right")
    if revised:
        assert bin_spec["edges"] == [40.123456789012345]
        assert base_row.recalibrated
        assert base_row.calibration_multiplier == pytest.approx(spec["calibration"]["multiplier"])
        assert spec["calibration"]["multiplier"] != pytest.approx(1.0)
        assert spec["numeric_terms"] == [
            {"feature": numeric_feature, "log_coefficient": np.log(np.exp(3.183e-9))}
        ]
        log_coefficient = factors.loc[factors.feature == numeric_feature, "log_coefficient"].item()
        assert log_coefficient == pytest.approx(
            spec["numeric_terms"][0]["log_coefficient"], rel=1e-15, abs=0
        )
    score_workbook = workbook_scorer(path.parent / "tariff.xlsx")

    def score_specification(values):
        values = values.copy()
        for transform in spec["transformations"]:
            for feature, mapping in transform["features"].items():
                value = values[feature]
                if transform["type"] == "bins":
                    value = np.nan if pd.isna(value) else float(value)
                    if np.isnan(value):
                        bin_index = mapping["missing_bin"]
                    else:
                        if not np.isfinite(value):
                            raise ValueError("nonfinite numeric")
                        bin_index = sum(
                            value > edge if mapping["closure"] == "right" else value >= edge
                            for edge in mapping["edges"]
                        )
                    values[feature] = mapping["labels"][bin_index]
                else:
                    values[feature] = (
                        mapping["missing"]
                        if pd.isna(value)
                        else next(
                            (
                                entry["group"]
                                for entry in mapping["groups"]
                                if type(entry["level"]) is type(value) and entry["level"] == value
                            ),
                            mapping["unseen"],
                        )
                    )
        result = spec["base_rate"]
        for term in spec["numeric_terms"]:
            value = values[term["feature"]]
            if value is None or not np.isfinite(value):
                raise ValueError("missing/nonfinite numeric")
            result *= np.exp(term["log_coefficient"] * value)
        for term in spec["categorical_terms"]:
            value = values[term["feature"]]
            factor = next(
                entry["factor"]
                for entry in term["levels"]
                if type(entry["level"]) is type(value) and entry["level"] == value
            )
            result *= factor
        return result

    for case in agreements:
        values = {
            key: (float(value["$float"]) if isinstance(value, dict) else value)
            for key, value in case["input"].items()
        }
        if case["outcome"] == "reject":
            with pytest.raises(ValueError):
                score_workbook(values)
            with pytest.raises(ValueError):
                score_specification(values)
        else:
            assert score_workbook(values) == pytest.approx(case["expected_rate"], rel=1e-12, abs=0)
            assert score_specification(values) == pytest.approx(
                case["expected_rate"], rel=1e-12, abs=0
            )

    script = [sys.executable, str(path.parent / "score.py")]
    result = subprocess.run(script, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    batch = cases.assign(record_id=[81, 19], exposure=[0.637, 0.024])
    batch.to_parquet(tmp_path / "inputs.parquet")
    output = tmp_path / "rates.csv"
    result = subprocess.run(
        [*script, str(tmp_path / "inputs.parquet"), str(output)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    rows = pd.read_csv(output)
    assert rows.record_id.tolist() == batch.record_id.tolist()
    expected = fitted["glm"].predict(cases)
    np.testing.assert_allclose(rows.predicted_rate, expected, rtol=1e-12, atol=0)
    np.testing.assert_allclose(
        rows.predicted_period_cost, expected * batch.exposure, rtol=1e-12, atol=0
    )
    workbook_rates = [score_workbook(values) for values in cases.to_dict("records")]
    np.testing.assert_allclose(
        rows.predicted_period_cost, workbook_rates * batch.exposure, rtol=1e-12, atol=0
    )
    np.testing.assert_allclose(
        [case["expected_rate"] for case in agreements[: len(cases)]],
        expected,
        rtol=1e-12,
        atol=0,
    )


@pytest.mark.parametrize("problem", ["missing_predictor", "no_ids", "no_rationale"])
def test_final_boundary_errors(journey, problem):
    _, _, final, run, models = journey
    rationale = "Approved"
    if problem == "missing_predictor":
        final = final.drop(columns="driver_age")
    elif problem == "no_ids":
        run = run.model_copy(update={"record_ids": ()})
    else:
        rationale = " "
    with pytest.raises(ValueError):
        evaluate_final(
            run,
            models,
            model="glm",
            df=final,
            final_test_ids=final.record_id.tolist(),
            rationale=rationale,
        )


def test_final_refit_handoff_cross_process_identity(journey, tmp_path):
    full, _, _, _, _ = journey
    run, models = evaluated(journey)
    save_run(run, models, tmp_path / "evaluated.pkl")
    full.to_parquet(tmp_path / "full.parquet")
    code = """
import sys
from pathlib import Path
import pandas as pd
from azoic import load_run, save_run, refit_production, export_production
root = Path(sys.argv[1])
run, models = load_run(root / 'evaluated.pkl')
production, fitted = refit_production(
    run, models, df=pd.read_parquet(root / 'full.parquet'), rationale='Approved')
save_run(production, fitted, root / 'production.pkl')
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    code = """
import sys
from pathlib import Path
import pandas as pd
from azoic import load_run, export_production
root = Path(sys.argv[1])
run, models = load_run(root / 'production.pkl')
export_production(run, models, cases=pd.DataFrame({'driver_age': [30.], 'region': ['urban']}),
                  feature_units={'driver_age': 'years', 'region': 'category'}, out=root / 'bundle')
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_raw_typed_categorical_handoff_preserves_schema_and_rejects_unseen(journey, tmp_path):
    full, _, _, run, _ = journey
    full = full.copy()
    full["ordered_int"] = pd.Categorical(
        np.resize([2, 1, 3], len(full)), categories=[2, 1, 3], ordered=True
    )
    full["flag"] = pd.Categorical(
        np.resize([True, False], len(full)), categories=[True, False], ordered=True
    )
    config = run.config.model_copy(deep=True)
    config.preprocessing = None
    config.features = ["ordered_int", "flag", "vehicle_age"]
    run, models = run_experiment(config, df=full.iloc[:480], return_estimators=True)
    run = evaluate_final(
        run,
        models,
        model="glm",
        df=full.iloc[480:],
        final_test_ids=full.record_id.iloc[480:].tolist(),
        rationale="Selected",
    )
    production, fitted = refit_production(run, models, df=full, rationale="Approved")
    cases = pd.DataFrame(
        {
            "ordered_int": pd.Categorical([2, 1], categories=[2, 1, 3], ordered=True),
            "flag": pd.Categorical([True, False], categories=[True, False], ordered=True),
            "vehicle_age": [4.0, 6.0],
        }
    )
    units = {"ordered_int": "category", "flag": "category", "vehicle_age": "years"}
    for bad_cases in [cases.assign(ordered_int=True), cases.assign(flag=1)]:
        with pytest.raises(ValueError, match="supplied synthetic case cannot be scored"):
            export_production(
                production, fitted, cases=bad_cases, feature_units=units, out=tmp_path / "invalid"
            )
        assert not list(tmp_path.iterdir())

    path = export_production(
        production,
        fitted,
        cases=cases,
        feature_units=units,
        out=tmp_path / "bundle",
    )
    specification = json.loads(path.read_text())
    feature_schemas = {feature["name"]: feature for feature in specification["features"]}
    assert feature_schemas["ordered_int"]["categories"] == [2, 1, 3]
    assert feature_schemas["flag"]["categories"] == [True, False]
    assert feature_schemas["ordered_int"]["ordered"] is True
    agreements = json.loads((path.parent / "agreement.json").read_text())
    assert all(
        case["outcome"] == "rate" for case in agreements if case["case"].startswith("synthetic-")
    )
    assert all(
        case["outcome"] == "reject" for case in agreements if case["case"].endswith("-unseen")
    )
    result = subprocess.run(
        [sys.executable, str(path.parent / "score.py")], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    # Record-oriented engines can supply scalar columns; the recipe restores the fitted schema.
    records = pd.DataFrame(cases.to_dict("records"))
    records.to_parquet(tmp_path / "inputs.parquet")
    result = subprocess.run(
        [
            sys.executable,
            str(path.parent / "score.py"),
            str(tmp_path / "inputs.parquet"),
            str(tmp_path / "rates.csv"),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    np.testing.assert_allclose(
        pd.read_csv(tmp_path / "rates.csv").predicted_rate, fitted["glm"].predict(cases), rtol=1e-12
    )
    records["ordered_int"] = True
    records.to_parquet(tmp_path / "unseen.parquet")
    result = subprocess.run(
        [
            sys.executable,
            str(path.parent / "score.py"),
            str(tmp_path / "unseen.parquet"),
            str(tmp_path / "unseen.csv"),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "unknown raw category for 'ordered_int'" in result.stderr
    assert not (tmp_path / "unseen.csv").exists()


@pytest.mark.parametrize("production_card", [False, True])
def test_final_cards_keep_protected_columns_under_experiment(journey, production_card):
    from azoic import model_card

    full, development, final, run, _ = journey
    config = run.config.model_copy(deep=True)
    config.spec.protected_cols = ["vehicle_brand"]
    run, models = run_experiment(config, df=development, return_estimators=True)
    run = evaluate_final(
        run,
        models,
        model="glm",
        df=final,
        final_test_ids=final.record_id.tolist(),
        rationale="Selected",
    )
    if production_card:
        run, _ = refit_production(run, models, df=full, rationale="Approved")
    card = model_card(run)
    experiment = card.split("## Experiment", 1)[1].split("\n## ", 1)[0]
    assert "- protected columns: `vehicle_brand`" in experiment
    assert card.count("- protected columns:") == 1
