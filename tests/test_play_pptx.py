"""Exercise the offline ES module through the same graph JSON as the editor."""

import shutil
import subprocess
from pathlib import Path
from typing import Final
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest
from harness.graph import Graph
from harness.scene import Box, Scene
from office_reader import read_slide
from pptx import Presentation
from pptx.util import Emu, Pt

MODULE: Final = Path(__file__).resolve().parents[1] / "docs/play/pptx.js"
NODE: Final = shutil.which("node")
RUN: Final = """
import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
if (process.argv[2] === "store") globalThis.CompressionStream = undefined;
const source = readFileSync(process.argv[1]).toString("base64");
const { pptx } = await import("data:text/javascript;base64," + source);
const graph = JSON.parse(readFileSync(0, "utf8"));
const original = JSON.stringify(graph);
const result = await pptx(graph);
assert(result instanceof Blob);
assert.equal(result.type, "application/vnd.openxmlformats-officedocument.presentationml.presentation");
assert.equal(JSON.stringify(graph), original);
process.stdout.write(Buffer.from(await result.arrayBuffer()));
"""


def export(scene: Scene, output: Path, *, compress: bool = True) -> Path:
    if not NODE:
        pytest.skip("Install Node.js 18+ to test the browser module")
    data = Graph.model_validate(scene).model_dump_json(exclude_defaults=True)
    result = subprocess.run(
        [
            NODE,
            "--input-type=module",
            "-e",
            RUN,
            MODULE,
            "zip" if compress else "store",
        ],
        input=data.encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=30,
    )
    _ = output.write_bytes(result.stdout)
    return output


@pytest.fixture(scope="module")
def edited(tmp_path_factory: pytest.TempPathFactory) -> Path:
    scene = Scene(960, 540, 'Vesicle "β" <cutaway> & labels')
    scene.layer("paper", "ground", "").rect(Box(0, 0, 960, 540), "FCFCF8")
    _ = scene.layer("empty", "node", "Removed")
    part = scene.layer("part-321", "node", 'Top & "bottom"')
    part.path(
        "Fold <wash>",
        [
            ("M", (-4.75, 35)),
            ("C", (30.25, 10), (60, 80.5), (80, 50)),
            ("L", (70, 69)),
            ("Z",),
            ("M", (40, 30)),
            ("L", (55, 45)),
        ],
        "98ADEF",
        "221137",
        1.25,
        0.327,
    )
    part.line([(10, 100), (150, 100)], "D36143", name="Edge")
    part.text("A & B < C  β", 100, 72.5, 14.25, "883344", True, "serif")
    part.marks[-1].opacity = 0.65
    return export(scene, tmp_path_factory.mktemp("drawing") / "edited.pptx")


def test_editable_groups_follow_the_final_layer_order(edited: Path) -> None:
    slide = read_slide(edited, width=960)
    assert slide.count == 1
    assert slide.page_emu == (12192000, 6858000)
    assert slide.scene.title == 'Vesicle "β" <cutaway> & labels'
    assert list(slide.shape_ids) == ["paper", "part-321"]
    part = slide.scene.get("part-321")
    assert part.label == 'Top & "bottom"'
    assert [mark.name for mark in part.marks] == ["Fold <wash>", "Edge", "Label"]
    assert not slide.warnings


def test_single_mark_keeps_its_name_without_a_layer_label(edited: Path) -> None:
    slide = read_slide(edited)
    assert slide.scene.get("paper").label == "Ground"


def test_empty_drawing_exports_a_blank_slide(tmp_path: Path) -> None:
    file = export(Scene(1024, 768, "Empty"), tmp_path / "blank.pptx")
    deck = Presentation(str(file))
    assert len(deck.slides) == 1
    assert len(deck.slides[0].shapes) == 0


def test_compound_curves_and_strokes_are_preserved(edited: Path) -> None:
    part = read_slide(edited, width=960).scene.get("part-321")
    curve, edge, _ = part.marks
    assert (curve.fill, curve.stroke, curve.width, curve.opacity) == (
        "98ADEF",
        "221137",
        1.25,
        0.327,
    )
    assert [op[0] for op in curve.ops] == ["M", "C", "L", "Z", "M", "L"]
    assert curve.ops[0][1] == pytest.approx((-4.75, 35))
    assert curve.ops[1][2] == pytest.approx((60, 80.5))
    assert curve.ops[-1][1] == pytest.approx((55, 45))
    assert (edge.fill, edge.stroke, edge.width) == (None, "D36143", 1)
    assert edge.ops[-1][1] == pytest.approx((150, 100))


def test_text_stays_live_and_centered(edited: Path) -> None:
    label = read_slide(edited, width=960).scene.get("part-321").marks[-1]
    assert label.text == "A & B < C  β"
    assert (label.bold, label.family, label.size) == (True, "serif", 14.25)
    assert (label.fill, label.opacity) == ("883344", 0.65)
    assert label.box.center == pytest.approx((100, 72.5), abs=0.001)


def test_moving_a_group_in_the_deck_moves_its_paths_and_text(
    edited: Path, tmp_path: Path
) -> None:
    deck = Presentation(str(edited))
    group = deck.slides[0].shapes[1]
    group.left = Emu(group.left + Pt(21))
    moved = tmp_path / "moved.pptx"
    deck.save(str(moved))
    part = read_slide(moved, width=960).scene.get("part-321")
    assert part.marks[0].ops[0][1] == pytest.approx((16.25, 35))
    assert part.marks[-1].box.center == pytest.approx((121, 72.5), abs=0.001)


def test_native_slide_has_no_image_or_external_links(edited: Path) -> None:
    deck = Presentation(str(edited))
    assert deck.core_properties.title == 'Vesicle "β" <cutaway> & labels'
    assert len(deck.slides[0].shapes) == 2
    assert deck.slides[0].slide_layout.slide_master == deck.slide_master
    with ZipFile(edited) as archive:
        assert archive.testzip() is None
        assert not any("/media/" in name for name in archive.namelist())
        for name in archive.namelist():
            if name.endswith(".rels"):
                for rel in ET.fromstring(archive.read(name)):
                    assert rel.get("TargetMode") != "External"
        slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
    ids = [elem.attrib["id"] for elem in slide.iterfind(".//{*}cNvPr")]
    assert len(set(ids)) == len(ids)
    assert len(slide.findall(".//{*}custGeom")) == 3
    assert not slide.findall(".//{*}pic")


@pytest.mark.parametrize("compression", [ZIP_DEFLATED, ZIP_STORED])
def test_large_path_on_portrait_poster(tmp_path: Path, compression: int) -> None:
    scene = Scene(480, 960, "Detailed outline", poster=True)
    part = scene.layer("outline", "node", "Contour")
    part.line([(i % 320, i // 320) for i in range(10001)], "C50019", 2, 0.5)
    file = export(
        scene, tmp_path / "outline.pptx", compress=compression == ZIP_DEFLATED
    )
    with ZipFile(file) as archive:
        assert archive.getinfo("ppt/slides/slide1.xml").compress_type == compression
    slide = read_slide(file, width=480)
    assert slide.page_emu == (16459200, 32918400)
    outline = slide.scene.get("outline").marks[0]
    assert len(outline.ops) == 10001
    assert outline.ops[-1][1] == pytest.approx((80, 31))
    assert (outline.opacity, outline.width) == (0.5, 2)
