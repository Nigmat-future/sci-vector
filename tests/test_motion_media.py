"""Decode actual encoder output and inspect editable native transitions."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest
from lxml import etree as ET
from PIL import Image, ImageChops
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.scene import Scene
from motion import Timeline, animate
from motion.powerpoint import NS


def moving_disc():
    scene = Scene(200, 100, "Velocity")
    scene.layer("disc", "node", "Disc").oval(30, 50, 15, 15, "CC2525")
    timeline = Timeline(
        duration=1,
        tracks={"disc": [{"t": 0}, {"t": 1, "x": 140}]},
        captions=[
            {"start": 0, "end": 0.5, "text": "Starting point"},
            {"start": 0.5, "end": 1, "text": "Destination"},
        ],
    )
    return scene, timeline


def check_motion(first, last, width):
    def red(frame, x):
        r, g, b = frame.getpixel((round(x * width), width // 4))
        return r > 160 and g < 85 and b < 85

    assert red(first, 0.15) and not red(first, 0.85)
    assert red(last, 0.85) and not red(last, 0.15)
    assert first.height > width // 2
    band = (0, width // 2 + 2, width, first.height)
    assert ImageChops.difference(first.crop(band), last.crop(band)).getbbox()


def test_gif_palette_delays_and_burned_captions(tmp_path):
    scene, timeline = moving_disc()
    result = animate(
        scene, tmp_path / "gif", timeline, formats=("gif",), width=320, fps=24
    )
    with Image.open(result["files"]["gif"]) as image:
        assert image.n_frames == 24 and image.info["loop"] == 0
        first = image.convert("RGB")
        duration = 0
        for i in range(image.n_frames):
            image.seek(i)
            duration += image.info["duration"]
        assert duration == 1000
        check_motion(first, image.convert("RGB"), 320)


def test_gif_retains_a_one_frame_signal_between_palette_samples(tmp_path):
    scene = Scene(200, 120, "Short event")
    scene.layer("signal", "node", "Pulse").oval(100, 60, 30, 30, "21965A")
    tl = Timeline(
        duration=1,
        tracks={
            "signal": [
                {"t": 0, "opacity": 0},
                {"t": 0.04, "opacity": 1},
                {"t": 0.08, "opacity": 0},
            ]
        },
    )
    result = animate(
        scene, tmp_path / "signal", tl, formats=("gif",), width=200, fps=25
    )
    with Image.open(result["files"]["gif"]) as image:
        for i, expected in enumerate([(255, 255, 255), (33, 150, 90), (255, 255, 255)]):
            image.seek(i)
            assert image.convert("RGB").getpixel((100, 60)) == expected


@pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")),
    reason="H.264 integration needs ffmpeg and ffprobe",
)
def test_mp4_h264_padding_and_streamed_gif(tmp_path):
    scene, timeline = moving_disc()
    result = animate(
        scene, tmp_path / "movie", timeline, formats=("mp4", "gif"), width=321, fps=12
    )
    mp4 = result["files"]["mp4"]
    stream = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_streams",
                "-of",
                "json",
                mp4,
            ]
        )
    )["streams"][0]
    assert (stream["codec_name"], stream["pix_fmt"]) == ("h264", "yuv420p")
    w, h = stream["width"], stream["height"]
    assert w == 322 and h % 2 == 0 and int(stream["nb_frames"]) == 12
    assert float(stream["duration"]) == pytest.approx(1)
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            mp4,
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ]
    )
    stride = w * h * 3
    assert len(raw) == stride * 12
    check_motion(
        Image.frombytes("RGB", (w, h), raw[:stride]),
        Image.frombytes("RGB", (w, h), raw[-stride:]),
        321,
    )
    with Image.open(result["files"]["gif"]) as gif:
        assert gif.width == 321 and gif.n_frames == 12


def test_morph_native_curves_text_transform_and_alpha(tmp_path):
    scene = Scene(320, 180, "Native pose")
    group = scene.layer("body", "node", "Tracked group")
    group.oval(50, 80, 20, 20, "008899", opacity=0.6)
    group.text("A", 50, 80, 16, "FFFFFF")
    timeline = Timeline(
        duration=2,
        tracks={
            "body": [
                {"t": 0, "opacity": 0.5},
                {"t": 0.5},
                {"t": 1.5, "x": 40, "rotation": 90, "scale": 1.5, "opacity": 1},
            ]
        },
        pivots={"body": [40, 80]},
        captions=[
            {"start": 0, "end": 1.5, "text": "Before"},
            {"start": 1.5, "end": 2, "text": "After"},
        ],
    )
    report = animate(scene, tmp_path / "deck", timeline, formats=("pptx",))
    path = report["files"]["pptx"]
    ppt = Presentation(path)
    assert len(ppt.slides) == report["slides"] == 3
    obj = ppt.slides[1].shapes[0]
    assert obj.name == "!!body" and obj.shape_type == MSO_SHAPE_TYPE.GROUP
    assert obj.shapes[1].text == "A"
    assert obj.rotation == 90
    unit = ppt.slide_width / scene.w
    assert (obj.left + obj.width / 2) / unit == pytest.approx(80)
    assert (obj.top + obj.height / 2) / unit == pytest.approx(95)
    assert obj.width / unit == pytest.approx(60)
    with ZipFile(path) as package:
        assert package.testzip() is None
        assert not any(n.startswith("ppt/media/") for n in package.namelist())
        slides = [
            ET.fromstring(package.read(f"ppt/slides/slide{i}.xml")) for i in range(1, 4)
        ]
    first, second, last = slides
    assert first.find("p:transition", NS).get("advTm") == "500"
    choice = second.find("mc:AlternateContent/mc:Choice", NS)
    assert choice.get("Requires") == "p159"
    assert choice.find("p:transition/p159:morph", NS).get("option") == "byObject"
    assert choice.find("p:transition", NS).get(f"{{{NS['p14']}}}dur") == "1000"
    assert second.find(".//mc:Fallback/p:transition/p:fade", NS) is not None
    assert "advTm" not in last.find("p:transition", NS).attrib
    alphas = first.xpath(".//p:grpSp//a:alpha/@val", namespaces=NS)
    assert alphas == ["30000", "50000"]
    for slide in slides:
        assert slide.find(".//a:custGeom//a:cubicBezTo", NS) is not None
        assert not slide.xpath("//p:pic|//a:blip", namespaces=NS)
        ids = slide.xpath(".//p:cNvPr/@id", namespaces=NS)
        assert len(ids) == len(set(ids))
    assert "Before" in first.xpath("//a:t/text()", namespaces=NS)
    assert "After" in last.xpath("//a:t/text()", namespaces=NS)
    assert "Before" not in last.xpath("//a:t/text()", namespaces=NS)


def test_group_zoom_scales_powerpoint_pen_and_type_once(tmp_path):
    from office_reader import read_slide

    scene = Scene(1200, 720, "Zoom")
    group = scene.layer("sample", "node", "Pen and type")
    group.line([(300, 240), (900, 240)], "F40F0F", width=20)
    group.text("Scale", 600, 460, 102, "163DAD")
    timeline = Timeline(
        duration=4,
        tracks={"sample": [{"t": 0}, {"t": 1.5, "scale": 0.5}, {"t": 3, "scale": 1.5}]},
    )
    path = Path(
        animate(scene, tmp_path / "zoom", timeline, formats=("pptx",))["files"]["pptx"]
    )
    with ZipFile(path) as deck:
        for i, ratio in enumerate((1, 0.5, 1.5), 1):
            root = ET.fromstring(deck.read(f"ppt/slides/slide{i}.xml"))
            assert int(root.find(".//p:grpSp//a:ln[@w]", NS).get("w")) == round(
                16 * 12700 * ratio
            )
            assert int(root.find(".//p:grpSp//a:rPr", NS).get("sz")) == round(
                8160 * ratio
            )
            slide = read_slide(path, i, width=1200)
            (marks,) = (
                layer.marks
                for layer in slide.scene.layers
                if layer.id in slide.shape_ids
            )
            assert next(m.size for m in marks if m.text) == pytest.approx(102 * ratio)
            assert next(m.width for m in marks if m.stroke) == pytest.approx(20 * ratio)


def test_complete_turn_is_split_and_hold_is_a_cut(tmp_path):
    scene, _ = moving_disc()
    tl = Timeline(
        duration=2,
        tracks={"disc": [{"t": 1, "rotation": 360}, {"t": 2, "x": 50, "ease": "hold"}]},
    )
    report = animate(scene, tmp_path / "turn", tl, formats=("pptx",))
    deck = Presentation(report["files"]["pptx"])
    assert [slide.shapes[0].rotation for slide in deck.slides] == [
        0,
        90,
        180,
        270,
        0,
        0,
    ]
    assert deck.slides[-1].shapes[0].left > deck.slides[-2].shapes[0].left
    with ZipFile(report["files"]["pptx"]) as package:
        penultimate = ET.fromstring(package.read("ppt/slides/slide5.xml"))
        final = ET.fromstring(package.read("ppt/slides/slide6.xml"))
    assert penultimate.find(".//mc:Choice/p:transition", NS).get("advTm") == "1000"
    assert final.find(".//p159:morph", NS) is None


def test_early_encoder_exit_preserves_diagnostics_and_discards_staging(
    tmp_path, monkeypatch
):
    scene, tl = moving_disc()
    spawn = subprocess.Popen

    def reject(_command, **kwargs):
        return spawn(
            [sys.executable, "-c", "raise SystemExit('Unavailable encoder')"], **kwargs
        )

    monkeypatch.setattr("motion.render.shutil.which", lambda _: sys.executable)
    monkeypatch.setattr("motion.render.subprocess.Popen", reject)
    with pytest.raises(RuntimeError, match="Unavailable encoder"):
        animate(scene, tmp_path / "broken", tl, formats=("html", "mp4"))
    assert list(tmp_path.iterdir()) == []
