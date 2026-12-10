# Workflow and operations API

!!! note "Azoic 0.8.0 documentation"

    This page describes Azoic 0.8.0. See the
    [changelog](https://github.com/ThomasBury/azoic/blob/main/CHANGELOG.md)
    for changes since 0.5.0.

These APIs turn validated configuration into reproducible runs, reports,
optional tracking, tuning results, and exportable tariffs. Read
[experiment configuration](../guide/experiment-configuration.md) for the run
path and [reporting and operations](../guide/operations.md) for task-oriented
examples.

| Module | Public API | Purpose |
|---|---|---|
| `azoic.workflow` | `ExperimentConfig`, `ModelSpec`, `PreprocessingSpec`, `TuningSpec`, `FloatDistribution`, `IntDistribution`, `CategoricalDistribution`, `Run`, `ModelResult`, `check_experiment`, `run_experiment`, `save_run`, `load_run`, `revise_run`, `evaluate_final`, `refit_production` | Validated configuration, runs, persistence and refreshed revision diagnostics |
| `azoic.tariff` | `export_tariff`, `export_tariff_json`, `load_tariff_json`, `TariffScorer`, `TariffPlan`, `distill_gbm`, `extract_tariff`, `most_exposed_levels`, `apply_tariff`, `recalibrate_for_total`, `RevisedTariff`, `revise_tariff`, `export_production` | Multiplicative tariff export, [batch scoring from typed JSON](../guide/operations.md#inspect-and-score-a-batch-in-python), [versioned tariff plans](../guide/operations.md#deliver-a-versioned-tariff-plan) and their [premium changes](../guide/operations.md#measure-the-premium-change-between-versions), distillation, audited factor revisions and [chosen base levels](../guide/operations.md#choose-base-levels) |
| `azoic.reporting` | `model_card`, `comparison_table`, `comparison_dashboard`, `tariff_review` | Markdown model cards, comparisons, HTML dashboard strings and frozen tariff-review bundles |
| `azoic.mlops` | `log_run` | MLflow run logging (lazy import) |
| `azoic.tune` | `tune_experiment`, `TuneResult` | Optuna tuning on inner splits of outer training data |

::: azoic.workflow

::: azoic.tariff

::: azoic.reporting

::: azoic.mlops

::: azoic.tune
