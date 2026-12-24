"""Shell-level smoke tests for the public entry point."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "sci-vector/scripts/sci_vector.py"


def cli(*args: str | Path, ok: bool = True):
    run = subprocess.run(
        [sys.executable, "-X", "utf8", str(COMMAND), *map(str, args)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=90,
    )
    if ok:
        assert run.returncode == 0, run.stderr
        return json.loads(run.stdout)
    assert run.returncode == 2 and "Traceback" not in run.stderr
    return run.stderr


def test_entry_points() -> None:
    output = subprocess.check_output(
        [sys.executable, str(COMMAND), "--help"], text=True
    )
    for command in (
        "studio",
        "publish",
        "animate",
        "narratives",
        "reconstruct",
        "harness",
        "compose",
    ):
        assert command in output


def test_studio_cli_end_to_end(tmp_path: Path) -> None:
    folder = tmp_path / "项目"
    catalog = cli("studio", "catalog")
    assert len(catalog) >= 50
    assert cli("studio", "new", "--blank", "-o", folder)["revision"] == 1
    step = cli("studio", "add", folder, "neuron", "--style", "ink")
    assert len(step["changed"]) == 1
    key = step["changed"][0]
    proposal = cli("studio", "edit", folder, "--say", f"将{key}改成蓝色", "--preview")
    assert proposal["changed"] == [key]
    assert cli("studio", "inspect", folder)["revision"] == 2
    assert cli("studio", "edit", folder, "--say", f"将{key}改成蓝色")["revision"] == 3
    cli("studio", "edit", folder, "--say", "删除所有受体", ok=False)
    assert cli("studio", "undo", folder)["revision"] == 2
    assert cli("studio", "redo", folder)["revision"] == 3
    dest = tmp_path / "export"
    cli("studio", "export", folder, "-o", dest)
    assert (dest / "figure.pptx").is_file()
    assert (dest / "checkout.json").is_file()
    assert (
        cli("studio", "open", dest / "figure.pptx", "-o", tmp_path / "again")[
            "revision"
        ]
        == 1
    )
    assert "changed" in cli(
        "studio", "edit", folder, "--say", f"删除{key}", "--expected", "1", ok=False
    )
