"""Paired cold-process measurements. Run on the same Windows host and volume."""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = {
    "cold_cli": ["--version"],
    "cold_studio": [],
    "studio_ui": [],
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
    report = destination.with_suffix(".metrics.json")
    args = [
        sys.executable,
        "-B",
        str(Path(__file__).with_name("_performance_worker.py")),
        str(scripts),
        str(destination),
        task,
        *TASKS[task],
    ]
    render = task in {"small", "dense", "editions"}
    if render:
        args.extend(["-o", str(destination)])
        if preview:
            args.append("--draft")
    start = time.perf_counter()
    proc = subprocess.run(args, cwd=root, capture_output=True, timeout=900, check=False)
    elapsed = time.perf_counter() - start
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode("utf8", "replace")[-2000:])
    metrics = json.loads(report.read_bytes())
    if metrics["peak_bytes"] < 8_000_000:
        raise RuntimeError("Renderer did not report its own peak memory.")
    if render and ("render_s" not in metrics or not any(destination.rglob("*.png"))):
        raise ValueError(f"No image in {destination}")
    return dict(
        elapsed_s=round(elapsed, 4),
        **metrics,
        output_bytes=sum(
            f.stat().st_size for f in destination.rglob("*") if f.is_file()
        ),
    )


def summarize(rows, pairs=5):
    results = {}
    for case in sorted({r["case"] for r in rows}):
        group = [r for r in rows if r["case"] == case]
        if any(
            sorted(r["pair"] for r in group if r["side"] == side)
            != list(range(1, pairs + 1))
            for side in ("base", "candidate")
        ):
            continue
        summary = {}
        for metric in sorted(set.intersection(*(set(r) for r in group))):
            if not metric.endswith(("_s", "_bytes")):
                continue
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
    parser.add_argument(
        "--tasks",
        nargs="+",
        choices=list(TASKS),
        default=[name for name in TASKS if name != "studio_ui"],
    )
    parser.add_argument("--pairs", type=int, default=5)
    parser.add_argument("--mode", choices=("both", "preview", "full"), default="both")
    args = parser.parse_args()
    if args.pairs < 1:
        parser.error("--pairs must be positive")
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    runs = destination / "measurements.jsonl"
    rows = (
        [json.loads(s) for s in runs.read_text().splitlines()] if runs.exists() else []
    )
    seen = {(r["case"], r["side"], r["pair"]) for r in rows}
    if any("cpu_s" not in row or row["pair"] > args.pairs for row in rows):
        parser.error(
            "Choose a fresh directory for a different measurement format or fewer pairs."
        )
    for task in args.tasks:
        modes = [True, False] if args.mode == "both" else [args.mode == "preview"]
        for preview in (
            [False] if task.startswith("cold_") or task == "studio_ui" else modes
        ):
            name = task + ("-preview" if preview else "")
            for i in range(1, args.pairs + 1):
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
                json.dumps(summarize(rows, args.pairs), indent=2), encoding="utf8"
            )


if __name__ == "__main__":
    for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"
    main()
