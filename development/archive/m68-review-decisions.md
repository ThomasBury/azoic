# M68 — Let reviewers decide after seeing the evidence

[Delivery order and status](../README.md#current-focus)

The [M67 measurement](m67-review-performance.md) preceded this change. Tariff
reviews required the author to supply a selection and rationale before the
reviewer had seen the comparison.

## Change

1. Make `selected` and `rationale` optional together in `tariff_review` and
   `azoic report --review`. With both omitted, generate all evidence and show
   **Decision pending**. With both supplied, require a valid candidate label or
   `incumbent` and a nonblank rationale. Reject partial input.
2. Document a reviewer-authored `decision.md` beside the completed bundle with
   date, reviewer, bundle identity, selection or rejection, and rationale tied
   to specific tables. Record the decision without regenerating the evidence.
   A selected candidate still needs an explicit frozen selection for final
   evaluation.

## Acceptance

- Exercise pending and decided reports through the API and CLI. Check partial
  input, blank rationale and invalid labels. Compare CSV evidence from pending
  and decided reports using the same inputs and verify the saved scoring path
  never fits or recalibrates.
- Update the operations guide, CLI reference and durable design contract. Run
  the focused review and CLI tests, `just check`, `just docs-build` and
  `git diff --check`.

## Result — 2026-12-02

Pending reviews include one-way validation plots for every candidate and the
incumbent. Reports with a declared selection include the one-way plots for
that selection. The [operations guide](../../docs/guide/operations.md#record-the-review-decision)
provides a reviewer-authored `decision.md` template and explains how to pass
the selected frozen fit explicitly to final evaluation.

The new tests reproduced eight failures on the pre-change code. The focused
review and CLI suite then passed 68 tests, covering both report modes, partial
input, whitespace-only rationale, invalid labels and saved scoring with fitting
and recalibration disabled. All 12 CSVs and all plots shared by the two reports
matched byte for byte in the API and CLI comparisons.

`just check` passed Ruff, Ty and 1,582 tests, with four skips and two expected
failures. `just docs-build` and `git diff --check` passed.
