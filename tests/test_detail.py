"""The same two views must survive editing, printing and animation."""

from pathlib import Path
from zipfile import ZipFile

import pytest
from harness.graph import Graph, load_graph
from harness.scene import Box, Scene
from motion import Timeline, bind
from studio.detail import DetailSettings, compose, export_detail
from studio.history import start
from studio.state import EditError, Sheet
from test_object_edits import sample
from test_studio_cli import cli


def test_detail_has_independent_id_and_a_true_drawing_scale() -> None:
    sheet = sample()
    start_data = sheet.graph.model_dump_json()
    source = sheet.objects["receptor-2"]
    scene, timeline = compose(
        sheet, ("receptor-2",), DetailSettings(label="Receptor", folio="Plate I")
    )
    assert (scene.w, scene.h) == (1920, 1200)
    assert len(scene.layers) == len(sheet.graph.layers) + 5
    a, b = scene.get("receptor-2"), scene.get("detail-receptor-2")
    assert len(a.marks) == len(b.marks) == len(source.marks)
    assert a.bounds.right < b.bounds.x
    ratio = b.bounds.w / a.bounds.w
    assert ratio > 1.25 and b.bounds.h / a.bounds.h == pytest.approx(ratio)
    assert b.marks[-1].owner == b.id
    assert b.marks[-1].size / a.marks[-1].size == pytest.approx(ratio)
    assert scene.get("detail-caption").marks[-1].text == f"{ratio:.2f}× view"
    tracks = bind(scene, timeline)
    for name in (a.id, b.id):
        track = tracks[name]
        assert track.at(0) == track.at(timeline.duration)
        assert track.at(3).scale == 1
        assert track.at(3).opacity == 1
    assert tracks[b.id].at(0).opacity == 0
    assert tracks[a.id].at(0).opacity == 1
    # The drawing clears the enlargement first, then waits for it to shrink.
    for t in (1.8, 5.5):
        assert tracks[a.id].at(t) == tracks[a.id].at(3)
        assert tracks[b.id].at(0).scale < tracks[b.id].at(t).scale < 1

    def point(layer):
        track = tracks[layer.id]
        return track.at(0).point(*layer.bounds.center, track.pivot)

    assert point(a) == pytest.approx(point(b))
    b.marks[0].fill = "ABABAB"
    assert b.marks[0].fill != a.marks[0].fill
    assert sheet.graph.model_dump_json() == start_data


def test_spread_group_is_enlarged_and_keeps_spacing_and_order() -> None:
    sheet = sample()
    scene, timeline = compose(sheet, ("receptor-3", "receptor-1"), DetailSettings())
    layers = [o for o in scene.layers if o.id.startswith("detail-receptor")]
    assert [o.id for o in layers] == ["detail-receptor-1", "detail-receptor-3"]
    a, b = layers
    original = scene.get("receptor-1"), scene.get("receptor-3")
    ratio = (b.bounds.cx - a.bounds.cx) / (
        original[1].bounds.cx - original[0].bounds.cx
    )
    assert ratio >= 1.25 - 1e-6
    assert a.bounds.h / original[0].bounds.h == pytest.approx(ratio)
    tracks = bind(scene, timeline)
    assert tracks[a.id].at(2) == tracks[b.id].at(2)
    assert b.bounds.right <= 1802


@pytest.mark.parametrize(
    "only", [(), ("missing",), ("title", "title"), ("receptor-2",), ("edge-1",)]
)
def test_empty_ambiguous_or_hidden_targets_are_rejected(only) -> None:
    sheet = sample().model_copy(update={"hidden": frozenset({"receptor-2"})})
    with pytest.raises(EditError):
        compose(sheet, only, DetailSettings())


def test_paper_is_not_a_detail_and_background_art_survives() -> None:
    scene = Scene(500, 300, "Two fields")
    bg = scene.layer("paper", "ground", "Paper")
    bg.rect(Box(0, 0, 500, 300), "FFFFFF")
    scene.layer("sheet", "node", "Circle").oval(200, 150, 40, 40, "486999")
    scene.layer("detail-sheet", "node", "Second circle").oval(
        300, 150, 40, 40, "984873"
    )
    sheet = Sheet(graph=Graph.model_validate(scene))
    with pytest.raises(EditError, match="paper"):
        compose(sheet, ("paper",), DetailSettings())
    out, _ = compose(sheet, ("sheet",), DetailSettings())
    assert "paper" not in {o.id for o in out.layers}
    assert out.get("sheet-1").role == "ground"
    assert out.get("detail-sheet-1").label == "Detail · Circle"
    bg.oval(112, 160, 12, 12, "0000DD")
    sheet = Sheet(graph=Graph.model_validate(scene))
    out, _ = compose(sheet, ("sheet",), DetailSettings())
    assert len(out.get("paper").marks) == 2


def test_long_captions_and_failed_exports_leave_no_partial_files(
    tmp_path: Path,
) -> None:
    with pytest.raises(EditError, match="shorter"):
        compose(sample(), ("receptor-1",), DetailSettings(label="W" * 100))
    dest = tmp_path / "output"
    with pytest.raises(ValueError, match="fps"):
        export_detail(sample(), dest, ("title",), DetailSettings(), ("html",), fps=0)
    assert not dest.exists()


def test_interchange_and_cli_are_replayable(tmp_path: Path) -> None:
    project = tmp_path / "study"
    start(project, sample())
    home = tmp_path / "output"
    report = cli(
        "studio",
        "detail",
        project,
        "--only",
        "receptor-1",
        "--label",
        "Receptor",
        "--motion",
        "html",
        "pptx",
        "-o",
        home,
    )
    assert report["revision"] == 1 and Path(report["plate"]) == home / "plate.pptx"
    assert {p.name for p in home.iterdir()} == {
        "plate.png",
        "plate.pdf",
        "plate.svg",
        "plate.pptx",
        "graph.json",
        "timeline.json",
        "animation.pptx",
        "animation.html",
    }
    for kind in ("plate", "animation"):
        with ZipFile(home / (kind + ".pptx")) as deck:
            assert not any(k.startswith("ppt/media/") for k in deck.namelist())
            data = deck.read("ppt/slides/slide1.xml")
            assert b"detail-receptor-1" in data and b"custGeom" in data
    graph = load_graph(home / "graph.json")
    timeline = Timeline.model_validate_json((home / "timeline.json").read_bytes())
    assert "detail-receptor-1" in bind(graph.scene(), timeline)
    assert "detail-receptor-1" in (home / "plate.svg").read_text(encoding="utf8")
    assert cli("studio", "inspect", project)["revision"] == 1
