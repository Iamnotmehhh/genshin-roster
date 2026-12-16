const assert = require("node:assert/strict");
const test = require("node:test");
const {
  createBackupEnvelope,
  parseBackupPayload
} = require("../backup-format.js");

const roster = { characters: [{ id: "c1", name: "旅行者" }], gachaWishes: { records: [] } };
const allocator = { pool: [{ slot: "花", owner: null, sub: [] }], charIds: ["c1"] };
const artifactFilter = { list: [{ id: "a1" }], recycle: [{ id: "r1" }] };

test("round-trips each persisted app data domain", () => {
  const envelope = createBackupEnvelope(roster, allocator, artifactFilter);
  const parsed = parseBackupPayload(JSON.stringify(envelope));

  assert.equal(parsed.legacy, false);
  assert.deepEqual(parsed.roster, roster);
  assert.deepEqual(parsed.allocator, allocator);
  assert.deepEqual(parsed.artifactFilter, artifactFilter);
});

test("accepts legacy roster-only backups without inventing missing domains", () => {
  const parsed = parseBackupPayload(JSON.stringify(roster));

  assert.equal(parsed.legacy, true);
  assert.deepEqual(parsed.roster, roster);
  assert.equal(parsed.allocator, null);
  assert.equal(parsed.artifactFilter, null);
});

test("retains legacy allocator pool while leaving unavailable character ids unset", () => {
  const parsed = parseBackupPayload({ ...roster, allocPool: allocator.pool });

  assert.equal(parsed.legacy, true);
  assert.deepEqual(parsed.allocator, { pool: allocator.pool, charIds: null });
});

test("rejects unsupported versions and incomplete current-format data", () => {
  assert.throws(() => parseBackupPayload({
    format: "genshin-roster-backup", version: 2, data: {}
  }), /版本不受支持/);
  assert.throws(() => parseBackupPayload({
    format: "genshin-roster-backup",
    version: 1,
    data: { roster, allocator, artifactFilter: { list: [] } }
  }), /圣遗物筛选数据无效/);
});
