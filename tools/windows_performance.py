"""Five paired cold-process measurements. Run on the same Windows host and volume."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

# A Windows venv launcher is a separate process. Measure inside the renderer.
DRIVER = """
import atexit, sys, runpy
from pathlib import Path
import win32api, win32process
report = Path(sys.argv[1])
@atexit.register
def write_peak():
    info = win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())
    report.write_text(str(info['PeakWorkingSetSize']), encoding='ascii')
sys.argv=sys.argv[2:]
if sys.argv[0]=='-c':
    code = sys.argv.pop(1)
    exec(code,{'__name__':'__main__'})
else:
    sys.path[0]=str(Path(sys.argv[0]).parent)
    runpy.run_path(sys.argv[0],run_name="__main__")
"""

ROOT = Path(__file__).resolve().parents[1]
TASKS = {
    "cold_cli": ["--version"],
    "cold_studio": ["--studio"],
    "small": ["scene", "vesicle"],
    "dense": ["sculpt", "vesicle"],
    "editions": [
        "editions",
        "vesicle",
        "--finishes",
        "halo",
        "woodcut",
        "--palettes",
        "original",
        "dusk",
    ],
}


def measure(root: Path, task: str, preview: bool, destination: Path):
    scripts = root / "sci-vector/scripts"
    args = [sys.executable, str(scripts / "sci_vector.py"), *TASKS[task]]
    if task == "cold_studio":
        args = [
            sys.executable,
            "-c",
            "import sys;sys.path.insert(0,sys.argv[1]);from studio.service import application;"
            "from pathlib import Path;app=application(Path(sys.argv[2]));assert app.routes",
            str(scripts),
            str(destination),
        ]
    elif task != "cold_cli":
        args.extend(["-o", str(destination)])
        if preview:
            args.append("--draft")
    report = destination.with_suffix(".peak")
    args = [sys.executable, "-B", "-c", DRIVER, str(report), *args[1:]]
    start = time.perf_counter()
    with subprocess.Popen(
        args, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as proc:
        out, error = proc.communicate(timeout=900)
        elapsed = time.perf_counter() - start
        peak = int(report.read_text(encoding="ascii")) if report.exists() else 0
    if proc.returncode:
        raise RuntimeError(error.decode("utf8", "replace")[-1000:])
    if peak < 8_000_000:
        raise RuntimeError("Renderer did not report its own peak memory.")
    if not task.startswith("cold_") and not any(destination.rglob("*.png")):
        raise ValueError(f"No image in {destination}")
    return dict(
        elapsed_s=round(elapsed, 4),
        peak_bytes=peak,
        output_bytes=sum(
            f.stat().st_size for f in destination.rglob("*") if f.is_file()
        ),
    )


def summarize(rows):
    results = {}
    for case in sorted({r["case"] for r in rows}):
        group = [r for r in rows if r["case"] == case]
        if len(group) != 10:
            continue
        summary = {}
        for metric in ("elapsed_s", "peak_bytes", "output_bytes"):
            a, b = (
                statistics.median(r[metric] for r in group if r["side"] == s)
                for s in ("base", "candidate")
            )
            summary[metric] = {
                "base": a,
                "candidate": b,
                "relative_change": round(b / a - 1, 4) if a else None,
                "review": bool(a and b / a > 1.2),
            }
        results[case] = summary
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tasks", nargs="+", choices=list(TASKS), default=list(TASKS))
    args = parser.parse_args()
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    runs = destination / "measurements.jsonl"
    rows = (
        [json.loads(s) for s in runs.read_text().splitlines()] if runs.exists() else []
    )
    seen = {(r["case"], r["side"], r["pair"]) for r in rows}
    for task in args.tasks:
        for preview in [False] if task.startswith("cold_") else [True, False]:
            name = task + ("-preview" if preview else "")
            for i in range(1, 6):
                for side in ("base", "candidate") if i % 2 else ("candidate", "base"):
                    if (name, side, i) in seen:
                        continue
                    root = args.baseline.resolve() if side == "base" else ROOT
                    version = json.loads(
                        (root / "sci-vector/scripts/version.json").read_bytes()
                    )["version"]
                    result = measure(
                        root, task, preview, destination / f"{name}-{i}-{side}"
                    )
                    row = dict(case=name, pair=i, side=side, version=version, **result)
                    rows.append(row)
                    with runs.open("a", encoding="utf8") as stream:
                        print(json.dumps(row), file=stream)
                    print(row, flush=True)
            (destination / "medians.json").write_text(
                json.dumps(summarize(rows), indent=2), encoding="utf8"
            )


if __name__ == "__main__":
    for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"
    main()
