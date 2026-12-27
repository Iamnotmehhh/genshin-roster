const test=require("node:test"),assert=require("node:assert/strict"),vm=require("node:vm");
const html=require("fs").readFileSync(require("path").join(__dirname,"../index.html"),"utf8");
const ctx=vm.createContext({});
vm.runInContext(html.slice(html.indexOf("const ROLE_TARGETS ="),html.indexOf("/* ---------- 圣遗物词条计算器",html.indexOf("const ROLE_TARGETS =")))+
 html.slice(html.indexOf("function targetFor"),html.indexOf("function render() {",html.indexOf("function targetFor"))),ctx);
const rec={role:"辅助",level:80,weapon:"测试",weaponLevel:80,talents:[1,1,9]};
test("role and custom thresholds share the exact check; tasks and pause take precedence",()=>{
 assert.equal(ctx.trainingState(rec),"已完成");
 assert.equal(ctx.trainingState({...rec,nextTask:"补充能"}),"养成中");
 assert.equal(ctx.trainingState({...rec,paused:true,nextTask:"补充能"}),"暂不培养");
 const goal={level:90,weaponLevel:null,substats:25,talents:[null,null,null]};
 assert.equal(ctx.trainingState({...rec,level:90,goal,substats:24.99}),"养成中");
 assert.equal(ctx.trainingState({...rec,level:90,goal,substats:"ok"}),"已完成");
 assert.equal(ctx.trainingState({...rec,role:""}),"未设目标");
 assert.equal(ctx.trainingState({...rec,weapon:"待定"}),"养成中");
 assert.equal(ctx.trainingState({...rec,goal:{level:null,weaponLevel:null,substats:null,talents:[null,null,null]}}),"未设目标");
});
test("dates and compact talents are validated",()=>{
 assert.equal(ctx.validAcquired("2024-02-29"),"240229");
 assert.equal(ctx.validAcquired("250229"),null);
 assert.equal(ctx.validAcquired("261332"),null);
 for(const [v,a] of [["199",[1,9,9]],["1/9/10",[1,9,10]],["1 9 10",[1,9,10]]])
  assert.deepEqual(Array.from(ctx.parseTalentQuick(v)),a);
 for(const v of ["1/9/11","1/2","abc","1.5/2/3"])assert.equal(ctx.parseTalentQuick(v),null);
});
test("inventory calculation requires five distinct complete pieces and respects effective attributes",()=>{
 const pieces=["花","羽","沙","杯","头"].map(slot=>({slot,owner:"甲",main:"测试",lv:20,sub:[{t:"暴击率",v:3.9},{t:"攻击力%",v:5.8}]}));
 ctx.SLOTS=pieces.map(p=>p.slot);ctx.inventory=()=>pieces;ctx.effectiveAttrsFor=()=>["暴击率"];
 ctx.SUBSTAT_MAX={"暴击率":3.9,"攻击力%":5.8};
 assert.equal(ctx.inventorySubstats({name:"甲"}),5);
 pieces[4].slot="花";assert.equal(ctx.inventorySubstats({name:"甲"}),null);
});
test("new character target data round trips and malformed values are rejected",()=>{
 const B=require("../backup-format"),goal={level:90,weaponLevel:null,substats:25,talents:[null,9,9]};
 const c={id:"c",name:"测试",goal,paused:true,nextTask:"升天赋"};
 assert.deepEqual(B.parseBackupPayload({characters:[c]}).roster.characters[0],c);
 for(const x of [{goal:{level:90}},{goal:{...goal,substats:-1}},{paused:"false"},{nextTask:42}])
  assert.throws(()=>B.parseBackupPayload({characters:[{...c,...x}]}));
});
