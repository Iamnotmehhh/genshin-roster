const assert = require("node:assert/strict");
const test = require("node:test");
const {
  createBackupEnvelope,
  parseBackupPayload,
  sanitizeBackupPayload,
  stripRetiredRosterFields
} = require("../backup-format.js");

const roster = { characters: [{ id: "c1", name: "旅行者" }] };
const allocator = { pool: [{ slot: "花", owner: null, sub: [] }], charIds: ["c1"] };
const art={id:"a1",slot:"花",main:"固定生命值",level:0,subs:[{stat:"暴击",value:3.9}]};
const artifactFilter = { list: [art], recycle: [{ id: "r1",at:42,art:{...art,id:"a2"} }] };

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


test("retired wish history is stripped from all backup paths without mutating originals", () => {
  const oldRoster = { ...roster, gachaWishes: { records: [{id: "wish1"}] } };
  const oldEnvelope = { format: "genshin-roster-backup", version: 1,
    data: { roster: oldRoster, allocator, artifactFilter } };
  assert.deepEqual(stripRetiredRosterFields(oldRoster), roster);
  assert.deepEqual(parseBackupPayload(oldRoster).roster, roster);
  assert.deepEqual(parseBackupPayload(oldEnvelope).roster, roster);
  assert.deepEqual(createBackupEnvelope(oldRoster, allocator, artifactFilter),
    createBackupEnvelope(roster, allocator, artifactFilter));
  assert.deepEqual(JSON.parse(sanitizeBackupPayload(JSON.stringify(oldEnvelope))),
    createBackupEnvelope(roster, allocator, artifactFilter));
  assert.deepEqual(JSON.parse(sanitizeBackupPayload(JSON.stringify(oldRoster))), roster);
  assert.equal(oldRoster.gachaWishes.records.length, 1);
  const clean = JSON.stringify(createBackupEnvelope(roster, allocator, artifactFilter), null, 2);
  assert.equal(sanitizeBackupPayload(clean), clean);
});
test("rejects malformed rows and unsupported envelopes before applying data", () => {
  for (const bad of [null, 12, [], "invalid"]) {
    assert.throws(() => parseBackupPayload({characters:[bad]}));
    assert.throws(() => parseBackupPayload({...roster,allocPool:[bad]}));
    const value=createBackupEnvelope(roster,allocator,artifactFilter);
    value.data.artifactFilter={list:[bad],recycle:[]};
    assert.throws(() => parseBackupPayload(value));
  }
  assert.throws(() => parseBackupPayload({...roster,format:"genshin-roster-backup",version:9}));
});
