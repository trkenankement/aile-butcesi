"""Real Chromium: press every visible button; confirm dialogs accepted or cancelled. args: port name mode(vazgec|onayla) lang viewport"""
import sys
from pwlib import *
port,name,mode,lang,vp=int(sys.argv[1]),*sys.argv[2:6]; yes=mode=="onayla"
SKIP=re.compile(r"^(logout|admin-logout|switch-user|demo-open|demo-delete|demo-banner-delete|nav-more|setup-demo)$")
norm=lambda t:re.sub(r"\d+","#",t)
with sync_playwright() as pw:
    S=server(port); s=P(pw,port,vp,lang,"dark" if vp=="telefon" else "light"); s.login(name); p=s.p
    pages=p.eval_on_selector_all(".nav-link","e=>e.filter(x=>!x.hidden).map(x=>x.dataset.page)"); tot=0; confs=0; dlg=set(); ov=[]; cl=[]; br=[]; err=[]; acted=set()
    t0=time.time()
    for pg in pages:
        try: s.nav(pg)
        except Exception as e: err.append(f"{pg}: {str(e)[:120]}"); p.reload(); s.idle(); continue
        ov+= [f"{pg}: {x}" for x in s.overflow()]; cl+=[f"{pg}: {x}" for x in s.clipped()]; br+=[f"{pg}: {x}" for x in s.broken()]
        seen=set()
        for _ in range(130):
            if time.time()-t0>520: err.append("süre doldu "+pg); break
            bs=p.evaluate("""(pg)=>{document.querySelectorAll('[data-qi]').forEach(e=>delete e.dataset.qi);return [...document.querySelectorAll(`#page-${pg} button,#page-${pg} summary,.topbar button`)].map((e,i)=>{e.dataset.qi=i;return e}).filter(e=>e.checkVisibility()&&!e.disabled).map(e=>[e.dataset.qi,e.id,(e.getAttribute('aria-label')||e.textContent.trim()).replace(/\\s+/g,' ').slice(0,90),e.className])}""",pg)
            b=next((x for x in bs if not SKIP.match(x[1]) and (k:=norm(re.sub(r'^[^ ]+ (işlemini|kaydını)','# \\1',x[2]))+x[3]) not in seen),None)
            if not b: break
            seen.add(norm(re.sub(r'^[^ ]+ (işlemini|kaydını)','# \\1',b[2]))+b[3]); tot+=1
            try:
                p.locator(f'[data-qi="{b[0]}"]').first.click(timeout=4000); p.wait_for_timeout(50)
                if s.vis("#confirm-dialog"):
                    confs+=1; q=s.confirm(yes); acted.add(norm(q)[:70])
                    try: p.wait_for_load_state("load",timeout=5000)
                    except Exception: pass
                s.idle()
                for _k in range(4):
                    d=p.evaluate("[...document.querySelectorAll('dialog[open]')].at(-1)?.id||''")
                    if not d: break
                    if d=="confirm-dialog": s.confirm(True); continue
                    dlg.add(d); ov+=[f"{d}: {x}" for x in s.overflow()]; cl+=[f"{d}: {x}" for x in s.clipped()]; br+=[f"{d}: {x}" for x in s.broken()]
                    p.keyboard.press("Escape"); p.wait_for_timeout(40)
                    if p.evaluate("(d)=>document.getElementById(d).open",d) and not s.vis("#confirm-dialog"):
                        err.append(f"{d}: Escape kapatmadı"); p.locator(f"#{d} .btn-close").first.click()
                if s.vis("#login"): s.login(name)
                if not p.evaluate("(g)=>document.querySelector('#page-'+g).classList.contains('active')",pg): s.nav(pg)
            except Exception as e:
                err.append(f"{pg}/{b[2][:40]}: {str(e).splitlines()[0][:110]}"); p.goto(f"http://127.0.0.1:{port}/"); s.idle()
                if s.vis("#login"): s.login(name)
                try: s.nav(pg)
                except Exception: break
    u=lambda x:sorted(set(x))[:8]
    exp4=[f for f in s.failed if not f.endswith(("401",))]
    k=f"{name}-{mode}-{lang}-{vp}"
    print("@@SUM",json.dumps(dict(k=k,pages=len(pages),buttons=tot,confirms=confs,dialogs=sorted(dlg),acted=sorted(acted),probs=s.probs[:15],failed=exp4[:15],ov=u(ov),cl=u(cl),br=u(br),err=err[:15],sec=round(time.time()-t0)),ensure_ascii=False),flush=True)
    S.stop()
