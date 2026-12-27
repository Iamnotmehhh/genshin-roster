const test=require('node:test'),assert=require('node:assert/strict');
const A=require('../artifact-judge'),{maxAssignment}=require('../allocation-search');
const html=require('fs').readFileSync(require('path').join(__dirname,'../index.html'),'utf8');
test('no game wish reader or buttons',()=>{
  const py=require('fs').readFileSync(require('path').join(__dirname,'../genshin-helper.py'),'utf8');
  assert.doesNotMatch(html+py,/btnGachaSync|gacha_find_url|webCaches|\/gacha\/(sync|progress|config|path)/);
  assert.match(py,/\/gacha\/import/);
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
