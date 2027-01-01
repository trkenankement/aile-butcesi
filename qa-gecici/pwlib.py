import json, os, re, shutil, sys, time, base64
sys.path.insert(0,"/home/user/qa/work")
from lib import Srv, Cl
from playwright.sync_api import sync_playwright
BASE="/home/user/qa/data/uibase"; SEC={"Ada":"test-ada-1","Bora":"1111","Ceren":"2222","Deniz":"3333"}; MID={"Ada":1,"Bora":2,"Ceren":3,"Deniz":4}
BROKEN=re.compile(r"\b(undefined|NaN|null|Infinity|Invalid Date)\b|\[object|\$\{|\{\d\}")
ENGINE=os.environ.get("ENGINE","chromium")
VP={"masaüstü":(1280,900),"tablet":(820,1180),"telefon":(390,844)}
def server(port,base=BASE,day="2027-01-01",auto=None):
    d=f"/home/user/qa/data/pw{port}"; shutil.rmtree(d,ignore_errors=True)
    if base: shutil.copytree(base,d)
    return Srv(d,port,day,auto=auto,env={"QUIET":"1"})
class P:
    def __init__(s,pw,port,vp="masaüstü",lang="tr",theme="light",browser=None):
        s.port=port; s.b=browser or getattr(pw,ENGINE).launch(); w,h=VP[vp]
        s.ctx=s.b.new_context(viewport={"width":w,"height":h},locale="tr-TR" if lang=="tr" else "en-GB",timezone_id="Europe/Istanbul",service_workers="block",accept_downloads=True,has_touch=vp!="masaüstü",**({} if ENGINE=="firefox" else {"is_mobile":vp=="telefon"}))
        s.ctx.add_init_script(f"try{{if(!localStorage.getItem('lang'))localStorage.setItem('lang','{lang}');if(!localStorage.getItem('gorunum'))localStorage.setItem('gorunum','{theme}')}}catch{{}}")
        s.probs=[]; s.failed=[]; s.fl=0; s.new()
    def new(s):
        s.p=s.ctx.new_page(); s.p.set_default_timeout(6000); s.p.on("pageerror",lambda e:s.probs.append("hata: "+str(e)[:200])); s.p.on("console",lambda m:m.type=="error" and "Failed to load resource" not in m.text and s.probs.append("konsol: "+m.text[:200]))
        s.fl=0
        def up(r): s.fl+=1
        def dn(r): s.fl-=1
        s.p.on("request",up); s.p.on("requestfinished",dn); s.p.on("requestfailed",dn)
        s.p.on("response",lambda r:r.status>=400 and not re.search(r"/api/(fx|prices|inflation)",r.url) and s.failed.append(f"{r.request.method} {r.url.split('/',3)[3]} {r.status}")); return s.p
    def idle(s):
        q=0
        for _ in range(400):
            s.p.wait_for_timeout(25); q=q+1 if s.fl<=0 else 0
            if q>=6: break
        else: s.fl=0
    def login(s,name,secret=None):
        s.p.goto(f"http://127.0.0.1:{s.port}/"); s.p.locator("#login-members button").filter(has_text=name).first.click(); s.p.fill("#login-pin",secret or SEC[name]); s.p.click("#login-form button[type=submit]"); s.p.wait_for_selector(".page.active",state="visible",timeout=15000); s.idle()
        if s.p.locator("#setup-dialog").is_visible(): s.p.click("#setup-close")
    def nav(s,pg):
        l=s.p.locator(f'.nav-link[data-page="{pg}"]')
        if not l.is_visible(): s.p.click("#nav-more")
        l.click(); s.idle()
    def vis(s,sel): return s.p.locator(sel).first.is_visible()
    def txt(s,sel): return s.p.locator(sel).first.inner_text()
    def confirm(s,yes):
        s.p.wait_for_selector("#confirm-dialog[open]",timeout=4000); q=s.txt("#confirm-question"); s.p.click("#confirm-accept" if yes else "#confirm-cancel"); s.p.wait_for_selector("#confirm-dialog[open]",state="hidden"); s.idle(); return q
    def api(s,path): return s.ctx.request.get(f"http://127.0.0.1:{s.port}{path}").json()
    def aria(s,rx,root="body"): return s.p.locator(f"{root} button").filter(visible=True).and_(s.p.get_by_role("button",name=re.compile(rx))).first
    def broken(s): return s.p.evaluate("""()=>{const w=document.createTreeWalker(document.body,4),o=[];while(w.nextNode()){const e=w.currentNode.parentElement;if(!/SCRIPT|STYLE|OPTION/.test(e.tagName)&&e.checkVisibility()&&/\\b(undefined|NaN|null|Infinity|Invalid Date)\\b|\\[object|\\$\\{|\\{\\d\\}/.test(w.currentNode.nodeValue))o.push(w.currentNode.nodeValue.slice(0,80))}return o}""")
    def overflow(s): return s.p.evaluate("""()=>{const W=document.documentElement.clientWidth,o=[];if(document.documentElement.scrollWidth>W+1)o.push('sayfa '+document.documentElement.scrollWidth+'>'+W);for(const e of document.querySelectorAll('.page.active *, .topbar *, dialog[open] *')){if(!e.checkVisibility())continue;const r=e.getBoundingClientRect();if(!r.width||r.right<=W+1&&r.left>=-1)continue;let a=e.parentElement,ok=false;while(a){const c=getComputedStyle(a);if(/auto|scroll|hidden|clip/.test(c.overflowX)){ok=true;break}a=a.parentElement}if(!ok)o.push(e.tagName+'#'+e.id+'.'+String(e.className).slice(0,30)+' '+Math.round(r.right))}return o.slice(0,5)}""")
    def clipped(s): return s.p.evaluate("""()=>{const o=[];for(const e of document.querySelectorAll('.page.active button,.page.active .stat-value,.topbar button,.topbar h1,dialog[open] button,dialog[open] label,.nav-link .nav-label')){if(!e.checkVisibility())continue;const c=getComputedStyle(e);if(e.scrollWidth>e.clientWidth+2&&/hidden|clip/.test(c.overflowX)&&!e.classList.contains('visually-hidden')&&c.display!=='inline')o.push((e.id||e.className)+': '+e.textContent.trim().slice(0,40))}return o.slice(0,5)}""")
    def shot(s,name,q=45,full=False):
        b=s.p.screenshot(type="jpeg",quality=q,full_page=full,scale="css"); print(f"@@IMG {name} {base64.b64encode(b).decode()}",flush=True)
ROWS=[]
def row(id,title,exp,obs,ok,note=""):
    st=ok if isinstance(ok,str) else "PASS" if ok else "FAIL"; r=dict(id=id,title=title,expected=str(exp)[:300],observed=str(obs)[:400],status=st,note=str(note)[:400]); ROWS.append(r); print("@@ROW "+json.dumps(r,ensure_ascii=False),flush=True)
