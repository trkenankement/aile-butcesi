import sys,shutil,json,re
from playwright.sync_api import sync_playwright
import pwlib
from pwlib import *
port=int(sys.argv[1]); pw=sync_playwright().start(); S=server(port,auto=1); s=P(pw,port,"telefon"); s.login("Ada"); p=s.p
p.evaluate("""()=>{window.ev=[];for(const t of ['pointerdown','click'])document.addEventListener(t,e=>{ev.push(t+':'+(e.target.closest('button')?.dataset.page||e.target.closest('button')?.id||e.target.className||e.target.tagName)+'@'+Math.round(e.clientX)+','+Math.round(e.clientY))},true);const o=showPage;window.showPage=function(...a){ev.push('showPage:'+a[0]);return o.apply(this,a)}}""")
A=lambda n:next(a for a in s.api("/api/settings")["accounts"] if a["name"]==n)
act=lambda:p.evaluate("[document.querySelector('.page.active').id,document.getElementById('sidebar').classList.contains('more-open'),document.getElementById('toast')?.checkVisibility(),ev.splice(0)]")
def go(pg):
    l=p.locator(f'.nav-link[data-page="{pg}"]'); v=l.is_visible()
    if not v: p.click("#nav-more")
    a=act(); l.click(); s.idle(); print("@@ST",pg,"görünür" if v else "diğer",a,act(),flush=True)
for w in(0,0,1500,6000):
    go("cards"); c=next(a for a in s.api("/api/settings")["accounts"] if a["kind"]=="kredi_karti" and a["owner_member_id"]==1 and a["balance_minor"]<-20000); p.evaluate("id=>payCard(settings.accounts.find(a=>a.id===id))",c["id"]); p.select_option("#pay-card-source",str(A("Ada Banka")["id"])); p.fill("#pay-card-amount","1"); p.click("#pay-card-form button[type=submit]"); s.idle(); p.wait_for_timeout(w); print("@@ST ödendi, bekleme",w,act()); go("goals")
for a in("goals","plan","calendar","me","goals"): go("cards"); go(a)
S.stop()
