import sys,shutil,json; from pathlib import Path
from playwright.sync_api import sync_playwright
from lib import *
port=int(sys.argv[1]); H=Path(__file__).parent; D=f"/tmp/st{port}"; shutil.copytree("/home/user/qa/data/uibase",D)
S=Srv(D,port,"2027-01-01",env={"QUIET":"1"}); full=(H/"tabler.full.css").read_text(); sub=(H/"tabler.sub.css").read_text()
J="""()=>[...document.querySelectorAll('*')].filter(e=>e.checkVisibility&&e.checkVisibility()).map(e=>{const o={};for(const ps of ['','::before','::after']){const c=getComputedStyle(e,ps||null);for(const k of c)if(!k.startsWith('--'))o[ps+k]=c.getPropertyValue(k)}return [e.tagName+'.'+e.className+'#'+e.id,o]})"""
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_context(viewport={"width":1440,"height":900},locale="tr-TR",color_scheme="light",reduced_motion="reduce").new_page(); css={"v":full}
    g.route("**/vendor/tabler.min.css",lambda r:r.fulfill(body=css["v"],content_type="text/css; charset=utf-8"))
    g.goto(f"http://127.0.0.1:{port}/"); g.locator("#login-members button").filter(has_text="Ada").first.click(); g.fill("#login-pin","test-ada-1"); g.click("#login-form button[type=submit]"); g.wait_for_selector(".page.active",state="visible")
    got=[];pic=[]
    for v in(full,full,sub):
        css["v"]=v; g.reload(); g.wait_for_selector(".page.active",state="visible"); g.wait_for_load_state("networkidle"); g.evaluate("showPage('overview')"); g.wait_for_timeout(400); got.append(g.evaluate(J)); pic.append(g.screenshot(full_page=True,animations="disabled"))
    print("@@ST tam-tam aynı:",pic[0]==pic[1],"tam-sade aynı:",pic[0]==pic[2],len(got[0]),len(got[2]))
    from collections import Counter; C=Counter(); ex={}
    for (n,x),(m,y) in zip(got[1],got[2]):
        for k in set(x)|set(y):
            if x.get(k)!=y.get(k): C[k]+=1; ex.setdefault(k,(n[:80],x.get(k),y.get(k)))
    for k,v in C.most_common(25): print("@@ST",k,v,json.dumps(ex[k],ensure_ascii=False)[:300])
S.stop()
