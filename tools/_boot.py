"""Time Studio from a new library to the first visible drawing, as the test fixture does."""
import sys,time,threading,socket,tempfile
from pathlib import Path
root=Path(sys.argv[1]); n=int(sys.argv[2]); rate=int(sys.argv[3]); sys.path.insert(0,str(root/"sci-vector/scripts"))
import uvicorn
from playwright.sync_api import sync_playwright
from studio.service import application
with sync_playwright() as pw:
    b=pw.chromium.launch(channel="chrome")
    out=[]
    for k in range(n):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, socket.socket() as s:
            s.bind(("127.0.0.1",0)); s.listen(40); o=f"http://127.0.0.1:{s.getsockname()[1]}"
            t=time.perf_counter(); srv=uvicorn.Server(uvicorn.Config(application(Path(d)),log_level="warning",ws="none")); th=threading.Thread(target=srv.run,kwargs={"sockets":[s]},daemon=True); th.start()
            p=b.new_page(viewport={"width":1440,"height":900}); rq=[]
            p.on("requestfinished",lambda r:rq.append((round(r.timing["responseEnd"]/1000,2),r.method,r.url.split("/",3)[3][:40])) if "/api/" in r.url else None)
            if rate>1:p.context.new_cdp_session(p).send("Emulation.setCPUThrottlingRate",{"rate":rate})
            p.goto(o); p.locator("#art #receptor-1").wait_for(timeout=120000); out.append(round(time.perf_counter()-t,2)); p.close(); slow=out[-1]>7; slow and print('  slow',out[-1],rq,flush=True); srv.should_exit=True; th.join(10)
    print(root.resolve().name,"cpu 1/%d"%rate,out,rq,flush=True); b.close()
