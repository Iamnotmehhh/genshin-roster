(function (root) {
  "use strict";

  const FORMAT = "genshin-roster-backup";
  const VERSION = 1;

  function records(list) {
    return Array.isArray(list) && list.every(item =>
      item !== null && typeof item === "object" && !Array.isArray(item));
  }

  function isRoster(value) {
    return !!value && records(value.characters);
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
    const { legacy, roster } = parseBackupPayload(value);
    let clean = value;
    if (legacy) {
      clean = roster;
    } else {
      if (roster !== value.data.roster) clean = { ...value, data: { ...value.data, roster } };
    }
    return clean === value ? input : typeof input === "string" ? JSON.stringify(clean) : clean;
  }

  function validateDomains(roster,pool=[],filter) {
    const ids=new Set();
    const idOk=id=>typeof id==="string" && /^[a-zA-Z0-9_-]+$/.test(id);
    const strings=a=>Array.isArray(a) && a.every(x=>typeof x==="string");
    const number=n=>Number.isFinite(n) && n>=0;
    const dict=o=>o && typeof o==="object" && !Array.isArray(o);
    const goalNumber=(n,max,min=1,integer=true)=>n===null || (typeof n==="number" && Number.isFinite(n) && n>=min && n<=max && (!integer||Number.isInteger(n)));
    const validGoal=g=>dict(g) && goalNumber(g.level,90) && goalNumber(g.weaponLevel,90) &&
      goalNumber(g.substats,100,0,false) && Array.isArray(g.talents) && g.talents.length===3 && g.talents.every(n=>goalNumber(n,10));
    for(const c of roster.characters) {
      if(!idOk(c.id) || ids.has(c.id) || typeof c.name!=="string" || !c.name.trim() ||
        (c.talents!=null && (!Array.isArray(c.talents)||c.talents.length!==3||!c.talents.every(number))) ||
        ["level","constellation","weaponLevel","weaponCopy"].some(k=>c[k]!=null&&!number(c[k])) ||
        (c.substats!=null && c.substats!=="ok" && !number(c.substats)) ||
        (c.weapon!=null && typeof c.weapon!=="string") || (c.effAttrs!=null&&!strings(c.effAttrs)) ||
        (c.goal!=null&&!validGoal(c.goal)) || (c.paused!=null&&typeof c.paused!=="boolean") ||
        (c.nextTask!=null&&typeof c.nextTask!=="string"))
        throw Error("角色字段无效或编号重复");
      ids.add(c.id);
    }
    const prefs=roster.preferences;
    if(prefs!=null && (!dict(prefs.weights)||!dict(prefs.roles) ||
      !Object.values(prefs.weights).every(number)||!Object.values(prefs.roles).every(strings)))
      throw Error("属性设置无效");
    if(!records(pool)||pool.some(p=>!["花","羽","沙","杯","头"].includes(p.slot) ||
      !records(p.sub)||p.sub.some(x=>typeof x.t!=="string"||!number(x.v)))) throw Error("圣遗物草稿无效");
    if(!filter) return;
    const seen=new Set();
    function check(a) {
      if(!a || !idOk(a.id) || seen.has(a.id) || !["花","羽","沙","杯","头"].includes(a.slot) ||
        typeof a.main!=="string" || !Number.isInteger(a.level) || a.level<0 || a.level>20 ||
        !records(a.subs) || a.subs.some(x=>typeof x.stat!=="string"||!number(x.value)))
        throw Error("圣遗物字段无效或编号重复");
      seen.add(a.id);
    }
    filter.list.forEach(check);
    for(const r of filter.recycle) {
      if(!idOk(r.id)||!number(r.at)) throw Error("回收站数据无效");
      check(r.art);
    }
  }

  function parseBackupPayload(input) {
    const value = typeof input === "string" ? JSON.parse(input) : input;
    if (isRoster(value) && !Object.prototype.hasOwnProperty.call(value, "format")) {
      if (Array.isArray(value.allocPool) && !records(value.allocPool))
        throw new Error("旧版分配器数据无效");
      validateDomains(value,value.allocPool);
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
    if (!data.allocator || !records(data.allocator.pool) ||
        !Array.isArray(data.allocator.charIds)) {
      throw new Error("备份中的分配器数据无效");
    }
    if (!data.artifactFilter || !records(data.artifactFilter.list) ||
        !records(data.artifactFilter.recycle)) {
      throw new Error("备份中的圣遗物筛选数据无效");
    }

    validateDomains(data.roster,data.allocator.pool,data.artifactFilter);
    return {
      legacy: false,
      roster: stripRetiredRosterFields(data.roster),
      allocator: data.allocator,
      artifactFilter: data.artifactFilter
    };
  }

  function createBackupEnvelope(roster, allocator, artifactFilter) {
    if (!isRoster(roster)) throw new Error("角色数据无效");
    if (!allocator || !records(allocator.pool) ||
        !Array.isArray(allocator.charIds)) {
      throw new Error("分配器数据无效");
    }
    if (!artifactFilter || !records(artifactFilter.list) ||
        !records(artifactFilter.recycle)) {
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

