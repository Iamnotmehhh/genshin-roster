(function (root) {
  "use strict";

  const FORMAT = "genshin-roster-backup";
  const VERSION = 1;

  function isRoster(value) {
    return !!value && Array.isArray(value.characters);
  }

  // 兼容旧数据，但不再加载或保存已退役的抽卡字段。
  function stripRetiredRosterFields(roster) {
    if (!roster || !Object.prototype.hasOwnProperty.call(roster, "gachaWishes")) return roster;
    const clean = { ...roster };
    delete clean.gachaWishes;
    return clean;
  }

  function sanitizeBackupPayload(input) {
    const value = typeof input === "string" ? JSON.parse(input) : input;
    parseBackupPayload(value);
    let clean = value;
    if (isRoster(value)) {
      clean = stripRetiredRosterFields(value);
    } else {
      const roster = stripRetiredRosterFields(value.data.roster);
      if (roster !== value.data.roster) clean = { ...value, data: { ...value.data, roster } };
    }
    return clean === value ? input : typeof input === "string" ? JSON.stringify(clean) : clean;
  }

  function parseBackupPayload(input) {
    const value = typeof input === "string" ? JSON.parse(input) : input;
    if (isRoster(value)) {
      return {
        legacy: true,
        roster: stripRetiredRosterFields(value),
        allocator: Array.isArray(value.allocPool)
          ? {
              pool: value.allocPool,
              charIds: Array.isArray(value.allocCharIds) ? value.allocCharIds : null
            }
          : null,
        artifactFilter: null
      };
    }

    if (!value || value.format !== FORMAT) {
      throw new Error("备份文件格式不受支持");
    }
    if (value.version !== VERSION) {
      throw new Error("备份版本不受支持：" + value.version);
    }

    const data = value.data;
    if (!data || !isRoster(data.roster)) {
      throw new Error("备份中的角色数据无效");
    }
    if (!data.allocator || !Array.isArray(data.allocator.pool) ||
        !Array.isArray(data.allocator.charIds)) {
      throw new Error("备份中的分配器数据无效");
    }
    if (!data.artifactFilter || !Array.isArray(data.artifactFilter.list) ||
        !Array.isArray(data.artifactFilter.recycle)) {
      throw new Error("备份中的圣遗物筛选数据无效");
    }

    return {
      legacy: false,
      roster: stripRetiredRosterFields(data.roster),
      allocator: data.allocator,
      artifactFilter: data.artifactFilter
    };
  }

  function createBackupEnvelope(roster, allocator, artifactFilter) {
    if (!isRoster(roster)) throw new Error("角色数据无效");
    if (!allocator || !Array.isArray(allocator.pool) ||
        !Array.isArray(allocator.charIds)) {
      throw new Error("分配器数据无效");
    }
    if (!artifactFilter || !Array.isArray(artifactFilter.list) ||
        !Array.isArray(artifactFilter.recycle)) {
      throw new Error("圣遗物筛选数据无效");
    }
    return {
      format: FORMAT,
      version: VERSION,
      data: { roster: stripRetiredRosterFields(roster), allocator, artifactFilter }
    };
  }

  const api = Object.freeze({ createBackupEnvelope, parseBackupPayload, stripRetiredRosterFields, sanitizeBackupPayload });
  root.GenshinBackup = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);

