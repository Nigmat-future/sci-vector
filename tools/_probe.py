"""Check Windows parallel projection without an exporter or a browser."""
import sys, time, os, faulthandler, platform, threading
from concurrent.futures import ThreadPoolExecutor
import numpy as np
faulthandler.enable()
faulthandler.dump_traceback_later(40, exit=True)
mode = sys.argv[1]
print(mode, np.__version__, platform.processor(), os.cpu_count(), os.getenv('OPENBLAS_NUM_THREADS'), flush=True)
sync = threading.Barrier(2)
def stress(i):
    rng = np.random.default_rng(i)
    b = rng.standard_normal((3, 3))
    a = rng.standard_normal((120000, 3))
    sync.wait()
    t = time.monotonic()
    for k in range(450):
        group = a[:97531+(k % 1024)]
        if mode == "einsum":
            y = np.einsum("...j,ij->...i", group, b)
        elif mode == "vec":
            y = group @ b[0]
        else:
            y = group @ b.T
        if not np.allclose(y[0], np.einsum("j,j->", group[0], b[0]) if mode=="vec" else np.einsum("j,ij->i", group[0], b)):
            raise AssertionError("Wrong result")
    return round(time.monotonic()-t, 3)
with ThreadPoolExecutor(2) as p:
    print("projection ok", list(p.map(stress,range(2))), flush=True)
faulthandler.cancel_dump_traceback_later()
