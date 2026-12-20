# M82–M83 — The role of GBM-to-GLM distillation

[Delivery order and status](../README.md#current-focus)

Recorded on 2026-12-12 from `main` at `de3ba38`, where PR #40 merged M77. The
latest release is 0.8.0. The maintainer asked whether Azoic should give up
distillation, accepted the recommendation below and asked for it to be applied
on a branch.

## How to use this page

- M82 is scheduled. It changes documentation and design records only.
- M83 is gated: start it only after its trigger is recorded in the
  [current-work page](../README.md#current-focus). Finishing M82 is not a trigger.
- Apply the [deprecation conditions](#deprecation-conditions) when P3 closes or
  M83 reports its real-portfolio comparison.
- Before changing `distill_gbm`, read the
  [tariff contracts](../design.md#tariff-review-final-evaluation-and-production).

## What distillation does today

Facts at `de3ba38`.

- `distill_gbm(teacher, X_fit, X_validation)` fits a log-link `RiskGLM` student
  to the teacher's predictions on the fit frame. The student inherits the
  teacher's objective as its family and keeps the `RiskGLM` default
  `alpha=0.001`. No penalty is chosen on claims.
- The teacher must be a fitted `RiskGBM` or a pipeline ending in one. The
  student reuses a copy of the teacher's fitted preprocessing, so a GBM trained
  on raw features yields a student on raw features, not on the tariff's bins
  and groups.
- `distillation_metrics_` holds fidelity on the validation frame only: the
  teacher–student deviance and the ratio of student to teacher totals. Nothing
  in the API compares the student with claims or with the direct GLM.
- `azoic export-tariff --config --distill` runs it on the run's stored training
  and test positions. The tutorial's scoring chapter compares the applied
  workbook with the direct GLM, raw GBM and structured teacher on the same
  held-out claims, without standard errors.

## Evidence

### freMTPL2

Run on 2026-12-12 outside the test suite, from the tutorial's cached data and
configuration: 534,138 training and 133,535 test policies from its random 20%
split, with 5,237 test claims. Each model is multiplied by its own training
O/P before evaluation. D² uses exposure-weighted Tweedie deviance at power 1.5
against the constant test mean. The standard error of each model's D²
difference from the direct GLM is computed per policy on the same test rows,
so it is paired. It linearizes the whole ratio, null deviance included,
because the null comes from the same claims; a rerun on 2026-12-20 added
this and reproduced every other figure. Holding the null fixed changes the
students' standard errors by less than 0.2% and the others' by less than
0.7%.

Tuned GBMs chose their tree count on an inner 80/20 split of the training rows.
Structured teachers learn on the GLM's bins and groups. Those supervised
mappings were fitted on all training rows, inner validation included, so the
50-tree search is not fully nested as rule 10 requires, although it did not
use outer-test outcomes. Raw GBMs use raw features; their students were fitted on the GLM's
bins outside `distill_gbm`, which cannot do this. The claims refit multiplies
each rating factor's log contribution by a coefficient and adds a base, both
fitted on training claims with the student's family.

| Model | Test D² | Gain vs direct GLM (points) | Paired SE | z | Gini |
|---|---|---|---|---|---|
| Direct Tweedie GLM (tutorial) | 5.279% | — | — | — | 0.320 |
| Frequency–severity GLM, same bins | 5.375% | +0.095 | 0.107 | 0.89 | 0.321 |
| Raw GBM, 100 trees (tutorial) | 6.073% | +0.794 | 0.509 | 1.56 | 0.342 |
| Raw GBM, 250 trees (tuned) | 5.765% | +0.485 | 0.632 | 0.77 | 0.339 |
| Structured teacher, 100 trees (tutorial) | 5.674% | +0.394 | 0.339 | 1.16 | 0.331 |
| Structured teacher, 50 trees (tuned) | 5.716% | +0.437 | 0.350 | 1.25 | 0.335 |
| `distill_gbm` student of the 100-tree structured teacher | 5.495% | +0.216 | 0.233 | 0.93 | 0.329 |
| … with the claims refit | 5.497% | +0.217 | 0.170 | 1.28 | 0.330 |
| `distill_gbm` student of the 50-tree structured teacher | 5.377% | +0.097 | 0.300 | 0.32 | 0.331 |
| … with the claims refit | 5.538% | +0.258 | 0.215 | 1.20 | 0.333 |
| Student of the 100-tree raw GBM, GLM bins | 5.593% | +0.313 | 0.261 | 1.20 | 0.333 |
| … with the claims refit | 5.601% | +0.321 | 0.223 | 1.44 | 0.332 |
| Student of the 250-tree raw GBM, GLM bins | 5.675% | +0.395 | 0.253 | 1.56 | 0.333 |
| … with the claims refit | 5.663% | +0.384 | 0.214 | 1.80 | 0.334 |

A raw GBM with 1,000 trees overfit (−2.10 points). The direct GLM's penalty
barely mattered: `alpha` of 0.01 and 0.0001 moved D² by +0.03 and −0.003 points.

- Every student beat the direct GLM, but none by twice its paired standard
  error. Neither did any GBM.
- Within the same bins, the `distill_gbm` students kept 55% (100-tree teacher)
  and 22% (50-tree teacher) of their teachers' gains, and 55% and 59% after
  the claims refit. The rest is plausibly interactions, which a multiplicative
  tariff cannot hold. Adding the strongest interaction to the direct GLM was
  not tested.
- The tuned 50-tree teacher fitted claims better than the 100-tree teacher, yet
  its student was the weakest. Its claims-refit coefficients were 1.1–2.0: the
  student's effects were attenuated, plausibly inherited from a teacher stopped
  early, although the study does not isolate the cause. Fidelity pointed the
  wrong way: teacher–student deviance 0.41, against 0.62 for the stronger
  student.
- At the claims-refit students' standard errors, and assuming they shrink with
  the square root of the number of claims, detecting a 0.3-point gain with 80%
  power at the 5% two-sided level needs roughly 13,000–23,000 test claims,
  2.5–4.3 times this test set. At the plain `distill_gbm` students' errors it
  needs about 25,000–41,000, 4.7–7.9 times.

### Synthetic portfolios

Four seeds with known true rates. Each result is the excess deviance against
the truth, indexed for each seed to a direct GLM whose second-difference
penalty is chosen on claims (100), then averaged over the seeds. Penalties
chosen with the true rates are left out.

- Students of a weak teacher (194): 129–133.
- Students of a tuned teacher (99): 91–95.
- With the student's penalty chosen on held-out claims and a claims refit
  that fits one slope to each of the student's age, power and density curves
  and re-estimates region as a categorical factor, students reached 90.5 from
  the weak teacher and 89 from the tuned one; by seed, from 23% better to 1%
  worse than the direct GLM.
- Smoothing the student afterwards gave 92.3–92.6 for the tuned teacher,
  against 93.1 for the plain student with its penalty chosen on claims, an
  edge that comes mostly from one seed. For the weak teacher it was worse:
  131.8–132.1 against 131.4. Smoothed factors extracted from SHAP values were
  worse than the plain student in all eight teacher–seed runs (95.0 for the
  tuned teacher).

Fidelity cannot separate these cases, because it measures agreement with the teacher.

The study scripts and their outputs are kept outside Git, under the ignored
`evidence/m82-distillation/` directory of the checkout that ran them.

## Decisions accepted on 2026-12-12

1. Keep `distill_gbm` and `export-tariff --distill`; their behaviour does not change.
2. Present distillation as an optional way to express a GBM as a multiplicative
   tariff, not as an accuracy method or as Azoic's main path. The direct GLM
   stays the default route to a tariff.
3. Before a distilled tariff is used, compare it with the direct GLM on the
   same held-out claims. A single split is descriptive, and a difference within
   about twice its paired standard error is not evidence either way.
4. Do not build in Azoic: mixing teacher predictions and claims in the target
   with automatically chosen weights, factor extraction from SHAP values, or
   interaction purification.
5. Anchor distillation to claims only when a named team relies on it (M83).
6. Deprecate distillation under the [conditions below](#deprecation-conditions).

## Scheduled milestone

### M82. Present distillation as an optional translation

Documentation and design records only.

1. Record this page, the [current-work](../README.md) entries and the
   [design contract](../design.md).
2. Where users meet distillation, present it as optional and not as an
   accuracy method: the README's feature list, the model-choice guide, the
   operations guide, the glossary, the `distill_gbm` docstring, the packaged
   tariff skill's export reference, the manual-tariff chapter's introduction
   and the changelog.

**Done when:**

- No user-facing page presents distillation as the route to a tariff or as a
  gain in accuracy.
- The operations guide states that the student's penalty is fixed and that the
  student can carry over the teacher's weaknesses, and asks for the comparison
  with the direct GLM on held-out claims.
- `just check`, `just docs-build` and `git diff --check` pass, and an
  independent review leaves no unresolved finding.

## Gated milestone

### M83. Anchor distillation to claims

**Trigger:** a named pricing team states in writing that it uses, or will use,
a distilled tariff for a production or filed tariff, and supplies a real
portfolio on which the feasibility check below passes. Requires M82.

**Feasibility check, before any implementation.** Record with the team:

- the comparison: the M83 student against the direct GLM on the same held-out
  claims, by exposure-weighted Tweedie deviance at power 1.5, expressed as D²
  points against the test's constant-mean null, at the 5% two-sided level;
- the sampling unit for its standard error: the policy, or the policyholder
  when one holds several policies;
- the smallest gain that would justify the distilled tariff, agreed with the
  team's pricing actuary. On freMTPL2, 0.3 points is about 6% of the direct
  GLM's explained deviance;
- the inner split of the training rows, which keeps each unit's rows
  together;
- the projected power. Fit the direct GLM, a teacher and today's
  `distill_gbm` student, with any learned preprocessing, on the
  inner-training rows only. Compute the paired standard error of their D²
  difference on the inner-validation rows as in item 4, and multiply it by
  the square root of the number of inner-validation units over the number
  of outer-test units, which assumes that units vary alike in both. The
  agreed gain must be at least 2.802 projected standard errors
  (1.960 + 0.842), which gives 80% power at the 5% two-sided level.

At freMTPL2's outer-test standard errors, a 0.3-point gain would need about
25,000–41,000 test claims for today's `distill_gbm` students and
13,000–23,000 for the claims-refit students, so the check may be stricter
than the final comparison needs. If the projected power is below 80%, M83
stays gated; record the result in the current-work checkpoint.

1. Choose the student's penalty by claims deviance on an inner split of the
   training rows instead of keeping `alpha=0.001`. Fit everything that ranks
   the candidate penalties (the teacher, learned bins and groups, and any
   claims refit) on the inner-training rows only, or fix it beforehand without
   inner-validation outcomes. Then refit the chosen procedure on all training
   rows and score the outer test once (rule 10).
2. Refit each rating factor's scale on training claims, report the
   coefficients and export the refitted tariff.
3. Accept a teacher trained on raw features together with the tariff's
   preprocessing, so that the student uses the tariff's bins and groups.
4. Beside fidelity, report for the student and the direct GLM on the same
   held-out claims: the deviance above from `sklearn.metrics` (rule 5), D²,
   Gini, a calibration table and O/P (rule 6). Add the paired standard error
   of the D² difference over the agreed sampling units, linearizing the whole
   ratio as the study does. For unit `c` with exposure `W_c`, take
   `D_c = W_c * (d_glm(c) - d_student(c))` and `N_c = W_c * d_null(c)`, where
   each `d` is the unit's mean deviance from the same sklearn function with
   its rows' exposures as weights, and `d_null` predicts the test's constant
   mean; the study's own deviance formula is not reused. The D² difference is
   `R = sum(D_c) / sum(N_c)`, and its standard error is
   `sqrt(sum((D_c - R * N_c) ** 2)) / sum(N_c)`; multiply both by 100 to
   express them in D² points. The null deviance comes from the same claims,
   so it is not held fixed; the constant mean needs no term of its own,
   because it minimizes the null deviance. Report them in
   `distillation_metrics_`, the workbook metadata and the CLI output.

Fix the interface on this page before work starts, including whether existing
calls keep today's defaults.

**Done when:**

- Seeded synthetic tests show that inner-validation outcomes never reach the
  fits that rank penalties and that outer test claims are never seen before
  the final evaluation. They also show that the refit recovers a known scale,
  that a raw teacher works with the tariff's preprocessing, and that the
  reported comparison matches an independent calculation.
- The predeclared comparison on the team's portfolio is reported with its
  paired standard error and power calculation, and recorded in the
  current-work checkpoint.
- The standard checks pass.

## Deprecation conditions

Deprecate `distill_gbm` and `export-tariff --distill` in the next minor
release, with a changelog entry, if either holds:

1. P3 closes, with its portfolio study, practitioner observations and
   receiving-engine pilot each meeting its closing criterion, and no named
   team has stated in writing that it uses, or will use, a distilled tariff
   for a production or filed tariff. Such a statement prevents deprecation
   under this condition even if M83 stays gated for lack of power.
2. M83 ran after its feasibility check projected at least 80% power for the
   agreed gain, and its predeclared comparison does not show the M83 student
   beating the direct GLM at the 5% two-sided level.

Record the decision in the current-work page. Removal needs a separate decision.
