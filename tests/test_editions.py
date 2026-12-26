"""Exercise the public command, the replay files, and a real native edit."""

import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))

from editions.build import build, recipe_for, variant
from harness.graph import load_graph
from quick import route
from spatial import render
from spatial.collection import COLLECTION
from spatial.examples import oval
from spatial.model import Camera, Cut, Light, Recipe
from spatial.render import draw


@pytest.mark.parametrize(
    "key,brief",
    [
        ("planet", "岩质行星剖面"),
        ("spiral", "对数螺旋"),
        ("weave", "平纹织物"),
        ("mitochondrion", "线粒体"),
        ("chloroplast", "chloroplast"),
        ("cable", "电缆"),
    ],
)
def test_new_scene_names(key, brief):
    assert route(brief)["example"] == key
    base = recipe_for(key)
    assert base == COLLECTION[key]()
    assert not draw(base, draft=True)[1]["visibility"]["issues"]


def test_keep_and_aliases():
    base = recipe_for("chloroplast")
    raw = base.model_dump_json()
    other, colors = variant(base, "gilt", "marine", ["envelope"])
    assert base.model_dump_json() == raw
    assert other.items[0].finish == base.finish
    assert other.items[0].color == base.items[0].color
    assert other.items[1].color == colors[base.items[1].color]
    assert other.items[2].color == other.items[5].color
    assert (
        other.cuts == base.cuts
        and other.camera == base.camera
        and other.light == base.light
    )
    clear = base.model_copy(update={"paper": None})
    assert variant(clear, "paper", "fern")[0].paper is None


@pytest.mark.parametrize(
    "finishes,palettes,keep",
    [
        (["zz"], ["original"], []),
        (["nacre"], ["../bad"], []),
        (["gilt", "gilt"], ["original"], []),
        (["gilt"], ["ember"], ["fakename"]),
        (["paper"] * 25, ["original"], []),
        ([], ["original"], []),
    ],
)
def test_invalid_inputs_leave_no_delivery(tmp_path, finishes, palettes, keep):
    with pytest.raises(ValueError):
        build("planet", tmp_path / "new", finishes, palettes, keep=keep)
    assert not (tmp_path / "new").exists()


@pytest.mark.parametrize("budget", [0, 64 * 1024**2])
def test_repaint_matches_fresh_projection_and_is_independent(monkeypatch, budget):
    monkeypatch.setattr(render, "MAX_SAMPLE_BYTES", budget)
    base = Recipe(
        title="Protected shell and crossing glass",
        camera=Camera(span=7),
        light=Light(ground=-2.1),
        cuts=(Cut(azimuth=0, elevation=10),),
        items=[
            oval(
                "rim",
                "Rim",
                (0, 0, 0),
                (2,) * 3,
                "359678",
                wall=0.25,
                heads=8,
                finish="gilt",
                section="EEF491",
            ),
            oval("a", "A", (-0.45, -1, 0), (1,) * 3, "F7A342", opacity=0.5, cut=False),
            oval("b", "B", (0.45, -1, 0), (1,) * 3, "5577FF", opacity=0.6, cut=False),
        ],
    )
    projection = render.Projection(base, draft=True, reuse=True)
    assert bool(projection.samples) == bool(budget)
    for finish, palette, keep in [
        ("halo", "fern", ["rim"]),
        ("woodcut", "mono", []),
        ("halo", "dusk", ["rim"]),
    ]:
        recipe, _ = variant(base, finish, palette, keep)
        got, expected = {}, {}
        scene, record = render.paint_view(projection, recipe, got)
        assert (scene, record) == draw(recipe, draft=True, coverage=expected)
        assert got == expected
        assert any(len(item["layers"]) > 1 for item in record["items"][1:])
        scene.get("shadow").marks[0].ops.clear()
        record["items"][0]["drag"][0].clear()
    with pytest.raises(ValueError, match="camera"):
        render.paint_view(
            projection, base.model_copy(update={"camera": Camera(span=9)})
        )


def test_cancel_during_study_discards_earlier_variants(tmp_path):
    def cancel(stage=""):
        if stage.startswith("Drawing marine / halo"):
            raise ValueError("Cancelled")

    with pytest.raises(ValueError, match="Cancelled"):
        build(
            "planet",
            tmp_path / "book",
            ["paper", "halo"],
            ["marine"],
            draft=True,
            checkpoint=cancel,
        )
    assert not list(tmp_path.iterdir())


def test_book_replay_and_edit(tmp_path, monkeypatch):
    shadow_passes = []
    shadows = render.Shadows

    def count_shadows(*args):
        shadow_passes.append(1)
        return shadows(*args)

    monkeypatch.setattr(render, "Shadows", count_shadows)
    folder = tmp_path / "proof"
    source = tmp_path / "scene.json"
    original = recipe_for("planet").model_copy(
        update={"w": 480, "h": 360, "title": "<x> & the globe"}
    )
    source.write_text(original.model_dump_json(), encoding="utf8")
    report = build(
        tmp_path, folder, ["paper", "nacre"], ["marine"], draft=True, workers=2
    )
    assert len(shadow_passes) == 1
    assert len(report["variants"]) == 2
    assert len(PdfReader(folder / "editions.pdf").pages) == 2
    assert "&lt;x&gt; &amp; the globe" in (folder / "index.html").read_text("utf8")
    Image.open(folder / "contact.png").verify()
    assert (
        Recipe.model_validate_json((folder / "original.json").read_bytes()) == original
    )
    assert json.loads((folder / "editions.json").read_text("utf8")) == report
    ppt = folder / "editions.pptx"
    with ZipFile(ppt) as z:
        assert not any(n.startswith("ppt/media/") for n in z.namelist())
    deck = Presentation(ppt)
    assert len(deck.slides) == 2
    x = deck.slides[0].shapes[-1].left
    deck.slides[0].shapes[-1].left += 30000
    moved = tmp_path / "edit.pptx"
    deck.save(moved)
    assert Presentation(moved).slides[0].shapes[-1].left == x + 30000
    assert Presentation(ppt).slides[0].shapes[-1].left == x
    for i, row in enumerate(report["variants"]):
        entry = folder / row["path"]
        recipe = recipe_for(entry)
        assert recipe.finish == row["finish"]
        assert (entry / "graph.json").is_file()
        assert load_graph(entry / "graph.json").scene() == draw(recipe, draft=True)[0]
        native = Presentation(entry / "figure.pptx").slides[0]
        native.name = row["label"]
        stored = Presentation(ppt).slides[i]
        assert stored.part.blob == native.part.blob
        assert row["label"] in stored.notes_slide.notes_text_frame.text
    with pytest.raises(FileExistsError):
        build(tmp_path, folder, ["paper"], ["marine"])
