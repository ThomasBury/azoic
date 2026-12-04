# Azoic 0.8.0 review remediation

[Delivery order and status](../README.md#current-focus)

## Diagnosis

- **P1. Standalone workbooks lose category types.** At `eaf9a35`, swapping
  integer `2` and text `"2"` as missing and unseen destinations swapped the
  frozen prices (approximately €100 and €300), while every workbook cell stayed
  identical. Production compared prices after Python had already mapped the
  raw inputs. The reopened workbook must supply the mappings as well as the
  factors. Scoring rule 2 already resolves the earlier continuous-coefficient
  rounding error.
  [Mapping writer](https://github.com/ThomasBury/azoic/blob/eaf9a35e718afbde0d7aacebff0af21f1e418d91/src/azoic/tariff.py#L456) ·
  [Agreement check](https://github.com/ThomasBury/azoic/blob/eaf9a35e718afbde0d7aacebff0af21f1e418d91/src/azoic/tariff.py#L954) ·
  [Continuous-coefficient regression](https://github.com/ThomasBury/azoic/blob/eaf9a35e718afbde0d7aacebff0af21f1e418d91/tests/test_tariff.py#L646)
- **P2. The example report drops known pricing context.** The freMTPL2 chapter
  defines EUR recorded claim costs, capped at €100,000 per individual claim,
  and excludes positive-count policies with no severity records. The shared
  experiment leaves these fields unset, so the model card cannot carry them.
  The diagnostics and frequency–severity chapters also quote fixed GLM
  metrics that differ from their current calculated tables.
  [Loss basis](../../examples/01-portfolio.qmd#what-target-is-being-modelled) ·
  [Shared configuration](../../examples/_shared.qmd#L204) ·
  [Diagnostics](../../examples/03-diagnostics.qmd#L245) ·
  [Frequency–severity](../../examples/06-frequency-severity.qmd#L252)
- **P3. The outstanding evidence requires people and an actual engine.** The
  target reconciliation establishes recorded cost on retained policies.
  Missing costs, the sensitivity of the pricing decision, unaided use, and
  agreement in the receiving engine are still open.
  [Current acceptance status](../README.md#unfinished-evidence-and-boundaries)

## Revised plan

Deliver P1 and P2 as separate engineering milestones, in that order. Finish
each milestone's checks and record the result before starting the next.
Recruitment and the actuarial study can proceed independently. Use a
P1-verified export revision for the workbook tasks and receiving-engine pilot.

### P1. Verify the workbook from raw quote inputs

Estimated effort is one to two engineering days.

1. Add a failing public-API regression. Fit a small tariff with known levels
   assigned to integer `2` and text `"2"` at visibly different rates. Export
   both missing/unseen assignments through `export_tariff` and through the
   production handoff. Reopen with typed cell readback. The fixture must show
   that the two assignments yield different missing/unseen prices on identical
   inputs. Keep the existing string-destination, continuous-coefficient, and
   failed-write cases.
2. Introduce workbook scoring rule 3. Keep the three sheets, readable mapping
   summaries, and rule 2 arithmetic. Add authoritative typed mapping records
   to `mappings`, using the same scalar values and ordered bin/group data as
   the production specification. Preserve bin labels in order, exact edges,
   closure, and separate missing/unseen destinations. Use separate type and
   value cells on executable group records, including fallback records. Store
   values as literal text, with round-trip text for numeric values, so Excel
   cannot change their types or precision. Keep one group entry per record so
   the existing 32,767-character summary-cell acceptance case still passes.
   [Workbook limit regression](../../tests/test_tariff.py#L1134)
   Keep the production JSON transformation schema and update its workbook rule
   version. Show the destination type in both the readable workbook summaries
   and the shared review mapping evidence so a reviewer can see a route swap.
3. Before delivering a production bundle, price raw synthetic probes using
   only the reopened workbook's mappings, base, and factors. Compare with
   the frozen scorer, including matching rejections. Decode the workbook once
   per export. Keep export on frozen rates and the recorded calibration.
   Keep the independent test reader separate from the exporter,
   so a matching writer and reader mistake cannot satisfy the regression.
4. Update the operations guide, design contract, changelog, and workbook
   readers in the tests or examples affected by the new rule. Tell users to
   regenerate rule 2 workbooks used for grouped fallback routing and update
   quoting templates to consume rule 3 mapping records. Preserve the supported
   rule 1/2 starter smoke paths for released packages.

**Done when** both swapped workbooks reproduce the right rates from raw
inputs. Known typed levels, missing and unseen values, both bin closures with
exact and adjacent edges, a large continuous input, the revised calibration,
and a fractional-year batch quote must agree at `rtol=1e-12`, `atol=0`.
Invalid inputs must produce the documented rejection, and a deliberately
corrupted route must stop delivery without leaving a partial bundle or changing
an earlier one. Run the workbook, production, review and starter checks, then
`just check`, `just docs-build` and `git diff --check`. Record the verified
revision for P3. Use the existing [starter matrix](../../.github/workflows/ci.yml#L14)
to exercise both the checkout wheel and the pinned release.

### P2. Carry the loss basis into reports

Estimated effort is half to one engineering day.

1. Populate the existing `DatasetSpec` fields in the shared freMTPL2
   configuration and the visible equivalent in the experiments chapter.
   Record EUR, observed recorded claim cost with unspecified valuation basis,
   the per-individual-claim cap, and exclusion of positive-count policies with
   no severity records. Derive the stated cap from the loader's cap constant.
   Keep the configuration equality check and verify that the same information
   survives the model card and the YAML used by the reporting chapter.
2. Replace fixed numbers in diagnostics and frequency–severity prose with
   interpretation tied to the computed tables. Where a numerical sentence is
   needed, derive it from the table in the same chapter. Keep raw and
   training-adjusted predictions and their metrics clearly labelled.

**Done when** the standalone model card identifies the known cost basis and
adjustments, the visible and shared configurations agree, and the experiments,
diagnostics, reporting, and frequency–severity chapters render from the pinned
cache with their prose and tables in agreement.
Verify that training membership, targets, weights and prediction scales stay the
same. Run the tutorial tests, `just check`, `just docs-build` and
`git diff --check`. Keep rendered files and source data out of Git.

### P3. Collect the pricing and handoff evidence

Estimated effort is several practitioner days after participants and staging
are available. Record each outcome under its existing protocol.

1. **M47/M48 portfolio sensitivity.** Have a pricing actuary agree on the
   observed cost basis and what change would alter the decision before seeing
   the comparisons. Freeze a seeded 20% holdout by policy ID from the eligible
   cohort. Fit the €50k, €100k, €200k, and uncapped recorded-cost variants on
   identical retained training IDs. Keep features, model settings and seeds
   fixed, and fit preprocessing only on the training rows. Score
   all fits on the same retained holdout against the common €100k basis and
   each fit's own basis. With the cap fixed at €100k, test the exclusion
   separately using the recorded missing-cost scenarios. Calculate the
   reference severity from retained training records and apply the scenario
   multipliers to it. Show observed results on the common retained holdout
   alongside the hypothetical results. Report rates,
   costs, exposure, claims, and observed/predicted overall and by age and
   area. Close when the actuary records a keep, change, or withhold decision
   with its assumptions and missing evidence.
   [Study protocol](tariff-acceptance.md#m47m48-portfolio-sensitivity)
2. **M62 practitioner observations.** On the P1-verified revision, run the
   current tasks with two medior actuaries, a senior actuary and an ML engineer.
   Record each attempt and any intervention. Close when all four complete
   their tasks unaided and blocking issues pass focused checks and observed
   retests. Preserve the existing rule that a senior rejection can pass the
   review task while withholding production approval.
   [Observation protocol](../README.md#m62-observation-protocol)
3. **Receiving-engine pilot.** Secure a pricing reviewer, a receiving engineer
   and access to their staging quoting engine. Freeze one verified bundle and
   synthetic quote set. Collect the reviewer's workbook prices and the
   engineer's staging results independently before disclosing reference
   values. Include boundary neighbors, typed routes, documented rejections,
   and a part-year quote. Close when both independently agree with the
   frozen annual rates and period costs at the bundle tolerance, with
   versions, discrepancies and any reruns recorded under ignored `evidence/`.
   [Pilot protocol](tariff-acceptance.md#receiving-engine-pilot)
