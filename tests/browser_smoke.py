"""Run with Playwright and Chromium. Uses an isolated profile and mocked cloud status."""
import os
import threading
import importlib.util
from pathlib import Path
from playwright.sync_api import sync_playwright

spec = importlib.util.spec_from_file_location("helper", Path(__file__).resolve().parents[1] / "genshin-helper.py")
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)
server = helper.HelperServer(("127.0.0.1", 0), helper.Handler)
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    p=b.new_page()
    p.set_default_timeout(4000)
    errors=[]
    p.on("pageerror",lambda e:errors.append(str(e)))
    p.on("dialog",lambda d:(errors.append(d.message),d.dismiss()))
    p.route("**/baidu/**",lambda r:r.fulfill(json={"hasKey":False}))
    p.goto(f"http://127.0.0.1:{server.server_port}/")
    p.evaluate("""()=>{
      const piece={slot:'花',owner:'温迪',main:'固定生命值',lv:0,sub:[{t:'暴击率',v:3.9},{t:'暴击伤害',v:7.8},{t:'攻击力%',v:5.8}]};
      localStorage.setItem(LS_KEY,JSON.stringify({characters:[{id:'c1',name:'温迪',level:90,role:'副C',weapon:'测试',talents:[8,9,9]}],gachaWishes:{records:[1]}}));
      localStorage.setItem(ALLOC_LS_KEY,JSON.stringify({pool:[piece,{slot:'羽',sub:[]}],chars:['c1']}));
      localStorage.setItem(AF_LS_KEY,JSON.stringify({list:[{id:'a1',slot:'花',main:'固定生命值',owner:'温迪',level:0,subs:piece.sub.map(s=>({stat:AF_KEY_MAP[s.t],value:s.v}))}],recycle:[]}));
    }""")
    p.reload()
    assert p.evaluate("[afData.list.length,allocPool.length,db.gachaWishes===undefined]")==[1,1,True],errors
    p.select_option("#training",label="培养中")
    assert p.locator("#tableArea").get_by_text("温迪",exact=True).count()==1
    p.click("#tabFilter")
    p.locator("#afTableArea").get_by_text("编辑",exact=True).click()
    assert p.input_value("#afMLevel")=="0"
    p.fill(".af-m-val >> nth=0","3.5")
    p.click("#btnAfManualAdd")
    assert p.evaluate("afData.list[0].subs[0].value===3.5 && afData.list[0].level===0"),errors
    p.get_by_text("分配装备",exact=True).click()
    p.click("#btnAllocRun")
    p.wait_for_selector("#allocResult h3")
    assert "3.5" in p.inner_text("#allocResult"),errors
    p.click("#btnAllocClose")
    p.reload()
    assert p.evaluate("afData.list.length===1 && afData.list[0].subs[0].value===3.5")
    p.click("#tabRecords")
    p.click("header summary")
    assert p.is_visible("#btnExport")
    p.route("**/uid/sync**",lambda r:r.fulfill(json={"ok":True,"characters":[{"name":"温迪","level":90,"talents":[8,9,9],"weapon":"测试"}],"pool":[{"slot":"花","owner":"温迪","main":"固定生命值","lv":0,"sub":[{"t":"暴击率","v":3.5},{"t":"暴击伤害","v":7.8},{"t":"攻击力%","v":5.8}]}]}))
    p.click("header summary")
    p.click("#btnMhy")
    p.fill("#syncUid","123456789")
    for _ in range(2):
        p.click("#btnUidSync")
        p.click("#btnConfirmOk")
        p.wait_for_function("document.getElementById('mhyStatus').textContent.includes('展柜已更新')")
        assert p.evaluate("afData.list.length===1"),errors
    p.click("#btnMhyClose")
    p.click("#btnAlloc")
    p.get_by_text("补全入库",exact=True).click()
    p.fill("#afMLevel","0")
    for i,val in enumerate(["3.9","7.8","5.8"]):
        p.locator(".af-m-stat").nth(i).select_option(["暴击率","暴击伤害","攻击力%"][i])
        p.locator(".af-m-val").nth(i).fill(val)
    p.click("#btnAfManualAdd")
    assert p.evaluate("afData.list.length===2 && allocPool.length===0"),errors
    p.click("#btnAllocClose")
    p.click("#tabFilter")
    p.locator("#afTableArea [onclick^=afShowScoreDetail]").first.click()
    assert p.is_visible("#afScoreDialog"),errors
    p.keyboard.press("Escape")
    print("8 x 100 browser worker ms",p.evaluate("""async()=>{
      const start=performance.now();
      const recs=AF.CFG.char_map.slice(0,8).map(c=>({name:c.n,role:'主C'}));
      const pieces=Array.from({length:100},(_,i)=>({slot:SLOTS[i%5],set:'测试'+i%3,sub:[{t:'暴击率',v:3.9+(i%10)},{t:'攻击力%',v:5.8}]}));
      const rows=allocationRows(recs,pieces);
      const worker=new Worker("allocation-search.js");
      await new Promise((resolve,reject)=>{worker.onmessage=resolve;worker.onerror=reject;worker.postMessage({rows,pieces,slots:SLOTS})});
      worker.terminate();return performance.now()-start;
    }"""))
    assert not errors,errors
    b.close()
server.shutdown()
server.server_close()
print("Browser checks passed")
