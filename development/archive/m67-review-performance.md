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

## Measurement — 2026-12-02

The two workloads use the seed-42 synthetic test portfolio with 500,000 rows,
four predictors and a random split of 400,000 training and 100,000 validation
rows. The period labels are contiguous monthly strings, in 120 or four groups.
Each workload uses one frozen Tweedie GLM, one frozen 30-tree GBM and incumbent
annual rates of EUR 400 with a zero every 127 rows. The review includes region
and vehicle brand segments. Both revisions read the same Parquet inputs and
saved estimators.

Runs used the same Intel Core i5-7300U Linux host and ext4 filesystem. The
recorded environment includes Python 3.12.7, NumPy 2.5.2, pandas 3.0.6,
scikit-learn 1.9.0, glum 3.4.1, LightGBM 4.7.0 and Matplotlib 3.11.1
with the Agg backend. Native math pools and Arrow CPU and IO pools were capped
at one thread, with CPU affinity 0–3. The baseline was the current working tree
based on `dd54160` with M65 and M66 applied. The reporting source blob was
`141d13f271a0f257fb14e44dd3cbbcc089a026f6` at baseline and
`b8d5486781bc928b33aa37242993b59c52c50255` with grouped scoring.
The lint-clean grouped source (`6003934a7c39def6fac007af1a20b57f6014edc6`)
compiles to the same instructions as the measured source.

Each measurement used a new process and output directory. The timer covered
the public `tariff_review` call, including validation, frozen scoring, table
assembly, CSV/plot/Markdown writes and the final rename. Preparation, input
loading, process startup and output verification were outside the timer. Peak
RSS is the Linux process high-water mark through report creation, including
input loading. Runs alternated the 120-period and four-period workloads within
each revision, with the six baseline runs first. OS caches were left warm and
background host activity was uncontrolled. The records CSV alone was 176.3 MiB
in every run.

| Periods | Revision | Elapsed by run (s) | Median (s) | Peak RSS by run (MiB) | Median (MiB) |
| ---: | --- | --- | ---: | --- | ---: |
| 120 | Baseline | 79.41, 70.62, 70.77 | 70.77 | 804.04, 798.94, 807.02 | 804.04 |
| 120 | Grouped | 40.29, 38.91, 38.50 | 38.91 | 807.12, 806.41, 810.40 | 807.12 |
| 4 | Baseline | 38.87, 39.30, 38.34 | 38.87 | 786.32, 796.14, 790.84 | 790.84 |
| 4 | Grouped | 38.26, 36.68, 36.54 | 36.68 | 784.32, 786.57, 799.57 | 786.57 |

Keep the optimization. With 120 periods, elapsed time fell 45.0% and peak RSS
rose 0.4%. With four periods, elapsed time fell 5.6% and peak RSS fell 0.5%.
SHA-256 comparisons matched all 12 CSVs, all five plots and the Markdown report
across the six runs for each workload. Exact CSV bytes verify the schemas,
row order and serialized values.

The local measurement harness, frozen inputs, per-run JSON and bundles are
under ignored `evidence/m67/`. The timings apply to these synthetic portfolios
with string periods on this host.
