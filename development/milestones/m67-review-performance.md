# M67 — Measure and reduce large-review time

[Delivery order and status](../README.md#current-focus)

Period scoring scans each partition again for each period and each candidate.
The reviews found a speedup in period scoring and substantial CSV writing time.
Use full-review measurements to decide whether to keep the change.

## Change and measurement

1. Prepare seeded 500,000-row workloads with 120 periods and a four-period
   control. Use the incumbent and two frozen fitted candidates in both. Time
   complete review generation, including CSV and plot writes. Use the same
   inputs, machine, thread limits and filesystem for both revisions. Time three
   fresh processes per revision for each workload. Record median elapsed time,
   median peak process memory and the individual runs.
2. Group row positions by period once per partition. Reuse them for period
   scoring across the incumbent and candidates. Match the period order from
   the calibration table and preserve the original row order within each group.
3. Compare every CSV's schema, row order and values with the baseline. Add
   focused coverage for ordered period labels, totals and the no-period path.
   Keep benchmark outputs in ignored evidence storage.

## Acceptance

Keep the change if the 120-period review is at least 10% faster and the
four-period control's time and peak memory each rise by at most 5%, using the
medians. If it misses a threshold, retain the measurement and close the
investigation without shipping the optimization. Run the focused review tests,
`just check`, `just docs-build` and `git diff --check` for a retained change.
Record the decision before [M68](m68-review-decisions.md) changes the same report.
