"""Repeat one concurrent job until time runs out. If a round stalls, print every thread's stack and stop."""
import faulthandler,os,re,socket,sys,tempfile,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
faulthandler.enable(all_threads=True)
root=Path(sys.argv[1]).resolve(); mode=sys.argv[2]; limit=float(sys.argv[3]); stall=float(sys.argv[4]) if len(sys.argv)>4 else 45
sys.path.insert(0,str(root/"sci-vector/scripts"))
def editions(d):
    from editions.build import build,recipe_for
    r=recipe_for("planet").model_copy(update={"w":480,"h":360,"title":"<x> & the globe"}); p=Path(d)/"scene.json"; p.write_text(r.model_dump_json(),encoding="utf8")
    build(Path(d),Path(d)/"proof",["paper","nacre"],["marine"],draft=True,workers=2)
def studio(d):
    import json,uvicorn,urllib.request
    from studio.service import application
    with socket.socket() as s:
        s.bind(("127.0.0.1",0)); s.listen(40); o=f"http://127.0.0.1:{s.getsockname()[1]}"
        srv=uvicorn.Server(uvicorn.Config(application(Path(d)),log_level="warning",ws="none")); th=threading.Thread(target=srv.run,kwargs={"sockets":[s]},daemon=True); th.start()
        op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        tk=re.search(r'sv-token" content="([^"]+)',op.open(o+"/",timeout=60).read().decode()).group(1)
        def get(u,body=None):
            q=urllib.request.Request(o+u,data=None if body is None else json.dumps(body).encode(),headers={"Content-Type":"application/json","X-Sci-Vector":tk}); return op.open(q,timeout=300).read()
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(get,["/","/api/catalog","/api/projects"]+(["/api/content"] if (root/"sci-vector/scripts/studio/content.py").exists() else [])))
            doc=json.loads(get("/api/new",{"kind":"sample"})); get(f"/api/projects/{doc['key']}/art?revision=1")
        srv.should_exit=True; th.join(12)
job={"editions":editions,"studio":studio}[mode]
end=time.time()+limit; times=[]
while time.time()<end:
    faulthandler.dump_traceback_later(stall,exit=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        t=time.perf_counter(); print("round",len(times)+1,flush=True) if len(times)<3 else None; job(d); times.append(time.perf_counter()-t)
    faulthandler.cancel_dump_traceback_later()
print(f"{root.name} {mode}: {len(times)} rounds, median {sorted(times)[len(times)//2]:.2f}s, longest {max(times):.2f}s, cpus {os.cpu_count()}",flush=True)
