"""A new render, vector delivery and failures of the fixed section preset."""

import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
import test_workbench
from PIL import Image
from pypdf import PdfReader

local = test_workbench.local


def test_marker_follows_exposed_paint_even_when_the_offset_suggests_otherwise():
    from harness.scene import Box, Scene
    from studio.section_plate import CX, CY, LOUPE, TARGET, compose, project_view

    source = Scene(1440, 1080, "Test occlusion")
    cargo = source.layer(TARGET, "node", "Cargo 06")
    cargo.rect(Box(CX - 60, CY - 25, 120, 50), "EF9332")
    foreground = source.layer("membrane", "node", "Mask")
    foreground.rect(Box(CX - 30, CY - 60, 60, 120), "5A6270")
    result = project_view(source)
    assert result.pixels == 2 * 30 * 50 * 4
    x, y = result.point
    assert 30 < abs(x - CX) < 60 and abs(y - CY) < 25
    drawing = compose(result, "shallow", 0.55, "focused")
    assert drawing.get("cargo-marker").bounds.center == pytest.approx(LOUPE.point(x, y))
    # Moving the front layer over both visible islands must remove the marker,
    # even though the target layer and its unoccluded bounding box still exist.
    foreground.rect(Box(CX - 75, CY - 40, 150, 80), "5A6270")
    hidden = project_view(source)
    assert hidden.pixels == 0 and hidden.point is None
    drawing = compose(hidden, "deep", -0.55, "focused")
    assert "cargo-marker" not in {layer.id for layer in drawing.layers}
    assert drawing.get("field").marks
    assert cargo.bounds.center == (CX, CY)


def test_missing_target_and_out_of_field_do_not_get_substitutes():
    from harness.scene import Box, Scene
    from studio.section_plate import CX, CY, TARGET, project_view

    scene = Scene(1440, 1080, "Other cargo")
    scene.layer("cargo-1", "node", "Another").rect(
        Box(CX - 15, CY - 15, 30, 30), "EF9332"
    )
    with pytest.raises(ValueError, match="incomplete"):
        project_view(scene)
    scene.layer(TARGET, "node", "Cargo 06").rect(Box(300, 300, 40, 40), "EF9332")
    model = project_view(scene)
    assert model.pixels > 0 and model.point is None


def compare_field(scene, exposed):
    """The two cutouts should differ only along sampled contour edges."""
    import numpy as np
    from harness.exports import render_png, svg_text
    from lxml import etree

    svg = etree.fromstring(svg_text(scene).encode())
    for group in list(svg):
        if group.get("id") in {"field", "caption", "cargo-marker"}:
            svg.remove(group)
    svg.attrib.update({"width": "618", "height": "618"})

    def read(view_box):
        svg.set("viewBox", view_box)
        png = render_png(etree.tostring(svg, encoding="unicode"), 618)
        with Image.open(BytesIO(png)) as image:
            return np.asarray(image.convert("RGB"), dtype=np.int16)

    # Compare the full-size detail to an independent 3× crop of the left panel.
    main = read("465 651 206 206")
    detail = read("1181 217 618 618")
    y, x = np.ogrid[:618, :618]
    interior = (x - 308.5) ** 2 + (y - 308.5) ** 2 < 304**2
    error = np.abs(main[interior] - detail[interior]).max(axis=1)
    assert np.mean(error > 10) < 0.01
    for image in [main, detail]:
        red, green, blue = image[interior].T
        orange = (red > green + 35) & (red > blue + 40)
        assert bool(orange.any()) == exposed


def test_real_views_svg_pdf_and_native_deck(local, tmp_path):
    from studio import section_series
    from studio.history import index
    from studio.section_plate import CX, CY, MAIN, ZOOM, R, X, Y, compose

    path = test_workbench.create(local)
    folder = tmp_path / path.split("/")[-1]
    initial = index(folder)
    base = path + "/study/sections/"
    response = local.post(base + "draw", json={"expected": 1})
    assert response.is_success, response.text[:200]
    data = response.json()
    assert data["target"] == "cargo-6" and data["magnification"] == 3
    frames = data["frames"]
    assert [f["offset"] for f in frames] == [0.55, 0, -0.55]
    assert [bool(f["visible_pixels"]) for f in frames] == [False, False, True]
    assert [bool(f["marker_source_xy"]) for f in frames] == [False, False, True]
    for frame in frames:
        with Image.open(
            BytesIO(base64.b64decode(frame["preview"].split(",")[1]))
        ) as pic:
            assert pic.size == (1600, 900)

    ids = None
    for frame in frames:
        name = frame["name"]
        projection = section_series.render(name)
        scene = compose(projection, name, frame["offset"], "focused")
        compare_field(scene, bool(frame["visible_pixels"]))
        parts = {
            o.id
            for o in scene.layers
            if o.role == "node" and not o.id.startswith("detail-")
        }
        assert len(parts) == 17 and (ids is None or ids == parts)
        ids = parts
        assert scene.get("field").marks[1].box.center == pytest.approx(
            MAIN.point(CX, CY)
        )
        for layer in scene.layers:
            if not layer.id.startswith("detail-"):
                continue
            assert all(
                (x - X) ** 2 + (y - Y) ** 2 <= (R * ZOOM + 0.01) ** 2
                for mark in layer.marks
                for op in mark.ops
                for x, y in op[1:]
            )
        if frame["visible_pixels"]:
            large = scene.get("detail-cargo-6").bounds
            small = scene.get("cargo-6").bounds
            assert large.w / small.w == pytest.approx(3, abs=0.02)
            assert large.h / small.h == pytest.approx(3, abs=0.02)
            assert large.contains(scene.get("cargo-marker").bounds.center)
        else:
            assert all(o.id != "cargo-marker" for o in scene.layers)
    assert not (folder / "exports").exists()
    assert not (folder / "study-preview.json").exists()

    def deliver(asset):
        out = local.post(base + "deliver", json={"expected": 1, "asset": asset})
        assert out.is_success, out.text[:200]
        files = out.json()["files"]
        return {name: local.get(url).content for name, url in files.items()}

    still = deliver("deep")
    svg = ET.fromstring(still["vesicle-deep.svg"])
    assert svg.get("width") == "183mm"
    assert svg.find(".//{*}image") is None
    assert svg.find("./{*}g[@id='cargo-marker']") is not None
    pdf = PdfReader(BytesIO(still["vesicle-deep.pdf"])).pages[0]
    assert float(pdf.mediabox.width) * 25.4 / 72 == pytest.approx(183, abs=0.01)
    assert "Cargo 06 in view" in pdf.extract_text()
    assert not list(pdf.images)

    deck = deliver("deck")["vesicle-sections.pptx"]
    assert len(deck) < 9_000_000
    with ZipFile(BytesIO(deck)) as package:
        assert not any(key.startswith("ppt/media/") for key in package.namelist())
        assert (
            len(
                ET.fromstring(package.read("ppt/presentation.xml")).findall(
                    ".//{*}sldId"
                )
            )
            == 3
        )
        for i, frame in enumerate(frames, 1):
            slide = package.read(f"ppt/slides/slide{i}.xml")
            assert b"custGeom" in slide and b"detail-heads" in slide
            assert frame["status"].encode() in slide
            assert (b"cargo-marker" in slide) == bool(frame["marker_source_xy"])
            notes = package.read(f"ppt/notesSlides/notesSlide{i}.xml")
            assert b"Schematic" in notes and b"time course" in notes
    assert index(folder) == initial


def test_bad_input_busy_session_and_cancelled_export(local, tmp_path, monkeypatch):
    from studio import section_series
    from studio.jobs import checkpoint

    path = test_workbench.create(local)
    folder = tmp_path / path.split("/")[-1]
    base = path + "/study/sections/"
    draw = base + "draw"
    body = {"expected": 1}
    assert local.post(draw, json={"expected": 2}).status_code == 400
    for bad in [{"finish": "unknown"}, {"cut": "../arbitrary"}, {"recipe": {}}]:
        assert local.post(draw, json={**body, **bad}).status_code == 422
    assert (
        local.post(base + "deliver", json={**body, "asset": "other"}).status_code == 422
    )

    entered, resume = Event(), Event()

    def blocked(bundle, request):
        bundle.mkdir()
        (bundle / "partial.svg").write_text("incomplete")
        entered.set()
        assert resume.wait(timeout=10)
        checkpoint()
        pytest.fail("The cancellation was lost")

    monkeypatch.setattr(section_series, "export", blocked)
    job = "a" * 32
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(
            local.post,
            base + "deliver",
            json={**body, "asset": "deck"},
            headers={"X-SV-Job": job},
        )
        try:
            assert entered.wait(timeout=10)
            assert "already" in local.post(draw, json=body).json()["detail"]
            assert local.post(f"/api/jobs/{job}/cancel", json={}).json()["active"]
        finally:
            resume.set()
        response = pending.result(timeout=10)
    assert response.status_code == 400 and "Cancelled" in response.json()["detail"]
    assert not list((folder / "exports").iterdir())
    monkeypatch.setattr(section_series, "proof", lambda request: {"ready": True})
    assert local.post(draw, json=body).json() == {"ready": True}
