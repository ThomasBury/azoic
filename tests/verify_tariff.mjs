import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

class QuoteError extends Error {}

function typedKey(label) {
    return JSON.stringify([label.type, label.value]);
}

function decimalText(text) {
    return text
        .replace(/^\p{White_Space}+|\p{White_Space}+$/gu, "")
        .replaceAll("_", "")
        .replace(/\p{Decimal_Number}/gu, (digit) => {
            const point = digit.codePointAt(0);
            let first = point;
            while (/\p{Decimal_Number}/u.test(String.fromCodePoint(first - 1))) {
                first--;
            }
            return String((point - first) % 10);
        });
}

function numericValue(label, feature, allowText = false) {
    let number;
    switch (label?.type) {
        case "int":
        case "bool":
            number = Number(label.value);
            break;
        case "float":
            number = label.value;
            break;
        case "str": {
            if (allowText) {
                const text = decimalText(label.value);
                if (/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(text)) {
                    number = Number(text);
                }
            }
            break;
        }
    }
    if (!Number.isFinite(number)) {
        throw new QuoteError(`${feature} must be finite and numeric`);
    }
    return number;
}

function score(tariff, input, exposure) {
    const values = new Map(Object.entries(input));
    const transformed = new Set();
    for (const step of tariff.transformations) {
        for (const [feature, mapping] of Object.entries(step.features)) {
            const value = values.get(feature);
            if (value === null) {
                values.set(feature, mapping.missing);
            } else if (step.type === "bins") {
                const number = numericValue(value, feature, transformed.has(feature));
                const index = mapping.edges.findIndex((edge) =>
                    mapping.closure === "right" ? number <= edge : number < edge
                );
                values.set(feature, mapping.labels[index === -1 ? mapping.edges.length : index]);
            } else {
                const match = mapping.groups.find((row) => typedKey(row.level) === typedKey(value));
                values.set(feature, match ? match.group : mapping.unseen);
            }
            transformed.add(feature);
        }
    }
    let linear = tariff.base_rate === 0 ? 0 : Math.log(tariff.base_rate);
    for (const { feature, log_coefficient } of tariff.numeric_terms) {
        linear += log_coefficient * numericValue(values.get(feature), feature);
    }
    for (const { feature, levels } of tariff.categorical_terms) {
        const value = values.get(feature);
        const match = value === null
            ? undefined
            : levels.find((row) => typedKey(row.level) === typedKey(value));
        if (!match) {
            throw new QuoteError(`${feature} has no factor for ${JSON.stringify(value)}`);
        }
        linear += Math.log(match.factor);
    }
    const rate = tariff.base_rate === 0 ? 0 : Math.exp(linear);
    const cost = rate * exposure;
    if (!Number.isFinite(rate) || (tariff.base_rate > 0 && rate <= 0) || !Number.isFinite(cost)) {
        throw new QuoteError("rate or period cost is outside the scoring range");
    }
    return { rate, cost };
}

function close(actual, expected, message) {
    assert.ok(
        Math.abs(actual - expected) <= 1e-12 * Math.abs(expected),
        `${message}: got ${actual}, expected ${expected}`,
    );
}

const directory = process.argv[2];
assert.ok(directory, "usage: node verify_tariff.mjs BUNDLE_DIRECTORY");
const tariff = JSON.parse(readFileSync(join(directory, "tariff.json"), "utf8"));
const agreement = JSON.parse(readFileSync(join(directory, "agreement.json"), "utf8"));
assert.equal(tariff.format, "azoic.tariff.1");
assert.equal(agreement.format, tariff.format);
assert.equal(agreement.tariff_id, tariff.tariff_id);
assert.ok(agreement.cases.length > 0);
const predictors = tariff.features.map(({ name }) => name).sort();
for (const { feature, reference, levels } of tariff.categorical_terms) {
    assert.ok(
        reference && levels.some((row) => typedKey(row.level) === typedKey(reference)),
        `${feature} reference must be one of its levels`,
    );
}

for (const quote of agreement.cases) {
    assert.deepEqual(Object.keys(quote.input).sort(), predictors, quote.case);
    assert.ok(Number.isFinite(quote.exposure_years) && quote.exposure_years >= 0, quote.case);
    if (quote.outcome === "reject") {
        assert.throws(() => score(tariff, quote.input, quote.exposure_years), QuoteError, quote.case);
    } else {
        assert.equal(quote.outcome, "rate", quote.case);
        const { rate, cost } = score(tariff, quote.input, quote.exposure_years);
        close(rate, quote.expected_rate, `${quote.case} annual rate`);
        close(cost, quote.expected_period_cost, `${quote.case} period cost`);
    }
}
console.log(`Verified ${agreement.cases.length} cases for ${tariff.tariff_id}`);
