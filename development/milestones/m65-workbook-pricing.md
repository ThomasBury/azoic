# M65 — Verify the exported workbook price

[Delivery order and status](../README.md#current-focus)

The production check compares in-memory rates before delivery. A reopened
workbook can pass that check and still misprice a quote. Raising the rounded
per-unit multiplier to a large input such as insured value in cents amplifies
the rounding error. A standalone workbook readback with a base of 100,000,
coefficient `3.183e-9` and input `100_000_000` reproduced a relative error of
`8.07e-9`, above the bundle tolerance of `1e-12`. Use this case if the original
review fixture is unavailable.

## Change

1. Start with a failing large-value regression through the existing workbook
   export. Keep the three sheets. Add a scoring-rule version to `base_rate` and
   write `log_coefficient` on continuous rows in `factors`. Use the coefficient
   from the exported tariff, including any recorded revision. Specify
   `EXP(log_coefficient × value)` for those rows. Keep the per-unit multiplier
   for reference and the typed lookup for categorical rows.
2. In `export_production`, reopen the staged workbook with typed cells before
   delivery. Verify the serialized mappings against the exported mappings.
   Score accepted probes using the reopened base and factors on the fitted
   transformed values. Compare to the frozen scorer at `rtol=1e-12`, `atol=0`.
   Report the failing case and discard staging on mismatch. Keep the current
   no-fit and no-recalibration export behavior.
3. Update the workbook examples, operations guide, design contract and changelog.
   Tell users to regenerate continuous-feature workbooks and update templates
   that exponentiate per-unit multipliers. Keep the production JSON arithmetic
   and versioned workbook rule aligned.

## Acceptance

- The reopened workbook agrees on the large-value regression. Cover structural
  and revised tariffs, calibration applied once, and boundary, missing and
  unseen routes. Check that a forced mismatch leaves earlier exports intact.
- Run the focused workbook and production tests, `just check`, `just docs-build`
  and `git diff --check`. Record results and the corrected export revision in
  the checkpoint. The [pilot and M62 workbook tasks](tariff-acceptance.md) use
  that revision.
