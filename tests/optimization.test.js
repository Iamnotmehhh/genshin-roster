const test=require('node:test'),assert=require('node:assert/strict');
const A=require('../artifact-judge'),B=require('../backup-format'),{optimize}=require('../allocation-search');
const art={slot:'沙',main:'生命值%',level:20,subs:[{stat:'暴击',value:7.8},{stat:'暴伤',value:7.8},{stat:'大攻',value:5.8},{stat:'充能',value:26}]};
test('recommendations compare all character overrides',()=>{
 const best=A.bestFit(art).solo;
 assert.ok(Math.abs(best.score-7.8)<1e-6);
 assert.equal(best.chars[0],'坎蒂丝');
 assert.ok(Math.abs(A.scoreDetail(art,{char:best.chars[0]}).score-best.score)<1e-6);
});
test('invalid flower and circlet mains rejected',()=>{
 assert.throws(()=>A.validateArt({...art,slot:'生之花'}),/不匹配/);
 assert.throws(()=>A.validateArt({...art,slot:'头',main:'元素充能效率'}),/不匹配/);
});
test('nested backup validation rejects invalid fields',()=>{
 for (const c of [{talents:'123'},{level:-1},{weapon:42},{effAttrs:[1]}])
   assert.throws(()=>B.parseBackupPayload({characters:[{id:'c',name:'测试',...c}]}));
 assert.throws(()=>B.parseBackupPayload({characters:[],preferences:{roles:[],weights:null}}));
});
test('equipped pairs earn bonus once, incompatible items stay unassigned',()=>{
 const input={slots:['花','羽','沙'],pieces:[{slot:'花',set:'A'},{slot:'羽',set:'A'},{slot:'羽',set:'B'},{slot:'沙'}],
 rows:[{name:'甲',scores:[1,1,1.2,-1],bonuses:{A:[0.5,1]}}]};
 for(const plan of Object.values(optimize(input))){
  assert.deepEqual(plan.assign[0],{花:0,羽:1,沙:-1});
  assert.equal(plan.totals[0],2.5);
 }
});
test('two plus two and four piece bonuses do not stack incorrectly',()=>{
 for(const [sets,expected] of [['AABB',4.6],['AAAA',5]]){
  const slots=['花','羽','沙','杯'];
  const result=optimize({slots,pieces:slots.map((slot,i)=>({slot,set:sets[i]})),
   rows:[{name:'甲',scores:[1,1,1,1],bonuses:{A:[0.3,1],B:[0.3,1]}}]});
  assert.equal(result.sum.totals[0],expected);
 }
});
test('no double assignment or forbidden placement in 8 x 100 simulation',()=>{
 const slots=['花','羽','沙','杯','头'];
 const pieces=Array.from({length:100},(_,i)=>({slot:slots[i%5],set:'S'+i%3}));
 const rows=Array.from({length:8},(_,i)=>({name:String(i),scores:pieces.map((p,j)=>(j*17+i*19)%23-1),bonuses:{S1:[.3,1]}}));
 const result=optimize({slots,pieces,rows});
 for(const {assign} of Object.values(result)){
   const used=new Set();
   assign.forEach((a,i)=>slots.forEach(slot=>{
     const j=a[slot]; if(j<0)return;
     assert.equal(pieces[j].slot,slot);
     assert.ok(rows[i].scores[j]>=0 && !used.has(j));used.add(j);
   }));
 }
});
test('priority and soft recharge target change assignment without double counting',()=>{
 const pieces=[{slot:'花',sub:[]},{slot:'花',sub:[{t:'元素充能',v:13}]}];
 const rows=[{name:'甲',scores:[3,2],bonuses:{},priority:true},{name:'乙',scores:[3.5,2],bonuses:{}}];
 assert.equal(optimize({slots:['花'],pieces,rows}).sum.assign[0].花,0);
 rows[0].erGoal=13;
 assert.equal(optimize({slots:['花'],pieces,rows}).sum.assign[0].花,1);
});
