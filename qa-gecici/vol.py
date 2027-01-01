import sqlite3,shutil,time,json
from lib import *
D="/home/user/qa/data/vol"; shutil.rmtree(D,ignore_errors=True); shutil.copytree("/home/user/qa/data/sim",D)
c=sqlite3.connect(D+"/aile-butcesi.sqlite3"); cols=[r[1] for r in c.execute("PRAGMA table_info(transactions)")]
trig=c.execute("select name,sql from sqlite_master where type='trigger' and tbl_name='transactions'").fetchall()
for n,_ in trig: c.execute(f"DROP TRIGGER {n}")
keep=[x for x in cols if x!="id"]
before=c.execute("select count(*) from transactions").fetchone()[0]
q=",".join(keep)
for k in range(9): c.execute(f"INSERT INTO transactions({q}) SELECT {q} FROM transactions WHERE id<=(SELECT max(id) FROM transactions)/{k+1} AND transaction_type='expense' AND coalesce(installment_group_id,0)=0" if "installment_group_id" in keep else f"INSERT INTO transactions({q}) SELECT {q} FROM transactions WHERE transaction_type='expense' LIMIT 1900")
for _,s in trig: c.execute(s)
c.commit(); n=c.execute("select count(*) from transactions").fetchone()[0]; c.close()
S=Srv(D,8795,"2027-01-01",env={"QUIET":"1"}); A=Cl(8795); A.login(1,"test-ada-1"); r={"rows":n,"boot_s":round(S.boot,2)}
for p in("/api/settings","/api/transactions","/api/reports/2026","/api/net-worth"):
    t=[]
    for i in range(5): a=time.time(); st,b,h=A.raw("GET",p); t.append((time.time()-a)*1000)
    r[p]=(st,round(sorted(t)[2]),len(b))
print(before,r); json.dump(r,open("/home/user/qa/out/vol.json","w")); S.stop()
