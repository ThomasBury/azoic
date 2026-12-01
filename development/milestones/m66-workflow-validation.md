# M66 — Catch invalid inputs and unusable results

[Delivery order and status](../README.md#current-focus)

Preflight currently accepts a Tweedie power of `2.0`, a zero-tree tuning choice,
numeric-looking text amounts and an infeasible inner split. Tuning can return an
infinite best loss, and saved-model CLI prediction can write negative rates.

## Change

1. Share GBM Tweedie power and positive integer tree-count checks between
   preflight, tuning and fitting. Keep direct fit checks after `set_params`.
   Validate every declared tree-count choice or integer range before starting
   any study. Reuse the configured split rules to check the inner split on
   outer training rows whenever tuning is declared or invoked. Model-setting
   errors must name the model and setting.
2. At the shared portfolio boundary, reject text values in exposure, claim amount
   and claim count, including numeric-looking text. Report the actual column
   and zero-based invalid row positions with the existing bounded error format.
3. Retain unusable trials and select the lowest finite completed loss for each
   model. Name the model and stop before final refit or outer scoring if there
   is no finite result. In `azoic predict`, reject negative rates before touching
   the quote CSV and accept valid zeros.

## Acceptance

- Add regressions for invalid base settings, zero-tree choices and ranges,
  infeasible inner splits and text in each outcome column. Assert that preflight
  and tuning reject these before fitting or starting trials.
- Test a mixed study and an all-invalid study, including absence of final refit
  and outer scoring on failure. Check that negative rates preserve an existing
  destination and valid zeros reach the CSV.
- Update the preflight and tuning guidance to describe these early checks and
  the remaining fit-time checks. Run focused workflow, tuning and CLI tests,
  `just check`, `just docs-build` and `git diff --check`.
