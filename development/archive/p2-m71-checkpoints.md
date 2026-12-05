# P2 and M71 implementation checkpoints

These records preserve the original implementation evidence. See [current work](../README.md) for delivery status and next actions.

## M71 versioned tariff plan — 2026-12-05

`TariffPlan` wraps a verified `azoic.tariff.1` tariff and its agreement cases
as `azoic.tariff-plan.1` with a name, insurer version, calendar effective date
and line of business. Building or loading a plan recomputes `plan_id` and
`tariff_id` and replays the embedded agreement. `load_tariff_json` now also
recomputes `tariff_id`. Because of that, the two staged-damage cases in the M69
export test now stop at the identity check, before the agreement replay. JSON
and YAML share one strict route. YAML rejects tags, aliases, and duplicate or
non-text keys, and reads scalars by JSON rules. Saves stage, reload and
hard-link the file, so an existing version is never replaced.

The 12 plan tests passed: JSON/YAML round trips after deleting the source
bundle, identical `plan_id` and scores, typed categories and exact edges,
modified factor and business labels, mismatched agreements, ambiguous YAML,
nonfinite numbers, and an existing or racing target. Node 26.9.0 verified 19
cases from the embedded tariff and agreement. The plan and typed-tariff tests
passed with Pydantic 2.7.0 and PyYAML 6.0.1. On Linux/Python 3.12.7,
`just check` passed Ruff, Ty and 1,606 tests, with four skips and two expected
failures. `just docs-build` and `git diff --check` passed. Fresh wheel and
sdist installs passed the distribution smokes, which load and score a saved
YAML plan in a fresh process. The verified checkout wheel has SHA-256
`4f933f974d7dd3de1de6c67c5821a5459bd021cd0e8750f5a202c8a1d1b31801`.
Hosted CI is unverified for this branch.

M71 engineering is complete. P3 and the
[M71 adoption test](../milestones/m71-tariff-plan.md#adoption-evidence-pending-people-required)
require participants and staging access. The next action is maintainer review
of this branch.

## P2 loss basis in reports — 2026-12-05

The shared and visible freMTPL2 configurations record EUR, observed recorded
claim cost with an unspecified valuation basis, the per-claim cap derived from
`CLAIM_CAP`, and the exclusion of positive-count policies without severity
records. The model card, the saved experiment YAML and the CLI model card carry
these fields, and the reporting chapter asserts them. The diagnostics and
frequency–severity chapters now print their comparisons from the computed
tables. The rendered values showed that the replaced prose was stale: the
direct GLM's raw deviance is 75.03 rather than 75.34, and its Gini is 0.320
rather than 0.310.

The experiments, diagnostics, reporting and frequency–severity chapters rendered
from the cached freMTPL2 data with Quarto 1.9.38. The 30 tutorial tests passed,
including the canonical-configuration equality and identical train/test
membership. On Linux/Python 3.12.7, `just check` passed Ruff, Ty and 1,594
tests, with four skips and two expected failures. `just docs-build` and
`git diff --check` passed. Rendered files and data remain ignored.

Next, start M71 by recording the tariff plan milestone and adding its failing
round-trip regression.
