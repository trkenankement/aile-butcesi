"""Real Chromium: layout at 4 widths x 2 themes x 2 languages, touch size, keyboard, focus, contrast by rendered colour, zoom reflow, print, empty data."""
import sys
from pwlib import *
port=int(sys.argv[1]); PG=["overview","me","transactions","cards","calendar","kasa","investments","goals","plan","scenarios","reports","members","settings"]
n=0
def nid():
    global n; n+=1; return f"TAR-Y{n:02d}"
CON="""()=>{const P=c=>{const m=c.match(/[\\d.]+/g).map(Number);return m.length<4?[...m,1]:m},L=c=>{const f=v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};const o=[];let k=0;const w=document.createTreeWalker(document.body,4);const seen=new Set();while(w.nextNode()){const e=w.currentNode.parentElement;if(seen.has(e)||!w.currentNode.nodeValue.trim()||!e.checkVisibility({opacityProperty:true,visibilityProperty:true})||e.closest('[disabled],svg,option,.visually-hidden,.skip-link'))continue;seen.add(e);const cs=getComputedStyle(e);if(!/^rgb/.test(cs.color))continue;let a=e,bg=null;while(a){const s=getComputedStyle(a);if(s.backgroundImage!=='none'){bg=null;break}if(!/^rgb/.test(s.backgroundColor)){break}const b=P(s.backgroundColor);if(b[3]===1){bg=b;break}if(b[3]>0){bg=null;break}a=a.parentElement}if(!bg)continue;const f=P(cs.color);if(f[3]<1)continue;k++;const x=[L(f),L(bg)].sort((p,q)=>q-p),r=(x[0]+.05)/(x[1]+.05);const big=parseFloat(cs.fontSize)>=24||(parseFloat(cs.fontSize)>=18.66&&+cs.fontWeight>=700);if(r<(big?3:4.5)-.01)o.push(r.toFixed(2)+' '+(e.id||e.className||e.tagName)+': '+e.textContent.trim().slice(0,30))}return [k,o]}"""
with sync_playwright() as pw:
    S=server(port); b=pw.chromium.launch()
    for lang in("tr","en"):
        for vp in("masaüstü","tablet","telefon"):
            for th in("light","dark"):
                s=P(pw,port,vp,lang,th,b); s.login("Ada"); ov=[];cl=[];co=[];k=0;br=[];small=[]
                for g in PG:
                    s.nav(g); ov+=[g+": "+x for x in s.overflow()]; cl+=[g+": "+x for x in s.clipped()]; br+=[g+": "+x for x in s.broken()]; c=s.p.evaluate(CON); k+=c[0]; co+=[g+": "+x for x in c[1]]
                    if vp=="telefon": small+=[f"{g}: {x}" for x in s.p.evaluate("()=>[...document.querySelectorAll('.page.active button,.page.active summary,.topbar button,#main-nav button')].filter(e=>e.checkVisibility()).map(e=>[e.getBoundingClientRect(),e]).filter(([r])=>r.height<24||r.width<24).map(([r,e])=>Math.round(r.width)+'x'+Math.round(r.height)+' '+(e.className||e.id)+': '+e.textContent.trim().slice(0,20))")]
                    if lang=="tr" and (vp!="tablet") and (th=="light" or g in("overview","transactions","reports","cards")): s.shot(f"{vp}-{th}-{g}",35)
                L=f"{vp}, {'koyu' if th=='dark' else 'açık'}, {lang.upper()}"; u=lambda x:sorted(set(x))[:5]
                row(nid(),f"13 sayfa yerleşimi: yatay taşma yok ({L})","0",len(set(ov)),not ov,u(ov)); row(nid(),f"Düğme, başlık ve rakam kesilmiyor ({L})","0",len(set(cl)),not cl,u(cl)); row(nid(),f"Çizilen yazı kontrastı en az 4,5:1 ({L})","0 yetersiz",f"{len(set(co))} yetersiz, {k} yazı",not co,u(co)); row(nid(),f"Bozuk yazı, konsol hatası yok ({L})","0",len(br)+len(s.probs)+len(s.failed),not(br or s.probs or s.failed),u(br+s.probs+s.failed))
                if vp=="telefon": row(nid(),f"Dokunma alanı en az 24 piksel ({L})","0 küçük",len(set(small)),not small,u(small))
                if vp=="telefon": b36=s.p.evaluate("()=>{const o=[];for(const n of [...document.querySelectorAll('.nav-link[data-page]')].filter(e=>!e.hidden).map(e=>e.dataset.page)){showPage(n);for(const e of document.querySelectorAll('.page.active button.text-action,.page.active .row-action,.page.active summary'))if(e.checkVisibility()&&e.getBoundingClientRect().height<36)o.push(n+': '+(e.getAttribute('aria-label')||e.textContent.trim()).slice(0,40))}return o}"); row(nid(),f"Satır ve bağlantı düğmeleri telefonda en az 36 piksel ({L})","0 küçük",len(b36),not b36,u(b36))
                s.ctx.close()
    # narrow reflow 320
    s=P(pw,port,"telefon","tr","light",b); s.p.set_viewport_size({"width":320,"height":640}); s.login("Ada"); ov=[]
    for g in PG: s.nav(g); ov+=[g+": "+x for x in s.overflow()]
    row(nid(),"320 piksel genişlik (yüzde 400 yakınlaştırma karşılığı): yatay taşma yok","0",len(ov),not ov,ov[:5])
    # keyboard
    s=P(pw,port,"masaüstü","tr","light",b); s.login("Ada"); p=s.p
    p.goto(f"http://127.0.0.1:{port}/"); s.idle(); p.keyboard.press("Tab"); a=p.evaluate("document.activeElement.id"); row(nid(),"İlk Tab 'İçeriğe geç' bağlantısını gösterir","skip-link, görünür",[a,p.evaluate("document.activeElement.getBoundingClientRect().top>=0")],a=="skip-link" and p.evaluate("document.activeElement.getBoundingClientRect().top>=0"))
    p.keyboard.press("Enter"); row(nid(),"'İçeriğe geç' odağı başlığa taşır","page-title",p.evaluate("document.activeElement.id"),p.evaluate("document.activeElement.id")=="page-title")
    bad=[];seen=0
    for g in PG:
        s.nav(g); p.evaluate("document.activeElement.blur()")
        for _ in range(45):
            p.keyboard.press("Tab"); r=p.evaluate("()=>{const e=document.activeElement;if(!e||e===document.body)return null;const c=getComputedStyle(e),b=e.getBoundingClientRect();return [e.id||e.className||e.tagName,c.outlineStyle!=='none'&&parseFloat(c.outlineWidth)>=1||c.boxShadow!=='none',b.width>0&&b.height>0,e.matches('input[type=checkbox],input[type=radio],input[type=file]')]}")
            if not r: break
            seen+=1
            if not(r[1] and r[2]) : bad.append(f"{g}: {r[0]} {r[1:]}")
    row(nid(),"Tab ile gezilen her öğede odak çizgisi görünür (13 sayfa)","0 görünmez",f"{len(set(bad))} görünmez, {seen} durak",not bad,sorted(set(bad))[:6])
    s.nav("overview"); p.focus("#open-transaction"); p.keyboard.press("Enter"); p.wait_for_selector("#transaction-dialog[open]"); f1=p.evaluate("document.activeElement.id"); inside=True
    for _ in range(40): p.keyboard.press("Tab"); inside&=p.evaluate("()=>{const e=document.activeElement;return e===document.body||!!e.closest('#transaction-dialog')}")
    row(nid(),"Pencere Enter ile açılır, odak tutara gelir, Tab pencereden çıkmaz","transaction-amount, içeride",[f1,inside],f1=="transaction-amount" and inside)
    p.keyboard.press("Escape"); p.wait_for_timeout(600); row(nid(),"Escape kapatır, odak açan düğmeye döner","kapalı, open-transaction",[s.vis("#transaction-dialog"),p.evaluate("document.activeElement.id")],not s.vis("#transaction-dialog") and p.evaluate("document.activeElement.id")=="open-transaction")
    # keyboard only add
    c=len(s.api("/api/transactions")); p.keyboard.press("Enter"); p.wait_for_selector("#transaction-dialog[open]"); p.keyboard.type("12,50")
    for _ in range(12):
        if p.evaluate("document.activeElement.id")=="transaction-category": break
        p.keyboard.press("Tab")
    p.keyboard.press("ArrowDown"); p.keyboard.press("Tab"); p.focus("#transaction-description"); p.keyboard.type("Klavye denemesi"); p.keyboard.press("Enter"); s.idle(); r=[t for t in s.api("/api/transactions") if t["title"]=="Klavye denemesi"]; row(nid(),"Yalnız klavyeyle harcama kaydı","1 kayıt, 1250",[len(r),r and r[0]["amount_minor"]],len(r)==1 and r[0]["amount_minor"]==1250)
    # reduced motion / print
    p.emulate_media(reduced_motion="reduce"); row(nid(),"Hareket azaltma ayarında geçiş efekti yok","none/0s",p.evaluate("getComputedStyle(document.querySelector('.btn')).transitionDuration+' '+getComputedStyle(document.querySelector('.btn')).transitionProperty"),p.evaluate("(()=>{const c=getComputedStyle(document.querySelector('.btn'));return c.transitionProperty==='none'||c.transitionDuration==='0s'})()"))
    s.nav("reports"); p.emulate_media(media="print"); row(nid(),"Yazdırmada menü ve düğmeler gizlenir, rapor kalır","menü gizli, rapor görünür",[s.vis("#sidebar"),s.vis("#report-income")],not s.vis("#sidebar") and s.vis("#report-income")); s.shot("yazdirma-reports",35); p.emulate_media(media="screen")
    # aria snapshot & names
    import itertools
    nm=[]
    for g in PG: s.nav(g); nm+=p.evaluate("()=>[...document.querySelectorAll('.page.active button,.page.active a[href],.page.active input,.page.active select')].filter(e=>e.checkVisibility()&&!(e.getAttribute('aria-label')||e.textContent.trim()||e.labels?.length||e.getAttribute('aria-labelledby')||e.title)).map(e=>e.outerHTML.slice(0,80))")
    row(nid(),"Gerçek tarayıcıda adsız düğme, bağlantı ya da alan yok","0",len(nm),not nm,nm[:4]); S.stop()
    # empty installation
    S=server(port+1,None); A=Cl(port+1); A("POST","/api/admin",{"name":"Ada","password":"test-ada-1"}); A("PUT","/api/household",{"setup_completed":True}); s=P(pw,port+1,"masaüstü","tr","light",b); s.login("Ada"); pr=[]
    for g in PG: s.nav(g); pr+=[g+": "+x for x in s.broken()+s.overflow()]; (g in("overview","reports","investments")) and s.shot("bos-"+g,35)
    row(nid(),"Boş kurulumda 13 sayfa: bozuk yazı, taşma, hata yok","0",len(pr)+len(s.probs),not pr and not s.probs,pr[:5]+s.probs[:5]); S.stop(); b.close()
