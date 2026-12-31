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
  // 初始解按部位精确匹配。套装收益跨部位，之后通过替换和互换改进。
  function shortfall(row,pieces,ids) {
    if(!row.erGoal) return 0;
    const er=ids.reduce((sum,j)=>sum+(pieces[j]?.sub?.find(e=>e.t==="元素充能")?.v || 0),0);
    return Math.max(0,row.erGoal-er)/6.5;
  }
  function optimize({slots,pieces,rows}) {
    const n=rows.length;
    const bySlot=slots.map(slot=>pieces.map((p,i)=>p.slot===slot?i:-1).filter(i=>i>=0));
    const initial=rows.map(()=>({}));
    const valid=(i,j)=>j<0 || rows[i].scores[j]>=0;
    for(const [k,slot] of slots.entries()){
      const ids=bySlot[k];
      const scores=rows.map(r=>ids.map(j=>r.scores[j]*(r.priority?2:1)+(pieces[j].owner===r.name?0.000001:0)).concat(Array(n).fill(0)));
      maxAssignment(scores).forEach((j,i)=>initial[i][slot]=ids[j]??-1);
    }
    function value(i,a){
      const row=rows[i], sets=new Map();
      let total=0;
      for(const slot of slots){
        const j=a[slot];
        if(j<0) continue;
        total+=row.scores[j];
        const set=pieces[j].set;
        if(set) sets.set(set,(sets.get(set)||0)+1);
      }
      for(const [set,count] of sets) {
        if(count>=2) total+=row.bonuses[set]?.[count>=4?1:0] || 0;
      }
      return Math.round((total-shortfall(row,pieces,Object.values(a)))*100)/100;
    }
    const rank=(totals,balanced)=>balanced?[...totals].sort((a,b)=>a-b):[totals.reduce((a,b,i)=>a+b*(rows[i].priority?2:1),0)];
    function improve(balanced){
      const assign=initial.map(a=>({...a}));
      const totals=assign.map((a,i)=>value(i,a));
      let current=rank(totals,balanced);
      for(let step=0;step<200;step++){
        let changed=false;
        outer: for(const [k,slot] of slots.entries()){
          const owners=new Map();
          assign.forEach((a,i)=>{if(a[slot]>=0) owners.set(a[slot],i);});
          for(let i=0;i<n;i++) for(const j of bySlot[k]){
            const prev=assign[i][slot], other=owners.get(j);
            if(prev===j || !valid(i,j) || (other!=null && !valid(other,prev))) continue;
            const before=totals[i], otherBefore=totals[other];
            assign[i][slot]=j;
            totals[i]=value(i,assign[i]);
            if(other!=null){
              assign[other][slot]=prev;
              totals[other]=value(other,assign[other]);
            }
            const next=rank(totals,balanced);
            const d=next.findIndex((v,t)=>Math.abs(v-current[t])>1e-7);
            if(d>=0 && next[d]>current[d]) {
              current=next; changed=true; break outer;
            }
            assign[i][slot]=prev; totals[i]=before;
            if(other!=null){assign[other][slot]=j;totals[other]=otherBefore;}
          }
        }
        if(!changed) break;
      }
      return {assign,totals};
    }
    return {balanced:improve(true),sum:improve(false)};
  }
  if(typeof WorkerGlobalScope!=="undefined" && root instanceof WorkerGlobalScope)
    root.onmessage=e=>root.postMessage(optimize(e.data));
  const api = Object.freeze({ estimateSearchStates, maxAssignment, optimize, shortfall });
  root.GenshinAllocation = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof globalThis !== "undefined" ? globalThis : this);

