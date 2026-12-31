const assert = require("node:assert/strict");
const test = require("node:test");
const { decideCloudSync } = require("../sync-policy.js");

test("uploads when the cloud backup is confirmed absent", () => {
  assert.equal(decideCloudSync({ cloudExists: false }), "push");
});

test("pulls when only the cloud has changed since the sync baseline", () => {
  assert.equal(decideCloudSync({
    cloudExists: true,
    cloudMtimeSeconds: 1_800_000_010,
    lastSyncedMtimeSeconds: 1_800_000_000,
    localChangeMs: 1_799_999_000_000
  }), "pull");
});

test("pushes when only the local data has changed since the baseline", () => {
  assert.equal(decideCloudSync({
    cloudExists: true,
    cloudMtimeSeconds: 1_800_000_000,
    lastSyncedMtimeSeconds: 1_800_000_000,
    localChangeMs: 1_800_000_001_000
  }), "push");
});

test("reports a conflict when both sides changed", () => {
  assert.equal(decideCloudSync({
    cloudExists: true,
    cloudMtimeSeconds: 1_800_000_010,
    lastSyncedMtimeSeconds: 1_800_000_000,
    localChangeMs: 1_800_000_001_000
  }), "conflict");
});

test("does nothing when neither side changed", () => {
  assert.equal(decideCloudSync({
    cloudExists: true,
    cloudMtimeSeconds: 1_800_000_000,
    lastSyncedMtimeSeconds: 1_800_000_000,
    localChangeMs: 1_799_999_999_000
  }), "none");
});

test("does not make a decision from missing or invalid cloud state", () => {
  assert.throws(() => decideCloudSync({ cloudExists: null }), /尚未确认/);
  assert.throws(() => decideCloudSync({
    cloudExists: true,
    cloudMtimeSeconds: 0,
    lastSyncedMtimeSeconds: 0,
    localChangeMs: 0
  }), /时间数据无效/);
});
