"""pytest plugin: time, memory and live threads for every slow phase, flushed at once."""
import ctypes,sys,threading,time,pytest
from ctypes import wintypes as w
class M(ctypes.Structure): _fields_=[("n",w.DWORD),("load",w.DWORD)]+[(k,ctypes.c_ulonglong) for k in ("tp","ap","tpf","apf","tv","av","aev")]
class C(ctypes.Structure): _fields_=[("cb",w.DWORD),("pf",w.DWORD)]+[(k,ctypes.c_size_t) for k in ("pw","ws","a","b","c","d","pfu","ppf")]
k=ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype=w.HANDLE; k.K32GetProcessMemoryInfo.argtypes=[w.HANDLE,ctypes.c_void_p,w.DWORD]
def spin():
    t=time.perf_counter(); x=0
    for i in range(2_000_000): x+=i
    return round((time.perf_counter()-t)*1000)
def report(phase,item,t,cpu):
    d=time.perf_counter()-t
    if d<4: return
    m=M(); m.n=ctypes.sizeof(m); k.GlobalMemoryStatusEx(ctypes.byref(m)); c=C(); c.cb=ctypes.sizeof(c); k.K32GetProcessMemoryInfo(k.GetCurrentProcess(),ctypes.byref(c),c.cb)
    names=sorted({x.name.split("-")[0].split(" ")[0] for x in threading.enumerate()})
    print(f"\nWATCH {time.strftime('%H:%M:%S')} {d:6.1f}s cpu {time.process_time()-cpu:6.1f}s {phase} {item.nodeid} ws {c.ws>>20}MB free {m.ap>>20}MB loop {spin()}ms threads {threading.active_count()} {names}",file=sys.__stderr__,flush=True)
def wrap(phase):
    @pytest.hookimpl(wrapper=True)
    def hook(item):
        t,cpu=time.perf_counter(),time.process_time()
        try: return (yield)
        finally: report(phase,item,t,cpu)
    return hook
pytest_runtest_setup=wrap("setup"); pytest_runtest_call=wrap("call")
