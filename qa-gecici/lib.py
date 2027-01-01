import http.client, json, subprocess, time, os, socket, random
PY="/home/user/qa/venv/bin/python"; SRC=os.environ.get("QA_SRC","/home/user/qa/src")
class Srv:
    def __init__(s, data, port, day=None, auto=None, env=None):
        s.data, s.port = data, port; os.makedirs(data, exist_ok=True)
        s.cf = data.rstrip("/")+".clock"
        if day: s.set(day)
        s.auto, s.env = auto, env or {}
        s.start()
    def set(s, day):
        with open(s.cf+".t","w") as f: f.write(str(day))
        os.replace(s.cf+".t", s.cf)
    def start(s):
        e={**os.environ,"AILE_BUTCESI_MARKET":"0","AILE_BUTCESI_PORT":str(s.port),"AILE_BUTCESI_DATA_DIR":s.data,"PYTHONDONTWRITEBYTECODE":"1",**s.env}
        import socket as k
        q=k.socket(); q.setsockopt(k.SOL_SOCKET,k.SO_REUSEADDR,1); q.bind(("127.0.0.1",s.port)); q.close()
        import atexit; atexit.register(lambda: s.p.poll() is None and s.p.terminate())
        s.log=open(s.data.rstrip("/")+".log","a")
        s.t0=time.time()
        s.p=subprocess.Popen([PY,"/home/user/qa/work/run_at.py",SRC,s.cf]+([str(s.auto)] if s.auto else []),env=e,stdout=s.log,stderr=s.log)
        for _ in range(200):
            try:
                c=http.client.HTTPConnection("127.0.0.1",s.port,timeout=5); c.request("GET","/api/health"); r=c.getresponse(); r.read()
                if r.status in (200,404,401): s.boot=time.time()-s.t0; return
            except OSError: time.sleep(.05)
            if s.p.poll() is not None: raise RuntimeError("server exited "+open(s.data.rstrip("/")+".log").read()[-500:])
        raise RuntimeError("no start")
    def stop(s, kill=False):
        (s.p.kill if kill else s.p.terminate)(); s.p.wait(30); s.log.close(); return s.p.returncode
class Cl:
    def __init__(s, port): s.port=port; s.cookie=None; s.c=None; s.last=None
    def raw(s, m, path, body=None, headers=None, ctype="application/json"):
        h=dict(headers or {})
        if s.cookie: h["Cookie"]=s.cookie
        if body is not None:
            if not isinstance(body,(bytes,)): body=json.dumps(body).encode()
            h["Content-Type"]=ctype
        for k in range(2):
            try:
                if s.c is None: s.c=http.client.HTTPConnection("127.0.0.1",s.port,timeout=60)
                s.c.request(m,path,body,h); r=s.c.getresponse(); d=r.read(); break
            except (http.client.HTTPException, ConnectionError, BrokenPipeError):
                s.c=None
                if k: raise
        sc=r.getheader("Set-Cookie")
        if sc: s.cookie=sc.split(";")[0]
        if r.getheader("Connection")=="close" or r.will_close: s.c=None
        return r.status,d,r
    def __call__(s,m,path,body=None,ok=True,**k):
        st,d,r=s.raw(m,path,body,**k)
        try: j=json.loads(d) if d else None
        except ValueError: j=d
        s.last=(st,j)
        if ok and st>=400: raise AssertionError(f"{m} {path} -> {st} {j} body={body}")
        return j if ok else (st,j)
    def login(s, mid, secret): return s("POST","/api/session",{"member_id":mid,"pin":secret})
class Res:
    def __init__(s, path): s.path=path; s.rows=[]
    def add(s, id, title, expected, observed, status=None, note=""):
        if status is None: status="PASS" if expected==observed else "FAIL"
        if status is True: status="PASS"
        if status is False: status="FAIL"
        s.rows.append(dict(id=id,title=title,expected=str(expected)[:400],observed=str(observed)[:400],status=status,note=note))
        if status!="PASS": print(status,id,title,"| exp",str(expected)[:200],"| obs",str(observed)[:300])
        json.dump(s.rows,open(s.path,"w"),ensure_ascii=False,indent=1)
