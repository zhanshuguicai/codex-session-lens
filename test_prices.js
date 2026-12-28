const assert = require("node:assert/strict");
const p = require("./prices.js");
const value = (b, n) => assert(Math.abs(p.cost(b) - n) < 1e-9);
value(["gpt-6.3-astra", 272000, 72000, 2000, 0, 0], 1.7088);
value(["gpt-6.3-astra", 272001, 72000, 2000, 0, 0], 3.377616);
value(["claude-opus-5-5", 12000, 8000, 500, 1000, 1000], 0.0326);
assert.equal(p.cost(["custom-v", 100, 90, 50, 0, 0]), null);
assert.equal(p.cost(["gpt-6.3-astra", 5, 6, 1, 0, 0]), null);
assert.deepEqual(
  p.total([
    ["gpt-6.3-astra", 1000, 0, 0, 0, 0],
    ["unknown", 5, 4, 0, 0, 0],
  ]),
  { n: 1, unknown: 1, usd: 0.008 },
);
global.localStorage = {
  getItem: () => JSON.stringify({ "custom-v": [[2, 1, 4, 3, 6]] }),
};
p.reload();
value(["custom-v", 1000000, 0, 0, 0, 0], 2);
console.log("Pricing checks passed");
