"""Verify a locally built Windows ZIP in an isolated directory without Python on PATH."""

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from zipfile import ZipFile

OWN = """import colorsys, random
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from sculpt import Part, ball, cloud, lattice

def build():
    pits = cKDTree(lattice(40) * 2)
    f = lambda p: np.maximum(ball(p, (0, 0, 0), 2), 0.25 - pits.query(p)[0])
    dots = cloud("dots", "Dots", lattice(40) * 2.02, 0.12, "coral")
    return dict(title="Own", parts=[Part("body", "Body", "shell", f, ((-2.1,) * 3, (2.1,) * 3)), dots], floor=-2.0)
"""


def verify(archive: Path, work: Path):
    if os.name != "nt":
        raise ValueError("Run the Windows package check on Windows.")
    work = work.resolve()
    work.mkdir(parents=True)
    app = work / "全新 解压" / "Sci Vector"
    with ZipFile(archive) as data:
        if data.testzip() is not None:
            raise ValueError("Broken Windows archive")
        data.extractall(app.parent)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PYTHON", "CONDA", "VIRTUAL_ENV"))
    }
    env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
    env["CODEX_HOME"] = str(work / "离线 测试")
    if shutil.which("python", path=env["PATH"]):
        raise ValueError("Test PATH contains Python.")
    exe = app / "Sci Vector.exe"
    installed = Path(env["CODEX_HOME"]) / "skills/sci-vector"
    release = json.loads((app / "version.json").read_bytes())
    assert release == json.loads(
        (app / "Skill/sci-vector/scripts/version.json").read_bytes()
    )

    def run(program, *args):
        proc = subprocess.run(
            [program, *args],
            cwd=work,
            check=False,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=210,
            encoding="utf8",
            errors="replace",
        )
        if proc.returncode:
            raise ValueError(proc.stdout[-1600:])
        return proc.stdout.strip()

    t = time.perf_counter()
    result = json.loads(run(exe, "--install-skill"))
    duration = time.perf_counter() - t
    assert result["groups"] > 0 and result["version"] == release["version"]
    print("Installed and reopened built-in sample.", flush=True)
    (installed / "assets").mkdir()
    (installed / "assets/keep.txt").write_text("custom", encoding="utf8")
    backup = json.loads(run(exe, "--install-skill"))["backup"]
    assert (Path(backup) / "SKILL.md").is_file()
    assert (installed / "assets/keep.txt").read_text(encoding="utf8") == "custom"
    # The installed runtime must be independent from the download.
    app.rename(app.parent / "Studio copy")
    runner = installed / "run.cmd"

    def command(*args):
        return run(env["COMSPEC"], "/d", "/c", "call", runner, *args)

    assert command("--version") == release["version"]
    assert not any(json.loads(command("doctor"))["missing_by_task"].values())
    assert json.loads(command("explode", "--list"))["recipes"]
    assert "chloroplast" in command("scene", "--list")
    assert "--looks" in command("atlas", "--help")
    command(
        "editions", "planet", "--finishes", "halo", "contour", "--draft", "-o", "looks"
    )
    assert (work / "looks/editions.pptx").is_file()
    command("orbit", "planet", "--frames", "3", "--keys", "2", "--draft", "-o", "sweep")
    assert (work / "sweep/index.html").is_file()
    command("axial", "optics", "-o", "lens")
    command("layer-explorer", "lens", "-o", "lesson.html")
    command("colour-proof", "lens", "-o", "colour")
    command("journal-sheet", "lens", "--widths-mm", "85", "180", "-o", "sizes")
    for name in (
        "lens/open-close.html",
        "lesson.html",
        "colour/proof.pdf",
        "sizes/index.html",
    ):
        assert (work / name).stat().st_size > 0
    print("Checked comparisons, motion, assembly, layers and proofs.", flush=True)
    receipt = installed / ".verified.json"
    first = receipt.stat().st_mtime_ns
    t = time.perf_counter()
    figure = work / "组会初稿"
    report = json.loads(
        command(
            "quick",
            "帮我画一个囊泡剖面，露出膜和内部颗粒，用于组会。给我能在PPT里单独改色的版本。",
            "--compare",
            "-o",
            figure,
        )
    )
    render = time.perf_counter() - t
    assert receipt.stat().st_mtime_ns == first
    assert report["groups"] and not report["hidden_or_tiny"]
    revise = work / "开口和颗粒"
    edit = json.loads(
        command(
            "quick",
            "--from",
            figure,
            "--cut-offset",
            "0.6",
            *[arg for i in range(4) for arg in ("--color", f"cargo-{i}=2459B6")],
            "-o",
            revise,
        )
    )
    assert edit["revision"] == 2 and (revise / "comparison.png").is_file()
    expected = json.loads((figure / "scene.json").read_bytes())
    for part in expected["items"]:
        if part["id"].startswith("cargo-"):
            part["color"] = "2459B6"
    expected["cuts"][0]["offset"] = 0.6
    assert expected == json.loads((revise / "scene.json").read_bytes())
    # Codex draws a new subject from a copy of a ready one or from its own file.
    ready = json.loads(command("sculpt", "--list"))
    assert len(ready) >= 11 and all(Path(p).is_file() for p in ready.values())
    assert (installed / "references/sculpt-board.jpg").is_file()
    copy, own = work / "改过的囊泡.py", work / "own.py"
    source = Path(ready["vesicle"]).read_text(encoding="utf8")
    copy.write_text(source.replace('"coral"', '"steel"'), encoding="utf8")
    own.write_text(OWN, encoding="utf8")
    sculpted = {}
    for name in (copy, own, "alveolus"):
        folder = work / ("sculpt-" + Path(name).stem)
        command("sculpt", name, "--draft", "-o", folder)
        assert (folder / "closeups.png").is_file()
        drawn = json.loads((folder / "report.json").read_bytes())
        sculpted[Path(name).stem] = len(drawn["parts"])
    command("sculpt", "vesicle", "-o", work / "sculpt-first")
    assert (work / "sculpt-first/figure.pptx").is_file()
    print("Sculpted a copy, a new file and two ready subjects.", flush=True)
    summary = {
        "version": release["version"],
        "offline_sample_s": round(duration, 2),
        "first_quick_s": round(render, 2),
        "groups": report["groups"],
        "upgrade": True,
        "cache": True,
        "revision": edit["revision"],
        "sculpted": sculpted,
        "python_on_path": False,
    }
    (work / "check.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    verify(args.archive, args.work)
