"""Scene recipes produce original, editable artwork and a portable source bundle."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from composition.scene import Recipe, assemble, build
from harness.graph import load_graph, save_scene
from harness.scene import Scene
from pptx import Presentation
from studio.edit import apply
from studio.state import Sheet, Step

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples/composition/membrane.json"


def test_scene_cli_and_native_objects(tmp_path):
    folder = tmp_path / "plate"
    subprocess.run(
        [
            sys.executable,
            ROOT / "sci-vector/scripts/sci_vector.py",
            "scene",
            SAMPLE,
            "-o",
            folder,
        ],
        cwd=tmp_path,
        check=True,
    )
    for suffix in ("png", "svg", "pdf", "pptx"):
        assert (folder / f"figure.{suffix}").stat().st_size > 1024
    sources = json.loads((folder / "source.json").read_bytes())
    assert (
        next(i for i in sources["items"] if i["item"] == "head")["points_to"]
        == "membrane"
    )
    graph = load_graph(folder / "graph.json")
    original = Sheet(graph=graph)
    assert [a.id for a in graph.layers[:3]] == ["paper", "distant", "middle"]
    assert len(original.objects["membrane"].marks) == 11
    moved = apply(original, [Step(op="move", ids=("middle",), dx=5)])
    assert moved.changed == ("middle",)
    assert moved.sheet.objects["focus"] == original.objects["focus"]
    ppt = Presentation(folder / "figure.pptx")
    shapes = {s.name.split("  ·  ")[0]: s for s in ppt.slides[0].shapes}
    assert set(shapes) == original.objects.keys()
    assert len(shapes["focus"].shapes) > 30
    assert shapes["rna"].shapes[0].text == "RNA"
    assert shapes["title"].text == "Membranes"
    # A native group survives a move and a save, while the other groups stay.
    x, other = shapes["middle"].left, shapes["focus"].left
    shapes["middle"].left += 12700
    ppt.save(tmp_path / "edited.pptx")
    reopened = Presentation(tmp_path / "edited.pptx")
    after = {s.name.split("  ·  ")[0]: s for s in reopened.slides[0].shapes}
    assert after["middle"].left == x + 12700
    assert after["focus"].left == other


def _drawing(tmp_path):
    scene = Scene(400, 250, "Local plate")
    scene.layer("first", "node", "First").oval(30, 40, 20, 10, "45ACAD")
    scene.layer("second", "node", "Second").oval(80, 40, 20, 10, "15799C")
    scene.layer("label", "extra", "Word", owner="first").text("A", 30, 40, 10, "FFFFFF")
    scene.layer("private", "node", "Private").oval(200, 200, 10, 10, "FFFFFF")
    save_scene(scene, tmp_path / "drawing.json")
    return {
        "id": "copy",
        "kind": "graph",
        "file": "drawing.json",
        "layers": ["label", "first"],
        "credit": "Original test illustration",
        "origin": "schematic",
        "box": [10, 10, 120, 80],
    }


def test_import_is_selective_preserves_names_and_rebuilds(tmp_path):
    drawing = _drawing(tmp_path)
    plan = {
        "title": "Parts",
        "w": 480,
        "h": 300,
        "paper": None,
        "items": [
            drawing,
            dict(drawing, id="another", box=[280, 10, 120, 80]),
            {
                "id": "note",
                "kind": "callout",
                "text": "Origin",
                "at": [60, 210],
                "target": "copy-first",
            },
            {
                "id": "subject",
                "kind": "motif",
                "key": "pollen",
                "box": [280, 120, 120, 120],
            },
        ],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf8")
    out = tmp_path / "result"
    build(path, out)
    info = json.loads((out / "source.json").read_bytes())
    assert info["items"][0]["credit"] == drawing["credit"]
    graph = load_graph(out / "graph.json")
    first, label, another, other_label = graph.layers[:4]
    assert label.owner == first.id == "copy-first"
    assert other_label.owner == another.id == "another-first"
    assert label.marks[0].owner == "copy-label"
    assert first.frame.w == pytest.approx(120)
    assert first.frame.h == pytest.approx(60)
    assert label.marks[0].size == pytest.approx(30)
    assert graph.layers[4].marks[-1].box.box().center == pytest.approx(
        first.frame.box().center
    )
    for asset in out.glob("asset-*.json"):
        assert [o.id for o in load_graph(asset).layers] == ["first", "label"]
    # A stand-alone bundle must not require the original file or overwrite it.
    assert len(load_graph(tmp_path / "drawing.json").layers) == 4
    replay = tmp_path / "replay"
    build(out / "scene.json", replay)
    assert load_graph(replay / "graph.json") == graph
    with pytest.raises(FileExistsError):
        build(path, out)
    assert load_graph(out / "graph.json") == graph


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"layers": ["absent"]}, "unknown layers"),
        ({"layers": ["first", "first"]}, "repeated layer"),
        ({"file": "../drawing.json"}, "under the recipe"),
        ({"box": [-4, 2, 120, 80]}, "boundary"),
        ({"id": "paper"}, "reserved"),
        ({"origin": "unknown"}, "origin"),
        ({"credit": ""}, "credit"),
        ({"credit": "    "}, "credit"),
    ],
)
def test_rejected_drawings_leave_no_partial_files(tmp_path, change, message):
    path = tmp_path / "plan.json"
    data = {
        "title": "Local",
        "w": 400,
        "h": 300,
        "items": [{**_drawing(tmp_path), **change}],
    }
    path.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError, match=message):
        build(path, tmp_path / "result")
    assert not (tmp_path / "result").exists()
    assert not list(tmp_path.glob(".sv-scene-*"))


@pytest.mark.parametrize(
    ("items", "message"),
    [
        (
            [{"id": "same", "kind": "motif", "key": "stoma", "box": [50, 50, 150, 150]}]
            * 2,
            "Repeated",
        ),
        (
            [
                {
                    "id": "line",
                    "kind": "callout",
                    "text": "Missing",
                    "at": [20, 20],
                    "target": "absent",
                }
            ],
            "earlier",
        ),
        (
            [
                {
                    "id": "band",
                    "kind": "bilayer",
                    "thickness": 30,
                    "points": [[20, 50], [40, 50], [30, 50], [100, 50]],
                }
            ],
            "left to right",
        ),
        (
            [
                {
                    "id": "band",
                    "kind": "bilayer",
                    "thickness": 200,
                    "points": [[20, 50], [50, 180], [90, 80], [110, 120]],
                }
            ],
            "soften",
        ),
    ],
)
def test_reject_unusable_elements(tmp_path, items, message):
    plan = Recipe(title="Check", w=400, h=300, items=items)
    with pytest.raises(ValueError, match=message):
        assemble(plan, tmp_path)
