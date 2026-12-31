const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const html = require("node:fs").readFileSync(require("node:path").join(__dirname,"../index.html"),"utf8");
function section(start,end) {
  const a=html.indexOf(start), b=html.indexOf(end,a);
  assert.ok(a>=0 && b>a);
  return html.slice(a,b);
}
const files=section("let fileWrites =", "function setStatus");
test("a failed file write aborts and never overlaps the next write",async()=>{
  const events=[];
  let count=0;
  const ctx={createBackupData:()=>({characters:[]}),fileHandle:{
    async createWritable(){
      const n=++count;
      events.push("open"+n);
      return {async write(){if(n===1)throw Error("full");},
        async abort(){events.push("abort");},async close(){events.push("close");}};
    }
  }};
  vm.runInNewContext(files,ctx);
  const first=ctx.writeFile(), second=ctx.writeFile();
  await assert.rejects(first,/full/);
  await second;
  assert.deepEqual(events,["open1","abort","open2","close"]);
});
test("allocator and filter edits share one write, restore suppresses intermediate writes",async()=>{
  let count=0;
  const ctx={queueMicrotask,localStorage:{setItem(){}},markLocalDataChanged(){},
    ALLOC_LS_KEY:"a",AF_LS_KEY:"f",allocPool:[],allocCharIds:[],afData:{},
    suppressLocalChangeMark:false,createBackupData:()=>({}),fileHandle:{
      async createWritable(){count++;return {async write(){},async close(){}};}
    }};
  vm.runInNewContext(files+section("function saveAlloc()", "function loadAlloc()")+
    section("function afSave()", "function afLoad()"),ctx);
  ctx.saveAlloc();ctx.afSave();
  await new Promise(setImmediate);
  assert.equal(count,1);
  ctx.suppressLocalChangeMark=true;ctx.afSave();ctx.saveAlloc();
  await new Promise(setImmediate);
  assert.equal(count,1);
});
const uid="123456789";
function cloud(change){
  const ctx={activeAccountUid:()=>uid,db:{accountUid:uid},editRevision:1,
    GenshinBackup:require("../backup-format"),createBackupData:()=>({characters:[]}),
    baiduRec:()=>({}),baiduSaveRec:r=>ctx.saved=r,baiduStatusCheck:async()=>{},
    fetch:async()=>({json:async()=>{
      change(ctx);
      return {ok:true,mtime:100,content:JSON.stringify({characters:[],accountUid:uid})};
    }})};
  vm.runInNewContext(section("function checkSyncAccount","function baiduApplyImport"),ctx);
  return ctx;
}
test("download rejects concurrent edits, account switches and changed cloud versions",async()=>{
  await assert.rejects(cloud(c=>c.editRevision++).baiduPullContent(uid,100),/数据发生变化/);
  await assert.rejects(cloud(c=>c.activeAccountUid=()=>"999999999").baiduPullContent(uid,100),/账号/);
  await assert.rejects(cloud(()=>{}).baiduPullContent(uid,99),/数据发生变化/);
  assert.equal((await cloud(()=>{}).baiduPullContent(uid,100)).mtime,100);
});
test("upload only clears the marker for the same unchanged account",async()=>{
  const edited=cloud(c=>c.editRevision++);
  await assert.rejects(edited.baiduPushContent(uid),/仍待同步/);
  assert.ok(edited.saved.local_change_ms>100000);
  const switched=cloud(c=>c.activeAccountUid=()=>"999999999");
  await assert.rejects(switched.baiduPushContent(uid),/账号/);
  assert.equal(switched.saved,undefined);
  const stable=cloud(()=>{});
  await stable.baiduPushContent(uid);
  assert.equal(stable.saved.local_change_ms,0);
});
test("pending or denied permission does not activate a previously connected file",async()=>{
  const status={},handle={requestPermission:async()=>"denied"};
  const ctx={window:{showSaveFilePicker:true},fileHandle:null,setStatus(){},
    document:{getElementById:()=>status},idb:async()=>({transaction:()=>({objectStore:()=>({
      get(){const rq={result:handle};queueMicrotask(()=>rq.onsuccess());return rq;}
    })})})};
  vm.runInNewContext(section("async function restoreHandle()", "function exportBackup()"),ctx);
  await ctx.restoreHandle();
  assert.equal(ctx.fileHandle,null);
  await status.onclick();
  assert.equal(ctx.fileHandle,null);
});
test("page scripts share the actual allocator and filter state when saving", async()=>{
  const writes=[];
  const ctx=vm.createContext({console,queueMicrotask,addEventListener(){},setInterval(){},setTimeout(){},location:{protocol:"file:"},document:{addEventListener(){},getElementById(){return null;}},
    localStorage:{getItem(){return null;},setItem(){}},writes});
  ctx.window=ctx;
  for(const m of html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)){
    const src=m[1].match(/src="([\w.-]+)"/);
    vm.runInContext(src?require("node:fs").readFileSync(require("node:path").join(__dirname,"..",src[1]),"utf8"):m[2],ctx);
  }
  await vm.runInContext(`(async()=>{
    fileHandle={createWritable:async()=>({write:async x=>writes.push(JSON.parse(x)),close:async()=>{}})};
    allocPool.push({slot:"花",sub:[]});
    afData.list.push({id:"a1"});
    saveAlloc();afSave();
    await Promise.resolve();await fileWrites;
  })()`,ctx);
  assert.equal(writes.length,1);
  assert.equal(writes[0].data.allocator.pool[0].slot,"花");
  assert.equal(writes[0].data.artifactFilter.list[0].id,"a1");
});
