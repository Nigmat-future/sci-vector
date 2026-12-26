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
from quick import route
from spatial.collection import COLLECTION
from spatial.model import Recipe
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


def test_book_replay_and_edit(tmp_path):
    folder = tmp_path / "proof"
    source = tmp_path / "scene.json"
    original = recipe_for("planet").model_copy(
        update={"w": 480, "h": 360, "title": "<x> & the globe"}
    )
    source.write_text(original.model_dump_json(), encoding="utf8")
    report = build(
        tmp_path, folder, ["paper", "nacre"], ["marine"], draft=True, workers=2
    )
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
    for row in report["variants"]:
        assert recipe_for(folder / row["path"]).finish == row["finish"]
        assert (folder / row["path"] / "graph.json").is_file()
    with pytest.raises(FileExistsError):
        build(tmp_path, folder, ["paper"], ["marine"])
