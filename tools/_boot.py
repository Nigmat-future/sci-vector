"""Time Studio exactly as the test fixture starts it: a new library, server and Chrome each time."""
import sys,time,threading,socket,tempfile
from pathlib import Path
root=Path(sys.argv[1]).resolve(); n=int(sys.argv[2]); sys.path.insert(0,str(root/"sci-vector/scripts"))
import uvicorn
from playwright.sync_api import sync_playwright
from studio.service import application
out=[]
for k in range(n):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, socket.socket() as s:
        s.bind(("127.0.0.1",0)); s.listen(40); o=f"http://127.0.0.1:{s.getsockname()[1]}"
        srv=uvicorn.Server(uvicorn.Config(application(Path(d)),log_level="warning",ws="none")); th=threading.Thread(target=srv.run,kwargs={"sockets":[s]},daemon=True); th.start()
        with sync_playwright() as pw:
            t=time.perf_counter(); at=lambda:round(time.perf_counter()-t,2); b=pw.chromium.launch(channel="chrome"); p=b.new_page(viewport={"width":1440,"height":900}); log=[("launch",at())]
            p.on("request",lambda r:"/api/" in r.url and log.append((">"+r.url.split("/api/")[1][:12],at()))); p.on("requestfinished",lambda r:"/api/" in r.url and log.append(("<"+r.url.split("/api/")[1][:12],at())))
            p.goto(o); log.append(("goto",at())); p.locator("#art #receptor-1").wait_for(timeout=120000); total=round(at()-log[0][1],2); out.append(total)
            if total>8 or not k: print("  detail",total,log,flush=True)
            b.close()
        srv.should_exit=True; th.join(12)
print(root.name,out,"max",max(out),flush=True)
