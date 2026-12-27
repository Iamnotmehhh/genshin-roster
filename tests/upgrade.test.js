const test=require('node:test'),assert=require('node:assert/strict');
const A=require('../artifact-judge'),{maxAssignment}=require('../allocation-search');
const html=require('fs').readFileSync(require('path').join(__dirname,'../index.html'),'utf8');
test('no wish history page, import, export or backend',()=>{
  const py=require('fs').readFileSync(require('path').join(__dirname,'../genshin-helper.py'),'utf8');
  assert.doesNotMatch(html+py,/tabGacha|pageGacha|btnGacha|gachaRender|gacha_parse|webCaches|\/gacha\//);
});
test('exact assignment handles greedy trap and empty slots',()=>{
 const s=[[10,9],[100,0],[0,0],[0,0]].map(row=>row.concat(Array(19).fill(0)));
 const ids=maxAssignment(s);
 assert.equal(ids.reduce((v,j,i)=>v+s[i][j],0),109);
 assert.deepEqual(maxAssignment([[],[]]),[-1,-1]);
 assert.deepEqual(maxAssignment([[1],[2]]),[-1,0]);
});
test('role overrides agree with breakdown',()=>{
 const a={slot:'杯',main:'攻击力%',level:20,subs:['暴击','暴伤','充能','精通'].map(stat=>({stat,value:A.CFG.roll_base.max[stat]*2}))};
 for(const c of A.CFG.char_map) {
   const opts={char:c.n};
   assert.equal(A.judge(a,opts).score,A.scoreDetail(a,opts).score,c.n);
 }
});
test('eligible functional archetype wins over an ineligible raw maximum',()=>{
 const a={slot:'生之花',main:'固定生命值',level:20,subs:[{stat:'大生',value:11.6},{stat:'精通',value:69},{stat:'小防',value:46},{stat:'暴击',value:7.8}]};
 assert.equal(A.judge(a).state,'★保留');
 assert.equal(A.scoreDetail(a).tid,'T5');
});
test('embedded scripts parse',()=>{
 for(const b of html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)) new (require('node:vm').Script)(b[1]);
});
test('startup removes retired local data and sanitizes previous and conflict snapshots',()=>{
  const vm=require('node:vm');
  const GenshinBackup=require('../backup-format');
  const roster={characters:[{id:'c',name:'旅行者'}],gachaWishes:{records:[{id:'old'}]}};
  const old=JSON.stringify(roster);
  const stored=new Map([['roster',old],['genshin-roster-hide-gacha-three','1'],
    ['genshin-roster-backups',JSON.stringify([{data:old,count:1,at:42,label:'old'}])]]);
  const ctx={GenshinBackup, LS_KEY:'roster', db:null,
    localStorage:{getItem:k=>stored.get(k)??null,setItem:(k,v)=>stored.set(k,v),removeItem:k=>stored.delete(k)},
    reportStorageFailure:(msg,e)=>{throw e;},createBackupData:()=>JSON.parse(stored.get('roster'))};
  vm.runInNewContext(html.slice(html.indexOf('function loadLocal()'),html.indexOf('function createBackupData()'))+
    html.slice(html.indexOf('const BK_KEY = '),html.indexOf('function renderBackupList()'))+
    'loadLocal(); snapshotBackup(); snapshotConflictBackup('+JSON.stringify(old)+',"conflict");',ctx);
  assert.deepEqual(JSON.parse(stored.get('roster')),{characters:roster.characters});
  assert.equal(stored.has('genshin-roster-hide-gacha-three'),false);
  const snapshots=JSON.parse(stored.get('genshin-roster-backups'));
  assert.equal(snapshots.length,2);
  assert.equal(snapshots[0].at,42);
  for(const snap of snapshots) assert.deepEqual(JSON.parse(snap.data),{characters:roster.characters});
});
