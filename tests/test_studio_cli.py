"""Shell-level smoke tests for the public entry point."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "sci-vector/scripts/sci_vector.py"


def test_registering_studio_does_not_load_renderers(tmp_path):
    # Exercise real route registration in an interpreter with a cold module cache.
    code = """
import sys
from pathlib import Path
from studio.service import application
assert application(Path(sys.argv[1])).routes
for module in ("sculpt.march", "spatial.render", "reconstruction.reading",
               "scipy.spatial", "scipy.ndimage", "pptx"):
    assert module not in sys.modules, module
import sculpt
assert all(getattr(sculpt, name) is not None for name in sculpt.__all__)
"""
    subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=COMMAND.parent,
        check=True,
        timeout=60,
    )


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
    assert len(catalog) >= 80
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


def test_ambiguous_cli_preview_and_commit(tmp_path: Path) -> None:
    project = tmp_path / "example"
    cli("studio", "new", "-o", project)
    edit = [
        "studio",
        "edit",
        project,
        "--say",
        "Make the receptor blue and move it up 12 px",
        "--expected",
        "1",
    ]
    question = cli(*edit, "--preview")["question"]
    assert "receptor-2" in question["candidates"]
    answer = question["key"] + "=receptor-2"
    plan = cli(*edit, "--preview", "--choose", answer)
    assert [s["op"] for s in plan["steps"]] == ["recolor", "move"]
    assert plan["steps"][-1]["dy"] == -12
    assert plan["untouched"] == 9
    cli(*edit, "--choose", answer, "--choose", answer, ok=False)
    cli(*edit, "--assist", ok=False)
    assert cli(*edit, "--choose", answer)["revision"] == 2
    cli(*edit, "--choose", answer, ok=False)


def test_image_project_keeps_original_and_recipe(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (400, 230), "white")
    ImageDraw.Draw(image).rectangle((40, 50, 180, 140), fill="#376BAD")
    source = tmp_path / "original.png"
    image.save(source)
    contents = source.read_bytes()
    project = tmp_path / "pictures" / "drawing"
    args = ["studio", "open", source, "--no-ocr", "--detail", "-o", project]
    assert cli(*args)["revision"] == 1
    assert (project / "input.bin").read_bytes() == contents
    assert (project / "original.png").exists()
    recipe = json.loads(next(project.rglob("recipe.json")).read_bytes())
    assert recipe["detail"] and not recipe["ocr"]
    cli(*args, ok=False)
    assert source.read_bytes() == contents
