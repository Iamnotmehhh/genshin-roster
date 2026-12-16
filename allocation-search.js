(function (root) {
  "use strict";

  function estimateSearchStates(characterCount, pieceCount, limit) {
    if (!Number.isInteger(characterCount) || characterCount < 0 ||
        !Number.isInteger(pieceCount) || pieceCount < 0 ||
        !Number.isFinite(limit) || limit < 0) {
      throw new Error("非法的分配搜索规模");
    }

    let ways = [1];
    let states = 1;
    for (let assigned = 1; assigned <= characterCount; assigned++) {
      const maxUsed = Math.min(assigned, pieceCount);
      const next = new Array(maxUsed + 1).fill(0);
      for (let used = 0; used <= maxUsed; used++) {
        next[used] = ways[used] || 0;
        if (used > 0) {
          next[used] += (ways[used - 1] || 0) * (pieceCount - used + 1);
        }
        states += next[used];
        if (states > limit) return states;
      }
      ways = next;
    }
    return states;
  }

  const api = Object.freeze({ estimateSearchStates });
  root.GenshinAllocation = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
