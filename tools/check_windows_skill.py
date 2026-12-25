"""Verify a locally built Windows ZIP in an isolated directory without Python on PATH."""

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from zipfile import ZipFile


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
    summary = {
        "version": release["version"],
        "offline_sample_s": round(duration, 2),
        "first_quick_s": round(render, 2),
        "groups": report["groups"],
        "upgrade": True,
        "cache": True,
        "revision": edit["revision"],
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
