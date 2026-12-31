(function (root) {
  "use strict";

  function decideCloudSync(state) {
    if (state.cloudExists === false) return "push";
    if (state.cloudExists !== true) throw new Error("云端是否存在备份尚未确认");

    const cloudMtime = Number(state.cloudMtimeSeconds);
    const lastMtime = Number(state.lastSyncedMtimeSeconds || 0);
    const localChangeMs = Number(state.localChangeMs || 0);
    if (!Number.isFinite(cloudMtime) || cloudMtime <= 0 ||
        !Number.isFinite(lastMtime) || lastMtime < 0 ||
        !Number.isFinite(localChangeMs) || localChangeMs < 0) {
      throw new Error("云同步时间数据无效");
    }

    const cloudChanged = cloudMtime > lastMtime;
    const localChanged = localChangeMs > lastMtime * 1000;
    if (cloudChanged && localChanged) return "conflict";
    if (cloudChanged) return "pull";
    if (localChanged) return "push";
    return "none";
  }

  const api = Object.freeze({ decideCloudSync });
  root.GenshinSyncPolicy = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
