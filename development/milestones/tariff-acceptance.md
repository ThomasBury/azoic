# Tariff handoff and portfolio acceptance

[Delivery order and status](../README.md#current-focus)

## Receiving-engine pilot

Arrange a pricing reviewer, a receiving engineer and staging access.
Run the pilot for one tariff in the software that will use it. Use a P1-verified
workbook and the corresponding [M70-verified typed export](azoic-080-review-remediation.md#m70-score-and-verify-the-exported-tariff).

1. Freeze the workbook and typed bundle for the same tariff, along with a
   separate blind synthetic quote set. Give the pricing reviewer the workbook
   and the engineer the typed tariff, schema, and published agreement cases.
   Collect workbook and staging results independently before revealing the
   expected outcomes for the blind quotes.
2. Test inputs just below, at and above bin edges, typed group routes, missing
   and unseen values, and a part-year quote. Compare unrounded annual rates
   and period costs at the bundle tolerance. Period cost equals annual rate
   times exposure in years. Check that routing and rejection outcomes agree.
3. Record the typed export's `tariff_id` and format, the workbook's SHA-256
   and scoring rule, and the engine version under `evidence/`. Record any
   disagreements and help. Repair repeatable blockers with focused checks.
   Rerun the blocked steps unaided and record the result for the tested tariff
   and engine.

## M62 practitioner observations

Run the four tasks against a revision that has passed P1, using the
[M62 observation protocol](../README.md#m62-observation-protocol). Record the
pilot alongside that evidence. M62 closes when all four unaided observations
pass and the protocol's repair and verification checks are complete. Record
installed-distribution and real-data tutorial evidence against the versions
they actually covered.

## M47/M48 portfolio sensitivity

This study can begin independently of the engineering milestones.

1. Have a pricing actuary review the exclusions and claim caps, define the
   observed cost being priced, and agree what change would alter the decision.
   Freeze one seeded 20% holdout by policy ID from the eligible cohort before
   applying the study exclusions or fitting any variant. Use
   the [tutorial GLM](../../examples/02-experiments.qmd) and fit preprocessing
   on training rows only.
2. Compare EUR 50k, EUR 100k, EUR 200k and uncapped targets on identical training
   IDs. Apply caps to individual claims before aggregation. Evaluate each fit
   on the same held-out policies against both the common EUR 100k target and
   its own target.
3. Vary selection separately at EUR 100k. Use the
   [tutorial's missing-cost scenarios](../../examples/01-portfolio.qmd) with
   retained severity cost estimated only from training data. Hold evaluation
   IDs fixed within each comparison. Label every hypothetical cost basis and
   keep observed evidence visible on the common retained subset.
4. Report changes in annual rates, observed and predicted claim costs, O/P,
   exposure and claim counts overall and by age and area. Record the actuary's
   keep, change or withhold decision, the assumptions it depends on, and the
   missing cost evidence. Keep study outputs under ignored `evidence/` and
   summarize the conclusion in the current-work checkpoint.
