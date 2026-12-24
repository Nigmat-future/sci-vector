"""Check unfolding on small, uneven, monochrome and unsuitable groups."""

from pathlib import Path
from zipfile import ZipFile

import pytest
from harness.graph import Graph
from harness.scene import Box, Scene
from motion import bind
from studio.detail import DetailSettings
from studio.history import active, start
from studio.state import EditError, Sheet
from studio.unfold import FIELD, compose_parts, export_parts
from test_studio_cli import cli


def drawing(n, tone="101422"):
    scene = Scene(500, 400, "Example")
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, 500, 400), "FCFCF8")
    parts = scene.layer("art", "node", "Drawing")
    for i in range(n):
        parts.oval(110 + (i % 4) * 60, 130 + (i // 4 % 3) * 34, 85, 77, tone)
    scene.layer("label", "node", "Label").text("A", 250, 190, 21, "333333")
    return Sheet(graph=Graph.model_validate(scene))


@pytest.mark.parametrize(
    ("n", "tone"), [(2, "101422"), (3, "FCFCF8"), (5, "101422"), (13, "FFFFFF")]
)
def test_uneven_grid_remains_on_the_page_with_separate_shapes(n, tone):
    sheet = drawing(n, tone)
    scene, timeline = compose_parts(sheet, ("art",), DetailSettings())
    boxes = []
    for key, track in bind(scene, timeline).items():
        b = scene.get(key).bounds
        pose = track.at(4)
        box = Box(
            *pose.point(b.x, b.y, track.pivot), b.w * pose.scale, b.h * pose.scale
        )
        assert not box.outside(FIELD)
        assert not any(box.overlap(previous) for previous in boxes)
        boxes.append(box)
    assert len(boxes) == n
    assert scene.title == "Drawing"


def test_unfold_rejects_ambiguous_and_unavailable_art(tmp_path: Path):
    sheet = drawing(4)
    for choice in [(), ("art", "label"), ("paper",), ("label",), ("missing",)]:
        with pytest.raises(EditError):
            compose_parts(sheet, choice, DetailSettings())
    for bad in (
        drawing(1),
        drawing(1025),
        sheet.model_copy(update={"hidden": frozenset({"art"})}),
    ):
        with pytest.raises(EditError):
            compose_parts(bad, ("art",), DetailSettings())
    with pytest.raises(ValueError):
        export_parts(sheet, tmp_path / "broken", ("art",), DetailSettings(), formats=())
    assert not (tmp_path / "broken").exists()


def test_cli_unfold_publishes_only_new_files(tmp_path: Path):
    folder = tmp_path / "project"
    dest = tmp_path / "result"
    sheet = drawing(5)
    start(folder, sheet)
    cmd = (
        "studio",
        "unfold",
        folder,
        "--only",
        "art",
        "--title",
        "Five shapes",
        "-o",
        dest,
    )
    assert "changed" in cli(*cmd, "--expected", "2", ok=False)
    assert not dest.exists()
    result = cli(*cmd)
    assert result["revision"] == 1
    assert set(result["files"]) == {
        "graph.json",
        "timeline.json",
        "animation.pptx",
        "animation.html",
        "source.svg",
        "parts.svg",
        "parts.png",
        "source.png",
    }
    with ZipFile(dest / "animation.pptx") as archive:
        assert not any(p.startswith("ppt/media/") for p in archive.namelist())
        assert archive.read("ppt/slides/slide2.xml").count(b"!!part-") == 5
    assert active(folder) == sheet
    assert "exists" in cli(*cmd, ok=False)
