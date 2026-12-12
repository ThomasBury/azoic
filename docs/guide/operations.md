# Reporting, comparison, tuning, MLflow, and tariff operations

!!! note "Azoic 0.8.0 documentation"

    This page describes Azoic 0.8.0. See the
    [changelog](https://github.com/ThomasBury/azoic/blob/main/CHANGELOG.md)
    for changes since 0.5.0.

Once candidates have a valid outer-test result, Azoic reuses the same `Run` for
human-readable reports, comparison, optional experiment tracking, and tariff
export.

## Write model cards and comparisons

```python
from pathlib import Path

from azoic.reporting import comparison_dashboard, comparison_table, model_card

Path("model-card.md").write_text(model_card(run), encoding="utf-8")

comparison = comparison_table([baseline_run, candidate_run])
comparison.to_csv("comparison.csv", index=False)
Path("comparison.html").write_text(
    comparison_dashboard([baseline_run, candidate_run]),
    encoding="utf-8",
)
```

## Save fitted candidates and resume without training

Keep a fitted candidate to review or score it later. The following checkout APIs
save the existing `Run` and every fitted estimator, including learned bin/group
mappings, as one standard Python pickle file:

```python
from azoic import load_run, run_experiment, save_run

run, estimators = run_experiment(config, return_estimators=True)
save_run(run, estimators, "candidates.pkl")

restored_run, fitted = load_run("candidates.pkl")
rates = fitted["tweedie-glm"].predict(new_portfolio[restored_run.feature_names])
```

Use the estimator dictionary returned alongside that same run. Reloading does
not read `config.data_path`, fit models or relearn mappings. Python prediction
returns pure-premium rates; multiply by exposure only when period costs are
needed. Preserve predictor names, order, types and category representation.

The file includes config, versions, the data fingerprint, split positions, recorded
IDs and aggregate diagnostics. A fitted-state fingerprint binds each named
candidate to its run. Portfolio row frames are excluded. Retain them
separately for audit and export recalibration. IDs, category vocabulary, model
state and aggregate claims remain sensitive information. New files use temporary
file permissions (user-only on POSIX); replacements preserve permission bits.
A failed serialization or replacement preserves the previous artifact.

!!! warning "Trusted files and matching environments only"

    Pickle loading can execute code. Only load files whose source and integrity
    you trust. Keep the same Azoic source revision and Python/dependency lock;
    `load_run` rejects differing recorded runtime versions after unpickling.
    Use artifacts that predate fitted-state fingerprints in their original
    trusted environment.
    This check does not authenticate the file or make untrusted loading safe.
    Cross-version portability and arbitrary custom Python components are not
    supported. See scikit-learn's
    [persistence guidance](https://scikit-learn.org/stable/model_persistence.html).

The CLI can save ordinary or selected tuned candidates, then consume their
stored state without training:

```bash
azoic fit --config experiment.yaml --save-run candidates.pkl --quiet
azoic tune --config experiment.yaml --save-run tuned.pkl --best-config selected.yaml --quiet
azoic compare --run candidates.pkl --run tuned.pkl --out comparison.csv
azoic report --run tuned.pkl --out model-card.md
azoic predict --run tuned.pkl --model tweedie-glm --data predictors.parquet --out rates.csv
azoic export-tariff --run tuned.pkl --model tweedie-glm --no-recalibrate --out structural.xlsx
azoic export-tariff --run tuned.pkl --model tweedie-glm --data development.parquet --out tariff.xlsx
```

`predictors.parquet` needs the saved predictors and, if declared, unique record
IDs; outcomes and exposure are unnecessary for rate scoring. The CSV preserves
input order and contains `predicted_rate` plus the declared ID. Reporting and
comparison reuse saved development diagnostics; scoring does not evaluate
final-test outcomes or establish independent performance.

Saved-run GLM recalibration requires the full original development frame,
including its index, row order, dtypes and categorical metadata. Its fingerprint
must match before the stored training positions are used. `--no-recalibrate`
exports structural fitted rates without any data file. Saved-run export never
fits or distills: GBM distillation remains an explicit `--config --distill`
training operation.

The selected config is also inside `tuned.pkl`; `--best-config` writes a separate
YAML with an absolute local data path so relocating that YAML does not change
its source data. Running it trains a new candidate. `fit`, `tune`, positional
`compare` configs and `export-tariff --config` remain training operations;
`compare` rejects mixing positional configs and saved runs. Controlled revisions
and final evaluation/production refit are described below.

## Interpret saved development evidence

A model card is Markdown and records the experiment data contract, fingerprint,
split, features, model parameters, held-out metrics, and a calibration preview
(first 12 rows; write full tables separately when every segment is needed).

Workflow runs snapshot the configuration and nested model parameters, so later
changes to the caller's config do not rewrite a result. Each model's
`resolved_params` also records every actual wrapper and preprocessing constructor
setting, including defaults, with a qualified `class` and sklearn
`__` component paths (for example `model__alpha` or `model__sev__family`).
Estimator and function values become qualified names; containers are copied.
This records constructors, not fitted coefficients, learned mappings or hidden
backend defaults.

`run.runtime_versions` records Python, Azoic and its numerical/model/data/runtime
stack once after the final fit. Tuned runs add Optuna and `run.tuning_settings`:
effective trial count, calibration penalty, search seed, sequential execution,
inner split controls and each model's sampler class, seed and resolved search
space. Keyword overrides take precedence over YAML; sampler seed is the search
seed plus the model's insertion position. Model seeds remain in `resolved_params`
and may be `None`. An ordinary run has empty tuning settings even if its config
contains a tuning section.

Cards show versions, tuning controls and constructor identities compactly;
inspect the result containers for all settings. MLflow uses `runtime_versions.*`,
`tuning_settings.*` and `<model>.resolved_params.*`, separately from existing
explicit `<model>.params.*`. Historical/manual results default to empty provenance:
cards say **unrecorded**, and logging never substitutes today's environment.

These snapshots support audit, not portable replay or deterministic predictions.
Keep the input data and environment lock yourself; `save_run` retains the fitted
models with their Run. Public
dictionaries and DataFrames remain mutable. The fingerprint includes categorical
vocabulary
(even unused levels), its dtype, declared category order, and the ordered flag.
Category-aware fingerprints intentionally change; evaluate older runs again
before comparing them with fresh results.

Comparison tables and dashboards warn once when runs differ in dataset
fingerprint, target/exposure columns, declared portfolio basis, or holdout
membership. The warning names the affected runs and preserves every row for descriptive comparison. Different
orders of the same holdout positions count as the same evaluated sample.

The CLI can run several configs and write their comparison table:

```bash
azoic compare baseline.yaml candidate.yaml --out comparison.csv
```

The Python-only `comparison_dashboard` API returns a standalone HTML string with
Plotly JavaScript embedded and requires the `plot` extra; the CSV table does
not. Write the string to a file as above and open it in a browser. There is no
dashboard CLI command.

All comparisons here are **development evidence**. Reserve a separate
[final-test portfolio](actuarial-workflow.md#freeze-portfolio-membership-before-experimenting)
before experimenting. The `test` metric suffix denotes development validation;
repeated review can influence selection, so it cannot establish independent
final-test performance.

## Tune without touching development validation during search

```bash
uv add "azoic[tune]"
azoic tune --config experiment.yaml
```

Put optional trial settings and model-specific scalar distributions in the
experiment YAML:

```yaml
tuning:
  n_trials: 30
  calibration_penalty: 2.0
  search_space:
    tweedie-glm:
      alpha:
        type: float
        low: 1.0e-6
        high: 0.1
        log: true
      l1_ratio:
        type: float
        low: 0.0
        high: 1.0
    tweedie-gbm:
      num_leaves:
        type: int
        low: 8
        high: 64
        step: 8
      max_depth:
        type: categorical
        choices: [-1, 4, 6]
```

A custom entry replaces that model's built-in search space; it is not merged
with the defaults. A model without a custom entry keeps the existing GLM or GBM
space exactly. `--trials` and `--calibration-penalty` override YAML values.
Omitted flags defer to YAML, then to the legacy defaults of 20 trials and 1.0.

`tune_experiment` still creates an inner split of outer training data,
minimizes Tweedie deviance plus a numeric O/P penalty, refits selected
parameters on all outer training data, and evaluates outer test once.
Configuration changes the candidate values, not this leakage boundary.

Invalid bounds, non-finite values, incompatible `step` and `log` settings,
empty spaces or categorical choices, unknown models or estimator parameters,
and extra fields fail while parsing the config. Family, link, objective,
Tweedie powers, exposure routing, and random seeds cannot be tuned.
Frequency-severity tuning remains unsupported.

!!! warning "Scale the calibration penalty"

    `abs(1 - O/P)` is unitless while Tweedie deviance depends on the portfolio.
    Increase the penalty only when calibration loss is too small to affect trial
    ordering; do not tune it on the final test result.

## Prepare a tariff review with an incumbent

The review bundle contains a Markdown report, complete CSV tables, and lift and
one-way plots. Generate it before asking the reviewer to choose a tariff. The
report scores fitted candidates without fitting or recalibrating them. Keep
final-test data reserved for the later frozen evaluation.

Use the original development frame in its saved order. Every run must record
`spec.id_col`, the same IDs, fingerprint, portfolio basis and training/validation
membership. Different predictors, fixed mappings and fitted factors are allowed.
The incumbent table must contain that same ID column and exactly those unique,
nonmissing IDs, in any order. Supply **pure-premium rates per year** on the same
currency/claim basis, with expense, profit and commercial loadings removed upstream.
Missing/duplicate/extra IDs and invalid rates raise before writing a bundle.

```python
import pandas as pd
from azoic import load_run, tariff_review

# These artifacts were fitted/revised beforehand; loading never fits.
fitted = load_run("fitted.pkl")
recalibrated = load_run("recalibrated.pkl")
revised = load_run("revised.pkl")

report = tariff_review(
    {"fitted": fitted, "recalibrated": recalibrated, "revised": revised},
    df=pd.read_parquet("development.parquet"),
    incumbent=pd.read_parquet("incumbent.parquet"),  # ID plus pure_premium_rate
    incumbent_rate="pure_premium_rate",
    out="tariff-review-01",  # new directory; its parent must exist
    limitations=["Sparse segments remain uncertain; independent final evaluation is pending."],
    segments=["driver_age", "region"],
)
print(report)  # tariff-review-01/review.md
```

With both decision arguments omitted, `review.md` shows **Decision pending**.
If the reviewer has already made a decision at generation time, supply both
`selected` (an `alias/model` label or `incumbent`) and a nonblank `rationale`.
To create a recalibrated candidate beforehand, call `revise_run` with
`replacements=[]` and `recalibrate=True`, using its recorded training population
as in the [revision recipe](#revise-factors-on-a-separate-candidate). Save that
returned pair separately. Report scales distinguish raw fitted, recalibrated,
revised and structural revised predictions; the recorded multiplier is never
applied twice. A new mapping is a separate refit, not a report-time edit.

The equivalent saved-run command uses each file's unique stem as its alias:

```bash
azoic report --review --run fitted.pkl --run recalibrated.pkl --run revised.pkl \
  --data development.parquet --incumbent incumbent.parquet \
  --incumbent-rate pure_premium_rate \
  --segment driver_age --segment region --out tariff-review-01
```

Without `--review`, `azoic report --run fitted.pkl` retains the compact model card
and needs no data. Review directories must be new: an existing directory is
rejected, and CSV/plot failures leave no partial bundle. Keep the bundle with
its saved artifacts and environment; it contains record IDs and outcomes.

| CSV | Complete evidence |
|---|---|
| `candidates.csv` | Candidate scale, recorded multiplier, config, runtime/tuning and revision evidence; factor availability |
| `records.csv` | Identical IDs/order and split for every rate, ID types, exposure/outcomes, annual rate, period cost and incumbent change |
| `totals.csv` | Whole development, training and validation totals, available counts, changed rows/exposure, O/P, Gini and fixed-power Tweedie deviance/D² |
| `calibration.csv` | Validation risk-decile calibration, exposure and available counts |
| `segments.csv` | Raw segment levels on identical rows, totals, available counts, changed records and aggregate incumbent changes |
| `temporal.csv` | Period totals, available counts and diagnostics within each partition; empty when no `time_col` is declared |
| `rate_changes.csv` | Percentage-change bands, unchanged rows (moves within 1e-10 %) and explicitly undefined zero-incumbent cases, with counts/exposure and costs |
| `mappings.csv`, `mapping_changes.csv` | Native preprocessing snapshots and before/after changes relative to the first candidate, including the types of missing and unseen destinations |
| `factors.csv`, `factor_changes.csv`, `revision_history.csv` | Log-link GLM base and factors, including continuous log coefficients, changes relative to the first candidate, and recorded replacement reasons |

Markdown previews stop at twelve rows; CSVs retain every row and unrounded
rates. Review the linked full tables before choosing a tariff. Empty cells mean
undefined or unavailable values: percentage change is undefined for **every zero
incumbent**, including zero-to-zero. Absolute differences remain defined.
Nonpositive predictions give infinite fixed-power deviance and undefined D²;
zero predicted totals give undefined O/P. Claim-free groups can have undefined D².
These are exposed, not replaced with favorable scores.

Segments default to the first run's raw predictors; protected columns are always
included. Raw numeric values can produce large tables; pass a short explicit
`segments` list for focused reviews. Groups stay identical across candidates;
they are not each model's learned bins. Missing raw levels retain their totals.
The report shows lift plots for the incumbent and every candidate. Pending reviews
also show one-way plots for all of them. When a selection is supplied at generation
time, the one-way plots focus on that selection. GBM/FSM candidates retain metrics
and rate comparisons but have no multiplicative factor decomposition.
Temporal tables are descriptive when the underlying split is random. Use change
bands to describe rate movements. A band treats a move within 1e-10 % (a
relative 1e-12) as unchanged, while changed-row counts in `totals.csv` and
`segments.csv` count any difference. Claims of superiority require independent
evidence.

### Record the review decision

After reading the full tables, the reviewer writes `decision.md` alongside
`review.md` in the completed bundle directory. Keep the report, tables and plots
as generated. Use the retained bundle's unique archive ID or path and the
development fingerprint from `review.md` to identify the evidence. Keep the
saved run files with the bundle so a candidate label resolves to the fitted artifact.

```markdown
# Tariff review decision

- Date (YYYY-MM-DD) — <decision date>
- Reviewer — <name or reviewer ID>
- Bundle — <unique archive ID or path>, development fingerprint <from review.md>
- Decision — <select alias/model, retain incumbent, or reject all candidates>

## Rationale

Cite the CSV filename, candidate, partition, and segment or period where
applicable. Record what the observed results support and what remains uncertain.
```

For example, cite validation O/P in `totals.csv` and the exposure and claim counts
behind an affected age group in `segments.csv`. A rejection should identify the
evidence or gaps that prevent selection. If a candidate is selected, pass its
saved fitted run, model name and rationale explicitly to
[final evaluation](#freeze-final-evidence-then-refit-production-explicitly).

## Log a completed run to MLflow

```python
from azoic.mlops import log_run

run_id = log_run(
    run,
    tracking_uri="sqlite:///mlflow.db",
    experiment_name="motor-pricing",
    artifacts=["model-card.md", "comparison.csv"],
)
print(run_id)
```

Install `azoic[mlops]` first. `log_run` records the data fingerprint,
flattened `experiment.preprocessing.binner.*` / `grouper.*` settings, each
model's `preprocess` flag, experiment fields, model parameters, finite metrics,
and the requested files or directories. The run name defaults to the experiment
config name. Artifacts
upload under `artifact_path="artifacts"` by default; a directory's contents
nest under `artifacts/<dir_name>` so the directory name is preserved, and a
missing artifact path raises `FileNotFoundError`. NaN and infinite metrics are
skipped because MLflow rejects non-finite values. Remote tracking remains an
environment concern; Azoic does not invent credentials or deployment policy.

## Export a multiplicative tariff

### Revise factors on a separate candidate

Use `revise_run` after any mapping change has been fitted through a new config.
It changes factors without fitting, verifies the original development portfolio
fingerprint and row order, and uses the recorded training positions for optional
recalibration. Every replacement requires a positive finite factor and a reason.
The `level` must match the fitted category's scalar type; numeric features use
`"_per_unit"` and a per-unit multiplier, not a log coefficient.

```python
from azoic import export_tariff, revise_run, save_run
from azoic.reporting import model_card

revised_run, revised_models = revise_run(
    run,
    estimators,
    model="tweedie-glm",
    df=development,
    replacements=[
        {
            "feature": "region",
            "level": "metro",
            "factor": 1.2,
            "reason": "Approved adjustment after segment review",
        }
    ],
)
revised = revised_models["tweedie-glm"]
revised_rates = revised.predict(new_portfolio[revised_run.feature_names])
print(model_card(revised_run))
save_run(revised_run, revised_models, "revised.pkl")
export_tariff(revised, "revised.xlsx", recalibrate=False)
```

`RevisedTariff` is a scoring artifact, not an estimator to fit or tune. It holds
a copy of its fitted source, revised factors and audit evidence. The original
Run/model remain unchanged. The returned Run recomputes development diagnostics
from revised predictions; cards and comparisons label the revision. Inspect
`revised_run.models["tweedie-glm"].revision` for each original/replacement factor,
reason and the calibration population, totals and multiplier. Public containers
remain caller-mutable; revise through the factory to keep the evidence aligned.

Recalibration defaults to on and computes one multiplier from the revised
training predictions. It multiplies the base once; predictions already include
it. Zero observed training claims give a zero multiplier. Repeated revisions
retain factor-change history and recompute calibration from the uncalibrated
revised tariff, rather than multiplying the previous calibration again. Set
`recalibrate=False` on `revise_run` for structural revised rates. A changed
reference-category factor is retained explicitly; the original reference basis
is not renormalized.

Export a revision with `recalibrate=False` because its calibration policy is
already recorded. The three-sheet writer includes preprocessing mappings,
original factors/reasons and the recorded multiplier. It preserves the existing
workbook on failed writes. The saved CLI route follows the same rule:

```bash
azoic report --run revised.pkl --out revised-card.md
azoic predict --run revised.pkl --model tweedie-glm --data predictors.parquet --out revised-rates.csv
azoic export-tariff --run revised.pkl --model tweedie-glm --no-recalibrate --out revised.xlsx
```

The lower-level `revise_tariff` API returns the same artifact for a direct GLM
or supported pipeline. Its caller chooses the calibration population explicitly;
`revise_run` adds saved membership checks, refreshed diagnostics and persistence
evidence. GBM/FSM factor revision is unsupported: use an explicit fitted GLM
tariff. Senior review and independent final evaluation remain later phases.

For an actuarial before/after walkthrough using a distilled tariff, see
[review and smooth an exported tariff](https://thomasbury.github.io/azoic/tutorial/10-manual-tariff.html).
It separates GBM approximation from factor adjustment and labels its premium
and loss-ratio assumptions.

### Export a fitted GLM

A fitted log-link `RiskGLM` or pipeline ending in one can be written to a
three-sheet workbook:

```bash
azoic export-tariff \
  --config experiment.yaml \
  --model tweedie-glm \
  --out tariff.xlsx
```

| Sheet | Contents |
|---|---|
| `base_rate` | Multiplicative base, `scoring_rule_version`, family, resolved link, intercept, and recalibration metadata |
| `factors` | Continuous log coefficients with reference per-unit multipliers, and typed categorical level relativities |
| `mappings` | Readable feature and preprocessing summaries, followed by typed scoring records for bins and groups |

Scoring rule `3` uses `EXP(log_coefficient * value)` for each continuous
feature and the matching `multiplicative_factor` for each categorical level.
Apply the fitted mappings first, then combine the factors with `base_rate`.
Sum the continuous log contributions before exponentiating. For example,
with a base of 100,000, a log coefficient of `3.183e-9` per cent and an insured
value of 100,000,000 cents, the rate before categorical factors is
`100000 * EXP(3.183e-9 * 100000000)`, about 137,478.86 per exposure year.
The continuous per-unit multiplier is a reference value. Update rule 1 templates
to use the log coefficient. Regenerate rule 2 workbooks used for grouped fallback
routing and update quoting templates to consume the rule 3 mapping records.

Read the rows with a populated `record_type` in sheet order. Apply each
consecutive set of records for a `step` and `feature` to that feature before
moving to the next set. Use the resulting values to match the typed levels
in `factors`.

| Record type | How to apply |
|---|---|
| `bin_edge`, `bin_label` | Read edges from `input_value` and labels from `destination_value`, preserving their separate orders. For a finite value, use the zero-based label index equal to the number of edges below the input for right closure, or at or below it for left closure. Reject infinities. |
| `bin_missing` | Read `interval_closure` for the edges and use the typed destination for missing input. |
| `group` | Match the raw input by `input_type` and `input_value` and use the typed destination. |
| `group_missing`, `group_unseen` | Use the separate typed destinations for missing input and for a nonmissing value without a matching group. |

Value cells are literal text. Decode each with its accompanying type cell
(`str`, `int`, `float`, or `bool`). Parse numeric text without rounding
and preserve strings as written, including empty strings. Booleans are
`True` or `False`. A manual group entry with a null key (`NoneType` with
value `None`, or a floating NaN) is superseded by the missing route. Read the
summary rows, including destination types, for review and the typed records
for scoring.

Pipeline export supports native `AutoBinner` and `AutoGrouper` steps, the
workflow's column removal, and `None` / `"passthrough"` steps. Preprocessing
mapping rows follow pipeline order. Removed columns have role `dropped` and
do not contribute any factors.
Scalers, arbitrary function transforms, `ColumnTransformer`, nested pipelines
and custom transformer subclasses are rejected before a workbook is opened.
Earlier exports could silently omit these transforms and misdescribe the fitted
model. Keep those pipelines in Python for scoring, or use the supported
preprocessing when a workbook is required.

Export rejects cells containing more than 32,767 characters and numeric integer
category labels containing more than 15 digits. It also rejects float category
labels in the factors sheet if the workbook would change their type or value.
For example, `1.0` reads back as an integer, and `1.2345678901234567` reads back
rounded. The error identifies the sheet, column and row.

Export writes and closes a temporary workbook beside the destination, then
atomically replaces the destination. A serialization, save or replacement error
preserves an existing workbook and removes the temporary file. Existing
destination permission bits are copied before replacement; a permission-setting
error also preserves the original file. This protects against failed writes;
it is not a power-loss durability guarantee.

Application sums the linear predictor before exponentiating. Invalid or
unrepresentable factors and rates raise `ValueError`; export also rejects
unrepresentable numeric per-unit factors. Zero observed claims can recalibrate
the base to zero. Workbook labels are literal text, including `=1+1`; numeric
and boolean level labels keep their types.

Recalibration is on by default and shifts the base to reproduce the observed
claim amount on `Run.train_indices` only. Direct GLMs and distilled students
keep the existing fit and holdout; the CLI does not refit on the full frame.
Holdout outcomes cannot change the exported rates or calibration factor.

Use `--no-recalibrate` when the structural model total is required. The tutorial
exports with `recalibrate=False` plus training-frame metadata and reports a
separate external training multiplier. Library `export_tariff` callers choose
their calibration frame explicitly and must supply a finite, non-negative 1D
vector of aggregate claim amounts with one value per calibration row. Keep
evaluation rows separate from that frame.

!!! danger "Application boundary"

    Tariff application rejects unseen categorical levels and non-finite numeric
    inputs. Do not silently map an unknown quote-time category into a factor.
    Resolve the data contract or publish an explicitly approved mapping first.

### Distill a GBM into a GLM tariff

A positive-objective GBM is not itself a multiplicative table. Distillation
fits a GLM student to the GBM's predictions so that the GBM can be expressed
as a tariff. It is optional and is not a way to improve accuracy: the direct
GLM already exports a tariff, and a student can fit held-out claims better or
worse than the direct GLM. Distill a held-out GLM student explicitly:

```bash
azoic export-tariff \
  --config experiment.yaml \
  --model tweedie-gbm \
  --distill \
  --out distilled-tariff.xlsx
```

The workbook describes the student and includes held-out teacher/student
fidelity metadata. The student is a log-link `RiskGLM` that inherits the
teacher's objective as its family -- and the Tweedie power when the objective
is tweedie -- fits with the `RiskGLM` default `alpha=0.001`, and reuses a copy
of the teacher's already-fitted preprocessing, so bins and group mappings are
not relearned from the holdout. Teacher predictions and exposure must be
positive and finite on both the fit and validation frames. Fidelity measures
agreement with teacher predictions, not accuracy against claims. The CLI uses
the run's stored training and test positions. Direct `distill_gbm` callers must
supply disjoint observations: the object-identity guard rejects the same frame
object, but separate objects or copies do not prove row independence. The
Python distillation API also preserves generic fitted upstream transforms;
exporting its student still requires the supported preprocessing above. The
[freMTPL2 tutorial](fremtpl2.md) applies the workbook
after fitted preprocessing and compares it with the direct GLM, raw GBM, and
structured teacher on the same held-out claims. It exports with
`recalibrate=False` and training-frame feature metadata, then reports raw metrics
and a separate external multiplier based on each candidate's own training O/P,
including the applied workbook. Calibration, Lorenz, and common training-bin age
comparisons accompany deviance, D², Gini, O/P, and portfolio totals.

Before using a distilled tariff, compare it with the direct GLM on the same
held-out claims, as the tutorial does; fidelity cannot replace that
comparison. The student approximates the teacher's predictions, so it
inherits their weaknesses, such as effects attenuated by early stopping, and
its penalty is not chosen on claims. A single split is descriptive: with a few
thousand held-out claims, D² differences of a few tenths of a point can be
sampling noise. The direct GLM remains the default; review both tariffs'
held-out results and factors before choosing the student.

### Choose base levels

A categorical feature's base level is the level with factor 1; the base rate
refers to it. Exports and revisions use the model's first level of each
feature unless you pass `reference=`, a mapping from feature to typed level.
The keys are the GLM's categorical inputs after preprocessing, so a binned or
grouped feature takes a bin or group label. Moving a base level changes the
base rate and every factor of that feature, but not the prices.

```python
from azoic import export_tariff_json, most_exposed_levels

reference = most_exposed_levels(fitted_glm, development, "exposure")
path = export_tariff_json(
    fitted_glm,
    "typed-tariff",
    cases=synthetic_cases,
    feature_units={"driver_age": "years", "region": "category"},
    reference=reference,
)
```

`most_exposed_levels` passes the frame through the fitted preprocessing and
returns, for each categorical model input, the level with the most exposure.
Ties go to the earlier level in the model's order. Every row needs at least
one day of exposure and a level the model knows. Exports never choose these
levels for you.

`extract_tariff`, `export_tariff`, `export_tariff_json`, `export_production`
(both formats), `revise_tariff` and `revise_run` accept `reference=`. A
feature you leave out keeps the model's first level. A key that is not a
categorical model input, a level the feature does not have, or a level of
another type raises `ValueError` before anything is written: `1`, `"1"` and
`True` are different levels.

A revision fixes its reference. Replacement factors are relative to it, so the
same replacement under two references gives different prices. The revision
evidence records the full reference in `revision["reference"]`, and a
production refit applies it again. Revising or exporting a revised tariff
rejects `reference=`. Revisions saved by Azoic 0.8.0 have no recorded
reference and keep the model's first levels. In the production bundle,
`specification.json` records each categorical term's `reference`, and the
workbook's `mappings` sheet shows it as `reference_level`.

The CLI always uses the model's first levels, because it has no typed input
for a level. Choose other base levels in Python.

## Score an outcome-free frame

Fitted workflow pipelines do not need outcome columns at prediction time.
Select exactly the fitted predictors, in order, followed by the configured
exposure column. Keep policy identifiers and other metadata alongside the
output, outside the prediction inputs:

```python
from azoic.workflow import run_experiment

run, estimators = run_experiment(config, return_estimators=True)
pipeline = estimators["tweedie-glm"]

unlabeled = test[[*run.feature_names, config.spec.exposure]]
predictions = pipeline.predict(unlabeled)
scored = test[["policy_id"]].copy()
scored["predicted_rate"] = predictions
scored["expected_period_cost"] = predictions * test[config.spec.exposure].to_numpy()
```

Here `test` is your scoring DataFrame and `policy_id` is its identifier column;
substitute your identifier name. Merely dropping outcomes can leave unused
columns that the fitted estimator rejects.

When the config declares preprocessing, the fitted binner and grouper accept
outcome-free or feature-only frames at prediction time, and a `drop_specials`
step removes any present outcome columns before the final estimator so targets
never leak into prediction inputs. Frequency-severity pipelines strip the same
columns inside the meta-estimator instead.

## Freeze final evidence, then refit production explicitly

Finish development review and record the selected fitted run, model name and
rationale before opening the reserved final-test portfolio. Supply that frozen
selection explicitly to final evaluation. Keep the
[original membership manifest](actuarial-workflow.md#freeze-portfolio-membership-before-experimenting)
and the same target, exposure and claim valuation basis. Evaluation scores the
existing fitted candidate: it does not fit, tune, revise factors or recalibrate.

```python
import json
from pathlib import Path

import pandas as pd
from azoic import evaluate_final, export_production, load_run, refit_production, save_run

run, estimators = load_run("selected.pkl")
manifest = json.loads(Path("portfolio-membership.json").read_text())
final_test = pd.read_parquet("final-test.parquet")
evaluated = evaluate_final(
    run, estimators, model="glm", df=final_test,
    final_test_ids=manifest["final_test"],
    rationale="Selected after development tariff review and recorded approval",
)
save_run(evaluated, estimators, "evaluated.pkl")

# This example concatenates partitions with string categories.
development = pd.read_parquet("development.parquet")
full = pd.concat([development, final_test])
full.to_parquet("full-production.parquet", index=True)
production, fitted = refit_production(
    evaluated, estimators, df=full,
    rationale="Approved parameter refit on development plus the final-test portfolio",
)
save_run(production, fitted, "production.pkl")

# Author synthetic cases; never copy real policy rows into the handoff cases.
cases = pd.DataFrame({"driver_age": [25.0, 60.0], "region": ["north", "south"]})
export_production(
    production, fitted, cases=cases,
    feature_units={"driver_age": "years", "region": "category"},
    out="production-handoff",
)
```

Adapt the selected model, predictor names, synthetic levels and units to the
actual saved run. The example assumes those two predictors. All existing model
kinds support final evaluation and refit. The workbook handoff requires a
log-link GLM with supported native preprocessing; it never distills a GBM.
An external calibration multiplier is not an artifact: record it beforehand with
`revise_run(..., replacements=[], recalibrate=True)` if that is the approved
candidate. A handoff never silently recalibrates a second time.

Final IDs must be unique, match the supplied manifest exactly and be disjoint
from every development ID. The returned copied `Run.final_evaluation` binds the
selected fitted-state/configuration fingerprints, final-data fingerprint, IDs, metrics,
calibration totals and selection rationale. Development metrics stay separate.
The original run remains unchanged. An already evaluated run cannot be evaluated
again through this API. A caller can still reuse an older copy or inspect data
outside Azoic; predeclaration and one-time final use remain procedural controls.

`refit_production` requires that evaluated candidate and exactly the union of
its development and final-test membership. Supply the unchanged source portfolio
with the declared IDs and original index, or concatenate the exact frames used
for fitting and evaluation. Refit recovers each partition by ID, restores its
recorded categorical vocabulary, label dtype and ordering, then checks both
fingerprints. Keep all columns in their original order, including excluded
columns, and keep their original values and index labels. The full frame may
arrive in any row order.

For integer categories, convert each partition's labels through `object` to
a nullable integer dtype **before** concatenating or writing Parquet. For example,
if `policy_band` holds signed integer categories in both original frames:

```python
parts = [
    frame.assign(policy_band=frame["policy_band"].astype(object).astype("Int64"))
    for frame in (development, final_test)
]
full = pd.concat(parts)
full.to_parquet("full-production.parquet", index=True)
```

Use `UInt64` for unsigned integer labels. The intermediate `object` conversion
keeps integer labels exact when categories contain missing values. Refit rejects
labels that changed type or were rounded during concatenation or storage.
When vocabularies differ, the full fit uses the development category order
followed by levels found only in the final-test vocabulary. If pandas considers
two differently typed levels equal, the full portfolio keeps the original values
and types in an object column.

Refitting freezes learned native bins and groups, including interval closure and
missing and unseen destinations, and clones the final estimator's settings to
fit new parameters. It never
searches hyperparameters or relearns transformations. Recorded factor overrides
are reapplied (the latest approved replacement per typed level); the recorded
calibration policy is recomputed once on the full training portfolio.

The new `Run.production` records rationale, identities, mapping/calibration
policy, full-population rate-change summaries and predecessor evaluation.
`Run.final_evaluation` is empty for this new fit. Its metrics end in `_full` and
are training evidence only; predecessor holdout metrics do not become claims
about the new fit. `model_card` and `comparison_table` label this distinction.
Use the table for production comparisons; the development dashboard and tariff
review reject production artifacts. Revisions must precede final evaluation.

The CLI consumes those same saved artifacts and JSON declarations:

```bash
azoic evaluate-final --run selected.pkl --model glm --data final-test.parquet \
  --membership portfolio-membership.json --rationale "Frozen selection" --out evaluated.pkl
azoic refit-production --run evaluated.pkl --data full-production.parquet \
  --rationale "Approved full fit" --out production.pkl
azoic export-production --run production.pkl --cases synthetic-cases.parquet \
  --units feature-units.json --out production-handoff
python production-handoff/score.py
python production-handoff/score.py predictors.parquet rates.csv
```

`feature-units.json` maps every predictor to a nonempty unit string, for example
`{"driver_age": "years", "region": "category"}`. `synthetic-cases.parquet` has
exactly the selected predictor columns. Missing files, invalid inputs and failed
writes produce CLI parameter errors. CLI evaluation/refit require a new saved
output path; the Python `save_run` replacement policy remains unchanged.

The new handoff directory contains:

| File | Contract |
| --- | --- |
| `specification.json` | `azoic.production.1`: predictor types/declared units, portfolio basis, ordered typed mappings, exact edges/closure/routes, base/factors/formula, workbook scoring-rule version, calibration, revisions, artifact hashes, runtime/settings and evaluation/refit lineage |
| `tariff.xlsx` | `base_rate`, `factors`, `mappings`; the workbook and specification both use the same log-coefficient formula and include any recorded calibration in the base |
| `production.pkl` | Trusted same-environment production Run and fitted model; source row frames are excluded |
| `agreement.json` | Caller synthetic cases plus exact/neighboring boundaries, known levels, missing/unseen inputs and nonfinite numeric probes; expected unrounded rate or explicit rejection |
| `score.py` | With no arguments, verifies agreement cases; with input Parquet/output CSV arguments, batch scores rates and optional exposure-period costs |

JSON uses `{"$float": "inf"}`, `-inf` or `nan` for nonfinite values. A JSON
`null` represents missing input. Category levels match by scalar type and
value. For example, `true`, `1`, `1.0`, and `"1"` are distinct.
Probe construction and both recipe modes use the recorded category vocabulary
and order. Unmatched raw categories are rejected before dtype conversion.
Fixed groups send unmatched values to the declared unseen destination and
missing values to the declared missing destination. Agreement uses relative
tolerance `1e-12` and absolute tolerance zero. Before delivery Azoic reopens the
staged workbook and uses its typed mappings, base and factors to price or reject
each raw probe. A disagreement with the frozen scorer fails the export and
identifies the case or changed mapping. Rates are unrounded. Period cost
is rate times exposure in years. The recipe preserves input order and
available IDs. An existing handoff directory is rejected; failed writes remove
staging and preserve earlier bundles. The specification and saved run include
real membership IDs and aggregate outcomes; apply portfolio data controls even
though agreement inputs are synthetic.

The receiving engine must implement these mappings and pass the same cases.
Passing Azoic's Python checks does not establish agreement with an external
engine. The pure premium excludes expense and profit loadings, commercial
adjustments and taxes; see the [premium ladder](../reference/glossary.md#premium-ladder).
Release, deployment, monitoring and rollback ownership remain downstream.
Performance measurements and observed user handoffs remain M62 work.

## Export a standalone typed tariff

Use the JSON handoff when the recipient needs the pricing rules, units and
synthetic quotes. The selected production refit supplies the frozen tariff.

```bash
azoic export-production --run production.pkl --cases synthetic-cases.parquet \
  --units feature-units.json --format json --out typed-tariff
```

In Python, pass `format="json"` to `export_production`. To export an already
fitted log-link GLM, a supported native preprocessing pipeline or a
`RevisedTariff` directly, use the same synthetic predictor frame and units.
Pass the optional `DatasetSpec` to carry its currency and loss basis.

```python
from azoic import export_tariff_json

path = export_tariff_json(
    fitted_glm,
    "typed-tariff",
    cases=synthetic_cases,
    feature_units={"driver_age": "years", "region": "category"},
)
```

The export returns the path to `tariff.json` in a new directory. It uses the
fitted base or the revised base with its recorded calibration already applied.
The bundle has three files.

| File | Contents |
| --- | --- |
| `tariff.json` | `azoic.tariff.1`, tariff identity, predictor units, available loss basis and currency, ordered transformations, fitted base, log coefficients, and categorical factors with each feature's base level |
| `tariff.schema.json` | Draft 2020-12 JSON Schema for `tariff.json` |
| `agreement.json` | Matching format and tariff identity, typed synthetic inputs, exposure in years and unrounded expected rates and period costs or explicit rejections |

Keep fitted Python objects, run configuration, membership IDs and data paths
in the audit workflow. The CLI defaults to `bundle`.

Each label and nonmissing quote input has a `type` tag and a `value`.
`{"type":"bool","value":true}`, `{"type":"int","value":"2"}`,
`{"type":"float","value":2.0}`, and `{"type":"str","value":"2"}` are distinct
categorical values. Keep integer category values as decimal strings through
lookup, including values above the safe integer range of binary64. Float
values are finite JSON numbers and `null` represents missing input. The
agreement cases use `{"type":"nonfinite","value":"inf"}` (or `"-inf"`) for
infinite inputs. Use object-typed pandas columns for mixed categorical
values in Python so pandas preserves their scalar types. Excel cell limits
apply only to the workbook handoff.

### Inspect and score a batch in Python

Read the loss basis, annual base rate and factors from `tariff.json`.
Numeric terms list log coefficients. Each categorical term records its typed
`reference`, the base level that the base rate refers to, and gives each
typed level a multiplicative factor. Export uses the model's first level of
each feature as the reference unless you
[choose base levels](#choose-base-levels). A revision keeps its reference even
when it changes the level's factor.

```python
import json
from pathlib import Path

import pandas as pd

from azoic import load_tariff_json

path = Path("typed-tariff/tariff.json")
document = json.loads(path.read_text(encoding="utf-8"))
print(document["loss_basis"], document["base_rate"], document["prediction_unit"])
print(pd.DataFrame(document["numeric_terms"]))
for term in document["categorical_terms"]:
    print(term["feature"], term["reference"], pd.json_normalize(term["levels"]))

tariff = load_tariff_json(path)
quotes = pd.read_parquet("synthetic-cases.parquet").assign(exposure_years=0.5)
scores = tariff.score(quotes, exposure_col="exposure_years")
print(scores[["predicted_rate", "predicted_period_cost"]])
```

The loader reads JSON regardless of the filename and checks the format, schema
and routing rules. Each `reference` must match one of its term's levels by type
and value. Supply the raw predictors and a separate exposure column.
The scorer keeps the quote index and ignores extra columns. An invalid quote
stops the batch with its row position, index and the failed input check.
Change the exposure for a quote to change its period cost while keeping its
annual rate.

### Reproduce the scoring rules in another runtime

1. Read the required predictors in `features`. Numeric predictors accept
   finite numbers and booleans interpreted as 0 or 1. Apply `transformations`
   in array order. Bins use the listed edges and labels in order. With
   `closure="right"` an exact edge goes in the lower bin, and with
   `closure="left"` it goes in the upper bin. A missing input uses the
   recorded missing label. Groups match by tag and value and use the explicit
   missing and unseen destinations. When a later bin step consumes a text
   destination from an earlier transformation, convert that destination to a
   finite decimal number before looking up the bin. An infinite numeric input
   is rejected.
2. Resolve each numeric term and each categorical factor in the transformed
   inputs. Reject missing or nonfinite continuous values and missing or
   unmatched categorical levels at this stage. After input validation, a
   zero base produces a zero rate. Otherwise start with `log(base_rate)`,
   add each `log_coefficient * value` in numeric-term order and then
   each `log(factor)` in categorical-term order. Exponentiate the sum once.
   The annual rate must be finite and positive for a positive base. The
   `reference` labels do not enter the price.
3. Use finite, nonnegative exposure in years. Multiply the unrounded annual
   rate by exposure for the period cost. Reject a quote if this product is
   nonfinite. Agreement cases use half-year exposure. Compare prices at
   relative tolerance `1e-12` and absolute tolerance zero and match each
   accept or reject outcome.

Azoic computes expected results from the frozen fit and checks the rates,
period costs and rejections against the staged tariff before delivery.
From an Azoic checkout, run the independent reference verifier with Node.

```bash
node tests/verify_tariff.mjs typed-tariff
```

The verifier reads `tariff.json` and `agreement.json` and exits with an
error on a mismatch. Agreement in a receiving engine requires running the
cases there.

The loader recomputes `tariff_id` from the validated content and rejects a
mismatch. Anyone who edits the file can also recompute its ID. To verify the
file you received, compare its SHA-256 with the value supplied through a
trusted channel. Change prices through a revision and a new export.

## Deliver a versioned tariff plan

A tariff plan keeps the business name, version, effective date and line of
business with the verified prices in a single `azoic.tariff-plan.1` file.
Build it from an exported `tariff.json` and its sibling `agreement.json`.

```python
from azoic import TariffPlan

plan = TariffPlan.from_export(
    "typed-tariff/tariff.json",
    name="Private motor",
    version="2027.1",
    effective_date="2027-01-01",
    line_of_business="motor",
)
plan.save("private-motor-2027.1.json")
print(plan.plan_id, plan.tariff_id)
```

The version is your own label; Azoic never chooses the latest plan. The
effective date is a `YYYY-MM-DD` calendar date. The file embeds the tariff and
its agreement cases, so it needs no other file. `TariffPlan.json_schema()`
returns its Draft 2020-12 schema.

JSON is the exchange format. A `.yaml` or `.yml` file holds the same data and
gets the same `plan_id`. YAML plans are read as plain JSON data: tags, aliases
and duplicate keys are rejected, and unquoted scalars follow JSON rules. A
version such as `1.10` must be quoted to stay text; `no` and `2027-01-01`
are text. `save` writes a new file only. It reloads and verifies the staged
file before publishing it, and never replaces an existing file.

```python
import pandas as pd

plan = TariffPlan.load("private-motor-2027.1.json")
quotes = pd.read_parquet("synthetic-cases.parquet").assign(exposure_years=0.5)
scores = plan.score(quotes, exposure_col="exposure_years")
```

Loading recomputes `plan_id` and `tariff_id` and replays the embedded agreement
cases. It rejects changes that leave either ID out of sync. Both IDs are SHA-256
hashes of canonical JSON written by Python. The receiving team should record
`plan_id` and the business version, then compare the exchanged file's SHA-256
with the value received through a trusted channel.

Scoring returns the same unrounded annual rates and period costs as
`load_tariff_json`. To check prices in another runtime, write the embedded
`tariff` and `agreement` objects to `tariff.json` and `agreement.json` and run
the reference verifier or the receiving engine on them.

### Trace how a quote was rated

Use `score_with_trace` to see which rules and factors produced a quote's
price. For a half-year quote with a base rate of EUR 100, a routed age factor
of 1.5 and all other factors equal to 1, the running annual rate reaches
EUR 150 and the period cost is EUR 75.

```python
import json

import pandas as pd

from azoic import TariffPlan

plan = TariffPlan.load("private-motor-2027.1.json")
quote = pd.read_parquet("synthetic-cases.parquet").head(1).assign(exposure_years=0.5)
scores, traces = plan.score_with_trace(quote, exposure_col="exposure_years")
print(json.dumps(traces[0], indent=2, allow_nan=False))
```

The `scores` DataFrame matches `score`. Each trace identifies its quote by
zero-based row position and records the `tariff_id`, `plan_id` and `version`.
The same method on a standalone scorer from `load_tariff_json` records the
`tariff_id` alone.

Read `routing` in order to follow each rule's tagged input and destination.
Routes are `edge` for a bin lookup, `group` for a matching category, `missing`
for missing input, and `unseen` for an unmatched category. A bin lookup reports
a zero-based `bin_number`. Other routes report `null` for that field, and a
missing input appears as `null`.

Read `terms` to follow the annual rate from the exported `base_rate`, which
already reflects any applied calibration. Numeric terms show the log
coefficient, its product with the input (`contribution`) and the exponentiated
factor. Categorical terms show the tagged level and its stored factor.
Each `running_rate` comes from the accumulated log rate. Unrepresentable
contributions, numeric factors and running rates appear as `null`. A zero
base gives a zero running rate. The trace ends with `exposure_years` and the
exact unrounded `predicted_rate` and `predicted_period_cost`.

### Compare two saved tariff versions

Call `before.compare_versions(after)` to see the stored pricing changes, and
`before.compare_premiums(after, quotes, exposure_col=...)` to measure their
effect on quote prices. For example, both of these motor plans have a base
rate of EUR 100, a bin edge at age 30, and factors of 1 for the lower bin and
1.5 for the upper bin. The new plan puts age 30 in the lower bin. The same
half-year quote costs EUR 75 before and EUR 50 after: a ratio of 2/3 and a
premium change of −33.3%.

```python
import json

import pandas as pd

from azoic import TariffPlan

before = TariffPlan.load("private-motor-2027.1.json")
after = TariffPlan.load("private-motor-2027.2.json")
comparison = before.compare_versions(after)
print(json.dumps(comparison, indent=2, allow_nan=False))

quotes = pd.DataFrame({"driver_age": [30.0], "exposure_years": [0.5]})
per_quote, summary = before.compare_premiums(after, quotes, exposure_col="exposure_years")
print(per_quote[["before_period_cost", "after_period_cost", "ratio", "change_band"]])
print(summary[["priced_by_both", "before_period_cost", "after_period_cost", "premium_change"]])
```

The comparison reports each plan's IDs, business labels, prediction unit and
loss basis. Check `loss_basis_changed` before interpreting term changes.
`base_rate` and `terms` show the before and after values, their `ratio`, and
the status `unchanged`, `changed`, `added` or `removed`. The ratio is the
multiplicative effect of the change on price: after divided by before for the
base rate and categorical factors, so 0.5 to 0.6 gives 1.2 and 2.0 to 2.1
gives 1.05. Numeric terms store log coefficients, so their ratio is
`exp(after - before)`, the change in the factor per unit of the input.
Categorical terms match levels by type and value. A predictor kind change
produces a removal and an addition. The ratio is `null` for added or removed
rows, for a base rate or factor that was zero before, and when the result is
outside the floating-point range: it overflows, or it underflows to zero
although the after value is not zero.

`references` gives each categorical feature's typed base level before and
after, with `null` on a side where the feature has no categorical term, and a
`changed` flag. The `base_rate` row is the multiplier applied before the term
factors. It equals the rate at the base levels with every numeric input at
zero only while the base levels' factors are 1, which a revision can change.
Moving the base level of a feature changes the base rate and every factor of
that feature by one common ratio, its inverse on the base rate, while prices
stay the same. Use `compare_premiums` to measure the effect on prices.

`routing` lists the rules on each side for every transformed feature, in
scoring order. The `changed` flag compares bin edges, closure, label order
and missing destinations, or typed group mappings and their missing and
unseen destinations. Renaming a step or reordering entries within a group
mapping leaves that flag false. In this example the base and terms stay the
same, and the change in bin closure accounts for the price difference.

### Measure the premium change between versions

`compare_premiums` prices the same quotes with both plans. It never fits and
needs no claims data. It returns two DataFrames, `per_quote` and `summary`.

`per_quote` keeps the quote index. For each version, the `before_` and
`after_` columns give the annual rate, the period cost, the outcome (`rate` or
`reject`) and the rejection reason. The reason is the message `score` would
raise for that row, without its row prefix. A rejection leaves that version's
rate and cost as `NaN` instead of stopping the comparison, so a renewal book
can contain a level known to only one version. `ratio` is the after period
cost divided by the before period cost. `change_band` uses the tariff review's
bands: right-closed intervals with edges at −50, −20, −5, 0, 5, 20 and 50
percent, `unchanged` for a move within 1e-10 % (a relative 1e-12), and
`undefined (zero before)` when the before cost is zero. The tolerance absorbs
rounding in log-space scoring: a plan rebased to another base level can price
a quote one floating-point step apart, and the band still reads `unchanged`. The ratio is `NaN` and the band is `None` unless both
versions price the quote. Columns named in `by` follow, copied from the quotes.

`summary` starts with the overall row, followed by one row for each level of
each `by` column, in order of first appearance. Levels match by type and
value, so `1`, `True` and `"1"` stay apart, and missing values form one level.
Each row reports the number of quotes that both versions price, their exposure
years, their before and after period costs, and the premium change,
Σ after ÷ Σ before − 1. The change is `NaN` when Σ before is zero. The row
also counts quotes newly rejected, newly accepted and rejected by both; with
`priced_by_both`, these counts add up to the row's quotes. `premium_level` is
`pure premium`, because a tariff plan holds the
[pure premium](../reference/glossary.md#premium-ladder): the change excludes
loadings, commercial adjustments and taxes.

The quotes must contain every predictor of both versions, the exposure column
and the `by` columns. A missing column raises `ValueError` naming it. So do a
repeated `by` name, one that clashes with an output column, an exposure column
that is a predictor of either version, and plans with different loss-basis
currencies, all before any quote is scored. Invalid values in a row, including
its exposure, are rejections. `score` and `score_with_trace` still raise at
the first rejected row.

## Operational checklist

- Preserve the config, data fingerprint, and generated report together.
- Compare candidates on the same held-out rows.
- Record optional integrations without moving business logic into them.
- Check workbook totals and reference levels before deployment.
- Score an outcome-free frame to prove target and claim-count columns are not
  required at prediction time.
- Treat tariff deployment, approvals, monitoring, and rollback as downstream
  controls, not assumptions hidden inside a modelling library.

[Review configuration and CLI details](../reference/configuration-cli.md){ .md-button }
[Open the freMTPL2 operations example](fremtpl2.md){ .md-button .md-button--primary }
