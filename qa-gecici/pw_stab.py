"""Stabilizasyon turu, gerçek tarayıcı: faiz ve döviz penceresi, çift basış, yükseltme, axe, kesik sözlük. args: port viewport part"""
import sys, subprocess
from pwlib import *
import lib
port,vp,part=int(sys.argv[1]),sys.argv[2],sys.argv[3]; KP={"masaüstü":"M","telefon":"T","tablet":"B"}[vp]; num=0
def T(tag,title,exp,fn,s,note=""):
    global num; num+=1; a=len(s.probs); f=len(s.failed)
    try: o=fn(); ok=o==exp
    except Exception as e: o="hata: "+" ".join(str(e).split())[:900]; ok=False
    row(f"STB-{tag}{KP}{num:02d}",title,exp,o,ok,note or "; ".join((s.probs[a:]+([] if ok else s.failed[f:]))[:4]))
    try:
        for _ in range(4):
            if s.vis("#confirm-dialog"): s.confirm(True)
            elif s.p.evaluate("!!document.querySelector('dialog[open]')"): s.p.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>{delete d.dataset.dirty;d.close()})")
            else: break
    except Exception as e: print("kurtarma",e)
PGS="[...document.querySelectorAll('.nav-link[data-page]')].filter(x=>!x.hidden).map(x=>x.dataset.page)"
with sync_playwright() as pw:
    if part=="akis":
        S=server(port,day="2026-12-20",auto=1); s=P(pw,port,vp); s.login("Ada"); p=s.p; ST=lambda:s.api("/api/settings"); TX=lambda:s.api("/api/transactions"); A=lambda n:next(a for a in ST()["accounts"] if a["name"]==n)
        me=1; H={"Content-Type":"application/json","Origin":f"http://127.0.0.1:{port}"}
        def api(m,u,b): return s.ctx.request.fetch(f"http://127.0.0.1:{port}{u}",method=m,data=json.dumps(b),headers=H)
        V=api("POST","/api/accounts",{"name":"Yılsonu Vadeli","kind":"birikim","owner_member_id":me,"track_balance":True,"opening_balance_minor":10000000,"opening_date":"2026-01-01"}).json()["id"]; p.reload(); s.idle()
        ge=lambda:s.nav("members")
        def open_acc(n): ge(); s.aria(f"^{re.escape(n)}.*düzenle|^Düzenle.*{re.escape(n)}").click(); p.wait_for_selector("#settings-dialog[open]")
        def f():
            open_acc("Yılsonu Vadeli"); p.check("#settings-interest-enabled"); p.fill("#settings-interest-principal","100.000"); p.fill("#settings-interest-rate","40"); p.fill("#settings-interest-start-text","10/12/2026"); p.fill("#settings-interest-end-text","11/01/2027"); p.select_option("#settings-interest-basis","365"); p.fill("#settings-interest-tax","15"); p.click("#settings-form button[type=submit]"); s.idle()
            i=A("Yılsonu Vadeli")["interest"]; i or print("@@DIAG",p.evaluate("()=>[document.getElementById('settings-dialog').open,document.getElementById('toast').textContent,[...document.querySelectorAll('#settings-form :invalid')].map(e=>e.id+':'+e.validationMessage),document.getElementById('settings-interest-fields').hidden,document.getElementById('settings-name').value,document.getElementById('confirm-dialog').open,document.getElementById('confirm-question').textContent]"),flush=True); return [i["start_date"],i["end_date"],i["principal_minor"],i["annual_rate_bp"],i["withholding_bp"]]
        T("FU","Faiz kuralı formdan girilir: 10 Aralık 2026 - 11 Ocak 2027",["2026-12-10","2027-01-11",10000000,4000,1500],f,s)
        def f():
            ge(); s.aria("^Otomatik faiz: Yılsonu Vadeli").click(); p.wait_for_selector("#interest-auto-dialog[open]"); a=p.is_checked("#interest-auto-enabled"); p.check("#interest-auto-enabled"); d=p.is_disabled("#interest-auto-save"); p.select_option("#interest-auto-category",index=1); p.check("#interest-auto-confirm"); p.click("#interest-auto-save"); s.idle(); return [a,d,A("Yılsonu Vadeli")["interest_auto"]["status"]]
        T("FU","Otomatik faiz kapalı gelir, kategori ve onay olmadan kaydedilmez, onayla açılır",[False,True,"scheduled"],f,s)
        def f(): ge(); s.aria("^Otomatik faiz: Yılsonu Vadeli").click(); p.uncheck("#interest-auto-enabled"); p.click("#interest-auto-save"); s.idle(); return A("Yılsonu Vadeli")["interest_auto"]["status"]
        T("FU","Otomatik faiz pencereden kapatılır","off",f,s)
        S.set("2026-12-31"); 
        for y in(2024,2025,2026): api("POST",f"/api/years/{y}/close",{})
        S.set("2027-01-11"); p.reload(); s.idle(); cl=[c["year"] for c in ST()["closings"]]
        def f():
            ge(); s.aria("^Faizi kaydet: Yılsonu Vadeli").click(); p.wait_for_selector("#interest-post-dialog[open]"); d=p.is_disabled("#interest-post-save"); p.select_option("#interest-post-category",index=1); p.click("#interest-post-preview"); s.idle(); t=p.inner_text("#interest-post-summary"); e=s.vis("#interest-post-error"); n=len(TX())
            p.evaluate("()=>{const b=document.getElementById('interest-post-save');b.click();b.click();b.click()}"); s.idle(); return [2026 in cl,d,"2.980,82" in t,e,len(TX())-n,A("Yılsonu Vadeli")["balance_minor"]]
        T("FU","2026 kapalıyken 11 Ocak'ta faiz penceresi: önizleme 2.980,82 TL, üç kez art arda basılır, tek kayıt",[True,True,True,False,1,10298082],f,s)
        def f(): ge(); p.wait_for_timeout(200); return [s.p.get_by_role("button",name=re.compile("^Faizi kaydet: Yılsonu Vadeli")).filter(visible=True).count(),len([x for x in TX() if x["account_id"]==V])]
        T("FU","Kaydedilen dönem için 'Faizi kaydet' düğmesi kalkar",[0,1],f,s)
        b0=A("Ada Banka")["balance_minor"]
        def f():
            open_acc("Ada Banka"); l=s.vis("#settings-fx-locked"); d=[p.is_disabled("#settings-"+x) for x in("owner","kind","opening")]; p.fill("#settings-real","12.345,67"); p.evaluate("()=>{const b=document.querySelector('#settings-form button[type=submit]');b.click();b.click()}"); s.idle(); return [l,d,A("Ada Banka")["balance_minor"]]
        T("FU","Döviz geçmişli TL hesabı pencereden bugünkü tutarla düzeltilir; kilitli alanlar açıklanır",[True,[True]*3,1234567],f,s)
        def f(): open_acc("Ada USD"); return [s.vis("#settings-real"),"gelir ya da gider" in p.inner_text("#settings-fx-locked")]
        T("FU","Döviz hesabında bugünkü tutar alanı yok, yol gösteren açıklama var",[False,True],f,s)
        tl,us=A("Ada Banka")["id"],A("Ada USD")["id"]; n0=A("Ada USD")["native_balance_minor"]
        def fx(a,b,am,ta):
            p.click("#open-transaction"); p.wait_for_selector("#transaction-dialog[open]"); p.select_option("#transaction-type","transfer"); p.select_option("#transaction-member",str(me)); p.select_option("#transaction-account",str(a)); p.select_option("#transaction-target",str(b)); p.fill("#transaction-amount",am); p.fill("#fx-target-amount",ta); p.fill("#transaction-description","kur"); 
            r=[p.input_value(x) for x in("#fx-transfer-rate","#fx-source-rate","#fx-target-rate")]; p.evaluate("()=>{const b=document.querySelector('#transaction-form button[type=submit]');b.click();b.click();b.click()}"); s.idle(); return r
        def f(): r=fx(tl,us,"4.321,09","100,49"); return [r[0],r[2],A("Ada Banka")["balance_minor"],A("Ada USD")["native_balance_minor"]-n0]
        T("FU","Dolar alım: kurlar iki tutardan dolar, üç kez basınca tek kayıt",["0,023256","43,000199",1234567-432109,10049],f,s)
        def f(): r=fx(us,tl,"50,25","2.110,50"); return [r[0],r[1],A("Ada Banka")["balance_minor"],A("Ada USD")["native_balance_minor"]-n0]
        T("FU","Dolar satış: kurlar dolar, tek kayıt, iki bakiye kuruşuna",["42","42",1234567-432109+211050,10049-5025],f,s)
        kb=A("Ada Kart 1")["balance_minor"]; bb=A("Ada Banka")["balance_minor"]
        def f():
            s.nav("cards"); p.evaluate("id=>payCard(settings.accounts.find(a=>a.id===id))",A("Ada Kart 1")["id"]); p.select_option("#pay-card-source",str(tl)); p.fill("#pay-card-amount","10"); p.evaluate("()=>{const b=document.querySelector('#pay-card-form button[type=submit]');b.click();b.click();b.click()}"); s.idle(); return [A("Ada Kart 1")["balance_minor"]-kb,A("Ada Banka")["balance_minor"]-bb]
        T("CB","Kart ödemesine üç kez art arda basılır: bir kez işler",[1000,-1000],f,s)
        g0=next(g for g in ST()["goals"] if g["name"]=="Aile tatili")["saved_minor"]
        def f():
            s.nav("goals"); s.aria("Aile tatili.*(birikim|ekle|Ekle|Biriktir)|(Birikim ekle|ekle).*Aile tatili").click(); p.wait_for_selector("dialog[open]"); p.locator("dialog[open] input[inputmode=decimal]").first.fill("7"); p.evaluate("()=>{const b=document.querySelector('dialog[open] button[type=submit]');b.click();b.click();b.click()}"); s.idle(); return next(g for g in ST()["goals"] if g["name"]=="Aile tatili")["saved_minor"]-g0
        T("CB","Hedefe birikim eklerken üç kez basılır: bir kez işler",700,f,s)
        def f():
            n=len(ST()["members"]); s.nav("members"); p.click("#member-note"); p.fill("#settings-name","Çift Üye"); p.evaluate("()=>{const b=document.querySelector('#settings-form button[type=submit]');b.click();b.click();b.click()}"); s.idle(); return len(ST()["members"])-n
        T("CB","Üye eklerken üç kez basılır: tek üye",1,f,s)
        def f(): s.nav("me"); p.select_option("#me-language","en"); p.wait_for_selector("html[lang=en]",timeout=15000); s.idle(); a=p.inner_text("#page-title"); s.nav("me"); p.select_option("#me-language","tr"); p.wait_for_selector("html[lang=tr]",timeout=15000); s.idle(); return [a!="",bool(re.search("[ğışöçü]|Sayfam",p.inner_text("#page-title")))]
        T("DL","Dil, Benim Sayfam'dan İngilizceye ve geri Türkçeye geçer",[True,True],f,s)
        S.stop()
    if part=="sozluk":
        S=server(port); b=getattr(pw,ENGINE).launch(); s=P(pw,port,vp,"en","light",b); p=s.p; p.route("**/en.js",lambda r:r.abort()); 
        def f(): s.login("Ada"); s.nav("transactions"); return [s.p.evaluate("document.querySelectorAll('.page.active').length"),s.vis("#open-transaction"),[x for x in s.probs if "en.js" not in x and "ERR_FAILED" not in x]]
        T("DL","İngilizce sözlük indirilemezse uygulama açılır ve çalışır",[1,True,[]],f,s)
        s=P(pw,port,vp,"en","light",b); p=s.p; p.route("**/en.js",lambda r:(time.sleep(3),r.continue_()))
        def f(): s.login("Ada"); s.nav("me"); return [s.p.evaluate("[...document.querySelectorAll('.nav-label')].map(e=>e.textContent).join()").count("Benim"),p.evaluate("document.documentElement.lang")]
        T("DL","İngilizce sözlük 3 saniye gecikirse ekran İngilizce açılır, karışık dil kalmaz",[0,"en"],f,s)
        rq=[]; s=P(pw,port,vp,"tr","light",b); s.p.on("request",lambda r:rq.append(r.url.rsplit("/",1)[1])); s.login("Ada"); T("DL","Türkçe kullanımda İngilizce sözlük hiç istenmez",0,lambda:rq.count("en.js"),s)
        for lang in("tr","en"):
            s=P(pw,port,vp,lang,"light",b); s.login("Ada")
            def f(): 
                g=s.p.evaluate("[...document.querySelectorAll('.nav-group')].map(e=>[document.getElementById(e.getAttribute('aria-labelledby'))?.textContent.trim(),e.querySelectorAll('.nav-link:not([hidden])').length])"); return [all(x[0] and x[1] for x in g),sum(x[1] for x in g)]
            T("DL",f"Menü grupları ({lang.upper()}): her grubun adı ve sayfası var, 13 sayfanın hepsi menüde",[True,13],f,s)
            def f():
                o=[]
                for g in s.p.evaluate(PGS):
                    s.nav(g)
                    for i in range(s.p.locator(".page.active details.more-info").count()):
                        d=s.p.locator(".page.active details.more-info").nth(i)
                        if d.locator("summary").is_visible(): d.locator("summary").click(); o.append(d.evaluate("e=>e.open&&[...e.querySelectorAll('p')].every(x=>x.checkVisibility()&&x.textContent.trim())"))
                return [len(o)>0,all(o)]
            T("DL",f"'Ayrıntı' açıklamaları ({lang.upper()}) açılır, metinler yerinde",[True,True],f,s)
        b.close(); S.stop()
    if part=="yukselt":
        new=lib.SRC
        for i,(v,src) in enumerate((("3.0.1 (önceki main)","/home/user/qa/old/main"),("2.4.0","/home/user/qa/old/v2.4.0"))):
            lib.SRC=src; pt=port+i
            if i==0: S=server(pt)
            else: S=server(pt,None); c=Cl(pt); c("POST","/api/admin",{"name":"Ada","password":"test-ada-1"}); c("PUT","/api/household",{"setup_completed":True})
            s=P(pw,pt,vp); s.login("Ada"); a=[len(s.api("/api/transactions")),[x["name"] for x in s.api("/api/settings")["accounts"]]]; S.stop(); lib.SRC=new; S=Srv(S.data,pt,"2027-01-01",env={"QUIET":"1"}); s.probs.clear(); s.failed.clear()
            def f():
                s.p.reload(); s.idle(); 
                if s.vis("#login"): s.login("Ada")
                bad=[]
                for g in s.p.evaluate(PGS): s.nav(g); bad+=s.broken()+s.overflow()
                return [s.p.locator(".nav-group").count()>0,bad,[len(s.api("/api/transactions")),[x["name"] for x in s.api("/api/settings")["accounts"]]]==a,s.probs]
            T("YK",f"{v} açık kalan tarayıcı sekmesi güncellemeden sonra yenilenir: yeni menü gelir, 13 sayfa hatasız, kayıtlar aynı",[True,[],True,[]],f,s); s.b.close(); S.stop()
    if part=="axe":
        src=open("/home/user/qa/axe/node_modules/axe-core/axe.min.js").read(); S=server(port); b=getattr(pw,ENGINE).launch()
        for lang in("tr","en"):
            for th in("light","dark"):
                s=P(pw,port,vp,lang,th,b); s.login("Ada"); v={}; k=0; hp=set()
                run=lambda w:[(v.setdefault(x["id"],[x["impact"],0,w,x["nodes"][0]["target"],x["nodes"][0]["html"][:140]]),v[x["id"]].__setitem__(1,v[x["id"]][1]+len(x["nodes"]))) for x in s.p.evaluate("async()=>(await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']})).violations")]
                s.p.evaluate(src)
                def full(w): hp.update(w+" | "+y for y in s.p.evaluate("async()=>(await axe.run(document,{runOnly:{type:'rule',values:['label-content-name-mismatch','scrollable-region-focusable','aria-required-children','nested-interactive','target-size']}})).violations.flatMap(v=>v.nodes.map(n=>v.id+' | '+n.html.slice(0,260)))"))
                for g in s.p.evaluate(PGS): s.nav(g); s.p.wait_for_timeout(250); run(g); full(g); k+=1
                s.nav("overview"); s.p.click("#open-transaction"); s.p.wait_for_selector("#transaction-dialog[open]"); s.p.wait_for_timeout(300); run("işlem penceresi"); k+=1
                num+=1; row(f"STB-AX{KP}{num:02d}",f"axe-core erişilebilirlik taraması (WCAG 2.2 A/AA), {k} ekran ({vp}, {'koyu' if th=='dark' else 'açık'}, {lang.upper()}): kural ihlali yok","0 ihlal",f"{len(v)} kural",not v,json.dumps(v,ensure_ascii=False)[:1500]); print("@@AXE",json.dumps([vp,lang,th,sorted(hp)],ensure_ascii=False),flush=True)
        S.stop(); b.close()
    if part=="klavye":
        S=server(port); s=P(pw,port,vp); p=s.p; k=p.keyboard; ST=lambda:s.api("/api/settings"); TX=lambda:s.api("/api/transactions"); A=lambda n:next(a for a in ST()["accounts"] if a["name"]==n); ids=lambda:{x["id"] for x in TX()}
        def to(js,key="Tab",n=160):
            for _ in range(n):
                if p.evaluate(f"(()=>{{const e=document.activeElement;return !!e&&({js})}})()"): return
                k.press(key)
            raise RuntimeError("klavyeyle ulaşılamadı: "+js[:80])
        nm=lambda t:f"(e.getAttribute('aria-label')||e.textContent||'').trim().startsWith({json.dumps(t)})"
        go=lambda g:(p.evaluate("document.activeElement?.blur()"),to(f"e.matches('.nav-link[data-page={g}]')"),k.press("Enter"),s.idle())
        def pick(sel,text):
            to(f"e.matches({json.dumps(sel)})")
            for _ in range(60):
                if p.evaluate("t=>document.activeElement.selectedOptions[0]?.textContent.includes(t)",text): return
                k.press("ArrowDown")
            for _ in range(80):
                if p.evaluate("t=>document.activeElement.selectedOptions[0]?.textContent.includes(t)",text): return
                k.press("ArrowUp")
            raise RuntimeError("seçenek yok "+text)
        def f():
            p.goto(f"http://127.0.0.1:{port}/"); s.idle(); to("e.closest('#login-members')&&"+nm("A")+"||e.closest('#login-members')&&e.textContent.includes('Ada')"); k.press("Enter"); p.wait_for_timeout(200); to("e.id==='login-pin'"); k.type("test-ada-1"); k.press("Enter"); p.wait_for_selector(".page.active",state="visible",timeout=15000); s.idle(); return s.vis("#page-overview")
        T("KL","Yalnız klavyeyle giriş: üye seç, şifre yaz, Enter",True,f,s)
        def f():
            o=[]
            for g in p.evaluate(PGS): go(g); o.append(p.evaluate("g=>document.querySelector('#page-'+g).classList.contains('active')",g))
            return [len(o),all(o)]
        T("KL","13 sayfanın hepsine Tab ve Enter ile gidilir",[13,True],f,s)
        b1,b2=A("Ada Banka")["balance_minor"],A("Ada Mevduat")["balance_minor"]
        def f():
            i=ids(); to("e.id==='open-transaction'"); k.press("Enter"); p.wait_for_selector("#transaction-dialog[open]"); pick("#transaction-type","ransfer"); pick("#transaction-account","Ada Banka"); pick("#transaction-target","Ada Mevduat"); to("e.id==='transaction-amount'"); k.press("Control+A"); k.type("12,34"); k.press("Enter"); s.idle(); return [s.vis("#transaction-dialog"),len(ids()-i),A("Ada Banka")["balance_minor"]-b1,A("Ada Mevduat")["balance_minor"]-b2]
        T("KL","Yalnız klavyeyle hesaplar arası transfer",[False,1,-1234,1234],f,s)
        def f():
            go("transactions"); i=ids(); to("e.matches('button')&&/işlemini sil|işlemlerini sil|^Sil/.test(e.getAttribute('aria-label')||'')&&!!e.closest('tr')"); k.press("Enter"); p.wait_for_selector("#confirm-dialog[open]"); k.press("Escape"); s.idle(); a=ids()==i; to("e.matches('button')&&/işlemini sil|işlemlerini sil|^Sil/.test(e.getAttribute('aria-label')||'')&&!!e.closest('tr')"); k.press("Enter"); p.wait_for_selector("#confirm-dialog[open]"); to("e.id==='confirm-accept'"); k.press("Enter"); s.idle(); d=len(i-ids()); to("e.classList.contains('toast-action')",n=400); k.press("Enter"); s.idle(); return [a,d>=1,len(ids())==len(i)]
        T("KL","Yalnız klavyeyle silme: Escape vazgeçer, onay siler, Geri al düğmesine ulaşılır",[True,True,True],f,s)
        g0=next(g for g in ST()["goals"] if g["name"]=="Aile tatili")["saved_minor"]
        def f():
            go("goals"); to("e.matches('button')&&(e.getAttribute('aria-label')||'').includes('Aile tatili')&&/irik|ekle/i.test(e.getAttribute('aria-label')+e.textContent)"); k.press("Enter"); p.wait_for_selector("dialog[open]"); to("e.matches('input[inputmode=decimal]')"); k.type("5"); k.press("Enter"); s.idle(); return next(g for g in ST()["goals"] if g["name"]=="Aile tatili")["saved_minor"]-g0
        T("KL","Yalnız klavyeyle hedefe birikim",500,f,s)
        def f():
            go("cards"); to("e.matches('.period-bar')"); x=p.evaluate("document.activeElement.dataset.period"); k.press("Enter"); s.idle(); return [x is not None,p.evaluate("document.activeElement.dataset.period")==x,p.evaluate("document.activeElement.getAttribute('aria-pressed')")]
        T("KL","Kart dönem sütunu Enter ile seçilir, odak aynı sütunda kalır",[True,True,"true"],f,s)
        def f(): go("me"); to("e.id==='me-language'"); k.press("ArrowDown"); p.wait_for_selector("html[lang=en]",timeout=15000); s.idle(); return p.evaluate("document.documentElement.lang")
        T("KL","Dil yalnız klavyeyle değişir","en",f,s)
        S.stop()
