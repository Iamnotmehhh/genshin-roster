const assert = require("node:assert/strict");
const test = require("node:test");
const { estimateSearchStates } = require("../allocation-search.js");

test("counts all partial one-to-one assignments, including unassigned characters", () => {
  assert.equal(estimateSearchStates(2, 2, 1000), 11);
  assert.equal(estimateSearchStates(3, 1, 1000), 10);
  assert.equal(estimateSearchStates(4, 0, 1000), 5);
});

test("stops counting when characters outnumber pieces and the budget is exceeded", () => {
  assert.ok(estimateSearchStates(20, 18, 150000) > 150000);
});

test("rejects invalid search dimensions", () => {
  assert.throws(() => estimateSearchStates(-1, 2, 100), /非法/);
  assert.throws(() => estimateSearchStates(2, 2, -1), /非法/);
});
