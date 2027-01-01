"""Same data, two stylesheets: every page screenshot must be identical. usage: pw_pixel.py port"""
import sys,shutil,json,hashlib; from pathlib import Path
from playwright.sync_api import sync_playwright
import lib; from lib import *
port=int(sys.argv[1]); H=Path(__file__).parent; D=f"/tmp/px{port}"; shutil.copytree("/home/user/qa/data/uibase",D)
S=Srv(D,port,"2027-01-01",env={"QUIET":"1"}); full=(H/"tabler.full.css").read_text(); sub=(H/"tabler.sub.css").read_text(); bad=[]; n=0; dif=[]
with sync_playwright() as p:
    b=p.chromium.launch()
    for vp in((1440,900),(820,1100),(390,844)):
        for th in("light","dark"):
            c=b.new_context(viewport={"width":vp[0],"height":vp[1]},locale="tr-TR",color_scheme=th,reduced_motion="reduce"); g=c.new_page(); css={"v":full}
            g.route("**/vendor/tabler.min.css",lambda r:r.fulfill(body=css["v"],content_type="text/css; charset=utf-8"))
            g.goto(f"http://127.0.0.1:{port}/"); g.locator("#login-members button").filter(has_text="Ada").first.click(); g.fill("#login-pin","test-ada-1")
            shots={}
            for v in(full,sub):
                css["v"]=v
                if not shots: g.click("#login-form button[type=submit]"); g.wait_for_selector(".page.active",state="visible"); g.wait_for_load_state("networkidle")
                g.reload(); g.wait_for_selector(".page.active",state="visible")
                g.wait_for_load_state("networkidle")
                for nm in g.evaluate("[...document.querySelectorAll('.nav-link[data-page]')].filter(e=>!e.hidden).map(e=>e.dataset.page)"):
                    g.evaluate("n=>showPage(n)",nm); g.wait_for_load_state("networkidle"); g.wait_for_timeout(120); shots.setdefault(nm,[]).append(g.screenshot(full_page=True,animations="disabled"))
                for nm,js in(("islem","openDialog()"),("hesap",'openSettingsDialog("accounts",settings.accounts[0])'),("aile",'openSetup("family")'),("gelir","byId('me-incomes').click()")):
                    g.evaluate(js); g.wait_for_timeout(200); shots.setdefault("pencere:"+nm,[]).append(g.screenshot(animations="disabled")); g.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>{delete d.dataset.dirty;d.close()})")
            # login screen
            for k,(x,y) in shots.items():
                n+=1
                if x!=y: bad.append(f"{vp[0]}/{th}/{k}"); dif.append((k,x,y))
            c.close()
import base64
for k,x,y in dif[:2]:
    for t,z in(("tam",x),("sade",y)): print("@@IMG",k.replace(":","-")+"-"+t,base64.b64encode(z).decode())
print("@@ROW",json.dumps({"id":"TAR-PX1","title":"Sadeleşmiş stil dosyası: bütün sayfa ve pencereler piksel piksel aynı","status":"FAIL" if bad else "PASS","expected":[],"observed":bad,"note":f"{n} görüntü"},ensure_ascii=False)); S.stop()
