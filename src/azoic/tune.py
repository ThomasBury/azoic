"""Optuna hyperparameter search for ``ExperimentConfig`` models (v0.2 part 1).

Optuna lives in the ``tune`` extra (``uv sync --extra tune``); ``tune_experiment``
imports it lazily and raises with a clear pointer when the extra is missing.

For each named model, ``tune_experiment`` runs an optuna study whose per-trial
objective uses a numeric penalty rather than a constraint DSL (see
``development/design.md``):

    deviance_test + calibration_penalty * |1 - op_ratio_test|

per trial → fit/predict/score on a fixed inner split of the outer training
partition. The outer test partition remains untouched until the selected models
are refit on all outer training rows and evaluated once for the returned
canonical ``Run``.

The default search space touches only regularization / tree-structure
hyperparams. A typed custom model space replaces that model's default space.
Identity, routing, and seed params stay put, so AGENTS.md rules 1 and 4 are never
violated by a search suggestion.
"""

from __future__ import annotations

import json
from math import isfinite
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict, SkipValidation
from sklearn.pipeline import Pipeline

from azoic.data import load_data
from azoic.models import FrequencySeverityModel, RiskGBM, RiskGLM
from azoic.workflow import (
    CategoricalDistribution,
    ExperimentConfig,
    FloatDistribution,
    IntDistribution,
    ModelSpec,
    ParameterDistribution,
    Run,
    _assemble_run,
    _evaluate_split,
    _inner_split_indices,
    _split_indices,
    _validate_model_settings,
    _validate_portfolio,
    _validate_tuning_tree_counts,
)

__all__ = ["tune_experiment", "TuneResult"]


def _suggest(
    trial,
    kind: str,
    base: dict[str, Any],
    search_space: dict[str, ParameterDistribution] | None = None,
) -> dict[str, Any]:
    """Default actuarial-safe search space per ``kind``.

    Identity params (``family`` / ``link`` / ``objective`` / ``exposure_col`` /
    ``tweedie_power`` / ``tweedie_variance_power`` / ``random_state``) are
    inherited from the YAML and never sampled -- AGENTS.md rules 1 and 4 stay
    inviolable under search.
    """
    out = dict(base)
    if search_space is not None:
        for name, distribution in search_space.items():
            if isinstance(distribution, FloatDistribution):
                out[name] = trial.suggest_float(
                    name,
                    distribution.low,
                    distribution.high,
                    step=distribution.step,
                    log=distribution.log,
                )
            elif isinstance(distribution, IntDistribution):
                out[name] = trial.suggest_int(
                    name,
                    distribution.low,
                    distribution.high,
                    step=distribution.step,
                    log=distribution.log,
                )
            elif isinstance(distribution, CategoricalDistribution):
                out[name] = trial.suggest_categorical(name, distribution.choices)
        return out
    if kind == "glm":
        out["alpha"] = trial.suggest_float("alpha", 1e-6, 1.0, log=True)
        out["l1_ratio"] = trial.suggest_float("l1_ratio", 0.0, 1.0)
        return out
    out["num_leaves"] = trial.suggest_int("num_leaves", 4, 64)
    out["learning_rate"] = trial.suggest_float("learning_rate", 1e-3, 0.3, log=True)
    out["n_estimators"] = trial.suggest_int("n_estimators", 20, 300)
    out["min_child_samples"] = trial.suggest_int("min_child_samples", 1, 100)
    out["reg_alpha"] = trial.suggest_float("reg_alpha", 1e-8, 10.0, log=True)
    out["reg_lambda"] = trial.suggest_float("reg_lambda", 1e-8, 10.0, log=True)
    return out


def _objective_value(metrics: dict[str, float], calibration_penalty: float) -> float:
    """`deviance_test + penalty * |1 - op_ratio_test|`; +inf for unusable scores."""
    dev = float(metrics.get("deviance_test", float("inf")))
    op = float(metrics.get("op_ratio_test", float("nan")))
    if not (isfinite(dev) and isfinite(op)):
        return float("inf")
    return dev + calibration_penalty * abs(1.0 - op)


def _make_objective(
    config: ExperimentConfig,
    name: str,
    spec: ModelSpec,
    calibration_penalty: float,
    df,
    train_idx,
    test_idx,
    search_space: dict[str, ParameterDistribution] | None,
):
    def objective(trial):
        tuned_params = _suggest(trial, spec.kind, dict(spec.params), search_space)
        tuned_spec = spec.model_copy(update={"params": tuned_params})
        tuned_config = config.model_copy(update={"models": {name: tuned_spec}, "tuning": None})
        _, results = _evaluate_split(
            tuned_config,
            df,
            train_idx,
            test_idx,
            diagnostics=False,
        )
        return _objective_value(results[name].metrics, calibration_penalty)

    return objective


class TuneResult(BaseModel):
    """Full result of one ``tune_experiment`` invocation.

    ``best_params`` carries only the sampled (tuned) hyperparams per model; the
    identity params from the YAML live on ``Run.models[name].params``.
    ``estimators`` is populated only when ``return_estimators=True`` (mirror of
    the same kwarg on ``run_experiment``; needed by ``export_tariff`` after a
    tuned run).
    """

    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    best_params: dict[str, dict[str, Any]]
    best_values: dict[str, float]
    n_trials: int
    run: Run
    # Keep runtime value validation unchanged from the former Any boundary.
    estimators: (
        dict[str, SkipValidation[RiskGLM | RiskGBM | FrequencySeverityModel | Pipeline]] | None
    ) = None


def tune_experiment(
    config: ExperimentConfig,
    *,
    n_trials: int | None = None,
    calibration_penalty: float | None = None,
    random_state: int = 42,
    return_estimators: bool = False,
    df: pd.DataFrame | None = None,
) -> TuneResult:
    """Run an optuna study per named model; return a ``TuneResult`` whose
    ``run`` refits every selected model on outer training data and scores outer test.

    Each model needs a completed trial with finite inner loss before the final
    refit. Unusable scores are recorded as infinite losses.

    ``calibration_penalty`` scales ``|1 - op_ratio_test|`` to be commensurate
    with ``deviance_test`` -- tune it to your portfolio's deviance magnitude
    (a unitless ratio penalty is invisible against a six-figure Tweedie
    deviance; raise the penalty until calibration loss shows up in the trial
    ordering).

    Explicit ``n_trials`` and ``calibration_penalty`` values override
    ``config.tuning``; omitted values use YAML, then 20 and 1.0.
    ``return_estimators=True`` also populates ``TuneResult.estimators`` with
    ``{name: fitted_estimator}`` from the final ``run_experiment``.
    Supply only development data: outer test metrics are development validation,
    not independent final-test evidence. Supply ``df`` for an in-memory portfolio; otherwise load
    ``config.data_path``. Both routes validate and fingerprint the same way.
    """
    if n_trials is None:
        n_trials = config.tuning.n_trials if config.tuning is not None else 20
    if calibration_penalty is None:
        calibration_penalty = (
            config.tuning.calibration_penalty if config.tuning is not None else 1.0
        )
    if n_trials < 1:
        raise ValueError(f"n_trials must be >= 1; got {n_trials}")
    if not isfinite(calibration_penalty) or calibration_penalty < 0:
        raise ValueError(
            f"calibration_penalty must be a non-negative finite value; got {calibration_penalty}"
        )
    unsupported = [
        name for name, spec in config.models.items() if spec.kind == "frequency_severity"
    ]
    if unsupported:
        raise ValueError(f"tuning frequency_severity models is not supported: {unsupported}")
    try:
        import optuna
    except ImportError as e:
        raise ImportError(
            "azoic.tune.tune_experiment requires the `tune` extra "
            "(`uv sync --extra tune`); optuna could not be imported."
        ) from e
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    if df is None:
        df = load_data(config.data_path, spec=config.spec)
    _validate_portfolio(config, df)
    outer_train_idx, outer_test_idx = _split_indices(config, df)
    inner_train_idx, inner_test_idx = _inner_split_indices(config, df, outer_train_idx)
    _validate_tuning_tree_counts(config)
    for name, spec in config.models.items():
        _validate_model_settings(name, spec.build(config.spec))
    # ponytail: preprocessing refits per trial on the fixed inner split, upgrade by
    # pre-transforming inner train/test frames once when preprocessing dominates trial time

    best_params: dict[str, dict[str, Any]] = {}
    best_values: dict[str, float] = {}
    studies: dict[str, Any] = {}
    for i, (name, spec) in enumerate(config.models.items()):
        study = optuna.create_study(
            direction="minimize", sampler=optuna.samplers.TPESampler(seed=random_state + i)
        )
        study.optimize(
            _make_objective(
                config,
                name,
                spec,
                calibration_penalty,
                df,
                inner_train_idx,
                inner_test_idx,
                config.tuning.search_space.get(name) if config.tuning is not None else None,
            ),
            n_trials=n_trials,
        )
        best_trial = None
        best_loss = float("inf")
        for trial in study.get_trials(deepcopy=False, states=(optuna.trial.TrialState.COMPLETE,)):
            loss = trial.value
            if loss is not None and isfinite(loss) and loss < best_loss:
                best_trial, best_loss = trial, loss
        if best_trial is None:
            raise ValueError(f"model {name!r} has no finite loss among completed tuning trials")
        best_params[name] = dict(best_trial.params)
        best_values[name] = best_loss
        studies[name] = {
            "sampler": f"{type(study.sampler).__module__}.{type(study.sampler).__qualname__}",
            "seed": random_state + i,
            "direction": "minimize",
            "search_space": {
                key: json.loads(optuna.distributions.distribution_to_json(distribution))
                for key, distribution in best_trial.distributions.items()
            },
        }

    # Re-run with the merged best + identity params -- the canonical fresh Run
    # feeds model_card / export_tariff / log_run unchanged.
    final_models = {
        name: spec.model_copy(update={"params": {**spec.params, **best_params.get(name, {})}})
        for name, spec in config.models.items()
    }
    final_config = config.model_copy(update={"models": final_models})

    feature_names, results = _evaluate_split(
        final_config,
        df,
        outer_train_idx,
        outer_test_idx,
    )
    run = _assemble_run(
        final_config,
        df,
        outer_train_idx,
        outer_test_idx,
        feature_names,
        results,
        tuning_settings={
            "n_trials": int(n_trials),
            "calibration_penalty": float(calibration_penalty),
            "random_state": random_state,
            "n_jobs": 1,
            "inner_split": {
                "split": config.split,
                "test_size": config.test_size,
                "random_state": config.random_state,
            },
            "models": studies,
        },
    )
    return TuneResult(
        best_params=best_params,
        best_values=best_values,
        n_trials=int(n_trials),
        run=run,
        estimators=(
            {name: result.estimator for name, result in results.items()}
            if return_estimators
            else None
        ),
    )
