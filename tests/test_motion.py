"""Seek, replay, safety and package contracts for vector animation."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import runpy
import sys
from itertools import pairwise
from pathlib import Path

import pytest
from lxml import html

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.exports import svg_text
from harness.scene import Box, Scene
from motion import Timeline, animate, cli, reveal
from motion.timeline import bind
from studio.document import load_scene, save_scene


def figure():
    scene = Scene(320, 180, "A short orbit")
    scene.layer("ground", "extra", "").rect(Box(0, 0, 320, 180), "FCFDFD")
    scene.layer("heading", "title", "Orbit").text("Orbit", 160, 20, 16, "1C3042")
    scene.layer("body", "node", "Planet").oval(55, 90, 15, 15, "156786")
    scene.layer("focus", "node", "Star").oval(150, 90, 22, 22, "FA8C42")
    scene.layer("link", "edge", "", source="body", target="focus").line(
        [(70, 90), (128, 90)], "001122", 2
    )
    return scene


def test_reveal_pins_context_and_replays_by_id(tmp_path):
    scene = figure()
    before = svg_text(scene)
    timeline = reveal(scene)
    assert list(timeline.tracks) == ["body", "focus", "link"]
    assert [cue.text for cue in timeline.captions] == [
        "Planet",
        "Star",
        "Planet → Star",
    ]
    tracks = bind(scene, timeline)
    assert tracks["focus"].at(0).opacity == 0
    assert all(track.at(timeline.duration).opacity == 1 for track in tracks.values())
    result = animate(scene, tmp_path / "first", timeline)
    json.dumps(result, allow_nan=False)
    assert (
        svg_text(scene) == before == Path(result["source"]).read_text(encoding="utf8")
    )
    restored = Timeline.model_validate_json(Path(result["timeline"]).read_bytes())
    assert restored == timeline
    copy = animate(load_scene(Path(result["graph"])), tmp_path / "copy", restored)
    assert (
        Path(copy["files"]["html"]).read_bytes()
        == Path(result["files"]["html"]).read_bytes()
    )
    with pytest.raises(FileExistsError):
        animate(scene, tmp_path / "first", timeline)
    assert load_scene(tmp_path / "first").title == scene.title


def test_sparse_keyframes_are_absolute_and_seekable():
    tl = Timeline(
        duration=3,
        tracks={
            "body": [
                {"t": 1, "x": 100, "rotation": 90, "scale": 2, "ease": "ease-in"},
                {"t": 2, "opacity": 0, "ease": "hold"},
                {"t": 3, "x": 0, "ease": "ease-out"},
            ]
        },
        pivots={"body": [40, 90]},
        captions=[
            {"start": 1, "end": 2, "text": "A"},
            {"start": 2, "end": 3, "text": "B"},
        ],
    )
    track = bind(figure(), tl)["body"]
    assert track.at(0.5).x == 25
    assert track.at(1).point(55, 90, track.pivot) == pytest.approx((140, 120))
    assert track.at(1.99).opacity == 1
    assert track.at(2).opacity == 0
    assert track.at(2.5).x == 25
    assert track.at(3).rotation == 90
    assert track.at(0.5).x == 25
    assert [tl.caption_at(t) for t in [0, 1, 2, 3, 1]] == ["", "A", "B", "B", "A"]


def test_receptor_unfolds_into_one_native_path_per_cell():
    from studio.unfold import FIELD

    study = runpy.run_path(str(ROOT / "examples/motion/receptor.py"))
    scene, timeline = study["example"]()
    tracks = bind(scene, timeline)
    assert len(tracks) == 475
    cells = set()
    field = FIELD
    for key, track in tracks.items():
        assert track.at(0) == track.at(timeline.duration)
        (mark,) = scene.get(key).marks
        assert mark.ops and not mark.text
        pose = track.at(4)
        x, y = pose.point(*mark.box.center, track.pivot)
        col, row = (x - field.x) * 19 / field.w, (y - field.y) * 25 / field.h
        assert col % 1 == pytest.approx(0.5) and row % 1 == pytest.approx(0.5)
        edge = mark.width if mark.stroke else 0
        assert (mark.box.w + edge) * pose.scale < field.w / 19
        assert (mark.box.h + edge) * pose.scale < field.h / 25
        cells.add((int(col), int(row)))
    assert cells == {(col, row) for row in range(25) for col in range(19)}


def test_reveal_preserves_imported_context_and_reads_existing_details():
    scene = figure()
    scene.get("ground").role = "ground"
    scene.get("ground").id = "page"
    for line in ("This label", "came from the drawing"):
        scene.get("body").text(line, 80, 130, 12, "155577", name="Detail")
    for key in ("edge-1", "edge-2"):
        scene.layer(key, "edge", key).line([(20, 100), (290, 100)], "101010")
    tl = reveal(scene)
    assert "page" not in tl.tracks
    assert tl.captions[0].text == "This label came from the drawing"
    assert tl.captions[-1].text == "Connections"
    assert tl.tracks["edge-1"] == tl.tracks["edge-2"]


@pytest.mark.parametrize(
    "bad",
    [
        {"duration": 0},
        {"duration": float("inf")},
        {"tracks": {"body": []}},
        {"tracks": {"body": [{"t": 0.5}, {"t": 0.5}]}},
        {"tracks": {"body": [{"t": 3}]}},
        {"tracks": {"body": [{"t": 0, "x": float("nan")}]}},
        {"tracks": {"body": [{"t": 0, "opacity": 1.01}]}},
        {"tracks": {"body": [{"t": 0, "scale": 0}]}},
        {"tracks": {"body": [{"t": 0, "ease": "elastic"}]}},
        {"tracks": {"body": [{"t": 0, "rotate": 3}]}},
        {"pivots": {"missing": [20, 20]}},
        {
            "captions": [
                {"start": 0, "end": 1, "text": "A"},
                {"start": 0.5, "end": 2, "text": "B"},
            ]
        },
        {"captions": [{"start": 0, "end": 1, "text": "\x00"}]},
    ],
)
def test_invalid_timeline(bad):
    spec = {"duration": 2, "tracks": {"body": [{"t": 0}, {"t": 1, "x": 4}]}}
    with pytest.raises(ValueError):
        Timeline.model_validate(spec | bad)


def test_untrusted_labels_are_data(tmp_path):
    # Includes an ID colliding with a control, a script end tag and template tokens.
    attack = '</script><script>window.injection=1</script><img src=x onerror="alert(1)">{{SVG}}&'
    scene = Scene(320, 180, attack)
    layer = scene.layer("play", "node", attack)
    layer.text(attack, 160, 90, 8, "0A3953", name=attack)
    report = animate(scene, tmp_path / "offline", reveal(scene))
    markup = Path(report["files"]["html"]).read_text(encoding="utf8")
    page = html.fromstring(markup)
    assert page.xpath("string(//h1)") == attack
    assert page.xpath("string(//svg[@id='diagram']//text)") == attack
    assert len(page.xpath("//*[@id='play']")) == 1
    assert len(page.xpath("//g[@data-layer-id='play']")) == 1
    assert not page.xpath(
        "//img | //iframe | //object | //foreignobject | //*[@onerror] | //*[@src]"
    )
    assert "innerHTML" not in markup
    config, code = page.xpath("//script")
    assert json.loads(config.text)["captions"][0]["text"] == attack
    policy = page.xpath("//meta[@http-equiv]/@content")[0]
    assert "default-src 'none'" in policy
    for block in (code, page.xpath("//style")[0]):
        digest = base64.b64encode(hashlib.sha256(block.text.encode()).digest()).decode()
        assert f"'sha256-{digest}'" in policy


def test_unknown_layer_and_failed_encode_publish_nothing(tmp_path, monkeypatch):
    scene = figure()
    tl = reveal(scene)
    scene.get("focus").id = "changed"
    with pytest.raises(ValueError, match="focus"):
        animate(scene, tmp_path / "unknown", tl)
    scene.get("changed").id = "focus"
    monkeypatch.setattr("shutil.which", lambda _: None)
    with pytest.raises(RuntimeError, match="ffmpeg"):
        animate(scene, tmp_path / "partial", tl, formats=("html", "mp4"))
    with pytest.raises(ValueError):
        animate(scene, tmp_path / "escape", tl, formats=("../outside",))
    scene.get("body").marks[0].fill = '000000"/><injected x="'
    with pytest.raises(ValueError):
        animate(scene, tmp_path / "bad", tl)
    assert list(tmp_path.iterdir()) == []


def test_cli_default_and_authored_timeline(tmp_path, capsys):
    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers(dest="cmd", required=True))
    graph = tmp_path / "figure.json"
    save_scene(figure(), graph)
    args = parser.parse_args(["animate", str(graph), "-o", str(tmp_path / "auto")])
    assert cli.run(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert list(report["files"]) == ["html"]
    args = parser.parse_args(
        [
            "animate",
            str(graph),
            "--timeline",
            report["timeline"],
            "--formats",
            "html,pptx",
            "-o",
            str(tmp_path / "authored"),
        ]
    )
    assert cli.run(args) == 0
    rerun = json.loads(capsys.readouterr().out)
    assert set(rerun["files"]) == {"html", "pptx"}
    assert Path(report["timeline"]).read_bytes() == Path(rerun["timeline"]).read_bytes()


def test_kepler_geometry_matches_the_claim():
    demo = runpy.run_path(str(ROOT / "examples/motion/kepler.py"))
    scene, tl = demo["example"]()
    tracks = bind(scene, tl)
    expected = math.pi * demo["A"] * demo["B"] / 8
    arcs = []
    for key in ("a", "b"):
        area, length = 0, 0
        for i in range(demo["N"]):
            layer = scene.get(f"sector-{key}-{i + 1}")
            vertices = [op[1] for op in layer.marks[0].ops if op[0] in ("M", "L")]
            length += sum(math.dist(a, b) for a, b in pairwise(vertices[1:]))
            area += (
                abs(
                    sum(
                        x * v - y * u
                        for (x, y), (u, v) in pairwise(vertices + vertices[:1])
                    )
                )
                / 2
            )
        assert area == pytest.approx(expected, rel=0.0003)
        arcs.append(length)
        planet = tracks[f"planet-{key}"]
        ray = tracks[f"radius-{key}"]
        for t in planet.times:
            center = planet.at(t).point(*planet.pivot, planet.pivot)
            assert ray.at(t).point(*planet.pivot, ray.pivot) == pytest.approx(center)
    assert arcs[0] > arcs[1]
