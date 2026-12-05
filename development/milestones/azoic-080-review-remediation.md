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
- **M69/M70. The production JSON can change prices across runtimes.** At
  `ae9638d`, Node decoded integer `2` and float `2.0` as the same value.
  The float quote took the known route and returned €100.01 instead of
  €299.98. Adjacent integer labels above the safe integer range also
  collided. The generated self-test still passed after a tenfold change
  to the JSON base rate because it scored with the saved Python model.
  A fitted tariff with labels `2.0` and `4.0` could score in Python but
  failed export at the Excel cell check. The JSON also included holdout
  record IDs and the internal data path. The probe builder independently
  inferred one-row pandas dtypes, which made a boolean fallback quote
  fail even though it scored in an object-typed batch.
  [Export and agreement implementation](../../src/azoic/tariff.py)
- **P3. The outstanding evidence requires people and an actual engine.** The
  target reconciliation establishes recorded cost on retained policies.
  Missing costs, the sensitivity of the pricing decision, unaided use, and
  agreement in the receiving engine are still open.
  [Current acceptance status](../README.md#unfinished-evidence-and-boundaries)

## Revised plan

Deliver P1, P2, M69 and M70 as separate engineering milestones in the
[recorded order](../README.md#current-focus). Recruitment and the actuarial
study can proceed independently. Use a P1-verified revision for the M62
workbook tasks and an M70-verified revision for the receiving-engine pilot.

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

### M69. Export a standalone typed tariff

1. Reuse the fitted tariff extraction for the workbook and a JSON-only
   bundle. Provide a Python export for frozen log-link GLMs and their native
   preprocessing and revised tariffs. For the selected production refit,
   add `format="json"` to `export_production` and `--format json` to
   `azoic export-production`. Keep the existing bundle as the default.
   Export frozen coefficients, mappings and the final base rate without
   fitting or recalibrating. Apply Excel representability checks only to
   workbook delivery.
2. Write `tariff.json`, `tariff.schema.json` and `agreement.json` to a new
   directory. Use the format `azoic.tariff.1` and generate a Draft 2020-12
   schema from strict Pydantic models. Tag categorical keys, destinations
   and quote inputs. Use decimal strings for integer labels, finite JSON
   numbers for float labels, and `null` for missing input. Preserve
   ordered transformations, exact bin edges, closure,
   explicit missing and unseen routes, factors and continuous log
   coefficients. Include tariff identity, predictor units, available
   currency and loss basis, and annual-rate units. Keep membership IDs,
   internal paths, run configuration and fitted Python objects in the
   existing audit workflow.
3. Generate synthetic agreement cases from the frozen scorer and preserve
   raw scalar types when building comparison frames. Document the scoring
   order, including the sum in log space before exponentiation, the
   zero-base case after input validation, and period cost as the unrounded
   annual rate times exposure in years. Publish only after staged JSON
   readback and validation succeed, preserving earlier output on failure.

**Done when** an independent schema validator accepts the generated
tariff, and the fixture preserves `true`, `2`, `2.0`, `"2"` and adjacent
large integer labels across serialization. A tariff with integral float
categories exports to JSON even when its workbook is rejected. Test
single-row and batch probe agreement, amended factors and calibration
applied once, and use synthetic marker IDs and paths to verify their
absence from the bundle. Run the existing workbook and production tests,
`just check`, `just docs-build` and `git diff --check`. Document the
format version and CLI option.

### M70. Score and verify the exported tariff

1. Provide a Python loader and DataFrame batch recipe that use only the
   typed tariff file. Show an actuary how to inspect factors and reproduce
   annual rates and fractional-year costs. Validate the format version,
   schema and scoring invariants such as ordered edges, unique typed keys
   and valid destinations. Report malformed inputs and unmatched raw
   levels with actionable errors, while following declared fallback routes.
2. Reopen the staged tariff and score exported agreement cases before
   delivery. Compare rates and explicit rejections with the frozen
   scorer. In Linux CI, run a small independent reader using Node's
   standard library against the exported tariff and cases. Both readers
   use the same scoring contract and run with the data files alone.

**Done when** both readers agree at `rtol=1e-12`, `atol=0` on unrounded
annual rates and period costs and exactly on accept/reject outcomes.
Cover both interval closures and adjacent values, known and unseen typed
categories, missing and nonfinite inputs, a large continuous input, a
zero base, revised factors, and a part-year quote. Changing a staged
coefficient or route that affects an agreement case must stop delivery
and preserve earlier artifacts. Run the focused export tests, installed
distribution smokes, `just check`, `just docs-build` and
`git diff --check`. Record the verified revision and use it for the
existing receiving-engine pilot. Scope any vendor adapter after the pilot
identifies an importer and a concrete need.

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
3. **Receiving-engine pilot.** Run the existing pilot on the M70-verified
   tariff. Close when the workbook reviewer and receiving engineer reproduce
   the frozen rates, period costs and rejections on blind synthetic quotes.
   [Pilot protocol](tariff-acceptance.md#receiving-engine-pilot)
