# Maintenance and current work

This page is the sole current-status authority. For setup and checks, use
[CONTRIBUTING](../CONTRIBUTING.md); for durable contracts, use [design](design.md).
Read historical records only when their evidence is needed.

## Current focus

Complete one engineering milestone per session in the order below. Mark it `◐`
before implementation and `☑` after its acceptance checks pass. Record actual
results and the exact next action in the checkpoint, then stop.

- ☑ [M65 — Verify the exported workbook price](milestones/m65-workbook-pricing.md).
  The receiving-engine pilot and M62 workbook tasks require the corrected export.
- ☑ [M66 — Catch invalid inputs and unusable results](archive/m66-workflow-validation.md).
- ☑ [M67 — Measure and reduce large-review time](archive/m67-review-performance.md).
- ☑ [M68 — Let reviewers decide after seeing the evidence](archive/m68-review-decisions.md).
- ☑ [P1 — Verify the workbook from raw quote inputs](milestones/azoic-080-review-remediation.md#p1-verify-the-workbook-from-raw-quote-inputs).
- ☑ [P2 — Carry the loss basis into reports](milestones/azoic-080-review-remediation.md#p2-carry-the-loss-basis-into-reports).
- ☑ [M69 — Export a standalone typed tariff](milestones/azoic-080-review-remediation.md#m69-export-a-standalone-typed-tariff).
- ☑ [M70 — Score and verify the exported tariff](milestones/azoic-080-review-remediation.md#m70-score-and-verify-the-exported-tariff).
- ☑ [M71 — Deliver a versioned technical tariff](milestones/m71-tariff-plan.md).
  Requires M69/M70; its adoption evidence joins the receiving-engine pilot.
- ☑ Branch review fixes for standalone tariff filenames, YAML plan labels and
  tutorial claim cap precision.
- ☑ [M72 — Trace how a quote was rated](../docs/guide/operations.md#trace-how-a-quote-was-rated)
  with `score_with_trace`.
- ☑ [M73 — Compare two saved tariff versions](../docs/guide/operations.md#compare-two-saved-tariff-versions)
  with `compare_versions`.
- ☑ [M74 — Standardize premium and ratio terminology](milestones/m74-premium-terms-and-tariff-versions.md#m74-standardize-premium-and-ratio-terminology).
  Must pass before the 0.8.0 tag.
- ☑ [M75 — Report version changes as ratios and record base levels](milestones/m74-premium-terms-and-tariff-versions.md#m75-report-version-changes-as-ratios-and-record-base-levels).
  Must pass before the 0.8.0 tag; changes unreleased formats.
- ☑ [M76 — Measure the premium change between two versions](milestones/m74-premium-terms-and-tariff-versions.md#m76-measure-the-premium-change-between-two-versions).
  Requires M75. Merged in PR #39 and released in 0.8.0.
- ☑ [M77 — Choose base levels on every export path](milestones/m74-premium-terms-and-tariff-versions.md#m77-choose-base-levels-on-every-export-path).
  Requires M75.
- ☑ [M82 — Present distillation as an optional translation](milestones/m82-distillation-role.md#m82-present-distillation-as-an-optional-translation).
  Requested by the maintainer on 2026-12-12 after the distillation study.
  Documentation and design records only; behaviour is unchanged.

0.8.0 is tagged and released at `e867cb5` (the merge of PR #39), so it includes
M74–M76. [PR #41](https://github.com/ThomasBury/azoic/pull/41) (M82)
prepares 0.9.0, which adds M77 and M82; it is not tagged or published. Tagging and publication still require explicit
maintainer authorization.

**Gated work.** Do not start these milestones until their trigger is recorded
here. Finishing an earlier milestone is never a trigger.

- ⏸ [M78 — Decide the pricing-chain scope](milestones/m74-premium-terms-and-tariff-versions.md#m78-decide-the-pricing-chain-scope):
  a named pricing team or receiving engine asks for technical or commercial
  premiums and supplies its loading basis.
- ⏸ [M79 — Load the pure premium to the technical premium](milestones/m74-premium-terms-and-tariff-versions.md#m79-load-the-pure-premium-to-the-technical-premium):
  M78 accepted and expected outputs supplied.
- ⏸ [M80 — Apply commercial adjustments](milestones/m74-premium-terms-and-tariff-versions.md#m80-apply-commercial-adjustments):
  a receiving team's written specification; requires M79.
- ⏸ [M81 — Separate eligibility and decline rules](milestones/m74-premium-terms-and-tariff-versions.md#m81-separate-eligibility-and-decline-rules):
  the M71 eligibility condition; requires M76.
- ⏸ [M83 — Anchor distillation to claims](milestones/m82-distillation-role.md#m83-anchor-distillation-to-claims):
  a named pricing team states in writing that it uses, or will use, a
  distilled tariff for a production or filed tariff, and supplies a real
  portfolio on which the M83 feasibility check passes.

[P3](milestones/azoic-080-review-remediation.md#p3-collect-the-pricing-and-handoff-evidence)
covers the actuarial study, practitioner observations, and receiving-engine pilot.
Recruitment can begin now, and the study can begin once a pricing actuary is
available. The M62 workbook tasks require P1. The receiving-engine pilot
requires M70.

## Completed work and ongoing observations

- **0.7.2 delivery ☑** — published on 2026-11-19 from reviewed commit `15c9ec1`.
  [GitHub v0.7.2](https://github.com/ThomasBury/azoic/releases/tag/v0.7.2) and
  [PyPI 0.7.2](https://pypi.org/project/azoic/0.7.2/) are verified.
  [PR #30](https://github.com/ThomasBury/azoic/pull/30) merged at `fc13cb4`.
- **Pages tutorial snapshot ☑** — the Pages workflow uses the verified
  freMTPL2 archive attached to GitHub v0.7.1 after two OpenML metadata failures.
  The tutorial and strict site build passed locally.
- **0.7.1 delivery ☑** — published on 2026-11-19 from reviewed commit `eeda716`.
  [GitHub v0.7.1](https://github.com/ThomasBury/azoic/releases/tag/v0.7.1) and
  [PyPI 0.7.1](https://pypi.org/project/azoic/0.7.1/) are verified.
  [PR #29](https://github.com/ThomasBury/azoic/pull/29) merged at `bb2d04a`.
- **0.7.0 delivery ☑** — published on 2026-11-18 from reviewed commit `c52ce88`.
  [GitHub v0.7.0](https://github.com/ThomasBury/azoic/releases/tag/v0.7.0) and
  [PyPI 0.7.0](https://pypi.org/project/azoic/0.7.0/) are verified.
  [PR #29](https://github.com/ThomasBury/azoic/pull/29) carries the changes and
  the 0.7.1 follow-up.
- **0.6.2 audit remediation:** portfolio and fitted-model identity and the
  workbook label and mapping fixes are complete. M65 addresses the later
  finding on continuous-price arithmetic after reopening the workbook.
- **0.6.2 delivery ☑** — published on 2026-11-12 from reviewed commit `d459cd4`.
  [GitHub v0.6.2](https://github.com/ThomasBury/azoic/releases/tag/v0.6.2) and
  [PyPI 0.6.2](https://pypi.org/project/azoic/0.6.2/) are public and verified.
  [PR #28](https://github.com/ThomasBury/azoic/pull/28) was merged with
  `documentation`/`release` labels. Codex and CodeRabbit found no actionable issues;
  all nine release-commit CI jobs passed. The final checkpoint records publication
  only. No product milestone or merge is included.
- **Documentation brand colours ☑** — completed on 2026-11-12: ivory/red light
  mode, charcoal/sandstone dark mode and a compact, theme-aware homepage logo.
  Strict docs, local browser checks and contributor checks passed. The changes
  are included in 0.6.2; default Zensical components and artwork are preserved.
- **0.6.1 delivery ☑** — published on 2026-11-12 from reviewed commit `790ec57`.
  [GitHub v0.6.1](https://github.com/ThomasBury/azoic/releases/tag/v0.6.1) and
  [PyPI 0.6.1](https://pypi.org/project/azoic/0.6.1/) are public and verified.
  [PR #27](https://github.com/ThomasBury/azoic/pull/27) merged on 2026-11-12 with
  `documentation`/`release` labels. Codex found no issues; CodeRabbit's release-order
  finding is resolved. The post-publication commit records this checkpoint only.
- **Branding replacement ☑** — completed on 2026-11-12: README banner and four-badge
  row, docs logo and favicon use the supplied assets. Strict docs, local rendered
  previews and contributor checks passed; artwork and unrelated work are preserved.
- **Repository documentation consolidation ☑** — completed on 2026-11-12.
  Existing uncommitted work and historical evidence are preserved. No further
  product milestone or release is selected as part of this cleanup.
- **M62 ◐ — performance and observed handoffs:** engineering measurements and
  session preparation passed; all four actual practitioner observations remain
  pending. No practitioners have been observed. Resume only with real participants;
  scripted runs, agent trials and maintainer walkthroughs cannot complete M62.
- **Historical validation:** M64 skill installation passed on Linux and Windows.
  M63 tutorial and M56–M61 implementation completed. See the release and
  [historical records](archive/PROGRESS.md) for their original checks.

## Unfinished evidence and boundaries

| Obligation | Status and next action |
| --- | --- |
| M62 practitioner acceptance | Recruit two medior actuaries, one senior actuary and one ML engineer. Run the chain below on the P1-verified revision, repair blockers and repeat failed tasks. |
| M54/M55 independent maintainability | Obtain an independent maintainer's unaided installed-package [component recipe](../docs/reference/compatibility.md) reproduction and report ambiguities. Single-agent extension exercises are not independent evidence. |
| M47/M48 actuarial review | Run the [portfolio sensitivity study](milestones/tariff-acceptance.md#m47m48-portfolio-sensitivity) and record the actuary's decision and unresolved cost assumptions. |
| External engine/deployment | Recruit the pilot reviewers and secure staging access. Run the [pilot](milestones/tariff-acceptance.md#receiving-engine-pilot) with the verified typed export after M70. After M71, include the [tariff plan adoption test](milestones/m71-tariff-plan.md#adoption-evidence-pending-people-required). Deployment and rollback are downstream responsibilities. |
| Installed distribution and real-data tutorial | Fresh 0.8.0 wheel and sdist installs passed the distribution smokes, and the wheel passed the starter. Quarto rendered the scoring chapter with cached freMTPL2 data. A full book render of 0.8.0 remains pending. |
| Keep or deprecate distillation | When P3 closes, or when M83 reports its real-portfolio comparison, apply the [M82 deprecation conditions](milestones/m82-distillation-role.md#deprecation-conditions) and record the decision here. |
| Export wording from the M82 review | Two older documentation issues, not yet scheduled: the operations guide and chapter 4 say a structural export uses the training frame, which `export_tariff` reads only when recalibrating; the application-boundary warning does not separate unknown model-input levels from raw values that a declared workbook mapping routes. Fix both in one documentation change that renders chapter 4. |

Conditional features in [design](design.md#deferred-and-demand-gated-work) are
outside the audit remediation milestones.

## M62 observation protocol

### Preparation

Obtain agreement to observation/recording. Use anonymous participant IDs and keep
contact details separate. Use a clean directory for each attempt and record the
same checkout/lock/environment. Install dependencies beforehand; separately record
participant setup. Normal documentation/search/CLI help is allowed. Assistance by
an AI, colleague or facilitator makes the attempt assisted, not unaided acceptance.

Use the synthetic [first-model recipe](../docs/getting-started/first-model.md).
The facilitator may generate a pristine `portfolio.parquet` in advance but must
not supply its fitted outputs as participant work. Medior A starts with the recipe;
Medior B with the pristine portfolio. Declare stable IDs and reserve final periods
[before experimentation](../docs/guide/actuarial-workflow.md#freeze-portfolio-membership-before-experimenting).
Supply a synthetic incumbent rate of 400 EUR/year per development ID, with one
zero rate, explicitly as a comparison assumption. Preserve full frames, indices
and dtypes for fingerprint checks; use new output directories.

The senior receives Medior B's original/revised candidates, original development
frame and review bundle without final outcomes. The engineer receives the selected
frozen saved artifact, unchanged development/final frames, predeclared membership
and selection reasons. An upstream failure blocks the downstream chain; a facilitator
substitute can support a separate attempt but cannot pass the end-to-end handoff.

Explain only task outcomes and supplied inputs before starting. Record elapsed
and active minutes, breaks, abandoned work, errors, misunderstandings and exact
interventions. Schedule up to 90 minutes per medior/engineer task and 60 minutes
for senior review; these are session limits, not speed targets. A timeout is
unfinished. Observe without hints and capture explanations before correcting them.

### Tasks and acceptance

1. **Medior A:** fit/compare the GLM and raw GBM; hand over diagnostics, rates
   and an Excel tariff. Unaided, explain predictors, exposure weighting, rate
   versus period cost, ranking versus O/P, and workbook recalibration. The
   recipient must reproduce rates; synthetic results do not prove model superiority.
2. **Medior B:** save final membership before experiments; check explicit YAML
   predictors; fit/save candidates and resume scoring/comparison/export. Change
   one age boundary with a fixed native mapping and refit a separate candidate.
   Override a factor with a reason and one recorded training calibration. Deliver
   original/refitted/revised candidates and incumbent review. Pass only with final
   rows unused, sources preserved, identical report IDs/basis, matching workbook/
   Python rates, and a correct explanation of which operations fit or recalibrate.
3. **Senior actuary:** without the author/notebook, explain rate changes, affected
   groups, exposure/claims support, candidate scales, zero-incumbent percentages,
   uncertainty and missing evidence. Select with retained-table rationale or reject
   with justification. Rejection may pass review but blocks production approval;
   development comparisons must not be described as independent final evidence.
4. **ML engineer:** in a fresh process, load/score outcome-free quotes; evaluate
   the frozen selection once on reserved final membership; explicitly refit the
   exact original full-portfolio union. Export a new production bundle and run
   its batch recipe. Check unrounded rates, exact/adjacent boundaries and missing/
   unseen rejections. Keep predecessor final evidence attributed to the frozen fit,
   production metrics full-training only, and explain trusted pickle/environment
   limits plus deployment/rollback ownership. Python agreement is not engine agreement.

Use the [configuration](../docs/guide/experiment-configuration.md),
[preprocessing](../docs/guide/data-preprocessing.md) and
[operations](../docs/guide/operations.md) guides for these tasks.

### Evidence and repair

Store outputs, terminal logs, revision/versions and event CSVs under ignored
`evidence/m62/`, one directory per anonymous participant/attempt:

```csv
participant_id,role,attempt,task,start_utc,end_utc,elapsed_minutes,active_minutes,outcome,help,misunderstanding,evidence_path,blocker,next_action
```

Record actions/errors and exact messages without portfolio values, recovery time,
help and short verbatim explanations. Outcomes are `unaided-pass`, `assisted`,
`unfinished` or `blocked`. Keep failed and assisted attempts. Summarize by role,
link blockers to minimal fixes/focused checks, and repeat failed tasks, preferably
with fresh practitioners. Never silently upgrade an assisted attempt. M62 completes
only when all four unaided handoffs pass, blocking failures are resolved and
applicable project gates pass. Keep unobserved acceptance pending.

## Reproduce the M62 engineering measurement

After [contributor setup](../CONTRIBUTING.md#set-up-a-checkout), on Linux:

```bash
uv run python tests/benchmark_workflow.py --rows 1000000 --threads 1 --out /tmp/azoic-m62-million-1
```

Choose a new output directory; existing directories are rejected. The seeded
synthetic workload has 20 numeric/10 categorical predictors, compact levels,
no missingness, a native-preprocessed GLM and raw GBM. Fresh processes measure
fit/save and no-fit resume with prediction/report/workbook agreement checks.
Generation/imports/startup/verification are outside timed totals. Record hardware,
revision/status, versions, affinity and observed native/Arrow thread limits.
Stage RSS is sampled whole-process resident memory, not allocation deltas; report
kernel lifetime peak separately. Reads may use warm OS cache and desktop activity
is uncontrolled. Keep generated evidence outside Git. Use 500 rows for a quick
run or `uv run pytest tests/test_benchmark_workflow.py` for regression checks.

[Archived M62 methodology and results](archive/M62_VALIDATION.md) retain the full
measurement definitions, historical tables and limitations. Those measurements do
not cover tuning/FSM, large reviews, production-bundle performance, high cardinality,
missing-heavy portfolios or Windows performance. No runtime, memory or readiness promise follows.

## Latest checkpoint — M82 distillation role — 2026-12-12

Branch `docs/m82-distillation-role` from `main` at `de3ba38`, the merge of
PR #40 (M77).

The maintainer asked whether Azoic should give up distillation. On the
tutorial's cached freMTPL2 data, distilled students beat the direct GLM by
0.10–0.40 points of test D², never by twice the paired standard error, and
fidelity did not identify the weaker student. On four seeded synthetic
portfolios with known rates, students of a weak teacher had 29–33% more excess
deviance against the true rates than the direct GLM, and students of a tuned
teacher, or with a claims refit of their curves and region levels, 5–11%
less. The maintainer accepted the recommendation (keep it, present it as
optional, gate claims anchoring, record deprecation conditions) and asked for
it on a new branch with a Codex review (`gpt-6.2-sol`, high effort). The
[M82–M83 page](milestones/m82-distillation-role.md) holds the evidence and
decisions. The study scripts and outputs are under the ignored
`evidence/m82-distillation/`.

Changes in `7766f65`, documentation and design only:

- The M82–M83 page; the M82 and M83 entries above and a row in the
  unfinished-evidence table.
- Design: a tariff contract on distillation's role, and a deferred-work entry
  for M83 and the extensions Azoic will not build.
- README: distillation moves to the end of the feature list, marked optional.
- Model-choice guide: the GBM row no longer says that export requires
  distillation; it links to the new operations section.
- Operations guide: a "Distill a GBM into a GLM tariff" section. The
  application-boundary warning stays with GLM export. A closing paragraph asks
  for the comparison with the direct GLM and states the student's limits
  (revised after the review).
- The `distill_gbm` docstring, the tariff skill's export reference and an
  "Unreleased" changelog entry.

Checks on `7766f65`:

- `just check`: Ruff, Ty and 1,796 tests passed, with four skips, two
  expected failures and 1,116 warnings (537 seconds).
- `just docs-build` found no issues. The built operations page has the
  `distill-a-gbm-into-a-glm-tariff` anchor, and the model-choice link
  targets it. `git diff --check` passed.
- Not run: the tutorial book (no chapter changed) and the wheel and sdist
  smokes (the package changes only a docstring and a skill reference).

Review: `codex exec -m gpt-6.2-sol -c model_reasoning_effort=high -s
read-only --disable memories` reviewed `de3ba38..40e1fda` from a brief that
listed the accepted decisions and the evidence directory. Its log shows it read
the diff, the changed files, chapters 4, 5 and 10, the study scripts and
outputs, the P3 protocol and the tariff and workflow source, and ran only
read-only Git and shell commands and JSON arithmetic. It consulted no memory
notes. It reported four major and seven minor findings.

Fixed:

- Finding 1 (major), study nesting: the page says the structured teacher's
  50-tree search used bins and groups fitted on all training rows, so it is
  not fully nested.
- Finding 2 (major), M83's power gate: before the outer test is scored, M83
  records the comparison, the smallest gain agreed with the team's pricing
  actuary and a power calculation from an inner split. The trigger requires a
  written statement of reliance; deprecation condition 1 requires P3's three
  closing criteria.
- Finding 3 (major), leakage in M83's penalty choice: the fits that rank
  penalties use inner-training rows only; the chosen procedure is refitted on
  all training rows and the outer test is scored once. The done-when tests
  this.
- Finding 4 (major), superiority as a condition of use: the guide keeps the
  direct GLM as the default and asks for a review of both tariffs' held-out
  results and factors. Chapter 10's introduction links to chapter 4's
  comparison, which includes the direct GLM and the distilled workbook.
- Finding 5 (minor), M83's metrics: sklearn's exposure-weighted Tweedie
  deviance at power 1.5 (rule 5), a calibration table and O/P (rule 6), and a
  paired standard error from the same function.
- Finding 6 (minor), retained gains: 55% and 22% for the plain students, 55%
  and 59% after the refit.
- Finding 7 (minor), overstated inheritance: the guide, the page and M82's
  done-when say the student can carry over the teacher's weaknesses instead
  of copying its effect sizes, and the attenuation reading is qualified. The
  docstring's summary no longer promises an exportable GLM; its body says
  export needs preprocessing that `export_tariff` supports. The glossary entry
  drops the same promise and links to the operations section.
- Finding 10 (minor), synthetic and checkpoint wording: synthetic results are
  means over seeds of per-seed indexes, leaving out penalties chosen with the
  true rates (weak-teacher students 129–133, previously 128–133). Smoothing's
  edge for the tuned teacher, mostly from one seed, and its loss for the weak
  teacher are stated. This checkpoint attributes each result to its study.

Recorded, not changed, and listed in the unfinished-work table above. Both
texts predate this branch and concern GLM export, not distillation's role:

- Finding 8 (minor): the operations guide (twice) and chapter 4 say a
  structural export uses the training frame for feature metadata, but
  `export_tariff` reads `X` only when recalibrating. Fixing chapter 4 changes
  its code and needs a render.
- Finding 9 (minor): the application-boundary warning does not separate
  unknown model-input levels from raw values that a declared workbook mapping
  routes to a known level. This branch only moved the warning, which already
  allows an explicitly approved mapping.

Declined, finding 11 (minor): the review read the accepted exclusion as all
mixing of teacher predictions and claims. The maintainer accepted excluding
mixing "with automatic weights"; the brief's "target mixing" was the author's
shorthand, so the design keeps the qualifier.

Checks on the fixes in `b144854`:

- `just check`: Ruff, Ty and 1,796 tests passed, with four skips, two
  expected failures and 1,116 warnings (369 seconds). The run started after
  the docstring change; later edits touched only the glossary and these
  pages, which no test reads.
- `just docs-build` found no issues after the last documentation edit, and
  the glossary link resolves to the operations section. `git diff --check`
  passed.
- Not run: the tutorial book. Chapter 10 changes only prose; its new link
  follows the chapters' cross-chapter style, and the heading's generated id
  appears in the previously rendered chapter 4.

Second review: the same command, from a brief that listed the first
findings and their dispositions, reviewed `40e1fda..b144854` in 164 seconds.
It recomputed the study's figures from the saved outputs and found that they
match, verified both new links, and accepted the handling of findings 8, 9
and 11. It consulted no memory notes and reported one major and three minor
findings, all fixed:

- Major, M83's power gate: M83 now starts with a feasibility check before
  any implementation. It fixes the sampling unit (the policy, or the
  policyholder when one holds several policies), computes today's student's
  paired standard error on an inner split, scales it by the square root of
  the ratio of units and requires the agreed gain to reach 2.802 projected
  standard errors. Otherwise M83 stays gated. The M83 trigger above names
  the check.
- Minor, outer test: the page no longer says the outer test stayed
  untouched, since stage 2 scored other models on it before the structured
  search; the search did not use outer-test outcomes.
- Minor, synthetic refit: the page and this checkpoint name it: one slope
  for each of the student's age, power and density curves, with region
  re-estimated as a categorical factor.
- Minor, inheritance: the guide, M82's done-when and finding 7 above say
  the student can carry over the teacher's weaknesses, including attenuated
  effects.

Third review: the same command reviewed `b144854..425edd3` in 119 seconds.
It confirmed the second round's study, synthetic-refit and inheritance
fixes, consulted no memory notes, and reported two major findings, two
minor findings and a nit, all fixed:

- Major, the paired standard error: item 4 now specifies the study's
  linearized ratio estimator over sampling units, with each unit's deviance
  from sklearn, so units are weighted by exposure rather than equally. The
  feasibility check splits by unit, fits its models with any learned
  preprocessing on inner-training rows only, and states the projection's
  assumption.
- Major, deprecation with an underpowered portfolio: a written statement of
  use prevents deprecation under condition 1 even if M83 stays gated;
  condition 2 applies only after a feasibility check that projected at
  least 80% power.
- Minor, sample sizes: at freMTPL2's outer-test standard errors, a
  0.3-point gain needs about 25,000–41,000 test claims for today's students
  and 13,000–23,000 for the claims-refit students, so the check may be
  stricter than needed. The unsupported claim that it is conservative is
  gone.
- Minor, stale next action: replaced by the status below.
- Nit: the cutoff is 2.802 standard errors (1.960 + 0.842); 2.8 gives
  79.96% power.

Checks on the later rounds:

- `just check` on `425edd3`: Ruff, Ty and 1,796 tests passed, with four
  skips, two expected failures and 1,116 warnings (321 seconds). The third
  round changed only this page and the M82–M83 page.
- `just docs-build` found no issues and `git diff --check` passed after
  each round.

Fourth review: the same command verified `425edd3..8d31737` in 69 seconds
and reported no findings. It compared item 4's estimator with `stage3.py`,
recomputed the cutoff and sample sizes from the saved outputs, and consulted
no memory notes. Four rounds raised 20 findings: 17 fixed, two recorded as
follow-ups and one declined.

Status: ☑ complete. Behaviour is unchanged, and M83 stays gated.

Delivery: on 2026-12-13 the maintainer ran `/oss-pr`, which authorizes
pushing this branch and opening its pull request with the next version
prepared. [PR #41](https://github.com/ThomasBury/azoic/pull/41) opened on
2026-12-20 with the `documentation` and `release` labels.
0.9.0 is a minor release because M77 adds public API (`reference=` on every
export path and `most_exposed_levels`). The version moves in
`pyproject.toml`, `azoic.__version__`, the project's line in `uv.lock`
(`uv lock --check` passes), the three skills' `azoic-version`, the
changelog heading, the README, the installation, agent and starter pages,
and the documentation-version notes. The note on revisions saved by 0.8.0
stays. A full `uv lock` would also drop five Zensical wheel entries (32-bit
and ARM builds); that unrelated change is left out.

Checks on the bump:

- `just check`: Ruff, Ty and 1,796 tests passed, with four skips, two
  expected failures and 1,116 warnings (43 minutes, slowed by the smoke run
  below).
- `just docs-build` found no issues, and the site shows 0.9.0.
- The wheel and sdist from `uv build` passed `tests/smoke_distribution.py`
  and `azoic --help` in fresh Python 3.12 environments outside the
  checkout, with Node 26.9 on `PATH`.

Review of `1b76fca`, where all nine CI jobs passed:

- Codex found no major issues.
- CodeRabbit, minor: the D² standard error held the null deviance fixed,
  although it comes from the same claims. Fixed: item 4 of M83 now
  linearizes the whole ratio, and a rerun of the freMTPL2 study with it
  reproduced every other figure. The students' standard errors change by
  less than 0.2% and the others' by less than 0.7%; the largest z is 1.80,
  and the claims projections stand.
- CodeRabbit, low value: mark M82 complete on its own page. Declined: this
  page is the sole status authority, and milestone pages keep their
  planning class (M74's page still calls M74–M77 scheduled).

Next: Codex and CodeRabbit reviews and CI on the fix, then the
maintainer's merge. Tagging and publishing 0.9.0 after the merge need
explicit authorization. No merge, tag or publication is authorized.

## Previous checkpoint — M77 base levels on every export path — 2026-12-10

Branch `feat/m77-base-levels` from `e867cb5`, the merge of PR #39, which is
tagged `v0.8.0` and released. `f238c2f` records M76 as released in 0.8.0:
the tag included it, but the changelog still listed it under "Unreleased".

Maintainer choices before work (plan decisions 17–19): medium risk with no
plan challenge; same-provider frozen tests now and a Codex review after its
usage limit resets on 2026-12-10; the interface pinned in the plan, with
unknown `reference` keys rejected on every path; the 0.8.0 records fixed on
this branch.

Base checks on `e867cb5`: `just check` passed Ruff, Ty and 1,680 tests, with
four skips, two expected failures and 96 warnings (279 seconds).

The start record is the review base, `4448521`.

A fresh `claude -p` session (high effort; Read, Grep and Glob, edits only to
the new file, and `uv run pytest`) wrote
`tests/test_base_level_acceptance.py`, 114 tests, from the plan and public
interface only. The host applied `ruff format` to one line, then froze it at
`4d243e0`. On the base, 90 tests failed and one errored, each because M77
was missing: the `reference` keyword, `most_exposed_levels`, rejection of
unknown keys, or the recorded reference. 23 passed: behaviour M77 keeps, such
as the existing type checks and workbook price invariance. The writer left
untested: a revision saved by 0.8.0 without a reference, an empty
`reference={}` for a revised tariff, a missing exposure column in the helper,
and an unseen raw level that a grouper routes to a group.

Implementation (`059f182`):

- `export_tariff_json`, `export_production` (both formats), `revise_tariff`
  and `revise_run` take `reference=`. `extract_tariff` rejects keys that are
  not categorical model inputs, so every path does.
- `revise_tariff` extracts with the reference before applying replacements
  and records the full map in `revision["reference"]`. Revising a revision
  with `reference=` raises, as exporting one already did; `{}` counts as a
  reference there too. `refit_production` passes
  `revision.get("reference")`, so a 0.8.0 revision keeps glum's first levels.
- The bundle's `specification.json` adds a plain typed `reference` to each
  categorical term, in the same scalar form as its levels.
- `most_exposed_levels` validates exposure with `_pop_weight`, matches levels
  by type with `_category_codes`, rejects missing or unseen levels, and
  takes the first maximum of the exposure sums.
- Two regressions cover the writer's gaps: the refit of a revision without a
  recorded reference (it failed when the fallback was removed), and a
  missing exposure column in the helper.
- Documentation: a "Choose base levels" section in the operations guide, the
  design contract, the API reference row and an "Unreleased" changelog
  entry. The typing fixture and the distribution smoke call the helper; the
  smoke checks the bundle's recorded reference.

Checks on `059f182`:

- `uv run pytest tests/test_base_level_acceptance.py`: 114 passed, and
  `git diff 4d243e0 -- tests/test_base_level_acceptance.py` is empty.
- `just check`: Ruff, Ty and 1,796 tests passed, with four skips, two
  expected failures and 1,116 warnings (293 seconds).
- `just docs-build` and `git diff --check` passed. Node 26.9.0 was on `PATH`,
  so the tariff tests and the frozen tests ran the Node reader.
- `uv build` produced the wheel and sdist in a fresh directory. Fresh,
  isolated Python 3.12 installs of each passed `tests/smoke_distribution.py`
  outside the checkout and `azoic --help`.

Review (cross-provider, decision 18): after its limit reset, `codex exec -s
read-only -c model_reasoning_effort=high`, given only the reviewer brief, the
plan path, M77 and base `4448521`, reviewed `8692dce` and reported no
findings. Its log shows it read the full diff, the changed `tariff.py` and
`workflow.py` paths, the frozen tests, the M77 plan section, the design
contract and the smoke diff. It ran no tests or code, its report lists no
checked items, and it consulted its own memory notes from earlier Azoic
sessions, so it was not wholly fresh.

Deviations and residual risks:

- The frozen tests were same-provider (decision 18); the review was Codex.
- `reference={}` counts as a reference for a revised tariff and is rejected;
  the plan does not settle it and no test pins it.
- An unseen raw level that a grouper routes to a group is counted in that
  group by `most_exposed_levels`; no test pins it.
- The CLI still uses glum's first levels (plan item 3). Live agent trials and
  the Windows starter jobs were not run locally.

Status: ☑ complete. Next: push `feat/m77-base-levels` and open its PR once
the maintainer authorizes it. No merge, tag or publication is authorized.
M74–M77 are all done, and M78–M81 stay gated.

Plan review after the last scheduled milestone: a read-only Codex review at
high effort of `ec11c05...ae4418a` against the plan, looking for duplicated
abstractions, interface drift and end-to-end behaviour across export,
revision, refit, plans and both comparisons, reported no findings. Its log
shows it read the plan, this page, the source and test diffs, the Node
reader and smoke, and searched for leftover "technical" wording. It ran no
code. The full suite last ran on `059f182`, whose code equals this branch's:
later commits change only this page. PR #40 is open for M77.

## Previous checkpoint — M76 premium change between versions — 2026-12-09

Branch `feat/m76-premium-change` from `main` at `59bdd0c`, where PR #38 merged
M75. No `v0.8.0` tag exists. The maintainer chose, before work started:

- risk tier medium, with no plan challenge (plan decision 13);
- same-provider acceptance tests and review, because Codex is at its usage
  limit until 2026-12-10 09:50 (decision 13; a probe on 2026-12-07 confirmed
  the limit);
- build now, put the changelog entry under "Unreleased", open a PR when the
  gate passes, and merge only after the 0.8.0 tag (decision 14);
- the interface details now pinned in the plan (decision 15).

The start record is the review base, `b53903a`.

Base checks: in a worktree at `b53903a`, Ruff and Ty passed, and pytest passed
1,646 tests with four skips, two expected failures and 96 warnings. The one
failure, `tests/test_init.py::test_downstream_public_typing`, came from Ty not
finding the virtual environment from the worktree. It passed when rerun with
the environment visible, so the base is green. Two earlier attempts at these
steps were stopped by Claude Code because the machine ran low on memory; they
ran again one at a time.

A fresh `claude -p` session (high effort; Read, Grep and Glob, edits only to
the new file, and `uv run pytest`) wrote
`tests/test_premium_change_acceptance.py` from the plan and public interface
only. It is frozen at `f3899d4`. On the base, 28 tests failed, each with
`AttributeError` for the missing `compare_premiums`, and two passed: the
review's band edges and the unchanged `score` and `score_with_trace` messages.
The writer could not run Ruff, so the host checked the file: no lint or format
change was needed. The writer left untested what the plan does not fix: band
label text, the reason prefix, the value of the missing level, exposure
errors, a `None` currency, and the error wording.

Implementation (`5baa6a4`):

- `TariffPlan.compare_premiums` returns `(per_quote, summary)` as pinned in
  the plan. Both versions score each row through the row scorer behind
  `score`, and a `ValueError` becomes a rejection with its message. Invalid
  exposure is therefore a rejection by both versions, not a frame error.
- `score` and `score_with_trace` now share the frame check and per-row
  scorer with the comparison; their messages are unchanged.
- `metrics._change_bands` holds the review's bands. The review uses it with
  `undefined (zero incumbent)` and the comparison with
  `undefined (zero before)`.
- `by` levels are built before scoring, matched by `_category_key`, with all
  missing values in one level. An unhashable `by` value raises `TypeError`
  before scoring.
- Summary sums are floats even for an empty quote frame; NumPy's weighted
  `bincount` returns integers for empty input. A new regression in
  `tests/test_tariff_plan.py` failed without the fix and passes with it. It
  also covers exposure rejections.
- Documentation: the operations guide replaces the manual recipe and adds a
  section on the premium change; the glossary defines it; the design
  contract, the API reference row and an "Unreleased" changelog entry
  describe it. The guide-example test checks 75 → 50, a ratio of 2/3 and a
  change of −1/3. The typing fixture and the distribution smoke call the
  method.

Checks on `5baa6a4`:

- `uv run pytest tests/test_premium_change_acceptance.py`: 30 passed, and
  `git diff f3899d4 -- tests/test_premium_change_acceptance.py` is empty.
- `just check`: Ruff, Ty and 1,678 tests passed, with four skips, two
  expected failures and 96 warnings (297 seconds).
- `just docs-build` and `git diff --check` passed. Node 26.9.0 was on `PATH`,
  so the tariff tests ran the Node agreement checks.
- `uv build` produced the 0.8.0 wheel and sdist in a fresh directory. Fresh,
  isolated Python 3.12 installs of each passed `tests/smoke_distribution.py`
  outside the checkout, including `compare_premiums` on the saved YAML and
  JSON plans, and `azoic --help`.

Review 1 (same-provider, decision 13): a fresh `claude -p` session at high
effort, read-only (Read, Grep, Glob, and `git diff`, `git log` and `git show`),
given only the reviewer brief, the plan path, M76 and base `b53903a`, reviewed
`21d6127`. It ran no tests or code. It found one minor issue and no others:

- Confirmed: a price-identical rebase with factors that are not exact in
  binary (base 100 with factors 1 and 3, against base 300 with 1 and 1/3)
  put every quote in the band `(-5, 0]` instead of `unchanged`, because
  log-space scoring prices the two versions one floating-point step apart
  (premium change −1e-15). Reproduced before the fix. The maintainer chose
  a tolerance for both the comparison and the tariff review (plan decision
  16): `metrics._change_bands` treats a move within 1e-10 % (a relative
  1e-12) as `unchanged`. Two new regressions failed before the fix and pass
  with it: the band edges around the tolerance in `tests/test_metrics.py`,
  and the reviewer's rebase pair in `tests/test_tariff_plan.py`. The guide,
  the design contract, the changelog and the pinned band rule are updated.
  The review's changed-row counts still count any difference. Fixed in
  `11a6064`.

Checks on `11a6064`: Ruff, Ty, `zensical build --strict` and
`git diff --check` passed. `pytest` on the metrics, tariff-plan,
tariff-review and frozen acceptance files passed 254 tests, and the frozen
file is unchanged since `f3899d4`. The diff from `21d6127` adds only strict
assertions. The full `just check` was stopped by Claude Code at 65% because
the machine was low on memory. Every test up to then passed. After a
restart, `just check` ran alone on `11a6064`: Ruff, Ty and 1,680 tests
passed, with four skips, two expected failures and 96 warnings (268 seconds).

Review 2 (same-provider, set up as review 1) reviewed `763ecab` against
`b53903a` and found no defects. It confirmed that the tolerance matches
decision 16 and that the review's changed-row counts still count any
difference. Its one open point was the stopped full run, which the run
above has since closed. Like review 1, it ran no code.

Final checks on `763ecab`: `uv build` produced the 0.8.0 wheel and sdist,
and fresh, isolated Python 3.12 installs of each passed
`tests/smoke_distribution.py` outside the checkout and `azoic --help`.
`git diff --check` passed, and the frozen acceptance file is unchanged since
`f3899d4`.

Deviations and residual risks:

- Both reviews were same-provider (decision 13), not Codex. Neither ran
  code; their evidence comes from reading the diff.
- Decision 16 changes the tariff review's bands: a move within 1e-10 % now
  reads `unchanged`. The changelog records it under "Unreleased".
- Live agent trials and the Windows starter jobs were not run locally; CI
  runs the starter jobs.

Status: ☑ complete. Next: open the PR from `feat/m76-premium-change`. It
merges only after the maintainer tags 0.8.0 (decision 14). No merge, tag or
publication is authorized. M77 is the next milestone, in a new session.

## Previous checkpoint — M75 version ratios and base levels — 2026-12-07

Branch `feat/m75-version-ratios` from `main` at `d6644fe`, where PR #37 merged
M74. The maintainer set the risk tier to medium (plan decision
10): Codex writes the frozen acceptance tests and reviews at high effort, with
no plan challenge. The maintainer authorized opening a PR once the gate passes;
merging, tagging and publication still need separate authorization.

The plan now pins four interface details the frozen tests need: where
`reference` sits, `ratio` replacing `difference`, the shape of `references`,
and `ValueError` for an invalid reference. They follow the existing formats
and need maintainer review in the PR.

The start record is the base, `338b168`. Codex (high effort, fresh session,
plan and public interface only) wrote `tests/test_tariff_versions_acceptance.py`,
frozen at `1e1bbaa`. On the base, 21 tests failed for missing behaviour and 7
passed: the preserved workbook levels (2), the Node reader accepting a valid
non-unit reference (1), and four loader rejections that the base raised only
because it forbids unknown fields. A base-commit script confirmed the tests'
expected first levels (`9`, `"west"`, grouped `"zoned"`) for direct, pipeline
and distilled GLMs. On `main` at `d6644fe`, `just check` passed Ruff, Ty and
1,618 tests, with four skips, two expected failures and 94 warnings.

Implementation:

- `azoic.tariff.1` categorical terms carry a required typed `reference`. The
  scorer requires it to be one of the term's levels by type and value; scoring
  ignores it. `export_tariff_json`, which every typed export path uses, writes
  the extracted or revised tariff's reference, glum's first model level.
- `compare_versions` reports `ratio` instead of `difference`: after ÷ before for
  the base rate and factors, exp(after − before) for numeric log coefficients,
  and `null` when the row is added or removed, the denominator is zero, or the
  result is not finite. A sorted `references` list reports each categorical
  feature's typed base level on both sides.
- The Node reader rejects a missing reference or one outside the levels.
- The operations guide, design contracts and unreleased changelog describe
  the reference, the ratio and the base row. Existing tests now carry
  references and ratios. The loader test adds out-of-level and `2`/`"2"`
  reference cases. The distribution smoke asserts a unit base-rate ratio and
  unchanged references.

Checks on the implementation:

- `uv run pytest tests/test_tariff_versions_acceptance.py`: 28 passed, and
  `git diff 1e1bbaa -- tests/test_tariff_versions_acceptance.py` is empty.
- `just check`: Ruff, Ty, and 1,646 tests passed, with four skips, two expected
  failures and 96 warnings (791 seconds). The extra warnings are the acceptance
  fixtures' expected unseen-level messages from AutoGrouper.
- `just docs-build` and `git diff --check` passed.
- Node 26.9.0 ran the agreement checks in the tariff tests.
- `uv build` produced the 0.8.0 wheel and sdist. Fresh, isolated Python 3.12.7
  installs of each passed `tests/smoke_distribution.py` outside the checkout,
  including the saved YAML and JSON plan comparison, and `azoic --help`.

Deviation: the operations guide tells users to score both plans for price
effects instead of pointing to M76, because public documentation describes
current behaviour. `development/design.md` points to M76.

Review 1 (Codex, read-only, high effort, base `338b168`, reviewed `38d2cf8`)
did not finish. Codex hit its ChatGPT usage limit after about 82,000 tokens
and returned no findings; the limit resets on 2026-12-10 at 09:50. No paid
credits were used. Before stopping it reran Ty, which passed, and probed
ratio underflow. That edge is confirmed but not changed, because the plan
nulls only results that are not finite:

- **Open question.** A ratio that underflows is `0.0`, while one that
  overflows is `null`. For example, a log coefficient moving from 1e308 to
  −1e308, or a factor moving from 1e308 to 1e-308, reports `0.0`. A change
  between positive factors or exponentials always has a positive true ratio,
  so `null` may be more honest there. A base rate moving to zero legitimately
  reports `0.0`, as the frozen tests require.

On 2026-12-07 the maintainer approved a same-provider review (plan decision
11) and chose `null` for an underflowed ratio (decision 12). The comparison now
reports `null` when a ratio underflows to zero while the after value is not
zero, so only a base rate falling to zero reports `0`. A new regression in
`tests/test_tariff_plan.py` failed on `38d2cf8` (`assert 0.0 is None`) and
passes with the fix. The operations guide and design contract state the rule.
The tariff, tariff-plan and frozen acceptance tests passed (169), and the
frozen file is still unchanged since `1e1bbaa`.

At `ce7dd58`, `just check` passed Ruff, Ty and 1,647 tests, with four skips,
two expected failures and 96 warnings (273 seconds). The wheel and sdist were
rebuilt, and fresh Python 3.12.7 installs of each passed
`tests/smoke_distribution.py` outside the checkout, and `azoic --help`.

Review 2 is the approved same-provider review (decision 11). A fresh
`claude -p` session ran read-only (Read, Grep and Glob; Bash limited to `git
diff`, `git log` and `git show`) at high effort, with the reviewer brief, plan
path, milestone and base `338b168` only. Launching it was first blocked by
transient permission-check errors and succeeded when the maintainer asked for
a retry. It reviewed `ce7dd58` statically, because it could not run tests, and
reported **no findings**. Its one note is outside M75 and deferred to M77: the
workbook bundle's `specification.json` (`azoic.production.1`) has no
`reference`, while its mapping sheet records `reference_level`.

Gate:

- every M75 "Done when" item is met;
- the frozen acceptance tests are unchanged since `1e1bbaa` and pass;
- the standard checks pass;
- the review is done, with no confirmed findings;
- nothing was weakened: the branch adds no skips, xfails, `noqa`, type
  ignores or looser tolerances. The frozen tests' Node skip and `jsonschema`
  import guard follow the existing tests' practice.

Residual risks: the Codex review was cut short, so the only complete review
came from the host's own provider. The full Quarto book render of 0.8.0
remains pending, as before.

M75 is complete. Next: the maintainer reviews and merges the M75 PR. Merging
it does not authorize the 0.8.0 tag or publication. M76 and M77 require M75 and
start in new sessions.

## Previous checkpoint — M74 premium and ratio terms — 2026-12-06

Branch `docs/m74-premium-terms` from `main` at `ec11c05`. The approved plan is
committed alone as `0120fbb`, the base for M74 review. Risk tier: low
(documentation and help text only), so no frozen acceptance tests were written.
Host: Claude Opus 5.5 at the session default effort. Reviewer: Codex, read-only,
medium effort.

The glossary now owns the premium ladder, ratios and terms to qualify. It cites
Werner & Modlin, the CAS Statement of Principles, ASOP 29 and the Institut des
actuaires course by page or slide, and reproduces the worked example of 500.
"Technical tariff", "technical rate" and "technical pure premium" became
pure-premium wording in project files, help text, generated review text, the
tariff skill, docs, tutorials and design. The O/P and calibration-multiplier
rows moved from the modelling table to the ratios table. The incumbent column
in the docs example is `pure_premium_rate`, and tutorial 10 uses
`PERMISSIBLE_LOSS_RATIO`. The search also missed a few contradicting phrases,
which were fixed too: "technical basis" in the review text,
"target-loss-ratio" in the skill and design, and "commercial premium loading"
in tutorial 04. The `tests/test_revisions.py` fixture reason stays unchanged.
No public identifier, CLI option, output column or format changed.

The M74 search prints nothing (exit 1). `uv run azoic --help` exited 0 and shows
the new tagline. The tutorial, reporting and CLI tests passed (80 tests), including
the chapter 10 fresh-process test. `just check` passed Ruff, Ty and 1,618 tests,
with four skips, two expected failures and 94 warnings (275.07 seconds).
`just docs-build`, `git diff --check` and the local link and anchor check
passed. IA|BE confirmation remains pending: it needs a member with access to the
2017 underwriting guidance.

Review 1 (Codex at `125334a`) reported two major and two minor glossary
findings. All four were confirmed against the cited pages and fixed:

- the technical premium now grosses up the projected pure premium including LAE;
- rate × exposure now applies only to levels that scale with exposure;
- the CAS tax treatment now refers to taxes paid by the insurer;
- the French column was dropped, because slide 35 has no profit provision.

The last two are deviations from the plan's standard-terms table, which the
glossary now owns. After the fixes, `just docs-build`, the link check,
`git diff --check` and the M74 search passed again.

Review 2 (Codex at `54d8f78`) reported one major and two minor findings. All
three were confirmed and fixed:

- tutorial 10 now says the 70% permissible loss ratio covers losses and LAE,
  and that the scenario treats capped claim costs as that whole base;
- the combined ratio now gives both Werner & Modlin conventions;
- the terms to qualify are labelled as Azoic conventions with page citations.

The EU accounting claim about "technical" was removed, because EUR-Lex could
not be fetched to verify it. The chapter 10 test, `just docs-build`, the link
check, `git diff --check` and the M74 search passed after the fixes.

Review 3 (Codex at `cbcb673`) reported two new findings. Both are confirmed and
not yet fixed:

- **Major.** The glossary defines \(V\) and \(Q\) as shares of the *charged*
  premium, which the ladder calls the commercial premium. Werner & Modlin
  (pp. 142–143) apply them to the indicated premium, which is the technical
  premium. A 10% discount on the example of 500 leaves a 2.8% margin, not 10%.
- **Minor.** "No premium enters" O/P contradicts the ladder, because its
  denominator is the predicted pure-premium cost. Name the two denominators
  instead: predicted claim cost for O/P, earned premium for the loss ratio.

After escalation, the maintainer decided on 2026-12-06:

- \(V\) and \(Q\) are shares of the technical premium;
- adopt the O/P wording;
- M74 is low risk;
- IA|BE confirmation is not required.

These are recorded as plan decisions 7–9. The glossary now defines \(V\) and
\(Q\) on the technical premium. It shows that a 10% discount on the example cuts
the margin to about 2.8%. O/P and the loss ratio are distinguished by their
denominators in the glossary, the first-model guide and the actuarial-workflow
guide. A note for Belgian actuaries links to the IA|BE publications and
syllabus. `just docs-build`, the link check, `git diff --check` and the M74
search passed.

Review 4 (Codex at `cda5355`) reported two findings that follow from decision
9. Both were confirmed and fixed. The permissible loss ratio row now measures
\(F\) against the technical premium (\(F = 5\%\), PLR = 60% in the example).
The 2.8% is now labelled the expected underwriting margin under the example's
assumptions.

`just check` at `cda5355` passed Ruff, Ty and 1,618 tests, with four skips, two
expected failures and 94 warnings (297.44 seconds). The later `902bc2b` changes
only the glossary and this page; `just docs-build` and the link check passed on
it.

Review 5 (Codex at `902bc2b`) found no blocking issue and two minor ones, both
open:

- The glossary says commercial adjustments act on the period premium. M80
  lets the receiving team declare an annual or period basis. The fix is to say
  they act on their declared basis and can break proportionality with exposure.
- The rate definition cites ASOP 29 §2.8 from the 1997 edition. The reviewer
  says the current edition moved it and points to ASOP 30 §2.11; this is not
  yet verified.

On PR #37 at `ce8390b`, all nine CI jobs passed and Codex found no major
issues. CodeRabbit left seven minor findings, all confirmed and fixed. They
include both review 5 items:

- commercial adjustments act on their declared annual or period basis;
- the rate definition now cites ASOP 30 §2.11, because the December 2023
  ASOP 29 no longer defines a rate (checked in both PDFs);
- the glossary's pure-premium entry now says a frequency–severity model
  predicts the pure premium as the product of its components.

The plan now links to the glossary instead of keeping a copy that contradicted
decision 9. It also clarifies three later criteria:

- M75's zero-before rule applies only to the base rate and categorical
  factors, and numeric coefficients take the ratio exp(after − before);
- M75's base row is the multiplier applied before term factors;
- M77's identical-price check excludes revisions with factor replacements,
  whose factors are relative to the revision's reference.

M74 is complete. Next, after maintainer review and merge of PR #37, start M75.
Hold the 0.8.0 tag until M75 passes.

## Previous checkpoint — Premium terms and tariff version plan — 2026-12-06

This was a planning session; no product code changed. On `main` at `ec11c05`,
PR #36 has merged M72 and M73. PyPI's latest release is 0.7.2 and no `v0.8.0`
tag exists, so both tariff formats and `compare_versions` are still unreleased.

[The M74–M81 plan](milestones/m74-premium-terms-and-tariff-versions.md) records
the diagnosis, the decisions accepted on 2026-12-06 and standard premium terms
taken from the CAS Statement of Principles, Werner & Modlin and ASOP 29. It
also defines four scheduled milestones and four gated ones, each with its
completion checks. No public IA|BE definition was found. Confirming IA|BE
alignment needs a member with access to the 2017 underwriting guidance.

All local links and anchors on the three changed development pages resolved.
`just docs-build` and `git diff --check` passed. The new page has no trailing
whitespace. `just check` passed Ruff, Ty and 1,618 tests, with four skips, two
expected failures and 94 warnings (268.88 seconds). A dry run of the M74 search
found 37 matching lines, the baseline M74 must clear.

## Previous checkpoint — M73 tariff version comparison — 2026-12-05

Started after the M72 handoff. The working tree includes the validated M72
changes on the reviewed M71 merge at `d780ffdcb00cf86c6b473c1ac01d063fb32f2c7f`.

The stored plan comparison reports metadata, loss basis, typed terms, and each
transformed feature's ordered rules. The extracted operations example reproduced
the change from EUR 75 to EUR 50 for a half-year quote after a bin closure changed.
All 140 focused tariff and plan tests passed, including Node agreement checks.
`just check` passed Ruff, Ty and 1,618 tests, with four skips, two expected
failures and 94 warnings (587.99 seconds). `just docs-build` and
`git diff --check` passed.

PEP 517 built both artifacts with the declared backend, `uv-build` 0.11.33.
Fresh Linux/Python 3.12.7 wheel and sdist environments passed `uv pip check`
and the full distribution smokes. The fresh-process check compared saved YAML
and JSON plans and serialized the diff as strict JSON. The source install
reported that the uv 0.12.15 runner is outside the declared backend range.

On 2026-12-06, fetched `main` and confirmed the reviewed M71 merge is the PR
base. The delivery branch contains both M72 and M73 in separate commits. The
package, lock entry and packaged skill metadata agree on `0.8.0`. GitHub and
PyPI had no release at that version, so the existing version is retained.
Next, review the combined PR and verify CI on its head before maintainer merge.

## Previous checkpoint — M72 quote traces — 2026-12-05

Started from `main` at `d780ffdcb00cf86c6b473c1ac01d063fb32f2c7f` after
verifying that it matches GitHub `main` and contains the reviewed M71 fixes
from both `12daf3b0e77ec19538d6f5dbc472edb5bb0021a3` and
`9525e0eb51439c348a11c18afa6d8dcab8f0ce89`.

The standalone scorer and saved plans now return row-position traces through
the shared scoring path. The arithmetic regressions passed, including overflow
and underflow of a running rate followed by a finite final price. The extracted
operations example passed against a saved plan and reproduced EUR 75 for a
half-year quote. All 136 focused tariff and plan tests passed, including Node
agreement checks. The final `just check` passed Ruff, Ty and 1,614 tests, with
four skips, two expected failures and 92 warnings (312.59 seconds).
`just docs-build` and `git diff --check` passed.

Fresh Linux/Python 3.12.7 wheel and sdist installs passed `uv pip check` and
the full distribution smokes, including exact score parity and strict JSON
traces from a saved plan in a fresh process. The installs resolved compatible
runtime versions from the local cache. The build reported that uv 0.12.15 is
outside the declared backend version range and produced both artifacts.

M72 is ready for local review. The next engineering milestone is M73, comparing
two saved plans with `compare_versions`.

## Previous checkpoint — M71 baseline frozen — 2026-12-05

Standalone tariffs use the strict JSON reader regardless of filename. YAML
plan saves escape U+0085 to preserve label text and `plan_id`. The visible
and shared tutorial configurations carry the per-claim cap's full precision
into the model card and saved YAML.

The eight fixes were committed as `12daf3b0e77ec19538d6f5dbc472edb5bb0021a3`.
On that clean checkout, `just check` passed Ruff, Ty and 1,608 tests, with four
skips, two expected failures and 91 warnings (401.79 seconds). `just docs-build`
and `git diff --check main...HEAD` passed. The full branch was reviewed against
local `main` at `c5f40c79f5505c777c57c0870ad5ceadb0325bdf`.

Before the freeze, all three findings reproduced in the regressions. The 160
tariff, tariff-plan and tutorial tests passed, including Node agreement checks.
The 14 plan tests also passed with Pydantic 2.7.0. Fresh Linux/Python 3.12 wheel
and sdist smokes passed with compatible runtime dependencies from the local cache.

Quarto 1.9.38 rendered the experiments and reporting chapters from an isolated
freMTPL2 cache rebuild. The cleaning audit matched clipping at EUR 100,000.75,
and the notebook and CLI model cards and saved YAML all recorded that amount.

[PR #35](https://github.com/ThomasBury/azoic/pull/35) merged into `main`. The follow-up
hashes the validated tariff at export so integer and float inputs that normalize
to the same value get the same ID. The regression reproduced the failure with
zero and positive integer base rates. The operations guide explains how to
verify the exchanged file against a trusted checksum.

The follow-up passed all 132 tariff and tariff-plan tests, including the Node
agreement checks. `just check` passed Ruff, Ty and 1,610 tests, with four skips
and two expected failures. `just docs-build` and `git diff --check` passed.

All nine final-head CI jobs passed. Codex found no issues on the final commit.
The initial CodeRabbit findings were addressed and resolved. CodeRabbit reported
that the free review allowance was exhausted for the final commit.

[P2 and M71 implementation checkpoints](archive/p2-m71-checkpoints.md) preserve
the loss-basis rendering checks, tariff plan tests and distribution evidence.

## Previous checkpoint — M70 pull request review — 2026-12-05

[PR #33](https://github.com/ThomasBury/azoic/pull/33) delivers M69 and M70
for the prepared 0.8.0 release. The follow-up verifies native pipelines
with pass-through columns and a numeric text destination feeding a later
bin. The pandas integer-category regression passed on 3.0.0, 3.0.6 and
3.1.2. The pilot records both tariff identities and the runtime guide covers
overflow in period cost.

On Linux/Python 3.12.7, `just check` passed Ruff, Ty and 1,594 tests, with
four skips and two expected failures. The 15 focused export and production
tests, seven tests with pandas 3.0.0 and Pydantic 2.7.0, and the strict
documentation build passed. Node verified 54 generated cases. Fresh wheel
and sdist installs passed the distribution smokes, and `git diff --check`
passed.

The follow-up blob IDs are `01aae3b84d8e560f0668976961283a490e2fe890`
for `src/azoic/tariff.py` and `b70ab7cd2e156fcca359722225f4aed3ed5734d2`
for `tests/verify_tariff.mjs`. The verified checkout wheel has SHA-256
`dce890d59c5bfd5efee423be18978a3d0fc3a9a7bf142f9b81a68386b541e7cb`.

Verify the hosted checks and both reviews on the follow-up head before
maintainer merge. P2 is the next pending engineering milestone.

## Previous checkpoint — M70 typed tariff scoring — 2026-12-05

The Python loader scores raw quote batches from `tariff.json` and verifies
staged rates, costs and rejections against the frozen agreement cases.
The independent Node reader verified 38 cases across the typed-category,
boundary, revised and zero-base fixtures on Node 26.9.0. Deliberate
coefficient and route changes blocked publication and preserved the earlier
bundle. Node also rejected both changes in separate copies.

On Linux/Python 3.12.7, `just check` passed Ruff, Ty and 1,592 tests with four
skips and two expected failures. Five focused loader and export tests passed
with Pydantic 2.7.0. `just docs-build` and `git diff --check` passed. Fresh
wheel and sdist installs with runtime dependencies passed the distribution
smokes outside the checkout, including batch scoring from the tariff file
in a fresh process. Hosted CI remains unverified for this worktree.

The verified worktree is based on `ae9638d`. The Git blob IDs are
`141771f2275a565a86bad8ae06caf7c138a6fcac` for `src/azoic/tariff.py` and
`b8e38f2cc85601a2d12cfc7989e19cc1ed028c76` for `tests/verify_tariff.mjs`.
The verified checkout wheel has SHA-256
`ddec2ff0282d875290da51c664f203c7b3edfa4f2b130de6e2c0f34385485202`.

Next in the recorded order, start P2 by populating the loss-basis fields in
the shared and visible freMTPL2 configurations. Use this verified tariff
revision when the receiving engineer and staging environment are available
for the [pilot](milestones/tariff-acceptance.md#receiving-engine-pilot).

## Previous checkpoint — M69 typed tariff export — 2026-12-05

The Python and CLI typed export share tariff extraction and frozen probes with
workbook delivery. Agreement checks cover both bin closures, exact and adjacent
edges, distinct scalar types, half-year costs, a zero base and revised factors
with the recorded calibration. The JSON path exports integral float labels
rejected by Excel, excludes audit metadata and discards malformed staging.

On Linux/Python 3.12.7, `just check` passed Ruff, Ty and 1,591 tests with four
skips and two expected failures. The full run includes the workbook and
production tests. `just docs-build` and `git diff --check` passed. Six focused
export and CLI cases passed on Pydantic 2.7.0 and Typer 0.27.1. Independent
Draft 2020-12 validation accepted the generated tariff and Node preserved
the typed quote values, including adjacent large integers, through JSON
parsing and re-serialization.

Next in the recorded order, start P2 by populating the loss-basis fields in
the shared and visible freMTPL2 configurations. M70 covers scoring directly
from the typed files and verifying their agreement cases. The receiving-engine
pilot follows M70.

## Previous checkpoint — Typed tariff export plan — 2026-12-05

Recorded M69 and M70 after P2 and updated the existing pilot to use the verified
typed tariff. The export review reproduced wrong prices after JSON decoding in
Node and verified 67 synthetic cases with a temporary tagged-JSON reader.
Both engineering milestones are pending. Recruitment and M62 workbook
observations can proceed under their existing conditions.

For this documentation update, the six changed local links and their anchors
resolved. `just docs-build` and `git diff --check` passed. `just check` passed
Ruff, Ty and 1,586 tests, with four skips and two expected failures.

Next, start P2 by populating the loss-basis fields in the shared and visible
freMTPL2 configurations and checking the model-card and YAML outputs.

## Previous checkpoint — P1 raw-input workbook verification — 2026-12-04

Both public export regressions reproduced the scoring rule 2 failure before the
fix. Scoring rule 3 writes typed routing records. Production export decodes them
once and compares raw-input prices and rejections against the frozen scorer.
An incorrect typed route stopped delivery and preserved the earlier bundles.
The [operations guide](../docs/guide/operations.md#export-a-multiplicative-tariff)
records how to migrate rule 2 workbooks.

The final workbook, production and review run passed 189 tests. `just check`
passed Ruff, Ty and 1,586 tests, with four skips and two expected failures.
The strict documentation build and `git diff --check` passed. The Linux/Python
3.12 starter passed workbook, Python/YAML and CLI checks in fresh runtime
environments for the checkout wheel and the checksum-verified PyPI 0.5.0
wheel. The checkout wheel passed discovery and installation of all three
bundled skills using Library Skills 0.0.20. The hosted Windows cases remain
unverified for this worktree.

The P1-verified worktree is based on `eaf9a35`. Its Git blob IDs are
`5443899be83f30b6d807485670526c30e1d0739a` for `src/azoic/tariff.py`
and `9c5605fc4f6fac42e2309b5f8f38231f42380d0e` for `src/azoic/reporting.py`.
The verified 0.8.0 checkout wheel has SHA-256
`94fd4a5a6ef7d2583e5253fef5cb0971a93f1d78b6ca899e2bd98812b8c3473e`.
This revision establishes the workbook baseline for the P3 observations and
receiving-engine pilot.

Next, start P2 by populating the loss-basis fields in the shared and visible
freMTPL2 configurations and checking the model-card and YAML outputs.

## Previous checkpoint — 0.8.0 review remediation plan — 2026-12-04

The [remediation plan](milestones/azoic-080-review-remediation.md) recorded two
pending engineering milestones and the existing practitioner and engine evidence.
At the planning baseline, the typed-route reproduction yielded identical workbooks
with different frozen prices. The baseline passed `just check` (1,583 passed, four
skipped and two expected failures), a strict documentation build, link checks,
and `git diff --check`.

## Previous checkpoint — 0.8.0 preparation — 2026-12-02

The PR branch includes M65–M68 and is based on the 0.7.2 merge. Package,
lockfile and bundled skill versions match 0.8.0. The changelog records the
workbook scoring-rule migration.

Locked sync, Ruff, Ty, strict docs and `git diff --check` passed. The first
full pytest run passed 1,581 tests with four skips and two expected failures.
Its remaining saved-run subprocess timed out at 60 seconds during concurrent
local validation, then passed in a focused rerun. The serial full rerun passed
1,582 tests with four skips and two expected failures. Fresh runtime-only wheel
and sdist installs passed the distribution smokes. The installed wheel passed the
documented starter, and all 24 scoring chapter cells rendered to HTML with
cached freMTPL2 data.

Codex review found the continuous log coefficient missing from review CSV evidence.
The factor table now retains it. The review suite passed 38 tests, including
reconstructing frozen rates at `rtol=1e-12` from the saved evidence.
With that fix, `just check` passed Ruff, Ty and 1,583 tests, with four skips
and two expected failures. The strict documentation build and diff checks passed.

Next action is PR review and CI on the 0.8.0 branch. M62 practitioner
observations and the receiving-engine pilot still require participants and
access as recorded above.

## Previous checkpoint — M68 review decisions — 2026-12-02

The API and CLI now generate a pending review without selection arguments and
reject incomplete decisions. Pending reports include one-way plots for every
candidate and the incumbent. The operations guide covers recording the decision
beside the bundle and passing the frozen selection explicitly for final evaluation.

The focused review and CLI suite passed 68 tests. All 12 CSVs matched byte for
byte between pending and decided bundles through both entry points. Saved
scoring passed with fitting and recalibration disabled. `just check` passed
Ruff, Ty and 1,582 tests, with four skips and two expected failures.
`just docs-build` and `git diff --check` passed.

Next action is maintainer review of the local M65–M68 changes. M62 practitioner
observations and the receiving-engine pilot still require participants and access
as recorded above.

## Previous checkpoint — M67 review performance — 2026-12-02

Period scoring reuses row positions across the incumbent and both candidates.
On the seeded 500,000-row workloads, median elapsed time fell from 70.77 to
38.91 seconds (45.0%) with 120 periods. The four-period control was 5.6% faster
and used 0.5% less peak RSS. All 12 CSVs matched byte for byte in every run.
The [measurement record](archive/m67-review-performance.md) contains the
individual runs and setup. The optimization meets all three thresholds.

The focused tariff-review suite passed 29 tests. `just check` passed Ruff, Ty
and 1,574 tests, with four skips and two expected failures. `just docs-build`
and `git diff --check` passed.

Next engineering session, start [M68](archive/m68-review-decisions.md) by
adding coverage for pending decisions through the API and CLI.

## Previous checkpoint — M66 workflow validation — 2026-12-01

Shared outcome validation rejects numeric-looking text. Preflight and tuning
check GBM settings, declared tree counts and the inner split before studies.
Tuning selects the lowest finite completed loss and stops before refitting when
a model has none. Saved CLI scoring rejects negative rates before writing.

The new regressions reproduced 39 failures before the fix. The focused
workflow, tuning, CLI, model and data suites passed 621 tests with two skips and
two expected failures. A synthetic tuning smoke passed for an integer range
and for categorical tree counts. `just check` passed Ruff, Ty and 1,573 tests,
with four skips and two expected failures. `just docs-build` and
`git diff --check` passed.

Next engineering session, start M67 by measuring the current tariff review on
the seeded 500,000-row workloads with 120 periods and four periods.

## Previous checkpoint — M65 workbook pricing — 2026-12-01

The reopened-workbook regression reproduced a relative error of `8.07e-9` for an
input of 100 million cents. Workbook scoring rule `2` now exports the continuous
log coefficient and the regression passes at `rtol=1e-12`, `atol=0`. Production
export reopens the staged workbook, checks the mappings and prices accepted probes
using the serialized factors and base. Tests cover structural and revised tariffs,
one calibration, boundary and missing/unseen routes, and preservation of earlier
bundles after forced failures.

`just check` passed Ruff, Ty and 1,534 tests, with four skips and two expected
failures. The focused suite passed 207 tests and the final readback rerun passed
seven. `just docs-build` and `git diff --check` passed.

The verified export is workbook scoring rule `2` in the working tree based on
`dd54160`, with `src/azoic/tariff.py` Git blob `cc2be16a7027f19f352ede20f0230cf1db73a8bc`.
The starter and distribution smokes passed outside the checkout against an
installed local wheel with matching tariff source and existing checkout
dependencies. The 24 scoring chapter Python cells passed on 667,673 cached
freMTPL2 rows. Quarto's Jupyter kernel could not open a socket in the sandbox, so
the HTML render remains pending.

Run M62 and the pilot on a committed revision containing this workbook
correction once participants and staging are available.

## Previous checkpoint — review consolidation — 2026-11-25

Recorded M65–M68 and the acceptance dependencies from the reviews of `bb2d04a`.
`just check` passed with 1,531 tests, four skips and two expected failures.
The strict docs build, local Markdown link checks and `git diff --check` passed.

The next engineering session starts M65 by adding a failing regression for a
large continuous input in a reopened workbook. Pilot preparation needs the
reviewers and staging access. M62 observations and the actuarial study remain
pending.

## Previous checkpoint — 0.7.2 delivery — 2026-11-19

Locked offline sync, workflow lint, strict Zensical and `just check` passed
(1,531 tests, four skips, two expected failures). Fresh Python 3.12 installs
passed the wheel and source distribution smokes. A clean checkout rendered all
eleven tutorial pages in one pass and assembled the site with OpenML blocked.

[Codex](https://github.com/ThomasBury/azoic/pull/30#issuecomment-7016502818)
and [CodeRabbit](https://github.com/ThomasBury/azoic/pull/30#issuecomment-7016504954)
found no actionable issues on `15c9ec1`. All nine
[PR CI jobs](https://github.com/ThomasBury/azoic/actions/runs/44575546525)
passed on that commit. Tag `v0.7.2` points to `15c9ec1`.

The [release workflow](https://github.com/ThomasBury/azoic/actions/runs/44576533620)
passed build and PyPI publication. The public wheel and source archive match
their published checksums. A fresh Python 3.12 install passed dependency,
version and CLI checks. All 29 package and license files matched the local wheel.

Verify the live Pages deployment after the maintainer merges PR #30.

## Previous checkpoint — Pages tutorial snapshot — 2026-11-19

The [November 19 Pages run](https://github.com/ThomasBury/azoic/actions/runs/44563426527)
failed while fetching OpenML metadata for dataset 41214. The
[workflow](../.github/workflows/docs.yml) now downloads the
[freMTPL2 snapshot](https://github.com/ThomasBury/azoic/releases/download/v0.7.1/fremtpl2-openml-v1.tar.gz)
from the existing GitHub release and verifies its SHA-256 before extraction.
Both raw ARFF checksums match the pinned OpenML versions.

The public download and checksum step passed. A corrupted archive was rejected
before extraction. `actionlint` and `just check` passed (1,531 tests, four skips,
two expected failures). A clean checkout rendered all eleven tutorial pages
with OpenML requests blocked. The first seven pages rendered in the full book
run before a local temporary filesystem quota stopped it. The final four
chapters rendered after moving the build into the ignored workspace cache.
The strict Zensical build and tutorial assembly passed. Verify the Pages job
after the workflow change reaches `main`.

## Previous checkpoint — 0.7.1 delivery — 2026-11-19

CodeRabbit verified that a non-integral category label can change value when
written to Excel. Export now checks the workbook writer's numeric text and
rejects float labels that change on readback. Locked offline sync passed.

`just check` passed Ruff, Ty and 1,531 tests with four skips and two expected
failures. The strict docs build and fresh Python 3.12 wheel and source
distribution smokes passed.

[Codex review](https://github.com/ThomasBury/azoic/pull/29#issuecomment-7011511974)
found no issues on release commit `eeda716`. All five review threads are
resolved. CodeRabbit reached its free review limit for the rerun. All nine
[PR CI jobs](https://github.com/ThomasBury/azoic/actions/runs/44540263464)
passed on the release commit. Tag `v0.7.1` points to that commit.

The [release workflow](https://github.com/ThomasBury/azoic/actions/runs/44541362796)
passed build and PyPI publication. PyPI lists the wheel and source archive.
A fresh public install passed dependency, version and CLI checks. Its package
and license files matched the locally validated wheel byte for byte.

PR #29 subsequently merged at `bb2d04a`.

## Previous checkpoint — 0.7.0 delivery — 2026-11-19

Package metadata, the lockfile, bundled skills, installation examples and
changelog target 0.7.0. Older saved runs and production bundles require
their original trusted environment. Locked offline sync passed.

The first PR CI run found sub-`1e-15` relative differences between independent
fits of the same verified data. The regression now uses a `1e-12` relative
tolerance for the two sets of predictions and still checks the portfolio
fingerprint exactly.

CodeRabbit also found three edge cases. Workbook export rejects integer-valued
float factor labels before writing. Generated scoring probes retain their own
origin even when a feature name starts with `synthetic-`. Production refit
keeps verified scalar values when pandas cannot represent the combined category
labels. The follow-up passed `just check` (1,530 tests, 4 skips, 2 expected
failures), strict docs and fresh wheel and source distribution installs.
CodeRabbit reported that its free review allowance was exhausted.

All four review threads are resolved. [Codex review](https://github.com/ThomasBury/azoic/pull/29#issuecomment-6986037092)
found no issues on release commit `c52ce88` and all nine
[PR CI jobs](https://github.com/ThomasBury/azoic/actions/runs/44356891584) passed.
The `v0.7.0` tag points to that commit. The
[release workflow](https://github.com/ThomasBury/azoic/actions/runs/44357870391)
passed both build and PyPI publication. PyPI lists the wheel and source archive.
A fresh public PyPI install passed dependency, CLI and version checks. Its
package and license files matched the local wheel byte for byte. Wheel metadata
records the distinct local and CI uv generator versions.

The real-data tutorial, M62 practitioner handoffs and receiving-engine
agreement are pending.

## Previous checkpoint — audit remediation milestone 2 — 2026-11-18

The three-sheet export rejects overlong text and oversized numeric integer
category cells before opening a workbook. Typed category matching rejects raw
aliases and preserves distinct missing and unseen routes for fixed grouping.
Production probes use fitted preprocessing directly, and export formats its
preprocessing descriptions once.

`just check` passed Ruff, Ty and **1,528 tests** (4 skips, 2 expected failures,
29 warnings). The first full run stopped when the system temporary directory
hit its quota. The successful rerun used temporary files under the ignored
workspace test cache. The tests reopened workbooks at the supported limits,
verified destination preservation on failure and independently reproduced
rates from the workbook and specification. Both scorer modes agreed with
fitted rates, including batch period costs. `just docs-build` and
`git diff --check` passed.

The next milestone is preflight, tuning and large reviews. Distribution checks
belong to the release checkpoint above. The real-data tutorial, M62
practitioner handoffs and receiving-engine agreement remain pending.

## Previous checkpoint — audit remediation milestone 1 — 2026-11-18

Implemented typed portfolio fingerprints, categorical partition recovery and
shared fitted-state checks. Production refit accepts the original portfolio and
lossless concatenations, checks both partitions before scoring, and uses the
development category order followed by final-only levels. Same-name swaps fail
before scoring or replacing a saved artifact. The operations guide and bundled
tariff recipe show how to keep integer labels and indices exact. Artifacts
without fitted-state fingerprints require their original trusted environment.

`just check` passed Ruff, Ty and **1,523 tests** (4 skips, 2 expected failures,
22 warnings). Focused checks covered persistence, production refit, review and
revision, including fresh-process reload. The final tuned and revised copy
assertions passed in a two-test rerun. `just docs-build` and `git diff --check`
passed. The changes are included in the 0.7.0 release branch.

## Previous checkpoint — 0.6.2 delivery — 2026-11-12

- [x] Inspect the complete diff, current releases and delivery conventions.
- [x] Align the package, lockfile, bundled skills, docs and changelog with 0.6.2.
- [x] Run contributor checks, strict docs and installed wheel/sdist smokes.
- [x] Create Conventional Commits and a PR labelled `documentation` and `release`.
- [x] Obtain Codex review; address findings and recheck the release commit.
- [x] Publish `v0.6.2`, verify GitHub/PyPI publication and record the handoff.

The change adds documentation colours and a compact homepage logo in both modes.
Runtime behavior and dependency requirements remain unchanged from 0.6.1. The
README and documentation target 0.6.2; it was published before merge so their
exact installation commands are available when the site updates.

`uv sync --locked --all-extras --all-groups --offline` and `just docs-build`
passed. Fresh Linux/Python 3.12 wheel and sdist installations with locked
runtime-only dependencies passed `uv pip check` and the complete outside-checkout
smoke, including all eleven CLI helps, packaged skill recipes, saved-run and
production handoffs, and workbook-rate agreement. The runtime export matches the
current lockfile. Package license metadata, all 156 local file/anchor references
and 56 emitted branding references passed; runtime ASTs differ only in the version.
Evidence is under `/tmp/azoic-062-release/`; commands use
`UV_CACHE_DIR=/tmp/azoic-doc-cleanup-uv-cache`. `just check` passed Ruff, Ty and
**1,517 tests** (4 skips, 2 expected failures, 21 warnings; 426.40 seconds). Earlier browser evidence is retained below; previews and real-data
rendering were not rerun.

Commit `d459cd4` is on [PR #28](https://github.com/ThomasBury/azoic/pull/28),
labelled `documentation` and `release`. Codex completed review with no findings.
CodeRabbit also reported no actionable findings. All nine CI jobs passed in
[run 43250710885](https://github.com/ThomasBury/azoic/actions/runs/43250710885),
including the full locked checks, Linux/Windows starters and low/current runtime
wheel/sdist matrix on Python 3.12/3.14.
[GitHub v0.6.2](https://github.com/ThomasBury/azoic/releases/tag/v0.6.2) is published
from `d459cd4`; its tag matches package version 0.6.2. The
[release workflow](https://github.com/ThomasBury/azoic/actions/runs/43251507486)
passed build and PyPI publication. PyPI lists both the wheel and source archive.
A fresh Python 3.12 install from the public PyPI index passed dependency and CLI
checks; all 30 package, metadata and license files match the validated wheel byte
for byte, including the bundled skills. The first default-index install did not
yet see 0.6.2; an explicit `https://pypi.org/simple` install with
`--refresh-package azoic` succeeded.

The post-publication commit changes this checkpoint only and leaves the release
tag on `d459cd4`. The PR remains open and `main` is unchanged; Pages will update
after merge. Next action: maintainer review/merge of PR #28.
M62 stays pending actual practitioner observations.

## Previous checkpoint — documentation brand colours — 2026-11-12

- [x] Inspect current documentation, supplied artwork and native theme support.
- [x] Apply the approved colour variables and theme-aware homepage logo.
- [x] Verify desktop/mobile rendering, mode selection, controls and contrast.
- [x] Run strict docs, contributor checks and diff checks; record results.

One colour-only stylesheet sets the palette, including search's separate RGB
variables. The homepage uses the supplied light/dark SVGs at 448 × 120 px with
native theme selectors; the small header mark and favicon remain. The default
layout, fonts and semantic code/warning colours are preserved. Secondary greys
were adjusted from the plan to keep the native button hover fade accessible:
`#41494B` in light mode and `#C2BFB5` in dark mode.

`just docs-build` passed with no issues; `just check` passed Ruff, Ty and **1,517
tests** (4 skips, 2 expected failures, 21 warnings; 269.90 seconds), using
`UV_CACHE_DIR=/tmp/azoic-doc-cleanup-uv-cache`. `git diff --check` passed. All 56
emitted branding image/favicon references resolve.

Local headless Chrome passed twelve homepage/guide/reference renders at 1280/375 px
in both modes, plus four search views with results. Checks cover proportions,
overflow, image loading, keyboard focus, mobile navigation, system-default mode,
manual switching against system preference, and persistence across reload/navigation.
Selected homepage, guide, reference and search screenshots were visually inspected.
Measured link contrast is 7.16:1 in light mode and 11.11:1 in dark mode; secondary
button hover contrast is 4.58:1 and 4.84:1 respectively.

Evidence and the temporary browser script are under `/tmp/azoic-doc-brand-colours/`.
The sandbox blocked localhost sockets, so browser checks ran with approved local
server/Chrome access. External font/MathJax requests were blocked; these are local
previews, not deployed-site checks. Real-data tutorial renders and distribution
smokes were not rerun. No runtime/API/dependency changes or generated assets are
included. Changes are local and uncommitted; next action: review this documentation
change. No release, deployment or product milestone was started; M62 remains pending.

## Previous checkpoint — 0.6.1 delivery — 2026-11-12

- [x] Inspect the complete branch diff, previous checks and remote delivery conventions.
- [x] Create topical Conventional Commits and reconcile package/skill versions.
- [x] Run locked checks, strict docs and installed wheel/sdist smokes.
- [x] Open the PR with `documentation` and `release` labels; obtain bot review and repair findings.
- [x] Publish tag `v0.6.1` and the GitHub release from the reviewed commit; verify publication.

0.6.1 preparation passed: `uv sync --locked --all-extras --all-groups --offline`,
`just docs-build`, Ruff, Ty and **1,517 tests** (4 skips, 2 expected failures,
21 warnings; 450.86 seconds). Focused version/skill tests also passed (8 tests).
The lockfile differs only in Azoic's version; every skill metadata version matches.
Fresh Linux/Python 3.12 wheel and sdist installations with locked runtime-only
dependencies passed `uv pip check` and the complete outside-checkout distribution
smoke, including all eleven CLI helps, packaged skills and workbook agreement.
Both artifacts include the MIT license; the wheel declares `License-Expression:
MIT` and `License-File: LICENSE`. A README-only rebuild preserves every tested
package file byte for byte. Runtime ASTs are unchanged except the version string.
All 161 local file/anchor/image-source references resolve, and pinned README asset,
license and contributor-guide targets exist in commit `1259918`.

Artifacts and isolated environments are under `/tmp/azoic-release-u1ycw8dh/`;
commands used `UV_CACHE_DIR=/tmp/azoic-doc-cleanup-uv-cache`. Prior rendered-preview
evidence is retained below. Tag `v0.6.1` and the GitHub release now point to
reviewed commit `790ec57`. Codex completed with no findings; all nine CI jobs
passed in [run 43236915269](https://github.com/ThomasBury/azoic/actions/runs/43236915269).
The [release workflow](https://github.com/ThomasBury/azoic/actions/runs/43237975433)
passed build and PyPI publication. PyPI lists both 0.6.1 artifacts. A fresh registry
installation outside the checkout passed dependency/CLI/version/license/skill checks;
all package files match the locally validated wheel. Its first install attempt saw
the pre-publication cached index; `--refresh-package azoic` refreshed that entry.
Public pinned banner/license/contributor-guide targets return the exact committed
bytes. CodeRabbit's one minor finding required publication before merging; the
[evidence reply](https://github.com/ThomasBury/azoic/pull/27#discussion_r4551855449)
records the successful public install and its thread is resolved. No credits-based
review skip was needed for the release commit.

The PR remains open and `main` is unchanged; Pages will update after merge.
The post-publication commit changes this internal checkpoint only and does not move
the release tag. Next action: maintainer review/merge of PR #27. M62 human acceptance
stays pending; resume it only with actual participants. Real-data tutorial rendering
and live practitioner observations were not rerun for this maintenance release.

## Previous checkpoint — branding — 2026-11-12

- [x] Inspect branding references, supplied assets and pre-existing uncommitted work.
- [x] Replace README/docs branding and reconcile asset guidance and changelog.
- [x] Check rendered images, README fallback, links and narrow-screen layout.
- [x] Run strict docs, full contributor checks and diff checks; record results.

`just docs-build` passed with no issues; `just check` passed Ruff, Ty and **1,517
tests** (4 skips, 2 expected failures, 21 warnings; 374.63 seconds). Both commands
used `UV_CACHE_DIR=/tmp/azoic-doc-cleanup-uv-cache`. Ten local headless Chrome
previews passed at 1280/375 px:
GitHub-style and actual PyPI-sanitized README markup in light/dark modes, plus
the built docs homepage at both widths. Images load at their original proportions
without horizontal overflow; the GitHub picture selects dark/light correctly and
PyPI retains the light fallback and four linked badges. Representative screenshots
were visually inspected. All 55 emitted branding image/favicon references and 160
local/GitHub-main file/anchor references resolve. All four public badge endpoints
returned SVGs. `git diff --check` passed; only the six intended files differ from
the pre-task snapshot, with artwork and unrelated work preserved.

Previews and the temporary verification script are under
`/tmp/azoic-branding-o5vpktvu/`; README previews map the future raw GitHub image
URLs to local supplied files. The shared browser host was unavailable; these are
local renders, not live GitHub/PyPI website previews. No branding acceptance
blockers remain. Changes are local and uncommitted. Next action: review/deliver
this branding change together with its supplied assets; the raw README image URLs
become available when the assets reach `main`. The current PyPI release description
stays unchanged until a separately authorized release. No product milestone,
release, deployment or repository-settings change is included; M62 remains pending.
Real-data tutorial renders and distribution smokes were not rerun.

## Previous checkpoint — documentation consolidation — 2026-11-12

- [x] Inspect current records, cross-references and pre-existing uncommitted work.
- [x] Archive the four original records; consolidate current status/design and entry points.
- [x] Reconcile retained rules/obligations, local links and obsolete references.
- [x] Run strict docs, full contributor checks and diff checks; record actual results.

Verification: `just docs-build` passed with no issues; `just check` passed Ruff,
Ty and **1,517 tests** (4 skips, 2 expected failures, 21 warnings; 367.27 seconds).
Commands used `UV_CACHE_DIR=/tmp/azoic-doc-cleanup-uv-cache` after the initial docs
attempt could not write to the sandbox's default uv cache. `git diff --check`
passed. All 160 local/GitHub-main file and anchor references resolve in the current
tree, and all 55 referenced rule-ownership test nodes exist. The four archives
preserve original content except notices/relocated links, all twelve actuarial
rules remain verbatim, unrelated tracked contents match the pre-cleanup snapshot,
and Python runtime ASTs are unchanged. No runtime/API/dependency changes were made.

Not rerun: real-data tutorial renders, distribution smokes, live remote links or
human observations. No cleanup acceptance blockers remain. Changes are local and
uncommitted. Historical evidence is in [PROGRESS](archive/PROGRESS.md), [PRD](archive/PRD.md),
[preprocessing/release plan](archive/PREPROCESSING_FIX_PLAN.md) and
[M62 validation](archive/M62_VALIDATION.md). Archived instructions/permissions
are not current authority. Next action: review/deliver this documentation change;
resume M62 only when actual participants are available. Do not start product
work, publish or deploy automatically.
