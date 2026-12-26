"""Geometry and quality checks at the actual scene, Orbit and CLI boundaries."""

from argparse import Namespace
from pathlib import Path
from typing import get_args

import pytest
from composition import cli
from composition.scene import build
from editions.build import variant
from harness.exports import svg_text
from PIL import Image
from pptx import Presentation
from quick import route
from spatial.collection import COLLECTION
from spatial.examples import EXAMPLES, oval
from spatial.model import Camera, Cut, Finish, Light, Recipe
from spatial.render import draw
from spatial_motion import output
from spatial_motion.flight import Flight, Plan, load


def test_quick_starter_names_and_camera_replay(tmp_path, capsys):
    names = {
        "chloroplast": ["叶绿体", "chloroplast"],
        "mitochondrion": ["线粒体", "mitochondrion"],
        "planet": ["岩质行星", "rocky planet"],
        "spiral": ["对数螺旋", "logarithmic spiral"],
        "weave": ["平纹织物", "plain weave"],
        "cable": ["七芯电缆", "seven-conductor cable"],
    }
    assert names.keys() == COLLECTION.keys()
    assert cli.run(Namespace(list=True)) == 0
    catalog = capsys.readouterr().out
    for name, phrases in names.items():
        original = EXAMPLES[name]()
        assert name in catalog and original.title in catalog
        for phrase in phrases:
            assert route(phrase)["example"] == name
        folder = tmp_path / name
        build(Path(name), folder, draft=True, azimuth=original.camera.azimuth + 3)
        recovered = load(folder)
        assert recovered.camera.azimuth == original.camera.azimuth + 3
        assert recovered.items == original.items and recovered.cuts == original.cuts
        assert Presentation(folder / "figure.pptx").slides[0].shapes
        assert (folder / "figure.pdf").read_bytes().startswith(b"%PDF")


def test_twelve_finishes_hold_geometry_and_visibility():
    base = EXAMPLES["planet"]()
    images = set()
    for finish in get_args(Finish):
        scene, mapping = variant(base, finish, "original")
        assert not mapping
        assert scene.items == base.items and scene.cuts == base.cuts
        assert scene.camera == base.camera and scene.light == base.light
        projected, record = draw(scene, draft=True)
        assert not record["visibility"]["issues"]
        assert all(o["layers"] for o in record["items"])
        images.add(svg_text(projected))
    assert len(images) == 12


def specimen():
    return Recipe(
        title="Camera and light",
        w=400,
        h=320,
        light=Light(shadows=False),
        camera=Camera(span=6),
        items=(
            oval("outer", "Surface", (0, 0, 0), (1.8, 1.6, 2.1), "4F85C4"),
            oval("inner", "Interior", (0, 0, 0), (0.55,) * 3, "9763C8"),
        ),
    )


def test_32_frame_loop_and_coverage(tmp_path, monkeypatch):
    monkeypatch.setattr(output.shutil, "which", lambda _: None)
    out = tmp_path / "loop"
    recipe = specimen()
    plan = Plan(turn=360, frames=32, keys=4, size=300)
    report = output.build(recipe, plan, out)
    assert report["order"] == list(range(1, 33))
    assert report["keys"] == [1, 9, 17, 25]
    assert report["always_hidden"] == ["inner"]
    assert report["edge_frames"] == []
    assert len(Presentation(out / "keyframes.pptx").slides) == 4
    with Image.open(out / "orbit.gif") as gif:
        assert gif.n_frames == 32
    for number in report["keys"]:
        key = report["frames"][number - 1]["key_check"]
        assert key["preview_marks"] and key["export_marks"]
        assert key["issues"] == {"inner": "hidden"}
        assert load(out / "keys" / f"{number:03}") == Flight(recipe, plan).sample(
            number - 1
        )
    assert not (out / "orbit.mp4").exists()


def test_edge_empty_cut_and_midrun_cancel(tmp_path):
    base = specimen()
    clipped = base.model_copy(update={"camera": Camera(span=1.2)})
    report = output.build(
        clipped, Plan(turn=60, draft=True, frames=3), tmp_path / "clip"
    )
    assert report["edge_frames"] == [1, 2, 3]
    cut = base.model_copy(update={"cuts": (Cut(offset=3),)})
    with pytest.raises(ValueError, match="frame 3"):
        output.build(cut, Plan(frames=3, cut_to=-3, draft=True), tmp_path / "empty")
    assert not (tmp_path / "empty").exists()

    def cancel(stage=""):
        if "frame 2" in stage:
            raise ValueError("Cancelled")

    with pytest.raises(ValueError, match="Cancelled"):
        output.build(
            base, Plan(frames=3, draft=True), tmp_path / "cancel", checkpoint=cancel
        )
    assert not (tmp_path / "cancel").exists()
