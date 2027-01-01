"""Real Chromium timing: first paint, page switch, filter. args: port base label"""
import sys
from pwlib import *
port,base,label=int(sys.argv[1]),sys.argv[2],sys.argv[3]; med=lambda a:sorted(a)[len(a)//2]
with sync_playwright() as pw:
    S=server(port,base); s=P(pw,port); s.login("Ada"); p=s.p; out={"label":label,"rows":len(s.api("/api/transactions"))}
    for cold in(True,False):
        fc=[];rd=[];by=[]
        for _ in range(5):
            if cold: cdp=s.ctx.new_cdp_session(p); cdp.send("Network.clearBrowserCache")
            p.goto("about:blank"); p.goto(f"http://127.0.0.1:{port}/",wait_until="commit"); p.wait_for_function("()=>{const e=document.querySelector('#expense-value');return e&&e.textContent.trim()!=='—'&&e.checkVisibility()}",timeout=60000); rd.append(p.evaluate("performance.now()")); p.wait_for_load_state("load")
            fc.append(p.evaluate("performance.getEntriesByName('first-contentful-paint')[0]?.startTime||0")); by.append(p.evaluate("performance.getEntriesByType('resource').reduce((a,r)=>a+r.transferSize,0)+performance.getEntriesByType('navigation')[0].transferSize"))
        out["soğuk" if cold else "ılık"]={"ilk_cizim_ms":round(med(fc)),"rakamlar_ms":round(med(rd)),"KB":round(med(by)/1024)}
    nav={}
    for g in("transactions","cards","calendar","kasa","investments","plan","reports","overview"):
        t=[]
        for _ in range(3):
            p.evaluate("showPage('overview')" if g!="overview" else "showPage('goals')"); p.wait_for_timeout(80)
            t.append(p.evaluate("(g)=>new Promise(r=>{const t=performance.now();document.querySelector(`.nav-link[data-page=${g}]`).click();requestAnimationFrame(()=>requestAnimationFrame(()=>r(performance.now()-t)))})",g))
        nav[g]=round(med(t))
    out["sayfa_gecisi_ms"]=nav; p.evaluate("showPage('transactions')"); f={}
    J="([id,v])=>new Promise(r=>{const e=document.getElementById(id);const t=performance.now();e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));requestAnimationFrame(()=>requestAnimationFrame(()=>r(performance.now()-t)))})"
    for n,a in(("bütün aylar",["filter-scope","all"]),("arama",["filter-text","market"]),("tür",["filter-type","expense"])):
        t=[]
        for _ in range(5): p.evaluate("setFilter({scope:document.getElementById('filter-scope').value})"); t.append(p.evaluate(J,a))
        f[n]=round(med(t))
    out["filtre_ms"]=f; t=p.evaluate("()=>new Promise(r=>{const t=performance.now();document.getElementById('month-prev').click();requestAnimationFrame(()=>requestAnimationFrame(()=>r(performance.now()-t)))})"); out["ay_gecisi_ms"]=round(t); out["bellek_MB"]=round(p.evaluate("performance.memory?.usedJSHeapSize||0")/1048576)
    import statistics
    t=[]; 
    for _ in range(5): a=time.time(); s.api("/api/transactions"); t.append((time.time()-a)*1000)
    out["api_islemler_ms"]=round(med(t))
    # throttled first load (1.6 Mbps / 150 ms): baseline, without en.js, without Tabler css
    for nm,block in(("yavaş ağ",None),("yavaş ağ, sözlük yok","en.js"),("yavaş ağ, hazır stil yok","tabler.min.css")):
        t=[]; fc=[]
        for _ in range(3):
            cdp=s.ctx.new_cdp_session(p); cdp.send("Network.enable"); cdp.send("Network.clearBrowserCache"); cdp.send("Network.emulateNetworkConditions",{"offline":False,"latency":150,"downloadThroughput":200000,"uploadThroughput":94000}); cdp.send("Network.setBlockedURLs",{"urls":["*"+block+"*"] if block else []})
            p.goto("about:blank"); p.goto(f"http://127.0.0.1:{port}/",wait_until="commit")
            try: p.wait_for_function("()=>{const e=document.querySelector('#expense-value');return e&&/\\d/.test(e.textContent)}",timeout=60000); t.append(p.evaluate("performance.now()"))
            except Exception as e: t.append(-1)
            fc.append(p.evaluate("performance.getEntriesByName('first-contentful-paint')[0]?.startTime||0")); cdp.send("Network.setBlockedURLs",{"urls":[]}); cdp.detach()
        out[nm]={"ilk_cizim_ms":round(med(fc)),"rakamlar_ms":round(med(t))}
    print("@@PERF",json.dumps(out,ensure_ascii=False),flush=True); S.stop()
