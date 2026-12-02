"""Tests for azoic.cli: profile / fit / compare / export-tariff / tune (Typer).

Invokes commands via ``typer.testing.CliRunner`` end-to-end on a synthetic
portfolio written to a tmp parquet file. M5 acceptance: ``azoic
fit/compare`` run on an example YAML. M6 acceptance: ``azoic
export-tariff`` writes a 3-sheet xlsx from a fitted GLM. M7 acceptance:
``azoic tune`` writes a tuned-run model card.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from click import unstyle
from typer.testing import CliRunner

from azoic.cli import app
from tests.conftest import make_synthetic_portfolio

runner = CliRunner()


@pytest.mark.parametrize("rate", [-0.01, 0.0])
def test_cli_predict_preserves_csv_on_negative_rates_and_writes_zeros(tmp_path, monkeypatch, rate):
    saved = SimpleNamespace(
        feature_names=["risk"], config=SimpleNamespace(spec=SimpleNamespace(id_col=None))
    )
    estimators = {"glm": SimpleNamespace(predict=lambda X: np.array([3.0, rate]))}
    monkeypatch.setattr("azoic.cli.load_run", lambda path: (saved, estimators))
    data = tmp_path / "predictors.parquet"
    pd.DataFrame({"risk": [1.0, 2.0]}).to_parquet(data)
    quote = tmp_path / "quote.csv"
    previous = b"predicted_rate\n49.0\n"
    quote.write_bytes(previous)
    result = runner.invoke(
        app,
        [
            "predict",
            "--run",
            "candidate.pkl",
            "--model",
            "glm",
            "--data",
            str(data),
            "--out",
            str(quote),
        ],
    )
    if rate < 0:
        assert result.exit_code != 0
        assert "finite nonnegative rate" in str(result.exception)
        assert quote.read_bytes() == previous
    else:
        assert result.exit_code == 0, (result.output, result.exception)
        assert pd.read_csv(quote)["predicted_rate"].tolist() == [3.0, 0.0]


def test_cli_check_reads_only_and_never_fits(tmp_path, monkeypatch):
    import json

    from azoic.models import RiskGBM, RiskGLM
    from azoic.preprocessing import AutoBinner, AutoGrouper

    data = _write_portfolio(tmp_path, n=100)
    config = _write_yaml(tmp_path, _yaml(str(data)))
    original = {path.name: path.read_bytes() for path in tmp_path.iterdir()}

    def reject_fit(*args, **kwargs):
        raise AssertionError("check must not fit")

    for cls in (RiskGLM, RiskGBM, AutoBinner, AutoGrouper):
        monkeypatch.setattr(cls, "fit", reject_fit)
    result = runner.invoke(app, ["check", "--config", str(config)])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["evidence"] == "development" and report["n_rows"] == 100
    assert report["n_train"] + report["n_validation"] == 100
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == original


@pytest.mark.parametrize("force_color", [False, True])
def test_cli_check_reports_bounded_outcome_errors_without_repair(
    tmp_path, monkeypatch, force_color
):
    if force_color:
        monkeypatch.setenv("FORCE_COLOR", "1")
        monkeypatch.delenv("NO_COLOR", raising=False)
    else:
        monkeypatch.delenv("FORCE_COLOR", raising=False)
        monkeypatch.setenv("NO_COLOR", "1")
    data = _write_portfolio(tmp_path, n=100)
    frame = pd.read_parquet(data)
    frame.loc[2:8, "exposure"] = 0
    frame.to_parquet(data)
    config = _write_yaml(tmp_path, _yaml(str(data)))
    before = data.read_bytes()
    result = runner.invoke(app, ["check", "--config", str(config)], terminal_width=240)
    assert result.exit_code != 0
    if force_color:
        assert "\x1b[" in result.output
    output = unstyle(result.output)
    assert "column 'exposure'" in output and "7 invalid rows" in output
    message = " ".join(output.replace("│", " ").split())
    assert "[2, 3, 4, 5, 6]" in message
    assert data.read_bytes() == before


def _write_portfolio(tmp_path: Path, n: int = 2000, seed: int = 42) -> Path:
    p = tmp_path / "portfolio.parquet"
    make_synthetic_portfolio(n=n, seed=seed).to_parquet(p)
    return p


def _yaml(data_path: str, name: str = "smoke", gbm_estimators: int = 30) -> str:
    return f"""name: {name}
data_path: {data_path}
spec:
  target: claim_amount
  exposure: exposure
  claim_count: claim_count
features:
  - driver_age
  - vehicle_age
  - region
  - vehicle_brand
split: random
test_size: 0.2
random_state: 42
models:
  glm-tweedie:
    kind: glm
    params:
      family: tweedie
      link: log
      exposure_col: exposure
      tweedie_power: 1.5
  gbm-tweedie:
    kind: gbm
    params:
      objective: tweedie
      exposure_col: exposure
      tweedie_variance_power: 1.5
      n_estimators: {gbm_estimators}
      num_leaves: 15
      learning_rate: 0.05
      random_state: 42
"""


def _write_yaml(tmp_path: Path, body: str, name: str = "cfg.yaml") -> Path:
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# profile
# ---------------------------------------------------------------------------


def test_cli_profile_writes_csv(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path)
    out = tmp_path / "screening.csv"
    result = runner.invoke(
        app,
        [
            "profile",
            "--data",
            str(data),
            "--target",
            "claim_amount",
            "--exposure",
            "exposure",
            "--claim-count",
            "claim_count",
            "--out",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output
    assert out.exists()
    table = pd.read_csv(out)
    assert set(table["column"]) == set(make_synthetic_portfolio(n=10, seed=1).columns) - {
        "claim_amount",
        "exposure",
        "claim_count",
    }
    assert "action" in table.columns and "reason" in table.columns


def test_cli_profile_prints_plain_table_to_stdout(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path, n=100)
    result = runner.invoke(
        app,
        [
            "profile",
            "--data",
            str(data),
            "--target",
            "claim_amount",
            "--exposure",
            "exposure",
            "--claim-count",
            "claim_count",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "column" in result.output
    assert "claim_amount" not in result.output
    assert "exposure" not in result.output
    assert "claim_count" not in result.output
    assert "action" in result.output


def test_cli_profile_invalid_target_fails(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path)
    result = runner.invoke(
        app,
        [
            "profile",
            "--data",
            str(data),
            "--target",
            "no_such_target",
            "--exposure",
            "exposure",
        ],
    )
    assert result.exit_code != 0


@pytest.mark.parametrize(
    "path", ["s3://bucket/prefix/portfolio.parquet", "./local/portfolio.parquet"]
)
def test_cli_profile_forwards_exact_path(monkeypatch, path) -> None:
    received = []

    def loader(data, spec):
        received.append((data, spec))
        return pd.DataFrame({"amount": [0.0, 1.0], "exposure": [1.0, 1.0]})

    monkeypatch.setattr("azoic.cli.load_data", loader)
    result = runner.invoke(
        app, ["profile", "--data", path, "--target", "amount", "--exposure", "exposure"]
    )
    assert result.exit_code == 0, result.exception
    assert received[0][0] == path
    assert received[0][1].target == "amount"


# ---------------------------------------------------------------------------
# fit
# ---------------------------------------------------------------------------


def test_cli_fit_writes_md_card(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out_md = tmp_path / "card.md"
    result = runner.invoke(
        app,
        ["fit", "--config", str(cfg), "--out", str(out_md), "-q"],
    )
    assert result.exit_code == 0, result.output
    assert out_md.exists()
    md = out_md.read_text(encoding="utf-8")
    assert "Azoic model card -- smoke" in md
    assert "Model: `glm-tweedie` (glm)" in md
    assert "Model: `gbm-tweedie` (gbm)" in md


def test_cli_fit_shipped_yaml_from_another_directory(tmp_path: Path, monkeypatch) -> None:
    source = Path(__file__).parents[1] / "examples" / "tweedie.yaml"
    config_dir = tmp_path / "example"
    config_dir.mkdir()
    config = config_dir / source.name
    config.write_bytes(source.read_bytes())
    make_synthetic_portfolio(n=2000).to_parquet(config_dir / "synthetic.parquet")
    monkeypatch.chdir(tmp_path)
    card = tmp_path / "card.md"

    result = runner.invoke(app, ["fit", "--config", str(config), "--out", str(card), "-q"])

    assert result.exit_code == 0, result.output
    content = card.read_text()
    assert "Model: `tweedie-glm` (glm)" in content
    assert "Model: `tweedie-gbm` (gbm)" in content


def test_cli_fit_missing_config_path_fails(tmp_path: Path) -> None:
    missing = tmp_path / "nope.yaml"
    result = runner.invoke(app, ["fit", "--config", str(missing)])
    assert result.exit_code != 0


# ---------------------------------------------------------------------------
# compare
# ---------------------------------------------------------------------------


def test_cli_compare_two_configs_writes_csv(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path)
    cfg_a = _write_yaml(tmp_path, _yaml(str(data), name="cfg-a", gbm_estimators=20), name="a.yaml")
    cfg_b = _write_yaml(tmp_path, _yaml(str(data), name="cfg-b", gbm_estimators=40), name="b.yaml")
    out = tmp_path / "compare.csv"
    result = runner.invoke(
        app,
        ["compare", str(cfg_a), str(cfg_b), "--out", str(out)],
    )
    assert result.exit_code == 0, result.output
    assert out.exists()
    table = pd.read_csv(out)
    # Both configs produce two model rows each.
    assert set(table["config"]) == {"cfg-a", "cfg-b"}
    assert {"glm-tweedie", "gbm-tweedie"}.issubset(set(table["model"]))
    assert len(table) == 4
    assert "gini_test" in table.columns
    assert "op_ratio_test" in table.columns


# ---------------------------------------------------------------------------
# export-tariff (M6)
# ---------------------------------------------------------------------------


def test_cli_export_tariff_writes_three_sheet_xlsx(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out = tmp_path / "tariff.xlsx"
    result = runner.invoke(
        app,
        ["export-tariff", "--config", str(cfg), "--model", "glm-tweedie", "--out", str(out)],
    )
    assert result.exit_code == 0, result.output
    assert out.exists() and out.stat().st_size > 0
    xl = pd.read_excel(out, sheet_name=None)
    assert list(xl.keys()) == ["base_rate", "factors", "mappings"]
    assert bool(xl["base_rate"].iloc[0]["recalibrated"]) is True


def test_cli_export_tariff_no_recalibrate_flag(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out = tmp_path / "tariff.xlsx"
    result = runner.invoke(
        app,
        [
            "export-tariff",
            "--config",
            str(cfg),
            "--model",
            "glm-tweedie",
            "--no-recalibrate",
            "--out",
            str(out),
        ],
    )
    assert result.exit_code == 0, result.output
    xl = pd.read_excel(out, sheet_name=None)
    assert bool(xl["base_rate"].iloc[0]["recalibrated"]) is False


def test_cli_export_tariff_unknown_model_fails(tmp_path: Path) -> None:
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out = tmp_path / "tariff.xlsx"
    result = runner.invoke(
        app,
        ["export-tariff", "--config", str(cfg), "--model", "no-such-model", "--out", str(out)],
    )
    assert result.exit_code != 0
    assert "no-such-model" in result.output or "models" in result.output


def test_cli_export_tariff_gbm_model_rejected(tmp_path: Path) -> None:
    """export-tariff is multiplicative and only valid for a log-link GLM; the
    CLI rejects a GBM model name with a clear BadParameter message."""
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out = tmp_path / "tariff.xlsx"
    result = runner.invoke(
        app,
        ["export-tariff", "--config", str(cfg), "--model", "gbm-tweedie", "--out", str(out)],
    )
    assert result.exit_code != 0
    assert "RiskGLM" in result.output or "GLM" in result.output


@pytest.mark.parametrize("distill", [False, True])
def test_cli_export_tariff_uses_stored_split_and_fits_only_requested_model(
    monkeypatch, tmp_path: Path, distill: bool
) -> None:
    import azoic.cli as cli
    import azoic.workflow as workflow
    from azoic.models import RiskGBM, RiskGLM

    actual_run = cli.run_experiment
    actual_load = cli.load_data
    actual_fp = workflow._data_fingerprint
    actual_distill = cli._distill_gbm
    actual_glm_fit = RiskGLM.fit
    actual_gbm_fit = RiskGBM.fit
    runs = []
    partitions = []
    load_calls = 0
    fp_calls = 0
    glm_fits = 0
    gbm_fits = 0

    def record_load(*args, **kwargs):
        nonlocal load_calls
        load_calls += 1
        return actual_load(*args, **kwargs)

    def record_fp(df):
        nonlocal fp_calls
        fp_calls += 1
        return actual_fp(df)

    def record_glm_fit(self, X, y):
        nonlocal glm_fits
        glm_fits += 1
        return actual_glm_fit(self, X, y)

    def record_gbm_fit(self, X, y):
        nonlocal gbm_fits
        gbm_fits += 1
        return actual_gbm_fit(self, X, y)

    def record_run(config, **kwargs):
        run, estimators = actual_run(config.model_copy(update={"random_state": 7}), **kwargs)
        runs.append(run)
        return run, estimators

    def record_distill(teacher, X_fit, X_valid):
        partitions.append((X_fit.copy(), X_valid.copy()))
        return actual_distill(teacher, X_fit, X_valid)

    monkeypatch.setattr(cli, "load_data", record_load)
    monkeypatch.setattr(workflow, "load_data", record_load)
    monkeypatch.setattr(workflow, "_data_fingerprint", record_fp)
    monkeypatch.setattr(RiskGLM, "fit", record_glm_fit)
    monkeypatch.setattr(RiskGBM, "fit", record_gbm_fit)
    monkeypatch.setattr(cli, "run_experiment", record_run)
    monkeypatch.setattr(cli, "_distill_gbm", record_distill)
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out = tmp_path / "distilled.xlsx"
    target_model = "gbm-tweedie" if distill else "glm-tweedie"
    result = runner.invoke(
        app,
        [
            "export-tariff",
            "--config",
            str(cfg),
            "--model",
            target_model,
            *(["--distill"] if distill else []),
            "--no-recalibrate",
            "--out",
            str(out),
        ],
    )

    assert result.exit_code == 0, result.output
    assert load_calls == 1
    assert fp_calls == 1
    run = runs[0]
    assert list(run.models) == [target_model]
    if not distill:
        assert glm_fits == 1
        assert gbm_fits == 0
        assert not partitions
        assert out.exists()
        return
    assert gbm_fits == 1
    assert glm_fits == 1  # student GLM only; config's glm-tweedie was not fitted
    assert "Distillation fidelity" in result.output
    frame = pd.read_parquet(data)
    assert len(partitions) == 1
    fit, valid = partitions[0]
    pd.testing.assert_frame_equal(fit, frame.iloc[list(run.train_indices)][fit.columns])
    pd.testing.assert_frame_equal(valid, frame.iloc[list(run.test_indices)][valid.columns])
    sheets = pd.read_excel(out, sheet_name=None)
    assert list(sheets) == ["base_rate", "factors", "mappings"]
    base = sheets["base_rate"].iloc[0]
    assert base["distilled_from"] == "RiskGBM"
    assert base["teacher_objective"] == "tweedie"
    assert float(base["teacher_student_deviance"]) >= 0
    assert float(base["student_teacher_total_ratio"]) == pytest.approx(1.0, rel=0.05)


@pytest.mark.parametrize("distill", [False, True])
@pytest.mark.parametrize("recalibrate", [False, True])
def test_cli_export_tariff_ignores_holdout_outcomes(
    monkeypatch, tmp_path: Path, distill: bool, recalibrate: bool
) -> None:
    import azoic.cli as cli
    from azoic.tariff import apply_tariff, extract_tariff

    frame = make_synthetic_portfolio(n=1000)
    frame.index = np.arange(len(frame)) * 3 + 17
    data = tmp_path / "portfolio.parquet"
    frame.to_parquet(data)
    cfg = _write_yaml(
        tmp_path,
        _yaml(str(data))
        + "preprocessing:\n  binner:\n    cols: [driver_age, vehicle_age]\n    max_bins: 4\n",
    )
    actual_run = cli.run_experiment
    actual_export = cli._export_tariff
    runs = []
    exports = []

    def record_run(config, **kwargs):
        run, estimators = actual_run(config.model_copy(update={"random_state": 7}), **kwargs)
        runs.append(run)
        return run, estimators

    def record_export(est, out, **kwargs):
        exports.append((est, kwargs["X"].copy(), kwargs["y"].copy()))
        return actual_export(est, out, **kwargs)

    monkeypatch.setattr(cli, "run_experiment", record_run)
    monkeypatch.setattr(cli, "_export_tariff", record_export)
    workbooks = []
    for attempt in range(2):
        out = tmp_path / f"tariff-{attempt}.xlsx"
        result = runner.invoke(
            app,
            [
                "export-tariff",
                "--config",
                str(cfg),
                "--model",
                "gbm-tweedie" if distill else "glm-tweedie",
                *(["--distill"] if distill else []),
                *([] if recalibrate else ["--no-recalibrate"]),
                "--out",
                str(out),
            ],
        )
        assert result.exit_code == 0, result.output
        workbooks.append(pd.read_excel(out, sheet_name=None))
        if attempt == 0:
            changed = frame.copy()
            target_col = changed.columns.get_loc("claim_amount")
            changed.iloc[list(runs[0].test_indices), target_col] *= 10
            changed.to_parquet(data)

    assert runs[0].train_indices == runs[1].train_indices
    assert runs[0].test_indices == runs[1].test_indices
    assert set(runs[0].train_indices).isdisjoint(runs[0].test_indices)
    assert runs[0].data_fingerprint != runs[1].data_fingerprint
    est, calibration_X, calibration_y = exports[0]
    X = frame[list(est.feature_names_in_)]
    np.testing.assert_allclose(est.predict(X), exports[1][0].predict(X))
    for sheet in workbooks[0]:
        pd.testing.assert_frame_equal(workbooks[0][sheet], workbooks[1][sheet])

    train = frame.iloc[list(runs[0].train_indices)]
    glm = est.steps[-1][1]
    tariff = extract_tariff(glm)
    structural_base = tariff["base_rate"]
    base = float(workbooks[0]["base_rate"].iloc[0]["base_rate"])
    factor = train["claim_amount"].sum() / np.dot(
        est.predict(X.iloc[list(runs[0].train_indices)]), train["exposure"]
    )
    assert base / structural_base == pytest.approx(factor if recalibrate else 1.0)
    if recalibrate:
        pd.testing.assert_frame_equal(calibration_X, X.iloc[list(runs[0].train_indices)])
        pd.testing.assert_series_equal(calibration_y, train["claim_amount"])

    tariff["base_rate"] = base
    for row in workbooks[0]["factors"].itertuples(index=False):
        if row.level == "_per_unit":
            tariff["numeric"][row.feature] = row.log_coefficient
        else:
            tariff["categorical"][row.feature][row.level] = row.multiplicative_factor
    workbook_rates = apply_tariff(tariff, est[:-1].transform(X))
    np.testing.assert_allclose(workbook_rates, est.predict(X) * (factor if recalibrate else 1.0))
    if recalibrate:
        assert np.dot(
            workbook_rates[list(runs[0].train_indices)], train["exposure"]
        ) == pytest.approx(train["claim_amount"].sum())


# tune (M7 / v0.2 part 1)
# ---------------------------------------------------------------------------


def test_cli_tune_writes_card_and_prints_best_params(tmp_path: Path) -> None:
    pytest.importorskip("optuna")
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out_md = tmp_path / "tuned.md"
    result = runner.invoke(
        app,
        ["tune", "--config", str(cfg), "--trials", "2", "--out", str(out_md), "-q"],
    )
    assert result.exit_code == 0, result.output
    assert out_md.exists()
    md = out_md.read_text(encoding="utf-8")
    assert "Azoic model card -- smoke" in md
    assert "Model: `glm-tweedie` (glm)" in md
    assert "Model: `gbm-tweedie` (gbm)" in md
    # The CLI prints a `tuned <name>` summary line per model.
    assert "tuned glm-tweedie" in result.output
    assert "tuned gbm-tweedie" in result.output


def test_cli_tune_calibration_penalty_flag_passes_through(tmp_path: Path) -> None:
    pytest.importorskip("optuna")
    data = _write_portfolio(tmp_path, n=2000)
    cfg = _write_yaml(tmp_path, _yaml(str(data)))
    out_md = tmp_path / "tuned-penalized.md"
    result = runner.invoke(
        app,
        [
            "tune",
            "--config",
            str(cfg),
            "--trials",
            "2",
            "--calibration-penalty",
            "5.0",
            "--out",
            str(out_md),
            "-q",
        ],
    )
    assert result.exit_code == 0, result.output
    assert out_md.exists()


def test_cli_tune_options_defer_to_yaml_and_override_when_supplied(
    monkeypatch, tmp_path: Path
) -> None:
    import azoic.tune as tune_module

    calls = []

    def capture(config, *, n_trials=None, calibration_penalty=None):
        calls.append((n_trials, calibration_penalty, config.tuning))
        return SimpleNamespace(run=object(), best_params={})

    monkeypatch.setattr(tune_module, "tune_experiment", capture)
    monkeypatch.setattr("azoic.cli.model_card", lambda run: "")
    configured = _write_yaml(
        tmp_path,
        _yaml("ignored")
        + """tuning:
  n_trials: 3
  calibration_penalty: 2.0
""",
        name="configured.yaml",
    )
    fallback = _write_yaml(tmp_path, _yaml("ignored"), name="fallback.yaml")

    omitted = runner.invoke(app, ["tune", "--config", str(configured), "--quiet"])
    explicit = runner.invoke(
        app,
        [
            "tune",
            "--config",
            str(configured),
            "--trials",
            "4",
            "--calibration-penalty",
            "5.0",
            "--quiet",
        ],
    )
    legacy = runner.invoke(app, ["tune", "--config", str(fallback), "--quiet"])

    assert omitted.exit_code == explicit.exit_code == legacy.exit_code == 0
    assert calls[0][0:2] == (None, None)
    assert calls[0][2].n_trials == 3
    assert calls[0][2].calibration_penalty == 2.0
    assert calls[1][0:2] == (4, 5.0)
    assert calls[2] == (None, None, None)


def test_cli_help_lists_commands() -> None:
    # `tune` is always registered (optuna is imported lazily inside the command
    # body), so --help lists it whether or not the tune extra is installed.
    result = runner.invoke(app, ["--help"])
    for cmd in (
        "check",
        "profile",
        "fit",
        "compare",
        "report",
        "predict",
        "export-tariff",
        "tune",
        "evaluate-final",
        "refit-production",
        "export-production",
    ):
        assert cmd in result.output


@pytest.mark.parametrize("command", ["evaluate-final", "refit-production", "export-production"])
def test_module_execution_registers_production_commands(command):
    result = subprocess.run(
        [sys.executable, "-m", "azoic.cli", command, "--help"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Usage:" in result.stdout
