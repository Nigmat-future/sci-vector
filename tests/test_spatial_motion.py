"""Spatial sweeps use real section geometry and native, reusable keyframes."""

import argparse
import json
from zipfile import ZipFile

import pytest
from harness.graph import load_graph
from PIL import Image
from pptx import Presentation
from spatial.examples import oval
from spatial.model import Camera, Cut, Light, Recipe
from spatial_motion import cli, output
from spatial_motion.flight import Flight, Plan, load


def specimen(**kwargs):
    return Recipe(
        title="Layer </script> & core",
        w=400,
        h=320,
        camera=Camera(azimuth=5, elevation=12, span=6),
        cuts=(Cut(azimuth=0, elevation=15, offset=1),),
        light=Light(shadows=False),
        items=(
            oval("case", "Case", (0, 0, 0), (2.4, 1.75, 1.8), "208A75", wall=0.25),
            oval("core", "Core", (-0.55, 0, 0.3), (0.58,) * 3, "C65342", cut=False),
        ),
        **kwargs,
    )


def test_cut_only_leaves_camera_and_other_planes_alone():
    scene = specimen()
    second = Cut(azimuth=120, offset=0.2)
    with_wedge = scene.model_copy(update={"cuts": (*scene.cuts, second)})
    move = Flight(with_wedge, Plan(cut_plane=2, cut_to=-0.8, frames=5))
    assert move.order == [0, 1, 2, 3, 4, 3, 2, 1]
    assert move.keys == [0, 2, 4]
    assert move.sample(0) == with_wedge
    mid = move.sample(2)
    assert mid.camera == scene.camera and mid.light == scene.light
    assert mid.items is scene.items and mid.cuts[0] == scene.cuts[0]
    assert mid.cuts[1].offset == pytest.approx(-0.3)
    assert move.sample(4).cuts[1].offset == -0.8
    assert with_wedge.cuts[1].offset == 0.2


def test_whole_turn_has_no_doubled_endpoint():
    scene = specimen()
    move = Flight(scene, Plan(turn=-360, light_turn=360, frames=8, keys=4))
    assert move.order == list(range(8)) and move.keys == [0, 2, 4, 6]
    samples = [move.sample(i) for i in move.order]
    assert [p.camera.azimuth % 360 for p in samples] == [
        (5 - 45 * i) % 360 for i in range(8)
    ]
    for p in samples:
        assert Recipe.model_validate_json(p.model_dump_json()) == p
    assert not Flight(scene, Plan(turn=360, elevation_to=18)).periodic
    assert Flight(scene, Plan(light_turn=-360)).periodic
    assert Flight(scene, Plan()).turn == 90


def test_combined_motion_and_ease():
    scene = specimen()
    move = Flight(
        scene, Plan(turn=360, elevation_to=32, light_turn=-20, cut_from=3, frames=5)
    )
    assert move.sample(1).camera.elevation < 17
    assert move.sample(2).cuts[0].offset == 2
    end = move.sample(4)
    assert end.camera.elevation == 32 and end.camera.azimuth % 360 == 5
    assert end.light.azimuth == scene.light.azimuth - 20
    assert end.cuts == scene.cuts
    assert (
        Flight(scene, Plan(frames=5, elevation_to=32, linear=True))
        .sample(1)
        .camera.elevation
        == 17
    )


@pytest.mark.parametrize(
    "options",
    [
        {"frames": 2},
        {"frames": 3, "keys": 4},
        {"elevation_to": 91},
        {"turn": float("nan")},
        {"cut_to": float("inf")},
        {"cut_plane": 2, "cut_to": 1},
        {"turn": 0},
        {"cut_from": 1},
        {"draft": True, "full": True},
    ],
)
def test_reject_bad_moves(options):
    with pytest.raises(ValueError):
        Flight(specimen(), Plan(**options))


def test_rejects_flat_projection_and_existing_output(tmp_path):
    (tmp_path / "scene.json").write_text('{"format":"sci-vector.graph/1"}')
    with pytest.raises(ValueError, match="spatial"):
        load(tmp_path)
    with pytest.raises(FileExistsError):
        output.build(specimen(), Plan(), tmp_path)
    with pytest.raises(ValueError, match="frame 1"):
        output.build(
            specimen().model_copy(update={"camera": Camera(target=(85, 80, 60))}),
            Plan(frames=3, draft=True),
            tmp_path / "bad",
        )
    assert [p.name for p in tmp_path.iterdir()] == ["scene.json"]


def test_cli_bundle_and_native_edit(tmp_path, capsys):
    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers())
    out = tmp_path / "motion"
    scene = specimen(paper=None)
    path = tmp_path / "input.json"
    path.write_text(scene.model_dump_json(), encoding="utf8")
    args = parser.parse_args(
        [
            "orbit",
            str(path),
            "--turn",
            "-52",
            "--cut-to",
            "0.12",
            "--keys",
            "2",
            "--draft",
            "--frames",
            "3",
            "--fps",
            "12",
            "--size",
            "360",
            "-o",
            str(out),
        ]
    )
    assert cli.run(args) == 0
    assert "keyframes.pptx" in capsys.readouterr().out
    assert load(out) == scene
    report = json.loads((out / "orbit.json").read_text(encoding="utf8"))
    move = Flight(scene, Plan.model_validate(report["plan"]))
    assert report["keys"] == [1, 3] and report["order"] == [1, 2, 3, 2]
    with Image.open(out / "orbit.gif") as im:
        assert im.n_frames == 4
        elapsed = 0
        for n in range(im.n_frames):
            im.seek(n)
            elapsed += im.info["duration"]
        assert elapsed == 330
    with Image.open(out / "contact.png") as im:
        im.verify()
    html = (out / "index.html").read_text(encoding="utf8")
    assert "Layer </script>" not in html and html.count("data:image/png;base64,") == 3
    with ZipFile(out / "keyframes.pptx") as bundle:
        assert not any(name.startswith("ppt/media/") for name in bundle.namelist())
    deck = Presentation(out / "keyframes.pptx")
    assert len(deck.slides) == 2
    for n, slide in zip(report["keys"], deck.slides, strict=True):
        key = out / "keys" / f"{n:03}"
        assert load(key) == move.sample(n - 1)
        assert load_graph(key / "graph.json").layers
        assert (key / "figure.pdf").read_bytes().startswith(b"%PDF")
        assert "<image" not in (key / "figure.svg").read_text(encoding="utf8")
        assert f"frame {n:03}" in slide.notes_slide.notes_text_frame.text
        single = Presentation(key / "figure.pptx")
        assert [s.name for s in slide.shapes] == [
            s.name for s in single.slides[0].shapes
        ]
    shape = deck.slides[1].shapes[0]
    previous = shape.left
    shape.left += 12000
    deck.save(tmp_path / "changed.pptx")
    assert (
        Presentation(tmp_path / "changed.pptx").slides[1].shapes[0].left
        == previous + 12000
    )
    assert Presentation(out / "keyframes.pptx").slides[1].shapes[0].left == previous


def test_video_uses_preview_order_and_missing_encoder_fails_before_render(
    tmp_path, monkeypatch
):
    from contextlib import contextmanager
    from io import BytesIO

    import motion.render

    movie = tmp_path / "orbit.mp4"
    content = BytesIO()

    @contextmanager
    def encoder(path, fps):
        assert path == movie and fps == 17
        yield content

    monkeypatch.setattr(motion.render, "_mp4", encoder)
    output._video(
        movie, [b"a", b"b", b"c"], {"plan": {"fps": 17}, "order": [1, 2, 3, 2]}
    )
    assert content.getvalue() == b"abcb"
    monkeypatch.setattr(output.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="ffmpeg"):
        output.build(specimen(), Plan(mp4=True), tmp_path / "absent")
    assert not (tmp_path / "absent").exists()
