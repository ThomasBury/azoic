# M74–M81 — Premium terms, tariff versions and the pricing chain

[Delivery order and status](../README.md#current-focus)

Recorded on 2026-12-06 from `main` at `ec11c05`, where PR #36 merged M72 and M73.
PyPI's latest release is 0.7.2 and no `v0.8.0` tag exists. `azoic.tariff.1`,
`azoic.tariff-plan.1`, `score_with_trace` and `compare_versions` are therefore
unreleased and can still change without a new format version. M74 and M75 must
pass before the 0.8.0 tag. Tagging and publication still need explicit
maintainer authorization.

## How to use this page

- Implement one milestone per session in the [current-focus](../README.md#current-focus)
  order. Mark it ◐ before work and ☑ only when its **Done when** checks pass.
- M74–M77 are scheduled. M78–M81 are gated: start one only after its trigger
  is recorded in the current-work page. Finishing an earlier milestone is never
  a trigger.
- Before changing `tariff.py`, read the
  [tariff contracts](../design.md#tariff-review-final-evaluation-and-production)
  and the operations guide on [versioned plans](../../docs/guide/operations.md#deliver-a-versioned-tariff-plan).
- Every milestone runs `just check`, `just docs-build` and `git diff --check`.
  Format or scoring changes also need the Node reader, which the tariff tests
  run when Node is on `PATH`. They also need fresh wheel and sdist installs
  that run `tests/smoke_distribution.py` outside the checkout, as in the
  [CI recipe](../../.github/workflows/ci.yml#L91).
- Do not port ActuaFlow or Burning Cost code. Their designs were reviewed and
  rejected for the reasons in the diagnosis.

## Diagnosis

Facts at `ec11c05` unless marked as an assumption.

- **The version diff measures the wrong quantity.**
  [`compare_versions`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L2109)
  reports `difference = after - before`
  ([`_compare_tariff_values`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L1956)).
  For categorical factors this is an absolute change. For numeric terms it is
  a change in log coefficient. Relativities are read as ratios: 0.5→0.6 and
  2.0→2.1 both show 0.1, yet they are +20% and +5%.
- **The base level is not recorded in `azoic.tariff.1`.**
  [`_CategoricalTerm`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L172)
  has no reference level, although the workbook mapping summary records
  `reference_level`. Once base levels are selectable (M77), versions with
  identical prices but different base levels will show the base rate and
  every level as changed.
- **The base rate is not the price of a real risk when numeric terms exist.**
  It is the rate at the base levels with every numeric input at zero. A refit
  can move it far more than any premium. This follows from the arithmetic; it
  has not been observed.
- **Premium impact is a manual recipe that stops at the first bad quote.**
  The operations guide scores both plans by hand.
  [`TariffScorer._score`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L1781)
  raises at the first rejected row. A renewal book containing a raw level
  known to only one version therefore cannot be compared.
- **Base levels can be chosen in only two places.**
  [`extract_tariff`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L368)
  and the workbook
  [`export_tariff`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L958)
  accept `reference`. Several paths always use glum's first category level:
  [`export_tariff_json`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L2203),
  [`export_production`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L2358),
  [`revise_tariff`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/tariff.py#L822),
  the revision reapplied by
  [`refit_production`](https://github.com/ThomasBury/azoic/blob/ec11c05e436b2c219072e07dff19c467036f4e04/src/azoic/workflow.py#L1336),
  and the CLI. Base levels live in model-input space as typed bin and group
  labels. The CLI cannot express typed levels without ambiguity.
- **Azoic's wording contradicts the standard premium terms below.**
  - "Technical tariff", "technical rate" and "technical pure premium" are used
    to mean the pure premium. Uses include the PyPI description, the CLI help,
    the generated review text, the packaged tariff skill and the unreleased
    changelog entry. The M74 search finds 37 matching lines at `ec11c05`,
    22 of them "technical" phrases.
  - [`examples/index.qmd`](../../examples/index.qmd) defines a technical
    tariff as the cost before expenses.
  - The glossary's "burn-cost factor" is a calibration multiplier, whereas
    CAS uses "burning cost" for the pure premium itself.
  - The manual-tariff chapter calls a permissible loss ratio a "target loss
    ratio".
  - Nothing states that O/P is not a loss ratio.
- **The pricing chain beyond the pure premium is out of scope today**
  ([design scope](../design.md#scope-and-architecture)), and no receiving
  team has asked for it. The pilot and the M71 adoption evidence are pending.
  The only signal is the tutorial's 70% gross-up scenario. Demand is an
  unverified assumption.
- **Eligibility stays gated** by the existing
  [M71 condition](m71-tariff-plan.md#adoption-evidence-pending-people-required).
- **External designs were rejected.**
  - ActuaFlow's `compare_versions` reports absolute differences and ignores
    base levels.
  - ActuaFlow's eligibility rules are Python callables that are dropped on
    save. Ineligible quotes get premium 0, and unknown levels get factor 1.0.
  - ActuaFlow's `build_tariff_from_glm` silently drops numeric terms and
    interactions.
  - Burning Cost's `insurance-optimise` caps segment movements inside a rate
    optimiser. Azoic already [cut](../design.md#deferred-and-demand-gated-work)
    that kind of optimiser.

## Decisions accepted with this plan

Accepted on 2026-12-06. Record any later override here and in the current-work
checkpoint before the affected milestone starts.

1. Hold the 0.8.0 tag until M74 and M75 pass.
2. Adopt the premium ladder below. Azoic models the pure premium, and its
   tagline becomes "non-life pure-premium tariff modelling".
3. Taxes, levies and policy fees sit above the commercial premium (European
   presentation). The glossary notes that CAS includes premium taxes in the
   rate as a variable expense.
4. State whether claim amounts include ALAE or ULAE in the existing loss-basis
   text (`claim_valuation_basis`, `adjustments`). Add no schema field.
5. `compare_versions` reports `ratio` and drops `difference`.
6. Keep glum's first category level as the default base level. Add an
   explicit choice and an optional most-exposed helper.

Later decisions, recorded on 2026-12-06 during M74:

7. M74 is low risk, so it needs no frozen acceptance tests.
8. IA|BE confirmation is not required. The glossary carries a note for Belgian
   actuaries that links to the IA|BE publications and syllabus for alternative
   definitions.
9. \(V\) and \(Q\) are shares of the technical premium. Commercial
   adjustments change the margin actually earned.

Recorded on 2026-12-06 before M75 started:

10. M75 is medium risk. Codex writes its frozen acceptance tests and reviews
    at high effort; there is no plan challenge.

Recorded on 2026-12-07 during M75:

11. Codex reached its usage limit during the M75 review. The M75 review is a
    same-provider review: a fresh, read-only Claude session with the same
    reviewer brief.
12. A ratio that underflows to zero is `null` unless the after value is itself
    zero. Only the base rate can move to zero, so a change between positive
    values never reports `0`.

Recorded on 2026-12-07 before M76 started:

13. M76 is medium risk, with no plan challenge. Codex is at its usage limit
    until 2026-12-10, so fresh, read-only Claude sessions write the frozen
    acceptance tests and review at high effort. Both are same-provider work,
    as in decision 11.
14. M76 is built now on its own branch. Its changelog entry goes under a new
    "Unreleased" heading, and its PR merges only after the 0.8.0 tag.
15. The M76 interface details below are pinned for the frozen tests.

Recorded on 2026-12-08 during M76, after its review:

16. A change within 1e-10 % (a relative 1e-12, the agreement tolerance) is
    `unchanged` in both the premium comparison and the tariff review. A pure
    rebase can price a quote one floating-point step apart, and an exact-zero
    rule then put every quote of a price-identical rebase in a band next to
    0. The review's changed-row counts still count any difference.

Recorded on 2026-12-09 before M77 started, after the 0.8.0 release:

17. M77 is medium risk, with no plan challenge.
18. A fresh, read-only Claude session writes the M77 frozen acceptance tests
    (same-provider, as in decision 13). Codex reviews at high effort after
    its usage limit resets on 2026-12-10.
19. The M77 interface details below are pinned for the frozen tests. A
    `reference` key that is not a categorical model input is rejected on
    every path, including `extract_tariff` and `export_tariff`, which
    ignored it until now.

## Standard terms

M74 published the standard terms in the glossary, which owns them: the
[premium ladder](../../docs/reference/glossary.md#premium-ladder), the
[ratios](../../docs/reference/glossary.md#ratios) and the
[terms to qualify](../../docs/reference/glossary.md#terms-to-qualify). The
ladder runs from the pure premium through the projected pure premium and the
technical premium to the commercial premium and the total premium payable.
Change those definitions in the glossary, not here.

M76 adds one ratio to the glossary. The **premium change** is Σ after ÷
Σ before − 1, at a stated premium level, on quotes priced by both versions.

IA|BE confirmation is not required (decision 8).

## Scheduled milestones

### M74. Standardize premium and ratio terminology

Documentation and help text only, before the 0.8.0 tag. Rename no public
identifier, CLI option, column produced by Azoic, or file format.

1. Add three sections to the glossary: premium ladder, ratios and terms to
   qualify. Keep the existing entries and rename "Burn-cost factor" to
   "Calibration multiplier".
2. Replace "technical tariff", "technical rate" and "technical pure premium"
   with "pure-premium tariff" or "pure-premium rate" in every current file:
   - project files: `pyproject.toml`, `README.md`, `AGENTS.md`, `CHANGELOG.md`
     (unreleased entry only);
   - code text: `src/azoic/__init__.py`, the `src/azoic/cli.py` help, and the
     generated review text in `src/azoic/reporting.py`;
   - the packaged `azoic-tariff` skill reference;
   - docs: `docs/index.md`, the operations guide, the configuration and
     compatibility references, and the first-model guide;
   - tutorials and design: `examples/index.qmd`, `examples/04-scoring-tariff.qmd`,
     `examples/10-manual-tariff.qmd`, and `development/design.md`.

   Rename the docs example's incumbent column from `technical_rate` to
   `pure_premium_rate`.
3. Replace "burn-cost factor", "burn-cost adjustment" and "burn-cost
   multiplier" with "calibration multiplier" in tutorials 03 and 07, the
   actuarial-workflow guide and the diagnostics guide.
4. In tutorial 10, describe the 70% as an assumed total permissible loss ratio
   that grosses up the pure premium to a scenario premium. Rename
   `TARGET_LOSS_RATIO` to `PERMISSIBLE_LOSS_RATIO` in the chapter and in
   `tests/test_tutorial.py`.
5. Explain O/P versus the loss ratio where O/P is first defined in the guides.
   In the configuration reference, ask users to state ALAE and ULAE inclusion
   in `claim_valuation_basis` or `adjustments`.
6. Add one rule to `AGENTS.md` (documentation style) and `development/design.md`
   (documentation section): the glossary owns premium and ratio terms, and new
   APIs, outputs, reports and documentation use them.

**Done when:**

- This command prints nothing. It searches hidden skill files and phrases
  wrapped across lines, skips historical development records, and still checks
  the design contract:

  ```bash
  rg -n -i -U --hidden \
    "technical\s+(tariff|rate|pure)|burn.?cost\s+(factor|adjust|multiplier)|target[\s_]+loss[\s_]+ratio" \
    --glob '!development/**' --glob '!.git/**' . development/design.md
  ```

- The glossary cites a source and page for every new definition and reproduces
  the worked example of 500.
- The tutorial tests and `uv run azoic --help` pass.
- `just check`, `just docs-build` and `git diff --check` pass.
- Record the IA|BE confirmation as pending in the checkpoint.

### M75. Report version changes as ratios and record base levels

Before the 0.8.0 tag. Keep the format names `azoic.tariff.1` and
`azoic.tariff-plan.1`, because neither is released.

1. In `compare_versions`, replace `difference` with `ratio` on the base rate
   and on every term. The ratio is always the multiplicative effect on price:
   - after ÷ before for the base rate and categorical factors;
   - exp(after − before) for numeric log coefficients, computed in log space,
     which gives the per-unit factor ratio.

   The ratio is `null` for added or removed rows and when the result is not
   finite. For the base rate and categorical factors it is also `null` when
   before is zero. It is also `null` when it underflows to zero while the after
   value is not zero (decision 12). Numeric log coefficients always use exp(after − before),
   including when before is zero. `status` is unchanged.
2. Add a required typed `reference` label to each categorical term. It is the
   base level that the base rate refers to for that feature. Validation
   requires it to match one of the term's levels by type and value.
   - Every export fills it from the extracted or revised tariff's `reference`.
     That covers direct and pipeline GLMs, revised tariffs and distilled
     students.
   - Scoring ignores it.
   - The JSON Schema, `tariff_id` and agreement files regenerate.
   - The Node reader checks that the reference is one of the levels.
3. Add a `references` list to the comparison. Each entry has `feature`,
   `before`, `after` and `changed`, for every categorical feature on either
   side.
4. Update the comparison section of the operations guide, the `compare_versions`
   contract in `development/design.md` and the unreleased changelog entry.
   State that the base row is the multiplier applied before term factors. It
   equals the rate at the base levels with every numeric input at zero only
   while the base levels' factors are 1, which a revision can change. Point to
   M76 for premium effects.

Interface details, following the existing formats:

- `reference` sits on each categorical term beside `feature` and `levels`. It
  is a typed label in the same `{"type", "value"}` form as a level.
- `base_rate` and each `terms` row keep `before`, `after` and `status`, and
  carry `ratio` in place of `difference`.
- `references` is a top-level key of the comparison, sorted by feature like
  `routing`. `before` and `after` are typed labels, or `null` on a side where
  the feature has no categorical term. `changed` is true when the typed labels
  differ.
- An invalid reference makes `load_tariff_json` and `TariffPlan.load` raise
  `ValueError`, like any other invalid document.

Do not re-align factors to a common base level inside the diff. Revisions may
legitimately change the base level's own factor (see the revision guide), and
re-alignment would hide that change inside the other levels.

**Done when:**

- Ratios: 0.5→0.6 gives 1.2 and 2.0→2.1 gives 1.05. A numeric log coefficient
  moving from 0.01 to 0.02 gives exp(0.01), and one moving from 0 to 0.01 also
  gives exp(0.01). A zero base rate, added and removed rows, and an
  overflowing difference give `null`. The result serializes with
  `json.dumps(..., allow_nan=False)`.
- Rebasing: a hand-built pair of plans with identical prices and different
  base levels scores identically on its agreement cases (`rtol=1e-12`,
  `atol=0`). The diff reports the changed reference, one common ratio for
  every level of that feature, and its inverse on the base rate.
- The loader rejects a missing reference, a reference outside the levels, and
  a type mismatch between `2` and `"2"`.
- Every export path writes glum's first level by default.
- The Node reader agrees with the agreement cases and rejects a bad reference.
- The distribution smokes still compare saved YAML and JSON plans.
- The standard checks pass.

### M76. Measure the premium change between two versions

After the 0.8.0 tag; the change is additive. Depends on M75.

1. Add `TariffPlan.compare_premiums(other, quotes, *, exposure_col, by=())`.
   It never fits and needs no claims data. It returns `(per_quote, summary)`.
   - `per_quote` keeps the quote index. It holds rate, period cost, outcome
     (`rate` or `reject`) and reason for each version, the ratio of period
     costs, a change band, and the `by` columns.
   - `summary` has an overall row and one row per level of each `by` column.
     Each row reports the quote count, exposure years, and the before and after
     costs of quotes priced by both versions. It also reports the premium
     change and the numbers of quotes newly rejected, newly accepted and
     rejected by both.
   - Name the premium level, which is pure premium for `azoic.tariff-plan.1`.
2. Score each row through the existing row scorer and record rejections
   instead of raising. `score` and `score_with_trace` keep their behaviour and
   messages. A column required by either version but absent from `quotes` is
   a frame-level error that names the column.
3. Use the tariff review's change bands (−50, −20, −5, 0, 5, 20, 50, plus
   `unchanged` and `undefined (zero before)`). Define them once, in a place
   both modules can import without an import cycle.
4. Replace the manual recipe in the operations guide, and add "premium change"
   to the glossary.

Interface details (decision 15), following the existing formats:

- `before.compare_premiums(after, quotes, *, exposure_col, by=())` treats the
  calling plan as the before version, like `compare_versions`. `by` is one
  column name or a sequence of names.
- `per_quote` keeps the quote index and has these columns in order:
  `before_rate`, `before_period_cost`, `before_outcome`, `before_reason`,
  the same four `after_` columns, `ratio`, `change_band`, then the `by`
  columns copied from `quotes`.
  - A version's rate and period cost are `NaN` where it rejects the quote.
    Its outcome is `"rate"` or `"reject"`. Its reason is the row scorer's
    message for a rejection and `None` otherwise.
  - `ratio` is the after period cost ÷ the before period cost. It is `NaN`
    when either version rejects the quote or the before period cost is zero.
  - `change_band` places (after − before) ÷ before × 100 in the review's
    bands. A zero change, within decision 16's tolerance, is `"unchanged"`,
    and a zero before cost is `"undefined (zero before)"`. The band is `None` unless both versions
    price the quote.
- `summary` has the overall row first, then the levels of each `by` column in
  the given order, each in order of first appearance. Its columns are `by` and
  `level` (both `None` on the overall row), `premium_level` (`"pure premium"`),
  `priced_by_both`, `exposure_years`, `before_period_cost`,
  `after_period_cost`, `premium_change`, `newly_rejected`, `newly_accepted`
  and `rejected_by_both`.
  - The count, exposure years and costs cover the quotes that both versions
    price. `premium_change` is Σ after ÷ Σ before − 1, and `NaN` when
    Σ before is zero.
  - The four counts partition the row's quotes.
  - `by` levels match by type and value, so `1`, `True` and `"1"` stay apart.
    Missing values form one level.
- These raise `ValueError` before any row is scored:
  - a column required by either version, `exposure_col` or a `by` column
    that is absent from `quotes`; the message names it;
  - a repeated `by` name, or one that clashes with an output column;
  - an `exposure_col` that is a predictor of either version;
  - plans whose loss-basis currencies differ.
- The band edges and the banding helper live in `metrics.py`, which both
  `tariff.py` and `reporting.py` already import.

**Done when:**

- The guide's age-30 half-year quote reports 75→50, a ratio of 2/3 and a
  premium change of −33.3%.
- The M75 rebase pair reports a ratio of 1 for every quote and zero change.
- A raw level known only to the earlier version is counted as newly rejected,
  and the other rows are unaffected.
- A hand-calculated fixture matches Σ after ÷ Σ before − 1. Its zero-before
  quotes fall in the undefined band.
- Accepted rows equal `score` at `rtol=1e-12`, `atol=0`.
- The review's band edges are unchanged.
- The standard checks pass.

### M77. Choose base levels on every export path

After the 0.8.0 tag; the change is additive. Depends on M75.

1. Add `reference=` (a mapping from feature to typed model-input level) to:
   - `export_tariff_json`, and `export_production` in both formats;
   - `revise_tariff` and `revise_run`.

   A revision records its reference in the revision evidence, and
   `refit_production` passes the same reference again. Exporting a revised
   tariff still rejects a new reference.
2. Add `most_exposed_levels(estimator, X, exposure_col)`. It transforms `X`
   through the fitted preprocessing and returns, for each categorical model
   input, the typed level with the most exposure, breaking ties by category
   order. Callers pass the result explicitly. Export never chooses it
   implicitly.
3. Leave the CLI unchanged until a typed input format is designed. Document the
   Python route in the operations guide.

Interface details (decision 19):

- `reference: Mapping[str, Hashable] | None = None` is keyword-only on
  `export_tariff_json`, `export_production` (both formats), `revise_tariff`
  and `revise_run`, as it already is on `extract_tariff` and `export_tariff`.
  Keys are categorical model inputs: the GLM's categorical features after
  preprocessing, whose levels are bin or group labels. A feature left out
  keeps glum's first level.
- A key that is not a categorical model input, a level the feature does not
  have, or a level of another type (`1`, `"1"` and `True` differ) raises
  `ValueError` before anything is written.
- `RevisedTariff.revision["reference"]`, and so the run's revision evidence,
  holds the full `{feature: level}` map, defaults included. Revising a
  `RevisedTariff` again, or exporting one, rejects `reference`: the earlier
  choice is kept. `refit_production` passes `revision["reference"]` again; a
  revision saved by 0.8.0 without it keeps glum's first levels.
- In the production bundle, each `categorical_terms` entry of
  `specification.json` gains the typed `reference`, an additive change to
  `azoic.production.1`. The workbook `mappings` sheet keeps
  `reference_level` as `str(level)`.
- `most_exposed_levels(estimator, X, exposure_col) -> dict[str, Hashable]` is
  exported from `azoic.tariff` and `azoic`. It accepts a fitted `RiskGLM` or
  a native GLM pipeline and returns one level per categorical model input,
  in the model's feature order. Exposure follows actuarial rule 12. A level
  the model has not seen, or an empty `X`, raises `ValueError`. Ties go to
  the earlier level in glum's level order.

**Done when:**

- For every export path, and for revisions without factor replacements,
  prices are identical across base-level choices at `rtol=1e-12`, `atol=0`,
  including in the Node reader. A replacement factor is relative to the
  revision's own reference, which the revision evidence records. A test shows
  that the same replacement under two references gives different prices.
- In one bundle, the JSON `reference` equals the workbook `reference_level`.
- `1`, `"1"` and `True` are rejected before anything is written when they do
  not match the level's type.
- A refit keeps the revision's reference.
- The helper matches a hand-computed seeded fixture.
- The standard checks pass.

## Gated milestones

### M78. Decide the pricing-chain scope

Design record only; no code. **Trigger:** a named pricing team or receiving
engine asks Azoic for technical or commercial premiums and supplies its loading
basis.

**Deliverable:** a section in `development/design.md`, using the glossary's
[premium ladder](../../docs/reference/glossary.md#premium-ladder), that covers:

- which stages Azoic produces;
- the step catalogue and the units of each step;
- the boundary between steps that are linear in exposure and steps that are
  not;
- placement at plan level as `azoic.tariff-plan.2`, with `.1` still loading;
- the effects on traces, `compare_versions`, `compare_premiums`, agreement
  cases and the Node reader.

Keep an ordered list of typed steps, as the existing transformations do. Handle
channels with keyed lookups and covers with one plan per cover. Revisit a richer
structure only for aggregation across covers, such as a package minimum.
Exclude taxes, fees, rate optimisation and discretionary discounts.

**Done when** a pricing actuary has reviewed it, the worked example of 500 has
been recalculated independently, and the maintainer has recorded acceptance or
rejection. A rejection keeps the current scope statement.

### M79. Load the pure premium to the technical premium

**Trigger:** M78 accepted, and the team has supplied its loading basis with
expected outputs for synthetic quotes.

1. Add ordered, typed plan-level steps, each with a nonblank reason:
   - `multiply`: a scalar, or a lookup keyed by a typed raw category, for
     projection such as trend and large-loss loadings;
   - `add`: currency per exposure-year, scalar or keyed, for example a
     catastrophe loading by region;
   - `gross_up`: a fixed amount per exposure-year plus named V and Q shares
     whose sum is below 1.

   A keyed lookup rejects unseen levels unless the step declares a default.
   It never silently uses 1.0.
2. Output `technical_rate` and `technical_period_premium` alongside the
   pure-premium columns. Add one trace entry per step. Show loading changes in
   `compare_versions`, and let `compare_premiums` report the technical level.

**Done when:**

- The worked example gives exactly 500.
- A chained mark-up, (300 + 25) × 1.35 = 438.75, is shown to differ.
- Part-year cost stays linear in exposure.
- A change to loadings only keeps `tariff_id` and changes `plan_id`.
- Existing `.1` plans load and score unchanged.
- Saving and reloading in YAML gives the same plan, and Node agrees at every
  stage.
- The standard checks pass.

### M80. Apply commercial adjustments

**Trigger:** a receiving team's written specification. It must cover the
adjustments, the annual or period basis, the rounding mode, the cap definition,
the rule for new business, and who owns regulatory compliance. Requires M79.

1. Add the minimum premium, rounding, typed discounts with reasons, and caps on
   movement from a current-premium column on the same basis. Use decimal
   arithmetic with the declared rounding mode.
2. Output `commercial_premium` for the period, excluding taxes and fees. Apply
   variable-expense shares to the premium on which they are actually paid.

**Done when:**

- Python and Node agree exactly after rounding, including half-unit boundary
  cases.
- New business, meaning a missing current premium, is explicitly uncapped.
- Caps and minimums act on the declared basis.
- The total premium payable stays outside Azoic.
- The standard checks pass.

### M81. Separate eligibility and decline rules

**Trigger:** the existing M71 condition. A receiving team supplies a concrete
rule, the system that owns it, and expected outcomes for matches, missing
inputs and overlaps. Requires M76's per-quote outcomes.

1. Express rules as typed conditions on raw inputs, with a closed operator set:
   `eq`, `in`, `lt`, `le`, `gt`, `ge` and `missing`. Do not use expression
   strings.
2. Collect every matching reason code. Decline takes precedence over refer.
   A declined quote has a `null` price, never zero. A referred quote is still
   priced. Invalid inputs stay a separate outcome.

**Done when:**

- Saving and reloading in JSON and YAML preserves every rule.
- The agreement cases include `decline` and `refer` outcomes, and Node agrees
  with them.
- `compare_versions` lists rule changes.
- `compare_premiums` counts newly declined quotes.
- The standard checks pass.

## Sources

- Casualty Actuarial Society,
  [Statement of Principles Regarding Property and Casualty Insurance Ratemaking](https://www.casact.org/sites/default/files/2021-06/Statement%20of%20Principles%20Regarding%20P%26C%20Casualty%20Insurance%20Ratemaking_2021.pdf),
  reinstated 2021: Part I definitions and Principles 1–2.
- Werner and Modlin,
  [Basic Ratemaking, 5th edition](https://casact.org/library/studynotes/Werner_Modlin_Ratemaking.pdf),
  CAS 2016: pp. 1–10 (terms and ratios), p. 139 (permissible loss ratios) and
  pp. 141–143 (pure premium method and worked example).
- Actuarial Standards Board,
  [ASOP No. 29](https://www.actuarialstandardsboard.org/wp-content/uploads/2014/07/asop029_056.pdf),
  1997 edition, §2.7 premium-related expenses and §2.8 rate. The December 2023
  revision no longer defines a rate, so the glossary cites
  [ASOP No. 30](https://www.actuarialstandardsboard.org/wp-content/uploads/2014/02/asop030_148.pdf)
  §2.11 instead.
- Institut des actuaires,
  [Tarification : prime pure / prime commerciale](https://www.institutdesactuaires.com/global/gene/link.php?news_link=2017114005_2017-03-11-cea-1a-la-tarification-envoi-etudiants.pdf),
  CEA first year, 2017. It is a life-insurance course.
- IA|BE: the [syllabus](https://www.iabe.be/trainings/iabe-syllabus-for-actuarial-training)
  and the [publications page](https://www.iabe.be/expert-groups/output).
- ActuaFlow: the [changelog](https://actuaflow.readthedocs.io/en/latest/changelog.html)
  and the [tariff source](https://github.com/WattyAI/actuaflow), read
  2026-12-06. Burning Cost:
  [insurance-optimise](https://pypi.org/project/insurance-optimise/).
