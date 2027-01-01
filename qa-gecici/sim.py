"""36 months synthetic household, 2024-01..2026-12, via HTTP, with an independent oracle."""
import sys, random, json, calendar, time, shutil, os, pickle
from datetime import date, timedelta
from lib import *
R=random.Random(20270101); D="/home/user/qa/data/sim"
shutil.rmtree(D,ignore_errors=True)
S=Srv(D,8771,"2024-01-01",env={"QUIET":"1"}); A=Cl(8771); res=Res("/home/user/qa/out/sim.json")
t0=time.time()
post=[]   # (date, account, signed minor)
tx=[]     # dict rows
A("POST","/api/admin",{"name":"Ada","password":"test-ada-1"})
A("PUT","/api/household",{"name":"Deneme Ailesi","setup_completed":True,"currency":"TRY"})
st=A("GET","/api/settings"); ada=st["viewer_id"]; roles={r["name"]:r["id"] for r in st["roles"]}; cats={c["name"]:c["id"] for c in st["categories"]}
M={"Ada":ada}
A("PUT",f"/api/members/{ada}",{"monthly_income_minor":9000000,"income_from":"2024-01"})
for n,inc,role in (("Bora",7500000,"Tam yetkili"),("Ceren",5500000,"Üye"),("Deniz",0,"Sınırlı üye")):
    M[n]=A("POST","/api/members",{"name":n,"monthly_income_minor":inc,"role_id":roles[role]})["id"]
cats["Faiz ve Ücret"]=A("POST","/api/categories",{"name":"Faiz ve Ücret","group_name":"Temel İhtiyaçlar","behavior":"expense","rate_bp":0,"is_family":False})["id"]
ACC={}; OPEN={}; CARD={}
def acc(name,kind,owner,bal,**k):
    ACC[name]=A("POST","/api/accounts",{"name":name,"kind":kind,"owner_member_id":M.get(owner),"track_balance":True,"opening_balance_minor":bal,"opening_date":"2024-01-01",**k})["id"]; OPEN[name]=bal
acc("Ortak Kasa","ortak",None,5000000)
acc("Acil Durum","birikim",None,3000000,saving_category_id=cats["Sağlık ve Acil Durum"])
acc("Yatırım Hesabı","yatirim",None,2000000,saving_category_id=cats["Yatırım"])
TERMS=((31,10,10000000),(15,25,6000000),(1,11,4000000),(28,8,2500000))
for n,b1,b2 in (("Ada",4000000,20000000),("Bora",3000000,10000000),("Ceren",2000000,5000000),("Deniz",100000,500000)):
    acc(f"{n} Banka","banka",n,b1); acc(f"{n} Mevduat","birikim",n,b2)
    for i,(c,p,l) in enumerate(TERMS,1):
        nm=f"{n} Kart {i}"; acc(nm,"kredi_karti",n,0 if n=="Deniz" else -R.randrange(0,300000),statement_day=c,payment_day=p,credit_limit_minor=l if n!="Deniz" else l//5); CARD[nm]=(c,p)
inv={v:k for k,v in ACC.items()}
def dim(y,m,d): return date(y,m,min(d,calendar.monthrange(y,m)[1]))
def add_m(y,m,k): i=y*12+m-1+k; return i//12,i%12+1
def bal(a,day):
    return OPEN[a]+sum(x for d,n,x in post if n==a and d<=day)
def rec(day,kind,title,amt,who,account,cat=None,target=None,**k):
    b={"title":title,"transaction_date":day.isoformat(),"amount_minor":amt,"transaction_type":kind,"member_id":M[who],"account_id":ACC[account],**k}
    if cat: b["category_id"]=cats[cat]
    if target: b["target_account_id"]=ACC[target]
    r=A("POST","/api/transactions",b)
    n=k.get("installments",1)
    if n>1:
        each=amt//n
        for i in range(n):
            y,m=add_m(day.year,day.month,i); dd=dim(y,m,day.day); v=amt-each*(n-1) if i==0 else each
            post.append((dd,account,-v)); tx.append(dict(d=dd,k=kind,v=v,c=cat,w=who,a=account))
        return r
    s=1 if kind in("income","refund") else -1
    post.append((day,account,s*amt))
    if target: post.append((day,target,amt))
    tx.append(dict(d=day,k="expense" if kind=="refund" else kind,v=-amt if kind=="refund" else amt,c=cat,w=who,a=account,t=target,out=k.get("outside_budget",False)))
    return r
# recurring rules
rent=A("POST","/api/recurring",{"title":"Kira","amount_minor":1800000,"transaction_type":"expense","category_id":cats["Kira ve Aidat"],"member_id":ada,"account_id":ACC["Ortak Kasa"],"frequency":"monthly","next_date":"2024-01-31"})["id"]
net=A("POST","/api/recurring",{"title":"İnternet","amount_minor":45000,"transaction_type":"expense","category_id":cats["Faturalar"],"member_id":ada,"account_id":ACC["Ortak Kasa"],"frequency":"monthly","next_date":"2024-01-05"})["id"]
# investments
fund=A("POST","/api/assets",{"name":"Deneme Fonu","asset_type":"fon","currency":"TRY","account_id":ACC["Yatırım Hesabı"]})["id"]
etf=A("POST","/api/assets",{"name":"Dünya ETF","asset_type":"etf","currency":"USD","account_id":ACC["Yatırım Hesabı"]})["id"]
trades=[]  # asset,kind,date,qty_micro,price_minor,fee,fx,amount
def half(n,d):
    s=-1 if (n<0)!=(d<0) else 1; n,d=abs(n),abs(d); return s*((2*n+d)//(2*d))
def trade(asset,kind,day,qty=0,price=0,fee=0,fx=1000000,amount=0):
    b={"asset_id":asset,"trade_type":kind,"trade_date":day.isoformat(),"quantity_micro":qty,"price_minor":price,"fee_minor":fee,"amount_minor":amount}
    if asset==etf: b["fx_rate_micro"]=fx
    A("POST","/api/trades",b); trades.append((asset,kind,day,qty,price,fee,fx,amount))
    g=half(qty*price,10**6)
    c={"buy":-(g+fee),"sell":g-fee,"dividend":amount-fee,"fee":-amount}[kind]
    post.append((day,"Yatırım Hesabı",half(c*fx,10**6)))
goal1=A("POST","/api/goals",{"name":"Ada mevduat hedefi","member_id":ada,"target_minor":60000000,"target_date":"2027-06-01","account_id":ACC["Ada Mevduat"]})["id"]
goal2=A("POST","/api/goals",{"name":"Aile tatili","member_id":None,"target_minor":12000000,"target_date":"2027-07-15"})["id"]
goal2sum=0
interest_log=[]; late=[]; stmt_checks=[0,0]; errors=[]
def last_cut(c,today):
    d=dim(today.year,today.month,c)
    if d<today: return d
    y,m=add_m(today.year,today.month,-1); return dim(y,m,c)
def due_of(cut,p):
    d=dim(cut.year,cut.month,p)
    if d>cut: return d
    y,m=add_m(cut.year,cut.month,1); return dim(y,m,p)
def credits(a,after,upto): return sum(x for d,n,x in post if n==a and after<d<=upto and x>0)
def check_cards(today):
    s=A("GET","/api/settings"); by={x["id"]:x for x in s["accounts"]}
    for a in OPEN:
        e,o=bal(a,today),by[ACC[a]]["balance_minor"]; stmt_checks[0]+=1
        if e!=o: errors.append(("balance",today.isoformat(),a,e,o))
        if a in CARD:
            c,p=CARD[a]; k=by[ACC[a]]["card"]; cut=last_cut(c,today)
            debt=-bal(a,cut) if cut>=date(2024,1,1) else -OPEN[a]
            if cut<date(2024,1,1) and due_of(cut,p)<date(2024,1,1): debt=0
            stmt=max(0,debt); paid=min(stmt,credits(a,max(cut,date(2023,12,31)),today)); rem=stmt-paid; rem=min(rem,max(0,-e)); 
            exp=(cut.isoformat(),due_of(cut,p).isoformat(),stmt,rem)
            obs=(k["statement_date"],k["due_date"],k["statement_minor"],k["remaining_minor"]); stmt_checks[1]+=1
            if exp!=obs: errors.append(("card",today.isoformat(),a,exp,obs))
            fut=sum(t["v"] for t in tx if t["a"]==a and t["k"]=="expense" and t["d"]>today)
            if k["used_minor"]!=max(0,-e+fut): errors.append(("used",today.isoformat(),a,max(0,-e+fut),k["used_minor"]))
    return s
infl=1.0; jobless=lambda y,m: date(2025,7,1)<=date(y,m,1)<=date(2026,2,1)
start_dep=date(2024,1,1)
DEP={"Ada":(18000000,4200,365),"Bora":(9000000,4000,365),"Ceren":(4500000,3850,366),"Deniz":(400000,3000,360)}
acc_rows={x["id"]:x for x in A("GET","/api/settings")["accounts"]}
def set_rule(a,rule):
    row=next(x for x in A("GET","/api/settings")["accounts"] if x["id"]==ACC[a])
    A("PUT",f"/api/accounts/{ACC[a]}",{"interest":rule,"version":row["version"]} if "version" in row else {"interest":rule})
def dep_rules(s,e):
    for n,(P,r,b) in DEP.items():
        set_rule(f"{n} Mevduat",{"kind":"term_deposit","principal_minor":P,"annual_rate_bp":r,"start_date":s.isoformat(),"end_date":e.isoformat(),"day_basis":b,"withholding_bp":1500})
dep_rules(date(2024,1,1),date(2024,4,1))
CATS=["Kişisel Bakım","Tatil ve Eğlence","Dışarıda Yemek","Hobi/Spor Aktiviteleri","Ulaşım ve Araç","Mutfak","Evcil Hayvan","Özel Hedefler","Burs"]
fx=30000000; fundp=200
SALN={"Ada":9000000,"Bora":7500000,"Ceren":5500000}
for mi in range(36):
    y,m=add_m(2024,1,mi); d=lambda k:dim(y,m,k); infl*=1.02; raise_=1+0.35*(y-2024)
    S.set(d(1))
    if m==1 and y>2024:
        for n in SALN:
            if n=="Bora" and jobless(y,m): continue
            A("PUT",f"/api/members/{M[n]}",{"monthly_income_minor":int(SALN[n]*raise_),"income_from":f"{y}-01"})
    if (y,m)==(2025,7):
        row=next(x for x in A("GET","/api/settings")["members"] if x["id"]==M["Bora"])
        A("PUT",f"/api/members/{M['Bora']}",{"incomes":{"2025":[int(7500000*1.35)]*6+[1800000]*4+[0]*2}})
    if (y,m)==(2026,3): A("PUT",f"/api/members/{M['Bora']}",{"monthly_income_minor":8800000,"income_from":"2026-03"})
    # deposit interest at quarter start
    if m in (1,4,7,10) and mi:
        ps=dim(*add_m(y,m,-3),1); pe=d(1)
        for n,(P,r,b) in DEP.items():
            q=A("POST","/api/interest/quote",{"account_id":ACC[f"{n} Mevduat"],"category_id":cats["Ek gelir"]})
            days=(pe-ps).days; g=half(P*r*days,10000*b); w=half(g*1500,10000)
            if (q["gross_minor"],q["withholding_minor"],q["net_minor"])!=(g,w,g-w): errors.append(("deposit",str(pe),n,(g,w,g-w),q))
            A("POST","/api/interest/post",{"account_id":ACC[f"{n} Mevduat"],"category_id":cats["Ek gelir"],"fingerprint":q["fingerprint"],"confirmed":True})
            post.append((pe,f"{n} Mevduat",g-w)); tx.append(dict(d=pe,k="income",v=g-w,c="Ek gelir",w=n,a=f"{n} Mevduat",out=True)); interest_log.append((n,str(pe),g,w))
        if mi<33 or True: dep_rules(pe,dim(*add_m(y,m,3),1))
    # close previous year in mid January
    if m==1 and y>2024:
        S.set(d(3)); 
        sm=A("GET",f"/api/years/{y-1}/close")
        A("POST",f"/api/years/{y-1}/close",{})
        S.set(d(1))
    # income
    for n in ("Ada","Bora","Ceren"):
        if n=="Bora" and jobless(y,m):
            if (y,m)<(2025,11): rec(d(5),"income","İşsizlik ödeneği",1800000,n,f"{n} Banka","Düzenli gelir")
            continue
        v=int(SALN[n]*raise_) if n!="Bora" or (y,m)<(2026,3) else 8800000
        if n=="Ceren": v=int(v*R.uniform(.6,1.4))
        rec(d(1),"income","Maaş",v,n,f"{n} Banka","Düzenli gelir")
    if m==6: rec(d(15),"income","İkramiye",2500000,"Ada","Ada Banka","Ek gelir",outside_budget=True)
    # contributions
    for n,f in (("Ada",.45),("Bora",.40),("Ceren",.25)):
        amt=int(SALN[n]*raise_*f)//100*100
        if n=="Bora" and jobless(y,m): amt=200000
        S.set(d(5)); amt=min(amt,bal(f"{n} Banka",d(5)))
        if amt>0: rec(d(5),"transfer","Kasaya katkı",amt,n,f"{n} Banka",target="Ortak Kasa",contribution=True)
    rec(d(5),"transfer","Harçlık",int(400000*infl),"Deniz","Ortak Kasa",target="Deniz Banka")
    for t,c,v,k in (("Market","Mutfak",900000,7),("Market","Mutfak",850000,21),("Elektrik","Faturalar",180000,9),("Okul","Eğitim",220000,10)):
        rec(d(k),"expense",t,int(v*infl*R.uniform(.8,1.2)),R.choice(["Ada","Bora"]),"Ortak Kasa",c)
    if m%3==0:
        parts=[int(300000*infl),int(90000*infl),int(45050*infl)]
        A("POST","/api/transactions",{"title":"Büyük alışveriş","transaction_date":d(12).isoformat(),"transaction_type":"expense","member_id":ada,"account_id":ACC["Ortak Kasa"],"splits":[{"category_id":cats[c],"amount_minor":v} for c,v in zip(("Mutfak","Evcil Hayvan","Ev İçi Diğer Giderler"),parts)]})
        for c,v in zip(("Mutfak","Evcil Hayvan","Ev İçi Diğer Giderler"),parts):
            post.append((d(12),"Ortak Kasa",-v)); tx.append(dict(d=d(12),k="expense",v=v,c=c,w="Ada",a="Ortak Kasa"))
    # recurring via post
    for rid,day,v,c,t in ((net,d(5),45000,"Faturalar","İnternet"),(rent,d(31),1800000,"Kira ve Aidat","Kira")):
        r=A("POST",f"/api/recurring/{rid}/post",{})
        if r["occurrence"]!=day.isoformat(): errors.append(("recurring",str(day),t,str(day),r["occurrence"]))
        post.append((day,"Ortak Kasa",-v)); tx.append(dict(d=day,k="expense",v=v,c=c,w="Ada",a="Ortak Kasa"))
    # card spending
    for n,lo,hi,cnt in (("Ada",8000,90000,5),("Bora",30000,260000,7),("Ceren",15000,150000,6),("Deniz",3000,30000,4)):
        for _ in range(cnt):
            i=R.randint(1,4); rec(d(R.randint(1,31)),"expense",R.choice(["Kahve","Kıyafet","Sinema","Akaryakıt","Kitap"]),int(R.randint(lo,hi)*infl),n,f"{n} Kart {i}",R.choice(CATS[:5] if n=="Deniz" else CATS))
    if mi%4==1: rec(d(14),"expense","Telefon",int(2400000*R.uniform(.8,1.2)),"Ceren",f"Ceren Kart {1+mi%3}","Kişisel Bakım",installments=R.choice([3,6,9,12]))
    if mi%5==2:
        r=rec(d(8),"expense","Ayakkabı",300000,"Ada","Ada Kart 2","Kişisel Bakım"); rec(d(18),"refund","Ayakkabı iadesi",120000,"Ada","Ada Kart 2","Kişisel Bakım",refund_of=r["id"])
    # savings & investments
    S.set(d(28))
    k=bal("Ortak Kasa",d(28))-2500000
    if k>1000000:
        half_=k//2//100*100
        A("POST","/api/kasa/distribute",{"source_account_id":ACC["Ortak Kasa"],"date":d(28).isoformat(),"items":[{"category_id":cats["Sağlık ve Acil Durum"],"account_id":ACC["Acil Durum"],"amount_minor":half_},{"category_id":cats["Yatırım"],"account_id":ACC["Yatırım Hesabı"],"amount_minor":half_}]})
        for t in("Acil Durum","Yatırım Hesabı"): post.append((d(28),"Ortak Kasa",-half_)); post.append((d(28),t,half_)); tx.append(dict(d=d(28),k="transfer",v=half_,c=None,w="Ada",a="Ortak Kasa",t=t))
    fx=int(fx*1.012); fundp=int(fundp*1.03+1)
    A("POST","/api/fx",{"currency":"USD","rate_date":d(28).isoformat(),"rate_micro":fx})
    A("POST","/api/prices",{"asset_id":fund,"price_date":d(28).isoformat(),"price_minor":fundp})
    A("POST","/api/prices",{"asset_id":etf,"price_date":d(28).isoformat(),"price_minor":10000+mi*150})
    cash=bal("Yatırım Hesabı",d(28))
    if cash>1000000:
        trade(fund,"buy",d(28),qty=(cash//3)*10**6//fundp//10**6*10**6,price=fundp,fee=500)
        trade(etf,"buy",d(28),qty=half((cash//4)*10**12,fx*(10000+mi*150)),price=10000+mi*150,fee=100,fx=fx)
    if mi%9==8: trade(fund,"sell",d(28),qty=sum(t[3]*(1 if t[1]=="buy" else -1) for t in trades if t[0]==fund and t[1] in("buy","sell"))//5,price=fundp,fee=700); trade(etf,"dividend",d(28),amount=1234,fee=34,fx=fx)
    if mi%2==0: A("POST","/api/goal_entries",{"goal_id":goal2,"amount_minor":250000,"entry_date":d(20).isoformat()}); goal2sum+=250000
    if mi==20: A("POST","/api/goal_entries",{"goal_id":goal2,"amount_minor":-700000,"entry_date":d(21).isoformat()}); goal2sum-=700000
    # card payments at due dates falling in this month (sorted by day)
    pays=sorted((p,f"{n} Kart {i+1}",n,c) for n in M for i,(c,p,_) in enumerate(TERMS))
    for p,a,n,c in pays:
        day=d(p); S.set(day); cut=last_cut(c,day)
        debt=-(bal(a,cut) if cut>=date(2024,1,1) else OPEN[a]); rem=max(0,min(debt-credits(a,max(cut,date(2023,12,31)),day),-bal(a,day)))
        if rem<=0: continue
        src=f"{n} Banka"; have=bal(src,day); want=rem
        if n=="Bora" and jobless(y,m): want=int(rem*.3)
        if n=="Bora" and (y,m)==(2025,8) and a.endswith("1"): want=0
        want=min(want,have)
        if want<=0: late.append((str(day),a,rem)); continue
        rec(day,"transfer","Kart ödemesi",want,n,src,target=a,card_payment=True)
        if want<rem: late.append((str(day),a,rem-want))
    # late interest for Bora Kart 1 from day after due(10) to cut (month end) during unemployment
    if jobless(y,m):
        a="Bora Kart 1"; sdt=d(11); edt=d(31); S.set(sdt)
        acc1=next(x for x in A("GET","/api/settings")["accounts"] if x["id"]==ACC[a]); k1=acc1["card"]
        owed=k1["remaining_minor"]
        prev=sum(v for (aa,pd,v) in [z for z in interest_log if z[0]==a] if pd<=k1["statement_date"]) if False else sum(z[2] for z in interest_log if z[0]==a and z[1]<=k1["statement_date"])
        P=max(0,owed-prev)
        if P>0:
            set_rule(a,{"kind":"card_late","principal_minor":P,"annual_rate_bp":5100,"start_date":sdt.isoformat(),"end_date":edt.isoformat(),"day_basis":360,"withholding_bp":0})
            rec(d(20),"transfer","Ara ödeme",10000,"Bora","Bora Banka",target=a) if bal("Bora Banka",d(20))>10000 else None
            S.set(edt)
            q=A("POST","/api/interest/quote",{"account_id":ACC[a],"category_id":cats["Faiz ve Ücret"]})
            pr=P; w=0
            for i in range((edt-sdt).days):
                dd=sdt+timedelta(days=i)
                if i: pr=max(0,pr-sum(x for d_,n_,x in post if n_==a and d_==dd and x>0))
                w+=pr
            g=half(w*5100,10000*360)
            if q["net_minor"]!=g: errors.append(("late",str(edt),a,g,q["net_minor"]))
            A("POST","/api/interest/post",{"account_id":ACC[a],"category_id":cats["Faiz ve Ücret"],"fingerprint":q["fingerprint"],"confirmed":True})
            post.append((edt,a,-g)); tx.append(dict(d=edt,k="expense",v=g,c="Faiz ve Ücret",w="Bora",a=a)); interest_log.append((a,str(edt),g))
    # checks at 4 points of month
    for k in (3,12,26,31): S.set(d(k)); check_cards(d(k))
T=date(2027,1,1); S.set(T)
final=check_cards(T)
print("seconds",round(time.time()-t0,1),"tx",len(tx),"api tx",len(A("GET","/api/transactions")),"errors",len(errors),"late",len(late),"checks",stmt_checks,"interest",len(interest_log))
for e in errors[:15]: print(e)
pickle.dump(dict(post=post,tx=tx,ACC=ACC,OPEN=OPEN,CARD=CARD,M=M,cats=cats,trades=trades,fund=fund,etf=etf,goal1=goal1,goal2=goal2,goal2sum=goal2sum,late=late,interest=interest_log,errors=errors,checks=stmt_checks,rent=rent,net=net,roles=roles),open("/home/user/qa/out/sim.pkl","wb"))
S.stop()
