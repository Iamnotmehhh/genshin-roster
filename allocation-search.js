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

  // Rectangular Hungarian assignment. Dummy columns allow empty slots.
  function maxAssignment(scores) {
    const n = scores.length, m = scores[0]?.length || 0, size = Math.max(n,m);
    const zeros = () => Array(size+1).fill(0);
    const u=zeros(), v=zeros(), owner=zeros(), prev=zeros();
    for(let i=1;i<=n;i++){
      owner[0]=i;
      const used=zeros(), cost=zeros().fill(Infinity);
      let j=0;
      do {
        used[j]=1;
        const row=owner[j];
        let delta=Infinity, next=0;
        for(let k=1;k<=size;k++) if(!used[k]){
          const score=k>m ? 0 : scores[row-1][k-1];
          if(!Number.isFinite(score)) throw Error("无效的分配评分");
          const value=-score-u[row]-v[k];
          if(value<cost[k]) {cost[k]=value;prev[k]=j;}
          if(cost[k]<delta){delta=cost[k];next=k;}
        }
        for(let k=0;k<=size;k++){
          if(used[k]){u[owner[k]]+=delta;v[k]-=delta;}
          else cost[k]-=delta;
        }
        j=next;
      }while(owner[j]);
      do {const k=prev[j];owner[j]=owner[k];j=k;}while(j);
    }
    const result=Array(n).fill(-1);
    for(let j=1;j<=m;j++) if(owner[j]) result[owner[j]-1]=j-1;
    return result;
  }
  const api = Object.freeze({ estimateSearchStates, maxAssignment });
  root.GenshinAllocation = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);

