"""Real Chromium: every form saved, edited, cancelled, deleted, undone; tabs, double click, offline. args: port viewport part"""
import sys, zipfile, io, hmac, hashlib, struct
from pwlib import *
port,vp,part=int(sys.argv[1]),sys.argv[2],sys.argv[3]; K={"masaüstü":"M","telefon":"T","tablet":"B"}[vp]; num=0
pw=sync_playwright().start(); S=server(port,auto=1); s=P(pw,port,vp); s.login("Ada"); p=s.p
ST=lambda:s.api("/api/settings"); TX=lambda:s.api("/api/transactions"); s0=ST()
A=lambda n,x=None:next(a for a in (x or ST())["accounts"] if a["name"]==n); M=lambda n:next(m for m in ST()["members"] if m["name"]==n); bal=lambda n:A(n)["balance_minor"]
EXP=[c["id"] for c in s0["categories"] if c["behavior"]=="expense" and c["active"]]; toast=lambda:s.txt("#toast") if s.vis("#toast") else ""
def T(title,exp,fn):
    global num; num+=1; id=f"{os.environ.get('IDP','TAR')}-{K}{part.upper()}{num:02d}"; a=len(s.probs); f=len(s.failed)
    try: r=fn(); ok=r==exp; o=r
    except Exception as e: ok=False; o="hata: "+" ".join(str(e).split())[:1500]
    row(id,title,exp,o,ok,"; ".join((s.probs[a:]+([] if ok else s.failed[f:]))[:4]))
    if os.environ.get("SHOTS"): print("@@EV",id,p.evaluate("window.ev?ev.splice(0).slice(-40):0"),flush=True)
    try:
        for _ in range(4):
            if s.vis("#confirm-dialog"): s.confirm(True)
            elif p.evaluate("!!document.querySelector('dialog[open]')"): p.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>{delete d.dataset.dirty;d.close()})")
            else: break
        s.ctx.set_offline(False)
        if not ok: p.goto(f"http://127.0.0.1:{port}/"); s.idle(); s.vis("#login") and s.login("Ada")
    except Exception as e: print("kurtarma",e)
def entry(**k):
    p.click("#open-transaction"); p.wait_for_selector("#transaction-dialog[open]")
    for a in("type","amount","date","member","account","target","category","description","installments","repeat"):
        if a in k:
            e=p.locator("#transaction-"+a); v=str(k[a]); e.select_option(v) if e.evaluate("e=>e.tagName")=="SELECT" else e.fill(v)
save=lambda sel="#transaction-form button[type=submit]":(p.click(sel),s.idle())
op=lambda d="#transaction-dialog":p.evaluate("d=>document.querySelector(d).open",d)
os.environ.get("SHOTS") and p.evaluate("""()=>{window.ev=[];for(const t of ['pointerdown','click'])document.addEventListener(t,e=>{ev.push(t+':'+(e.target.closest('button')?.dataset.page||e.target.closest('button')?.id||e.target.className||e.target.tagName)+'@'+Math.round(e.clientX)+','+Math.round(e.clientY)+' '+document.querySelector('.page.active').id)},true);window.addEventListener('popstate',()=>ev.push('popstate'));new MutationObserver(()=>ev.push('menü:'+document.getElementById('sidebar').className)).observe(document.getElementById('sidebar'),{attributes:true})}""")
B="Ada Banka"; G=lambda:next(a for a in ST()["accounts"] if a["name"]=="Ada Mevduat")
find=lambda t:[x for x in TX() if x["title"]==t]
def press(rx,root="body"): s.aria(rx,root).click(); s.idle()
if part=="a":
    def f():
        b=bal(B); entry(amount="1.234,56",category=EXP[0],account=A(B)["id"],description="TRY bir"); save(); return [op(),bal(B)-b,len(find("TRY bir"))]
    T("Harcama ekle, kaydet",[False,-123456,1],f)
    def f(): s.nav("transactions"); press("^TRY bir işlemini düzenle"); p.fill("#transaction-amount","1.300"); save(); return find("TRY bir")[0]["amount_minor"]
    T("Harcamayı düzenle, kaydet",130000,f)
    def f(): press("^TRY bir işlemini düzenle"); p.fill("#transaction-amount","9"); p.click("#cancel-dialog"); q=s.confirm(False); a=op(); v=p.input_value("#transaction-amount"); p.click("#cancel-dialog"); s.confirm(True); return ["Silinsin mi" in q,a,v,op(),find("TRY bir")[0]["amount_minor"]]
    T("Düzenlemeden vazgeç: önce sorar, Vazgeç metni korur, Devam et kaydı değiştirmeden kapatır",[True,True,"9",False,130000],f)
    def f(): press("^TRY bir işlemini sil"); s.confirm(False); return len(find("TRY bir"))
    T("Silme onayında Vazgeç: kayıt durur",1,f)
    def f(): press("^TRY bir işlemini sil"); s.confirm(True); a=len(find("TRY bir")); press("^Geri al$"); return [a,len(find("TRY bir"))]
    T("Silme onayla, Geri al",[0,1],f)
    def f():
        entry(amount="5,55",category=EXP[0],account=A(B)["id"],description="Çift tık"); p.evaluate("()=>{const b=document.querySelector('#transaction-form button[type=submit]');b.click();b.click();b.click()}"); s.idle(); return len(find("Çift tık"))
    T("Kaydet'e art arda üç basış: tek kayıt",1,f)
    def f(): entry(amount="5,55",category=EXP[0],account=A(B)["id"],description="Gerçek çift tık"); p.dblclick("#transaction-form button[type=submit]"); s.idle(); return len(find("Gerçek çift tık"))
    T("Fareyle çift tıklama: tek kayıt",1,f)
    def f(): entry(amount="5,55",category=EXP[0],account=A(B)["id"],description="Gerçek çift tık"); p.click("#transaction-form button[type=submit]"); s.confirm(False); a=len(find("Gerçek çift tık")); p.click("#transaction-form button[type=submit]"); s.confirm(True); return [a,len(find("Gerçek çift tık"))]
    T("Aynı kayıt uyarısı: Vazgeç eklemez, Devam et ekler",[1,2],f)
    def f(): entry(amount="7",category=EXP[0],account=A(B)["id"],description="Kaydet yeni"); p.click("#save-again"); s.idle(); a=op(); p.fill("#transaction-amount","8"); p.select_option("#transaction-category",str(EXP[1])); p.fill("#transaction-description","Kaydet yeni 2"); save(); return [a,len(find("Kaydet yeni")),len(find("Kaydet yeni 2"))]
    T("Kaydet ve yeni: iki ayrı kayıt",[True,1,1],f)
    for v,n in(("","boş"),("0","sıfır"),("-5","eksi"),("abc","harf"),("1,2,3","bozuk ayırıcı")):
        def f(v=v): c=len(TX()); entry(amount=v,category=EXP[0],account=A(B)["id"]); p.click("#transaction-form button[type=submit]"); s.idle(); return [op(),len(TX())-c]
        T(f"Tutar {n}: form açık kalır, kayıt yok",[True,0],f)
    def f(): c=len(TX()); entry(amount="5",account=A(B)["id"],description="kategorisiz"); p.click("#transaction-form button[type=submit]"); s.idle(); return [op(),len(TX())-c]
    T("Kategori boş: form açık kalır, kayıt yok",[True,0],f)
    def f():
        entry(amount="300",category=EXP[0],account=A(B)["id"],description="Bölme"); p.click("#split-toggle"); r=p.locator("#split-rows > *"); r.nth(0).locator("input").fill("180"); r.nth(1).locator("select").select_option(str(EXP[1])); r.nth(1).locator("input").fill("100"); p.click("#transaction-form button[type=submit]"); s.idle(); a=op(); r.nth(1).locator("input").fill("120"); save(); return [a,sorted(x["amount_minor"] for x in find("Bölme"))]
    T("Kategorilere bölme: eksik toplam durur, tam toplam kaydolur",[True,[12000,18000]],f)
    card=next(a for a in s0["accounts"] if a["name"]=="Ada Kart 1")
    def f(): entry(amount="1.000",category=EXP[0],account=card["id"],description="Taksit"); p.select_option("#transaction-installments","3"); h=s.txt("#installment-hint"); save(); return ["333,34" in h,sorted(x["amount_minor"] for x in find("Taksit"))]
    T("3 taksit: önizleme ve kuruşlar",[True,[33333,33333,33334]],f)
    def f(): press("^Taksit işlemini sil"); q=s.confirm(True); a=len(find("Taksit")); press("^Geri al$"); return ["3 taksiti" in q,a,len(find("Taksit"))]
    T("Taksitli alışverişi sil ve geri al: üçü birlikte",[True,0,3],f)
    def f(): s.nav("transactions"); press("^Taksit işlemini düzenle"); p.click("#refund-from"); p.fill("#transaction-amount","250"); save(); return [x["amount_minor"] for x in TX() if x["refund_of"] and "Taksit" in x["title"]]
    T("İade gir",[-25000],f)
    def f(): entry(type="income",amount="1.000",category=next(c["id"] for c in s0["categories"] if c["name"]=="Ek gelir"),account=A(B)["id"],description="Ek gelir QA"); p.check("#transaction-outside"); save(); return [(x["transaction_type"],bool(x["outside_budget"])) for x in find("Ek gelir QA")]
    T("Ek gelir, bütçe dışı",[("income",True)],f)
    def f():
        src=next(a for a in ST()["accounts"] if a["name"]=="Ada Mevduat"); b=bal("Ada Mevduat"); entry(type="transfer",amount="99.999.999",account=src["id"],target=A("Ada Banka")["id"]); n=s.txt("#pay-note"); return [bool(n.strip()),bal("Ada Mevduat")==b]
    T("Transferde yetersiz bakiye: uyarı görünür, kaydetmeden bir şey değişmez",[True,True],f)
    def f():
        x,y=bal(B),bal("Ada Mevduat"); entry(type="transfer",amount="100",account=A(B)["id"],target=A("Ada Mevduat")["id"],description="Aktarım QA"); save(); return [bal(B)-x,bal("Ada Mevduat")-y]
    T("Hesaplar arası transfer",[-10000,10000],f)
    def f():
        u=A("Ada USD")["native_balance_minor"]; b=bal(B); entry(type="transfer",amount="4.230",account=A(B)["id"],target=A("Ada USD")["id"]); p.fill("#fx-target-amount","100"); p.fill("#fx-transfer-rate","0,023641"); p.fill("#fx-target-rate","42,30"); save(); return [A("Ada USD")["native_balance_minor"]-u,bal(B)-b]
    T("Dolar alım formu",[10000,-423000],f)
    def f():
        u=A("Ada USD")["native_balance_minor"]; b=bal(B); entry(type="transfer",amount="50",account=A("Ada USD")["id"],target=A(B)["id"]); p.fill("#fx-target-amount","2.120"); p.fill("#fx-transfer-rate","42,40"); p.fill("#fx-source-rate","42,40"); save(); return [A("Ada USD")["native_balance_minor"]-u,bal(B)-b] if not op() else toast()
    T("Dolar satış formu",[-5000,212000],f)
    def f(): entry(amount="9",category=EXP[0],account=A(B)["id"],description="Tekrar QA",repeat="monthly"); save(); s.nav("transactions"); return "Tekrar QA" in s.txt("#recurring-rows")
    T("Tekrar eden kayıt oluşur",True,f)
    def f(): press("^Tekrar QA tekrarını düzenle"); p.fill("#settings-amount","11"); save("#settings-form button[type=submit]"); a=next(r for r in ST()["recurring"] if r["title"]=="Tekrar QA")["amount_minor"]; press("^Tekrar QA tekrarını düzenle"); p.click("#settings-delete"); s.confirm(True); return [a,any(r["title"]=="Tekrar QA" and r["active"] for r in ST()["recurring"])]
    T("Tekrarı düzenle, sonra sil",[1100,False],f)
    def f():
        s.nav("overview"); d=next(r for r in ST()["recurring"] if r["active"] and r["next_date"]<="2027-01-08") if any(r["active"] and r["next_date"]<="2027-01-08" for r in ST()["recurring"]) else None
        if not d: return "yakın vade yok"
        c=len(TX()); press(f"^{re.escape(d['title'])} işlemini kaydet"); s.vis("#confirm-dialog") and s.confirm(True); return len(TX())-c
    T("Yaklaşan ödemeyi Genel Bakış'tan onayla: tek kayıt",1,f)
    def f():
        s.nav("transactions"); p.select_option("#filter-scope","all"); p.fill("#filter-text","olmayanbirşey123"); s.idle(); a=s.txt("#transaction-data-source"),"uyan kayıt yok" in s.txt("#all-transactions"); p.fill("#filter-text","TRY bir"); s.idle(); b=s.txt("#transaction-data-source"); p.fill("#filter-text",""); s.idle(); n=p.locator("#all-transactions tr.tx-row").count(); p.click("#tx-more"); return [a[0].startswith("0 kayıt"),a[1],b.startswith("1 kayıt"),n,p.locator("#all-transactions tr.tx-row").count()]
    T("Filtre: boş sonuç, tek satır, çok satır ve Daha fazla göster",[True,True,True,200,400],f)
if part=="b":
    def f():
        s.nav("cards"); c=next(a for a in ST()["accounts"] if a["kind"]=="kredi_karti" and a["owner_member_id"]==1 and a["balance_minor"]<-20000); p.evaluate("id=>payCard(settings.accounts.find(a=>a.id===id))",c["id"]); p.select_option("#pay-card-source",str(A(B)["id"])); p.fill("#pay-card-amount","99.999.999"); p.click("#pay-card-form button[type=submit]"); s.idle(); e=s.vis("#pay-card-error"); x=A(c["name"])["balance_minor"],bal(B); p.fill("#pay-card-amount","100,10"); p.click("#pay-card-form button[type=submit]"); s.idle(); return [e,A(c["name"])["balance_minor"]-x[0],bal(B)-x[1]]
    T("Kart ödemesi: fazlası reddedilir, kısmi ödeme iki tarafta aynı",[True,10010,-10010],f)
    def f():
        s.nav("goals"); p.click("#add-goal"); p.fill("#settings-name","Hedef QA"); p.fill("#settings-goal-target","1.000"); save("#settings-form button[type=submit]"); press("^Hedef QA hedefine birikim ekle"); p.fill("#goal-entry-amount","400"); save("#goal-entry-form button[type=submit]"); g=lambda:next(x for x in ST()["goals"] if x["name"]=="Hedef QA"); a=g()["saved_minor"]; press("^Hedef QA hedefine birikim ekle"); p.select_option("#goal-entry-direction","-1"); p.fill("#goal-entry-amount","900"); p.click("#goal-entry-form button[type=submit]"); s.idle(); return [a,op("#goal-entry-dialog"),g()["saved_minor"]]
    T("Hedef ekle, birikim ekle; fazlası çekilemez",[40000,True,40000],f)
    def f():
        press("^Hedef QA hedefini düzenle"); p.fill("#settings-goal-target","2.000"); save("#settings-form button[type=submit]"); g=lambda:next((x for x in ST()["goals"] if x["name"]=="Hedef QA"),None); a=g()["target_minor"]; press("^Hedef QA hedefini tamamlandı say"); s.confirm(False); b=g()["completed_date"]; press("^Hedef QA hedefini tamamlandı say"); s.confirm(True); return [a,b,bool(g() and g()["completed_date"])]
    T("Hedef düzenle; Tamamlandı: Vazgeç değiştirmez, Devam et tamamlar",[200000,None,True],f)
    def f():
        s.nav("investments"); p.click("#add-asset"); p.fill("#asset-name","Fon QA"); p.select_option("#asset-type","fon"); p.fill("#first-quantity","10"); p.fill("#first-price","25,50"); save("#invest-form button[type=submit]"); return ["Fon QA" in s.txt("#investment-rows"),op("#invest-dialog")]
    T("Varlık ekle, ilk alım",[True,False],f)
    def trade(ty,**k):
        p.click("#add-trade"); o=p.locator("#trade-asset option").filter(has_text="Fon QA").first.get_attribute("value"); p.select_option("#trade-asset",o); p.select_option("#trade-type",ty)
        for a,v in k.items(): p.fill("#trade-"+a,v)
        p.click("#invest-form button[type=submit]"); s.idle(); r=op("#invest-dialog"); return r
    def f(): a=trade("sell",quantity="11",price="30"); p.evaluate("document.querySelector('#invest-dialog').close()"); b=trade("sell",quantity="4",price="30"); pf=s.api("/api/portfolio"); q=next(x for x in pf["assets"] if x["name"]=="Fon QA"); return [a,b,q["quantity_micro"],q["realized_minor"]]
    T("Fazla satış reddedilir; 4 adet satış kârı 18 TL",[True,False,6000000,1800],f)
    def f(): p.click("#add-price"); o=p.locator("#price-asset option").filter(has_text="Fon QA").first.get_attribute("value"); p.select_option("#price-asset",o); p.fill("#price-value","40"); save("#invest-form button[type=submit]"); q=next(x for x in s.api("/api/portfolio")["assets"] if x["name"]=="Fon QA"); return q["value_minor"]
    T("Fiyat gir: 6 × 40 = 240 TL",24000,f)
    def f(): press("Fon QA.*Satış kaydını sil"); s.confirm(False); q=lambda:next(x for x in s.api("/api/portfolio")["assets"] if x["name"]=="Fon QA")["quantity_micro"]; a=q(); press("Fon QA.*Satış kaydını sil"); s.confirm(True); return [a,q()]
    T("Satışı sil: Vazgeç korur, Devam et geri alır",[6000000,10000000],f)
    def f():
        s.nav("scenarios"); p.click("#scenario-new"); p.fill("#scenario-name","Senaryo QA"); p.fill("#scenario-drop","40"); save("#scenario-form button[type=submit]"); r=p.locator(".scenario-row").first; r.locator("select").first.select_option("cut"); p.wait_for_timeout(150); p.locator('.scenario-row .scenario-percent').first.fill("50"); p.keyboard.press("Tab"); a=s.vis("#scenario-dirty"); p.click("#scenario-reset"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); b=s.vis("#scenario-dirty"); r=p.locator(".scenario-row").first; r.locator("select").first.select_option("cut"); p.wait_for_timeout(150); p.locator('.scenario-row .scenario-percent').first.fill("50"); p.keyboard.press("Tab"); p.click("#scenario-save"); s.idle(); x=next(x for x in ST()["scenarios"] if x["name"]=="Senaryo QA"); return [a,b,list(x["rules"].values())]
    T("Senaryo: karar değiştir, Geri al, yeniden değiştir, kaydet",[True,False,[5000]],f)
    def f(): p.click("#scenario-activate"); s.confirm(True); a=bool(next(x for x in ST()["scenarios"] if x["name"]=="Senaryo QA")["active_since"]); s.nav("overview"); p.click("#overview-scenario-off"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); b=bool(next(x for x in ST()["scenarios"] if x["name"]=="Senaryo QA")["active_since"]); s.nav("scenarios"); p.click("#scenario-settings"); p.click("#scenario-delete"); s.confirm(True); return [a,b,any(x["name"]=="Senaryo QA" for x in ST()["scenarios"])]
    T("Senaryo devreye al, çıkar, sil",[True,False,False],f)
    def f():
        s.nav("plan"); p.click("#category-note"); p.fill("#settings-name","Kategori QA"); p.fill("#settings-group","İstekler"); p.fill("#settings-rate","0"); save("#settings-form button[type=submit]"); c=lambda n:[x for x in ST()["categories"] if x["name"]==n]; a=len(c("Kategori QA")); press("^Kategori QA kategorisini düzenle"); p.fill("#settings-name","Kategori QA2"); save("#settings-form button[type=submit]"); b=len(c("Kategori QA2")); press("^Kategori QA2 kategorisini düzenle"); p.click("#settings-delete"); s.confirm(True); return [a,b,len(c("Kategori QA2"))]
    T("Kategori ekle, adını değiştir, sil",[1,1,0],f)
    def f(): press("^İstekler grubunu düzenle"); p.fill("#group-name","İstekler QA"); save("#group-form button[type=submit]"); a=any(c["group_name"]=="İstekler QA" for c in ST()["categories"]); press("^İstekler QA grubunu düzenle"); p.fill("#group-name","İstekler"); save("#group-form button[type=submit]"); return [a,any(c["group_name"]=="İstekler QA" for c in ST()["categories"])]
    T("Grup adını değiştir ve geri çevir",[True,False],f)
    def f():
        p.click("#plan-year-add"); p.fill("#year-new","2030"); save("#year-form button[type=submit]"); a=2030 in ST()["plan_years"]; p.select_option("#plan-year","2030"); s.idle(); p.click("#plan-year-delete"); s.confirm(False); b=2030 in ST()["plan_years"]; p.click("#plan-year-delete"); s.confirm(True); return [a,b,2030 in ST()["plan_years"]]
    T("Yıl ekle; silmede Vazgeç korur, Devam et siler",[True,True,False],f)
    def f():
        if 2026 not in ST()["plan_years"]: p.click("#plan-year-add"); p.fill("#year-new","2026"); save("#year-form button[type=submit]")
        p.select_option("#plan-year","2026"); s.idle(); p.click("#year-close-button"); p.wait_for_selector("#close-year-dialog[open]"); p.click("#close-year-skip"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); a="2026" in ST()["plan_rates"]; s.idle(); t=s.txt("#year-close-button"); p.click("#year-close-button"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); return [a,"yeniden aç" in t,"2026" in ST()["plan_rates"]]
    T("2026'yı kapat ve yeniden aç",[True,True,False],f)
    def f():
        s.nav("members"); p.click("#member-note"); p.fill("#settings-name","Üye QA"); p.fill("#settings-income","10.000"); save("#settings-form button[type=submit]"); press("^Üye QA üyesini düzenle"); p.fill("#settings-kasa-expected","500"); save("#settings-form button[type=submit]"); a=M("Üye QA")["kasa_expected_minor"]; press("^Üye QA üyesini düzenle"); p.click("#settings-delete"); s.confirm(True); return [a,any(m["name"]=="Üye QA" for m in ST()["members"])]
    T("Üye ekle, düzenle, sil",[50000,False],f)
    def f():
        press("^Bora üyesini düzenle"); p.uncheck("#settings-active"); p.click("#settings-form button[type=submit]"); s.confirm(True); a=M("Bora")["active"]; press("^Bora üyesini düzenle"); p.check("#settings-active"); p.click("#settings-form button[type=submit]"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); return [bool(a),bool(M("Bora")["active"])]
    T("Kaydı olan üyeyi pasifleştir ve geri aç",[False,True],f)
    def f():
        p.click("#account-note"); p.fill("#settings-name","Hesap QA"); p.select_option("#settings-owner","1"); p.check("#settings-track"); p.fill("#settings-opening","1.000,10"); save("#settings-form button[type=submit]"); a=bal("Hesap QA"); press("^Hesap QA hesabını düzenle"); p.fill("#settings-real","1.250,35"); save("#settings-form button[type=submit]"); b=bal("Hesap QA"); press("^Hesap QA hesabını düzenle"); p.click("#settings-delete"); s.confirm(True); return [a,b,any(x["name"]=="Hesap QA" for x in ST()["accounts"])]
    T("Hesap ekle, bugünkü tutarla düzelt, sil",[100010,125035,False],f)
    def f():
        p.click("#role-note"); p.fill("#settings-name","Rol QA"); p.check("#settings-see-budget"); save("#settings-form button[type=submit]"); a=any(r["name"]=="Rol QA" for r in ST()["roles"]); press("^Rol QA rolünü düzenle"); p.click("#settings-delete"); s.confirm(True); return [a,any(r["name"]=="Rol QA" for r in ST()["roles"])]
    T("Rol ekle ve sil",[True,False],f)
    def f(): press("isteğini reddet"); s.vis("#confirm-dialog") and s.confirm(True); return len(ST().get("join_requests") or [])
    T("Katılma isteğini reddet",0,f)
    def f():
        press("^Ceren için PIN'i sıfırla"); s.confirm(True); press("^Ceren için ilk giriş kodu ver"); p.wait_for_selector("#code-dialog[open]"); c=re.sub(r"\D","",s.txt("#code-value")); p.click("#code-close"); return len(c)
    T("PIN sıfırla: 6 haneli kod gösterilir",6,f)
if part=="c":
    def f():
        m=ST(); x=next(a for a in m["accounts"] if a["name"]=="Bora Kart 1"); entry(type="expense",amount="10",member=1,account=A(B)["id"]); p.select_option("#transaction-member","2"); v=p.input_value("#transaction-account"); t=p.locator("#transaction-account option:checked").inner_text() if v else ""; return [v,t]
    num_m=num
    try:
        r=f(); row(f"TAR-{K}C00","Harcama formunda üye Ada'dan Bora'ya değişince eski kaynak hesap",
            "temizlenir ya da yeni üyenin hesabı", r, "FAIL" if r[0]==str(A(B)["id"]) else "PASS")
    except Exception as e: print("C00",e)
    p.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>{delete d.dataset.dirty;d.close()})")
    def f():
        s.nav("me"); p.click("#me-incomes"); p.select_option("#income-year","2027"); i=p.locator("#income-months input"); i.nth(4).fill("50.000"); i.nth(5).fill("60.000,50"); save("#incomes-save"); return [[r["effective_month"],r["monthly_income_minor"]] for r in ST()["member_incomes"] if r["member_id"]==1 and r["effective_month"] in("2027-05","2027-06")]
    T("Aylara göre gelir kaydı",[["2027-05",5000000],["2027-06",6000050]],f)
    def f():
        s.nav("reports"); p.select_option("#report-year","2026"); s.idle(); p.fill("#report-inflation","32,5"); p.click("#report-inflation-save"); s.idle(); return [s.api("/api/reports/2026").get("inflation_bp"),s.vis("#report-real-head")]
    T("Enflasyon gir: reel değişim sütunu açılır",[3250,True],f)
    def f():
        with p.expect_download() as d: p.click("#report-csv"); s.vis("#confirm-dialog") and s.confirm(True)
        b=open(d.value.path(),"rb").read(); return [b[:3]==b"\xef\xbb\xbf",d.value.suggested_filename.endswith(".csv"),len(b)>300]
    T("Rapor CSV indir",[True,True,True],f)
    def f():
        s.nav("settings")
        with p.expect_download() as d: p.click("#export-xlsx"); s.vis("#confirm-dialog") and s.confirm(True)
        b=open(d.value.path(),"rb").read(); return [d.value.suggested_filename.endswith(".xlsx"),len([n for n in zipfile.ZipFile(io.BytesIO(b)).namelist() if "worksheets/sheet" in n])]
    T("Excel indir: geçerli dosya, sayfa sayısı",[True,32],f)
    def f():
        s.nav("settings")
        with p.expect_download() as d: p.click("#export-json"); s.confirm(True)
        global exported; exported=open(d.value.path(),"rb").read(); return len(json.loads(exported)["tables"]["transactions"] if "tables" in json.loads(exported) else json.loads(exported)["transactions"])==len(TX())
    T("JSON dışa aktar",True,f)
    def f():
        s.nav("settings"); p.click("#backup-now"); s.idle(); c=len(TX()); entry(amount="3",category=EXP[0],account=A(B)["id"],description="yedekten sonra"); save(); s.nav("settings"); s.aria("yedeğini geri yükle$").click(); q=s.confirm(False); a=len(TX())-c; s.aria("yedeğini geri yükle$").click(); p.on("dialog",lambda d:d.accept()); s.confirm(True); p.wait_for_selector("#login",state="visible",timeout=15000); s.login("Ada"); return [a,len(TX())-c]
    T("Yedekten geri yükle: Vazgeç değiştirmez, Devam et döner",[1,0],f)
    def f():
        c=len(TX()); entry(amount="3",category=EXP[0],account=A(B)["id"],description="dosyadan önce"); save(); s.nav("settings"); p.set_input_files("#restore-file",{"name":"y.json","mimeType":"application/json","buffer":exported}); s.confirm(True); p.wait_for_selector("#login",state="visible",timeout=15000); s.login("Ada"); return len(find("dosyadan önce"))
    T("Dosyadan geri yükle (JSON)",0,f)
    def f(): s.nav("settings"); p.set_input_files("#restore-file",{"name":"y.json","mimeType":"application/json","buffer":b"{bozuk"}); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); return [s.vis("#login"),len(TX())>1000]
    T("Bozuk dosya: oturum ve kayıtlar durur",[False,True],f)
    def f():
        s.nav("settings"); n=p.locator("#backup-rows tr").count(); s.aria("yedeğini sil$").click(); s.confirm(False); a=p.locator("#backup-rows tr").count(); s.aria("yedeğini sil$").click(); s.confirm(True); return [a-n,p.locator("#backup-rows tr").count()-n]
    T("Yedek sil: Vazgeç korur, Devam et siler",[0,-1],f)
    def f(): s.nav("settings"); p.select_option("#session-minutes","15"); s.idle(); a=ST()["household"]["session_minutes"]; p.click("#toggle-goals"); s.idle(); return [a,p.locator('.nav-link[data-page=goals]').is_hidden()]
    T("Oturum süresi ve sayfa gizleme",[15,True],f)
    def f():
        s.nav("me"); p.fill("#pin-current","test-ada-1"); p.fill("#pin-new","yeni-sifre-9"); p.click("#pin-save"); s.idle(); SEC["Ada"]="yeni-sifre-9"; p.click("#logout"); p.wait_for_selector("#login",state="visible"); s.login("Ada"); return s.vis(".page.active")
    T("Kendi şifresini değiştir, çık, yeni şifreyle gir",True,f)
    def totp(sec,t=None):
        import base64 as b; k=b.b32decode(sec+"="*(-len(sec)%8)); c=int((t or time.time())//30); h=hmac.new(k,struct.pack(">Q",c),hashlib.sha1).digest(); o=h[-1]&15; return str((struct.unpack(">I",h[o:o+4])[0]&0x7fffffff)%1000000).zfill(6)
    def f():
        global sec2; s.nav("me"); p.click("#second-factor-open"); p.fill("#second-password",SEC["Ada"]); p.click("#second-submit"); p.wait_for_selector("#second-key",state="visible"); sec2=re.sub(r"\s","",s.txt("#second-key")); p.click("#second-submit") if not s.vis("#second-code") else None; p.fill("#second-code",totp(sec2)); p.click("#second-submit"); p.wait_for_selector("#second-backup",state="visible"); n=p.locator("#second-backup li").count(); p.click("#second-close"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); return n>=5
    T("İki adımlı girişi aç: QR, kod, yedek kodlar",True,f)
    def f():
        p.click("#logout"); p.wait_for_selector("#login",state="visible"); p.locator("#login-members button").filter(has_text="Ada").first.click(); p.fill("#login-pin",SEC["Ada"]); p.click("#login-form button[type=submit]"); p.wait_for_selector("#login-otp",state="visible"); p.fill("#login-otp","000000"); p.click("#login-otp-form button[type=submit]"); s.idle(); e=s.vis("#login-error"); time.sleep(31-time.time()%30); p.fill("#login-otp",totp(sec2)); p.click("#login-otp-form button[type=submit]"); p.wait_for_selector(".page.active",state="visible"); return e
    T("İki adımlı giriş: yanlış kod reddedilir, doğru kod girer",True,f)
    def f():
        s.nav("me"); p.check("#sharing") if not p.is_checked("#sharing") else p.uncheck("#sharing"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); return toast()!=""
    T("Paylaşım anahtarı kaydolur ve bildirir",True,f)
    def f():
        entry(amount="44",category=EXP[0],account=A(B)["id"],description="Bağlantısız"); s.ctx.set_offline(True); p.click("#transaction-form button[type=submit]"); p.wait_for_timeout(500); a=op(),p.input_value("#transaction-description"),toast()[:16]; s.ctx.set_offline(False); c=len(find("Bağlantısız")); p.click("#transaction-form button[type=submit]"); s.idle(); return [a[0],a[1],a[2],c,len(find("Bağlantısız"))]
    T("Bağlantı kesikken kaydet: form korunur; bağlantı gelince tek kayıt",[True,"Bağlantısız","Kaydedilemedi: S",0,1],f)
    def f():
        # server saved but the answer is lost; user presses save again
        st={"n":0}
        def h(r):
            if r.request.method=="POST" and st["n"]==0: st["n"]=1; r.fetch(); r.abort()
            else: r.continue_()
        p.route("**/api/transactions",h); entry(amount="45",category=EXP[0],account=A(B)["id"],description="Yanıtı kayıp"); p.click("#transaction-form button[type=submit]"); p.wait_for_timeout(600); a=op(); 
        if a: p.click("#transaction-form button[type=submit]"); p.wait_for_timeout(300); q=s.vis("#confirm-dialog") and s.confirm(False); s.idle()
        p.unroute("**/api/transactions"); return [st["n"],len(find("Yanıtı kayıp"))]
    T("Sunucu kaydetti ama yanıt kayboldu, kullanıcı yeniden bastı: tek kayıt",[1,1],f)
    def f():
        entry(amount="20",category=EXP[0],account=A(B)["id"],description="İki sekme"); save(); q=s.ctx.new_page(); q.set_default_timeout(6000); q.goto(f"http://127.0.0.1:{port}/"); q.wait_for_selector(".page.active",state="visible"); q.wait_for_load_state("networkidle"); q.evaluate("showPage('transactions')"); n=lambda pg:pg.get_by_role("button",name=re.compile("^İki sekme işlemini düzenle")).first
        s.nav("transactions"); n(p).click(); n(q).click(); p.fill("#transaction-amount","21"); save(); q.fill("#transaction-amount","99"); q.click("#transaction-form button[type=submit]"); q.wait_for_timeout(600); o=q.evaluate("document.querySelector('#transaction-dialog').open"); t=q.locator("#toast").inner_text(); a=find("İki sekme")[0]["amount_minor"]; q.close(); return [a,o,bool(t)]
    T("İki sekme: eski formdaki değişiklik yeni kaydı ezmez",[2100,True,True],f)
    def f():
        q=s.ctx.new_page(); q.set_default_timeout(6000); q.goto(f"http://127.0.0.1:{port}/"); q.wait_for_selector(".page.active",state="visible"); q.wait_for_load_state("networkidle"); q.evaluate("showPage('transactions')"); s.nav("transactions"); press("^İki sekme işlemini sil"); s.confirm(True); q.get_by_role("button",name=re.compile("^İki sekme işlemini sil")).first.click(); q.click("#confirm-accept"); q.wait_for_timeout(600); t=q.locator("#toast").inner_text(); q.close(); return ["zaten silinmiş" in t,len(find("İki sekme"))]
    T("İki sekme: silinmiş kaydı ikinci kez silme",[True,0],f)
    def f():
        s.nav("reports"); p.select_option("#report-year","2024"); s.idle(); a=s.txt("#report-income"); 
        def h(r):
            if "2025" in r.request.url: time.sleep(1.2)
            r.continue_()
        p.route(re.compile(r"/api/reports/\d+$"),h); p.select_option("#report-year","2025"); p.wait_for_timeout(50); p.select_option("#report-year","2024"); p.wait_for_timeout(2600); p.unroute(re.compile(r"/api/reports/\d+$")); return [s.txt("#report-income")==a,p.input_value("#report-year"),"2024" in s.txt("#report-title")]
    T("Geciken 2025 raporu, sonradan seçilen 2024'ün üstüne yazmaz",[True,"2024",True],f)
    def f():
        s.nav("transactions"); s.nav("reports"); p.go_back(); s.idle(); a=p.evaluate("document.querySelector('.page.active').id"); p.reload(); s.idle(); return [a,p.evaluate("document.querySelector('.page.active').id")]
    T("Tarayıcıda Geri ve Yenile aynı sayfada kalır",["page-transactions","page-transactions"],f)
    def f():
        s.nav("overview"); r=[]
        for m in("2023-12","2024-02","2027-02"): p.fill("#month-select",m); p.dispatch_event("#month-select","change"); s.idle(); r.append([s.txt("#income-value"),len(s.broken())])
        return [r[0][0].endswith("0,00"),r[1][0]!=r[0][0],r[2][0].endswith("0,00"),sum(x[1] for x in r)]
    T("Ay geçişi: veri öncesi boş ay, 29 günlük şubat, ileri boş ay",[True,True,True,0],f)
    def f():
        s.nav("settings"); p.select_option("#settings-language","en"); p.wait_for_load_state("load"); s.idle(); a="Transactions" in p.locator("#main-nav").text_content() and p.get_attribute("#export-xlsx","href").endswith("?lang=en"); p.select_option("#settings-language","tr"); p.wait_for_load_state("load"); s.idle(); return [a,"İşlemler" in p.locator("#main-nav").text_content()]
    T("Dil İngilizceye ve Türkçeye geçer",[True,True],f)
    def f():
        s.nav("settings"); p.click("#demo-open"); s.idle(); s.vis("#confirm-dialog") and s.confirm(True); p.wait_for_timeout(2500); s.idle(); return s.vis("#demo-banner") or s.vis("#login")
    T("Demo verisini aç",True,f)
if part=="e":
    s1=ST(); mem={m["name"]:m["id"] for m in s1["members"]}; cat={c["name"]:c["id"] for c in s1["categories"]}; ac={a["name"]:a["id"] for a in s1["accounts"]}; tx=TX(); s.nav("transactions")
    combos=[dict(scope="all"),dict(scope="all",member="Bora"),dict(scope="all",account="Ceren Kart 2"),dict(scope="all",category="Mutfak"),dict(scope="all",type="income"),dict(scope="all",type="refund"),dict(scope="all",member="Ada",type="expense",category="Faturalar"),dict(scope="all",account="Ortak Kasa",type="transfer"),dict(scope="all",member="Deniz",account="Deniz Kart 1",category="Kişisel Bakım"),dict(scope="range",**{"from":"2024-02-01","to":"2024-02-29"}),dict(scope="range",member="Ceren",**{"from":"2025-12-15","to":"2026-01-15"}),dict(scope="all",member="Ada",account="Bora Kart 1"),dict(scope="all",account="Ada USD")]
    for c in combos:
        def f(c=c):
            s.nav("transactions"); p.evaluate("setFilter({})")
            for k,v in c.items():
                v={"member":mem,"account":ac,"category":cat}.get(k,{}).get(v,v); e=p.locator("#filter-"+k)
                if not e.is_visible(): p.click("#filter-toggle") if p.locator("#filter-toggle").is_visible() else None
                e.select_option(str(v)) if e.evaluate("e=>e.tagName")=="SELECT" else e.fill(str(v))
            s.idle(); t=s.txt("#transaction-data-source"); n=int(re.match(r"([\d.]+)",t)[1].replace(".","")) if re.match(r"[\d.]+",t) else 0
            w=[x for x in tx if (not c.get("member") or x["member_id"]==mem[c["member"]]) and (not c.get("account") or ac[c["account"]] in(x["account_id"],x["target_account_id"])) and (not c.get("category") or x["category_id"]==cat[c["category"]]) and (not c.get("type") or (x["transaction_type"]=="expense" and x["amount_minor"]<0 if c["type"]=="refund" else x["transaction_type"]==c["type"])) and (not c.get("from") or c["from"]<=x["transaction_date"]<=c["to"])]
            h=re.search(r"(?:harcama|iade) ([-−]?)₺([\d.,]+)",t); e=sum(x["amount_minor"] for x in w if x["transaction_type"]=="expense"); g=(int(h[2].replace(".","").replace(",",""))*(-1 if h[1] else 1)) if h else 0
            return [n==len(w),g==e,n if n!=len(w) else "",g if g!=e else ""]
        T("Filtre: "+", ".join(f"{k}={v}" for k,v in c.items()),[True,True,"",""],f)
    def f():
        p.evaluate("setFilter({})"); p.evaluate("()=>{const e=document.getElementById('filter-scope');e.value='all';e.dispatchEvent(new Event('input',{bubbles:true}));const t=document.getElementById('filter-text');for(const v of ['m','ma','mar','mark','market','']){t.value=v;t.dispatchEvent(new Event('input',{bubbles:true}))}}"); s.idle(); return int(re.match(r"([\d.]+)",s.txt("#transaction-data-source"))[1].replace(".",""))==len(tx)
    T("Hızlı yazılan arama: son metnin sonucu kalır",True,f)
    def sel(): return p.input_value("#transaction-account"),(p.locator("#transaction-account option:checked").inner_text() if p.input_value("#transaction-account") else "")
    for ty,nm in(("expense","Gider"),("income","Gelir"),("transfer","Transfer")):
        def f(ty=ty): entry(type=ty,member=1,account=ac[B]); p.select_option("#transaction-member","2"); return sel()[1]
        T(f"{nm} formu: üye Ada'dan Bora'ya değişince Ada'nın hesabı seçili kalmaz","",lambda f=f:(lambda r:"" if r!=B else r)(f()))
    def f(): entry(type="expense",member=1,account=ac["Ortak Kasa"]); p.select_option("#transaction-member","2"); return sel()[1]
    T("Üye değişince ortak kasa seçimi korunur","Ortak Kasa",f)
    def f(): s.nav("goals"); p.click("#add-goal"); p.select_option("#settings-goal-member","1"); o=[x for x in p.locator("#settings-goal-account option").all_inner_texts()]; p.select_option("#settings-goal-member","2"); return [any("Bora" in x for x in o),any("Ada" in x for x in p.locator("#settings-goal-account option").all_inner_texts())]
    T("Hedef formu: hesap listesi seçilen üyeye göre değişir",[False,False],f)
    def f(): s.nav("investments"); p.click("#add-asset"); p.select_option("#asset-owner","1"); a=p.locator("#asset-account option").all_inner_texts(); p.select_option("#asset-owner","2"); b=p.locator("#asset-account option").all_inner_texts(); return [any("Bora" in x for x in a),any("Ada" in x for x in b)]
    T("Varlık formu: bağlı hesap listesi sahibine göre değişir",[False,False],f)
    def f(): s.nav("cards"); c=next(a for a in ST()["accounts"] if a["kind"]=="kredi_karti" and a["owner_member_id"]==2 and a["balance_minor"]<0); p.evaluate("id=>payCard(settings.accounts.find(a=>a.id===id))",c["id"]); return [x for x in p.locator("#pay-card-source option").all_inner_texts() if "Ada" in x or "Ceren" in x]
    T("Bora'nın kart ödemesinde başka üyenin kişisel hesabı çıkmaz",[],f)
    def f():
        c=len(TX()); b=bal("Ortak Kasa"); s.nav("kasa"); press("^Ada için kasaya katkı ekle"); p.fill("#transaction-amount",""); p.click("#transaction-form button[type=submit]"); s.idle(); a=op(); p.fill("#transaction-amount","99.999.999"); p.select_option("#transaction-account",str(ac[B])); p.click("#transaction-form button[type=submit]"); s.idle(); return [a,op(),len(TX())-c,bal("Ortak Kasa")-b]
    T("Kasaya katkı: boş ve yetersiz tutar kaydolmaz",[True,True,0,0],f)
    def f(): s.nav("kasa"); b=bal("Ortak Kasa"); c=len(TX()); p.click("#open-distribute"); p.locator("#distribute-rows input").first.fill("9.999.999"); p.click("#distribute-save"); s.idle(); return [op("#distribute-dialog"),len(TX())-c,bal("Ortak Kasa")-b]
    T("Kalanı dağıt: yetersiz bakiye kaydolmaz",[True,0,0],f)
    def f(): s.nav("cards"); c=next(a for a in ST()["accounts"] if a["kind"]=="kredi_karti" and a["owner_member_id"]==1 and a["balance_minor"]<0); n=len(TX()); p.evaluate("id=>payCard(settings.accounts.find(a=>a.id===id))",c["id"]); p.fill("#pay-card-amount",""); p.click("#pay-card-form button[type=submit]"); s.idle(); return [op("#pay-card-dialog"),len(TX())-n]
    T("Kart ödemesi: boş tutar kaydolmaz",[True,0],f)
if part=="d":
    # Tam yetkili (Bora): forms
    s.ctx.close(); s=P(pw,port,vp); s.login("Bora"); p=s.p; MB="Bora Banka"
    def f(): b=bal(MB); entry(amount="12,34",category=EXP[0],account=A(MB)["id"],description="Bora QA"); save(); s.nav("transactions"); press("^Bora QA işlemini düzenle"); p.fill("#transaction-amount","20"); save(); press("^Bora QA işlemini sil"); s.confirm(True); press("^Geri al$"); return [bal(MB)-b,len(find("Bora QA"))]
    T("Tam yetkili: ekle, düzenle, sil, geri al",[-2000,1],f)
    def f(): s.nav("plan"); p.click("#category-note"); p.fill("#settings-name","Bora kat"); p.fill("#settings-group","İstekler"); save("#settings-form button[type=submit]"); press("^Bora kat kategorisini düzenle"); p.click("#settings-delete"); s.confirm(True); return any(c["name"]=="Bora kat" for c in ST()["categories"])
    T("Tam yetkili: kategori ekle ve sil",False,f)
    def f(): s.nav("scenarios"); p.click("#scenario-new"); p.fill("#scenario-name","Bora sen"); p.fill("#scenario-drop","20"); save("#scenario-form button[type=submit]"); return any(x["name"]=="Bora sen" for x in ST()["scenarios"])
    T("Tam yetkili: senaryo ekle",True,f)
    def f(): s.nav("goals"); p.click("#add-goal"); p.fill("#settings-name","Bora hedef"); p.fill("#settings-goal-target","100"); save("#settings-form button[type=submit]"); return any(x["name"]=="Bora hedef" for x in ST()["goals"])
    T("Tam yetkili: hedef ekle",True,f)
    def f(): s.nav("investments"); p.click("#add-asset"); p.fill("#asset-name","Bora fon"); p.fill("#first-quantity","1"); p.fill("#first-price","10"); save("#invest-form button[type=submit]"); return op("#invest-dialog")
    T("Tam yetkili: varlık ekle",False,f)
    def f():
        s.nav("kasa"); k=bal("Ortak Kasa"); press("^Bora için kasaya katkı ekle"); o=[x for x in p.locator("#transaction-account option").all_inner_texts()]; p.select_option("#transaction-account",str(A(MB)["id"])); p.fill("#transaction-amount","99.999.999"); p.click("#transaction-form button[type=submit]"); s.idle(); e=op(),bal("Ortak Kasa")-k; p.fill("#transaction-amount","10"); save(); return [any("Ada" in x or "Ceren" in x for x in o),e[0],e[1],bal("Ortak Kasa")-k]
    T("Tam yetkili: kasaya katkıda yalnız kendi hesabı; yetersiz bakiye kaydolmaz; 10 TL işler",[False,True,0,1000],f)
    def f(): return [s.p.locator('.nav-link[data-page=settings]').is_hidden(),s.ctx.request.get(f"http://127.0.0.1:{port}/api/export").status]
    T("Tam yetkili: Ayarlar ve dışa aktarma kapalı",[True,403],f)
    def f(): s.nav("members"); p.click("#account-note"); p.fill("#settings-name","Bora yeni"); save("#settings-form button[type=submit]"); return any(a["name"]=="Bora yeni" for a in ST()["accounts"])
    T("Tam yetkili: hesap ekle",True,f)
print("@@SUM",json.dumps(dict(k=f"form-{part}-{vp}",ok=sum(r["status"]=="PASS" for r in ROWS),n=len(ROWS),probs=s.probs[:10]),ensure_ascii=False)); s.ctx.close(); pw.stop(); S.stop()
