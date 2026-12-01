# M68 — Let reviewers decide after seeing the evidence

[Delivery order and status](../README.md#current-focus)

Complete the [M67 measurement](m67-review-performance.md) first. The review
currently requires the author to supply a selection and rationale before the
reviewer has seen the comparison.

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
