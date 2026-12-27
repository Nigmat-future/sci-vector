"""Geometry, static teaching text and independent native rotations."""

from io import BytesIO
from math import hypot, sqrt
from zipfile import ZipFile

import pytest
import test_workbench
from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

local = test_workbench.local
API = "/api/teaching/moire"


def test_triangular_rows(local):
    model = local.get(API).json()
    rows, radius, dot = model["rows"], model["radius"], model["dot"]
    assert model["maxAngle"] == 12
    assert rows == [[-y, half] for y, half in reversed(rows)]
    assert rows[len(rows) // 2] == [0, int(radius - dot)]
    for i, (y, half) in enumerate(rows):
        row = i - len(rows) // 2
        assert y == pytest.approx(row * sqrt(3) / 2)
        # Together with unit step within a row this gives six equidistant neighbours.
        assert half % 1 == (row % 2) / 2
        assert hypot(y, half) <= radius - dot < hypot(y, half + 1)


def test_angle_bounds(local):
    for angle in ("-0.1", "12.1", "4.05", "inf", "NaN", "bad"):
        result = local.get(API + ".pptx", params={"angle": angle})
        assert result.status_code == 422, angle


def _groups(slide):
    groups = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.GROUP]
    assert [s.name for s in groups] == ["Lower lattice", "Upper lattice"]
    return groups


def _bounds(shape):
    return shape.left, shape.top, shape.width, shape.height


@pytest.mark.parametrize("angle", [0, 5, 9.2, 12])
def test_native_layers(local, angle):
    model = local.get(API).json()
    result = local.get(API + ".pptx", params={"angle": angle})
    assert result.is_success
    assert result.headers["content-type"].endswith(".presentationml.presentation")
    assert f"moire-{angle:.1f}deg.pptx" in result.headers["content-disposition"]
    with ZipFile(BytesIO(result.content)) as archive:
        assert not any(
            n.startswith("ppt/media/") or n.endswith((".jpeg", ".png", ".svg"))
            for n in archive.namelist()
        )
        xml = etree.fromstring(archive.read("ppt/slides/slide1.xml"))
    assert not xml.findall(".//{*}pic") and not xml.findall(".//{*}blip")
    slide = Presentation(BytesIO(result.content)).slides[0]
    lower, upper = _groups(slide)
    assert _bounds(lower) == _bounds(upper)
    assert lower.rotation == 0 and upper.rotation == angle
    # Every centre and every path is shared. Rotation belongs only to the outer group.
    for a, b, (_, half) in zip(lower.shapes, upper.shapes, model["rows"], strict=True):
        assert _bounds(a) == _bounds(b)
        assert a.rotation == b.rotation == 0
        assert str(a.fill.fore_color.rgb) == model["lower"]
        assert str(b.fill.fore_color.rgb) == model["upper"]
        assert a.left * 2 + a.width == lower.left * 2 + lower.width
        pa = a._element.find(".//{*}custGeom")
        pb = b._element.find(".//{*}custGeom")
        assert etree.tostring(pa) == etree.tostring(pb)
        assert len(pa.findall(".//{*}moveTo")) == 2 * half + 1
        assert len(pa.findall(".//{*}cubicBezTo")) == 4 * (2 * half + 1)
    words = [s.text for s in slide.shapes if s.has_text_frame]
    assert "L / a = 1 / [2 sin(θ / 2)]" in words
    assert any("0° < θ ≤ 12°" in line for line in words)
    assert any("11.46a" in line and "6.37a" in line for line in words)
    assert any("stay fixed" in line for line in words)
    notes = slide.notes_slide.notes_text_frame.text
    assert "no finite moiré length" in notes and "static" in notes


def test_rotate_upper_save_and_reopen(local):
    result = local.get(API + ".pptx")
    deck = Presentation(BytesIO(result.content))
    lower, upper = _groups(deck.slides[0])
    assert upper.rotation == 5
    before = etree.tostring(lower._element)
    upper.rotation = 9
    out = BytesIO()
    deck.save(out)
    lower, upper = _groups(Presentation(out).slides[0])
    assert etree.tostring(lower._element) == before
    assert _bounds(lower) == _bounds(upper)
    assert lower.rotation == 0 and upper.rotation == 9
