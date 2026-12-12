# Glossary

Short definitions of the actuarial and modelling terms used across the guides.
Each entry points to the page that develops it. This page owns the premium and
ratio terms: documentation, reports and new outputs use them as defined here.

## Modelling and diagnostics

| Term | Meaning |
|---|---|
| Pure premium | Expected claim amount per unit of exposure -- the rate Azoic's pure-premium models predict. A frequency--severity model predicts it as the product of its frequency and severity components. See the [premium ladder](#premium-ladder) and [Actuarial workflow](../guide/actuarial-workflow.md) |
| Exposure | How much risk a row represents (for example policy-years); carried inside `X` and used as `sample_weight`, never as a feature |
| Tweedie deviance | Exposure-weighted mean deviance at power \(p\); experiment `deviance_test` fixes \(p = 1.5\) |
| \(D^2\) | \(1 - \text{candidate deviance} / \text{null deviance}\); comparable only within a common response family |
| Gini / Lorenz concentration | Ranking-only metric from the concentration curve, \(G = 1 - 2\int_0^1 C(u)\,du\); never evidence of calibration -- pair with [O/P](#ratios) and `calibration_table` |
| Lift | Observed and predicted pure-premium rates by predicted-risk segment; Azoic plots absolute rates without dividing by the portfolio average. See [Diagnostics and visualization](../guide/diagnostics-visualization.md) |
| Double lift | Segments binned by the ratio of two models' predictions, each compared with observations inside the ratio group |
| Calibration | Agreement between observed and predicted totals, portfolio-level (O/P) and per-segment (`calibration_table`) |
| Base, factors, relativities | The multiplicative tariff structure: an intercept base times per-feature level factors, exported to xlsx |
| Frequency--severity | Product of a claim-count rate model (all rows) and a claim-size model (rows with `claim_count > 0` only) |
| PDP / ICE | Partial dependence -- the exposure-weighted average prediction while varying one feature; individual conditional expectation -- one curve per sampled row |
| Distillation | Fitting a log-link GLM student to a positive-objective GBM teacher's predictions, to express the GBM as a multiplicative tariff; optional and not an accuracy method. See [Reporting and operations](../guide/operations.md#distill-a-gbm-into-a-glm-tariff) |
| Recalibration | Shifting the tariff base to reproduce an observed claim total; CLI export uses training rows only, library callers select their calibration frame and keep evaluation rows separate. See [Reporting and operations](../guide/operations.md) |
| Temporal split | Outer holdout on the latest fraction of `spec.time_col`; equal timestamps never cross the boundary |
| Stability | Per-period diagnostics (exposure, O/P, Gini, deviance, \(D^2\)) through real time via `stability_table` |

## Premium ladder

Azoic estimates the pure premium. The higher levels are defined so that
documents, reports and receiving systems share one vocabulary; Azoic does not
compute them.

| Level | Definition | CAS term |
|---|---|---|
| Pure premium | Expected claim cost per exposure-year on the declared loss basis. State whether claim amounts include allocated (ALAE) or unallocated (ULAE) loss adjustment expenses | Pure premium, also called loss cost or burning cost [WM p. 8] |
| Projected pure premium | The pure premium projected by trend and development to the period in which the rates apply, plus any large-loss loading | Projected pure premium [WM pp. 141–142] |
| Technical premium | \((\text{projected pure premium including LAE} + \text{fixed expense per exposure}) / (1 - V - Q)\): the price that covers expected costs | Indicated average rate [WM pp. 141–143]. A rate is "an estimate of the expected value of future costs" [SoP Principle 1; ASOP 30 §2.11] |
| Commercial premium | The premium charged before taxes and fees: the technical premium after discounts, movement caps, minimum premium and rounding | Premium, "the amount the insured pays" [WM p. 2] |
| Total premium payable | Commercial premium plus taxes, levies and policy fees billed to the policyholder | No separate level. Premium taxes, licences and fees paid by the insurer are underwriting expenses inside the rate [WM pp. 4–5] |

In the technical premium:

- the projected pure premium includes all loss adjustment expenses (LAE). If the
  modelled loss basis excludes ALAE or ULAE, add a provision for them before
  grossing up [WM p. 142];
- \(V\) is the share of the technical premium taken by variable expenses the
  insurer bears, such as commission and premium-proportional costs;
- \(Q\) is the underwriting profit and contingency provision, also a share of
  the technical premium;
- the fixed expense per exposure is the fixed underwriting expense per
  exposure-year [WM p. 131]. Divided by the technical premium on the same
  exposure, it is the fixed expense ratio \(F\).

The worked example in Werner and Modlin [WM p. 142] has a projected pure premium
of 300 including LAE, a fixed expense of 25 per exposure, \(V = 25\%\) and
\(Q = 10\%\):

\[
\text{technical premium} = \frac{300 + 25}{1 - 0.25 - 0.10} = \frac{325}{0.65} = 500.
\]

\(V\) and \(Q\) are shares of the technical premium, not of cost, so the costs are divided
by \(1 - V - Q\). Multiplying the costs by \(1 + V + Q\) instead would give
438.75 and underfund the expenses and profit.

Discounts and other commercial adjustments change the margin actually earned.
A 10% discount on the example charges 450. If variable expenses stay at 25% of
the premium charged, the expected underwriting margin under the example's
assumptions falls to \(450 - 112.50 - 325 = 12.50\), about 2.8% of the premium
instead of 10%.

The pure, projected pure and technical premiums each have an annual **rate**,
per exposure-year, and a **period premium**: the rate times the exposure in
years. Azoic's `predicted_rate` is the pure-premium rate and
`predicted_period_cost` is the expected claim cost for the period. Each
commercial adjustment acts on its declared basis, annual rate or period amount,
so the commercial premium is not always the rate times the exposure. For a
half-year quote at 100.51 a year, rounding the annual rate to whole units gives
\(101 \times 0.5 = 50.50\), whereas rounding the period amount gives 50.

By Azoic convention, taxes, levies and fees billed to the policyholder sit
above the commercial premium. CAS instead counts premium taxes and fees paid by
the insurer as underwriting expenses inside the rate [WM pp. 4–5]. Say which
convention a document uses.

French usage calls the pure premium the *prime pure*. Adding management
expenses gives the *prime d'inventaire*, and adding acquisition expenses gives
the *prime commerciale* [IA slide 35]. That chain has no profit provision or
commercial adjustment, so neither French name maps exactly onto the technical or
commercial premium defined here.

**For Belgian actuaries.** No public IA|BE definition of these terms was found,
so the glossary follows the CAS sources above. Compare them with the
French chain above, the [IA|BE publications](https://www.iabe.be/expert-groups/output),
including the members-only guidance on profitability and underwriting (2017),
and the references in the [IA|BE syllabus](https://www.iabe.be/trainings/iabe-syllabus-for-actuarial-training).
Where a document follows another convention, say which one.

Declare the loss basis with `claim_valuation_basis` and `adjustments` in the
[dataset specification](configuration-cli.md#datasetspec).

## Ratios

| Ratio | Definition | Source |
|---|---|---|
| Frequency | Claim count ÷ earned exposure | WM p. 7 |
| Severity | Losses ÷ claim count | WM p. 7 |
| Pure premium | Losses ÷ exposure = frequency × severity | WM p. 8 |
| O/P | Observed claim amount ÷ predicted pure-premium cost on the same rows, \(\sum_i \text{claim amount}_i / \sum_i \text{exposure}_i\,\widehat{\text{pure premium}}_i\). Near 1 is necessary, not sufficient. A calibration check of the model, not a loss ratio: O/P divides by the model's predicted claim cost, whereas a loss ratio divides by earned premium | [Actuarial workflow](../guide/actuarial-workflow.md#portfolio-and-segment-calibration) |
| Calibration multiplier \(c_m\) | Training O/P of model \(m\), \(\sum_{\text{train}} \text{claim amount} / \sum_{\text{train}} w\,\mu_m\), applied once to every rate (equivalently, to the tariff base). It balances training totals and is frozen before any test inspection. It is not a burning cost | [Actuarial workflow](../guide/actuarial-workflow.md#portfolio-and-segment-calibration) |
| Premium change | Σ after ÷ Σ before − 1 between two tariff versions, at a stated premium level, on the quotes both versions price. `compare_premiums` reports it at the pure-premium level, overall and by segment | [Operations](../guide/operations.md#measure-the-premium-change-between-versions) |
| Loss ratio | Losses ÷ premium, usually reported losses ÷ earned premium. State the loss basis and the premium level. With LAE included it is the loss and LAE ratio | WM p. 9 |
| LAE ratio | Loss adjustment expenses ÷ losses. The denominator is losses, not premium | WM p. 9 |
| Underwriting expense ratio | Underwriting expenses ÷ premium: acquisition-type expenses ÷ written premium, general expenses ÷ earned premium | WM p. 9 |
| Operating expense ratio (OER) | Underwriting expense ratio + LAE ÷ earned premium | WM p. 10 |
| Combined ratio | Loss ratio excluding LAE + LAE ÷ earned premium + underwriting expenses ÷ written premium (historical convention). Companies that divide expenses incurred throughout the policy by earned premium use loss ratio excluding LAE + OER instead. State the convention | WM p. 10 |
| Variable permissible loss ratio (VPLR) | \(1 - V - Q\) | WM p. 139 |
| Total permissible loss ratio (PLR) | \(1 - F - V - Q\): the share of each premium unit available for losses and LAE, with \(F\), \(V\) and \(Q\) all measured against the technical premium. In the example, \(F = 25/500 = 5\%\) and PLR = 300/500 = 60% | WM p. 139 |

## Terms to qualify

These are Azoic's wording conventions. A source is given where a convention
follows one.

- **"Technical" alone.** Werner and Modlin define no technical premium; the
  term is this ladder's label. Use the word only in "technical premium", never
  for the pure premium.
- **"Commercial" alone.** Werner and Modlin use it for commercial lines of
  business [WM ch. 15, p. 289]. Say "commercial premium" for the premium level.
- **"Gross" and "net".** Always say "of reinsurance" or "of taxes".
- **"Burning cost".** Use it only as a synonym of the pure premium [WM p. 8].
- **"Loss ratio".** Its denominator is a premium [WM p. 9], so never use it for
  O/P.
- **"Rate" and "premium".** A premium is calculated from a rate per unit
  of exposure [WM p. 13]; Azoic's exposure unit is the year. A premium is an
  amount for a stated period [WM p. 2].

## Sources

- **WM**: Werner and Modlin,
  [*Basic Ratemaking*](https://casact.org/library/studynotes/Werner_Modlin_Ratemaking.pdf),
  5th edition, Casualty Actuarial Society, 2016.
- **SoP**: Casualty Actuarial Society,
  [Statement of Principles Regarding Property and Casualty Insurance Ratemaking](https://www.casact.org/sites/default/files/2021-06/Statement%20of%20Principles%20Regarding%20P%26C%20Casualty%20Insurance%20Ratemaking_2021.pdf),
  reinstated 2021.
- **ASOP 30**: Actuarial Standards Board,
  [Treatment of Profit and Contingency Provisions and the Cost of Capital in Property/Casualty Insurance Ratemaking](https://www.actuarialstandardsboard.org/wp-content/uploads/2014/02/asop030_148.pdf),
  1997. The December 2023 revision of ASOP 29 no longer defines a rate.
- **IA**: Institut des actuaires,
  [Tarification : prime pure / prime commerciale](https://www.institutdesactuaires.com/global/gene/link.php?news_link=2017114005_2017-03-11-cea-1a-la-tarification-envoi-etudiants.pdf),
  CEA first-year course, 2017. The course covers life insurance.
- **IA|BE**: Institute of Actuaries in Belgium,
  [publications](https://www.iabe.be/expert-groups/output) and
  [syllabus for actuarial training](https://www.iabe.be/trainings/iabe-syllabus-for-actuarial-training),
  2021.

[Review the conceptual workflow](../guide/actuarial-workflow.md){ .md-button }
[See the diagnostics contracts](../guide/diagnostics-visualization.md){ .md-button }
