import pickle, shutil
from lib import *
P=pickle.load(open("/home/user/qa/out/sim.pkl","rb")); ACC,M,cats=(P[k] for k in("ACC","M","cats"))
D="/home/user/qa/data/uibase"; shutil.rmtree(D,ignore_errors=True); shutil.copytree("/home/user/qa/data/sim",D)
S=Srv(D,8790,"2027-01-01",env={"QUIET":"1"}); A=Cl(8790); A.login(M["Ada"],"test-ada-1")
u=A("POST","/api/accounts",{"name":"Ada USD","kind":"banka","owner_member_id":M["Ada"],"track_balance":True,"currency":"USD","opening_balance_minor":0,"opening_date":"2026-01-01"})["id"]
A("POST","/api/transactions",{"title":"Dolar alımı","transaction_date":"2026-12-28","amount_minor":4230000,"transaction_type":"transfer","member_id":M["Ada"],"account_id":ACC["Ada Banka"],"target_account_id":u,"source_native_minor":4230000,"target_native_minor":100000,"transfer_rate_micro":23641,"transfer_rate_date":"2026-12-28","target_reporting_rate_micro":42300000,"target_reporting_rate_date":"2026-12-28"})
for n,pin in (("Bora","1111"),("Ceren","2222"),("Deniz","3333")):
    c=A("POST",f"/api/members/{M[n]}/code",{})["code"]; Cl(8790)("POST","/api/session",{"member_id":M[n],"code":c,"new_pin":pin})
Cl(8790)("POST","/api/join",{"name":"Hala Gül","pin":"5555"})
S.stop(); print("ok")
