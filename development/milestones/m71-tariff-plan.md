# M71 — Deliver a versioned technical tariff

[Delivery order and status](../README.md#current-focus)

## Diagnosis

`azoic.tariff.1` carries prices, units and the available loss basis but only a
free-form `model` label. The receiving team has no business name, version,
effective date or line of business in the same file. The loader also trusted
`tariff_id` without recomputing it, and Pydantic and PyYAML both keep the last
duplicate key silently. PyYAML's YAML 1.1 rules turn `1.10`, `no` and
`2027-01-01` into a float, a boolean and a date. The need for business metadata
is inferred from the handoff, not yet observed in the receiving-engine pilot.

## Engineering milestone

1. Define `azoic.tariff-plan.1`: `plan_id`, nonblank `name`, `version` and
   `line_of_business`, a real `YYYY-MM-DD` `effective_date`, and the embedded
   `azoic.tariff.1` tariff and agreement documents. The version is an
   insurer-assigned label, and callers select a plan by its path.
2. Expose `TariffPlan.from_export(tariff_path, *, name, version, effective_date,
   line_of_business)`, `load`, `save`, `to_dict`, `json_schema` and
   `score(quotes, *, exposure_col)`. Building or loading a plan recomputes both
   identities and replays the embedded agreement cases. Scoring delegates to
   `TariffScorer`. Identities are SHA-256 of sorted, compact JSON of the
   validated content without its ID field. Azoic verifies them; a receiving
   team records `plan_id`, the business version and the SHA-256 of the
   exchanged file. `load_tariff_json` also verifies `tariff_id`.
3. JSON and YAML share one validation route. JSON rejects duplicate keys and
   nonfinite constants. YAML rejects duplicate or non-text keys, aliases and
   explicit tags, and reads scalars by JSON rules, so `1.10` is a number and
   `no` and `2027-01-01` are text. Both then pass strict JSON validation.
   `save` stages, reloads and verifies the file, then publishes it with a hard
   link that cannot replace an existing file.

**Done when** both formats reload after the source bundle is deleted, give the
same `plan_id`, preserve typed categories and exact bin boundaries, and score
identically to the source tariff. Modified payloads, mismatched agreement files,
ambiguous YAML, unknown fields and formats, and nonfinite numbers are rejected.
A failed or racing save preserves the existing file. Node agrees with the
embedded tariff and agreement at `rtol=1e-12`, `atol=0`, with identical
accept/reject outcomes. Run `just check`, `just docs-build`, `git diff --check`
and fresh wheel and sdist smokes that load and score a saved plan.

## Adoption evidence (pending, people required)

Test adoption with two revisions of one motor tariff. An actuary reviews one
factor change through the existing revision workflow, freezes a new business
version, and hands over the workbook and plan. An engineer loads the named
version in a fresh environment and reproduces the annual rate, part-year cost
and rejection outcomes on blind quotes in the receiving engine. Both
participants should complete the handoff unaided and agree on the version, loss
basis and changed factor. Record elapsed time, assistance and mismatches against
the existing workbook-plus-JSON handoff under the
[pilot protocol](tariff-acceptance.md#receiving-engine-pilot). Keep insurer
adoption pending until observed.

Revisit eligibility and tier assignment only when a receiving team supplies a
concrete rule, the system that owns it, and expected outcomes for matches,
missing inputs and overlaps. Any future rule must survive serialization and
return an explicit decision rather than encode ineligibility as a zero rate.
