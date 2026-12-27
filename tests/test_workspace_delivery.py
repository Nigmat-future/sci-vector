"""Physical panel size, return provenance and local Studio preview."""

import json
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
import test_desktop_flow
import test_workbench
from harness.exports import write_powerpoint
from pptx import Presentation
from pypdf import PdfReader
from studio.checkout import Checkout, embedded, stamp
from studio.delivery import deliver, sync
from studio.history import active, index
from studio.state import EditError
from test_studio_plates import archive, figure, post, ref

local = test_workbench.local
page = test_desktop_flow.page
RAW = {"content-type": "application/octet-stream"}


def plate(local, width):
    sources = [ref(figure(local, letter + "01")) for letter in "ABCDEF"]
    doc = post(
        local,
        "/api/projects/" + sources[0]["key"] + "/panels/draw",
        expected=1,
        sources=sources,
        style={
            "width_mm": width,
            "font_pt": 7,
            "label_pt": 6,
            "columns": 3,
            "margin_mm": 2,
            "legend": "Key",
        },
    )
    path = "/api/projects/" + doc["key"]
    post(local, path + "/aliases", expected=1, id="B-label", aliases=["Beta group"])
    return path, doc["key"]


def readback(bundle, width):
    raw = bundle.read("figure.pptx")
    deck = Presentation(BytesIO(raw))
    assert deck.slide_width / 36000 == pytest.approx(width, abs=0.03)
    with ZipFile(BytesIO(raw)) as pptx:
        xml = ET.fromstring(pptx.read("ppt/slides/slide1.xml"))
        assert [
            run.find("{*}rPr").get("sz")
            for run in xml.findall(".//{*}r")
            if run.findtext("{*}t") == "A"
        ] == ["700"]
    page = PdfReader(BytesIO(bundle.read("figure.pdf"))).pages[0]
    assert float(page.mediabox.width) * 25.4 / 72 == pytest.approx(width, abs=0.001)
    fonts = []

    def visit(text, cm, tm, fd, size):
        if text.strip() == "A":
            fonts.append(size)

    page.extract_text(visitor_text=visit)
    assert fonts == pytest.approx([7], abs=0.01)
    svg = ET.fromstring(bundle.read("figure.svg"))
    assert svg.attrib["width"] == f"{width}mm"
    return raw


def edited(raw, *, move=False, rounded=False, resize=False):
    deck = Presentation(BytesIO(raw))
    if move:
        obj = next(s for s in deck.slides[0].shapes if s.name.startswith("A-label "))
        obj.left += 80000
    if rounded:
        deck.slide_width, deck.slide_height = (
            round(round(v * 8 / 12700) * 12700 / 8)
            for v in (deck.slide_width, deck.slide_height)
        )
    if resize:
        deck.slide_width *= 2
        deck.slide_height *= 2
    buffer = BytesIO()
    deck.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("width", [89, 183])
def test_panel_checkout_roundtrip_and_readback(local, tmp_path, width):
    path, key = plate(local, width)
    folder = tmp_path / key
    before = active(folder)
    info = post(local, path + "/delivery-preview", expected=2)
    assert info["width_mm"] == pytest.approx(width)
    assert info["min_letter_pt"] == pytest.approx(7)
    assert info["min_font_pt"] == pytest.approx(6)
    assert info["roundtrip"]
    assert not (folder / "exports").exists()
    files = post(local, path + "/deliver", expected=2)
    with archive(local, files) as bundle:
        raw = readback(bundle, width)
        checkout = json.loads(bundle.read("checkout.json"))
        assert checkout["format"] == "sci-vector.checkout/2"
        assert checkout["page_emu"][0] == width * 36000
        assert checkout["purpose"] == "editable"
    url = path + "/sync?expected=2"
    for data in (raw, edited(raw, rounded=True)):
        answer = local.post(url + "&base=2", content=data, headers=RAW)
        assert answer.status_code == 400 and "No supported" in answer.text
    answer = local.post(url, content=edited(raw, resize=True), headers=RAW)
    assert answer.status_code == 400 and "dimensions changed" in answer.text
    assert active(folder) == before and index(folder).head == 2
    moved = local.post(url, content=edited(raw, move=True, rounded=True), headers=RAW)
    assert moved.is_success, moved.text[:180]
    assert moved.json()["changed"] == ["A-label"]
    assert active(folder).aliases == before.aliases == {"B-label": ("Beta group",)}
    again = post(local, path + "/deliver", mode="project", expected=3)
    with archive(local, again) as bundle:
        saved = readback(bundle, width)
        assert json.loads(bundle.read("checkout.json"))["purpose"] == "native"
    answer = local.post(path + "/sync?expected=3", content=saved, headers=RAW)
    assert answer.status_code == 400 and "No supported" in answer.text


@pytest.mark.parametrize("width", [89, 183])
def test_proof_and_print_inherit_size_but_cannot_replace_checkout(
    local, tmp_path, width
):
    path, key = plate(local, width)
    folder = tmp_path / key
    before = active(folder)
    assert post(local, path + "/preflight")["dimensions"]["width_mm"] == width
    proof = post(local, path + "/proof/repair", expected=2)
    assert proof["before"]["dimensions"]["width_mm"] == width
    assert post(local, path + "/preflight", id="single")["dimensions"]["width_mm"] == 85
    assert (
        post(local, path + "/preflight", width_mm=100)["dimensions"]["width_mm"] == 100
    )
    for route in ("/proof/deliver", "/deliver"):
        extra = {"mode": "print"} if route == "/deliver" else {}
        files = post(local, path + route, expected=2, paper={"dpi": 120}, **extra)
        with archive(local, files) as bundle:
            assert "checkout.json" not in bundle.namelist()
            raw = readback(bundle, width)
            deck = tmp_path / "publication.pptx"
            deck.write_bytes(raw)
            assert embedded(deck) is None
        for data in (raw, edited(raw, move=True)):
            answer = local.post(
                path + "/sync?expected=2&base=2", content=data, headers=RAW
            )
            assert answer.status_code == 400 and "checkout" in answer.text
            assert active(folder) == before and index(folder).head == 2


def test_flattened_plate_keeps_width_without_a_checkout(local):
    path, _ = plate(local, 183)
    files = post(local, path + "/deliver", expected=2, mode="share", reviewed=True)
    with archive(local, files) as bundle:
        assert "checkout.json" not in bundle.namelist()
        deck = Presentation(BytesIO(bundle.read("figure.pptx")))
        assert deck.slide_width / 36000 == pytest.approx(183, abs=0.001)
        assert len(deck.slides[0].shapes) == 1
        pdf = PdfReader(BytesIO(bundle.read("figure.pdf"))).pages[0]
        assert float(pdf.mediabox.width) * 25.4 / 72 == pytest.approx(183, abs=0.001)


@pytest.mark.parametrize("sidecar", [False, True])
def test_legacy_presentation_checkout_remains_at_original_size(
    local, tmp_path, sidecar
):
    _, key = plate(local, 89)
    folder = tmp_path / key
    journal = index(folder)
    original = active(folder)
    old = tmp_path / "legacy.pptx"
    write_powerpoint(original.visible(), old)
    checkout = Checkout(
        project=journal.project_id, revision=2, digest=journal.current.graph_hash
    )
    if sidecar:
        (tmp_path / "checkout.json").write_text(
            checkout.model_dump_json(exclude_none=True), encoding="utf8"
        )
    else:
        stamp(old, checkout)
    with pytest.raises(EditError, match="No supported"):
        sync(folder, old, base_revision=2)
    old.write_bytes(edited(old.read_bytes(), move=True))
    assert sync(folder, old).current.changed == ("A-label",)
    assert active(folder).aliases == original.aliases
    dest = tmp_path / "second"
    deliver(folder, dest)
    assert Presentation(dest / "figure.pptx").slide_width == 960 * 12700
    assert float(
        PdfReader(dest / "figure.pdf").pages[0].mediabox.width
    ) == pytest.approx(960)


def test_checkout_geometry_must_match_local_export_and_selection_has_none(
    local, tmp_path
):
    path, key = plate(local, 183)
    folder = tmp_path / key
    summary = post(local, path + "/delivery-preview", expected=2, only=["A-label"])
    assert not summary["roundtrip"] and summary["layout_width_mm"] is None
    svg = local.post(
        path + "/delivery-preview?artwork=true",
        json={"expected": 2, "only": ["A-label"]},
    )
    assert "A-label" in svg.text and "B-label" not in svg.text
    assert (
        local.post(path + "/delivery-preview", json={"expected": 1}).status_code == 400
    )
    deliver(folder, tmp_path / "out")
    deck = tmp_path / "out/figure.pptx"
    reference = embedded(deck)
    assert reference is not None
    stamp(deck, reference.model_copy(update={"page_emu": (12345, 54321)}))
    with pytest.raises(EditError, match="original export size"):
        sync(folder, deck)
    assert index(folder).head == 2


@test_desktop_flow.pytestmark
def test_export_preview_print_defaults_and_manual_width_in_studio(page, tmp_path):
    from harness.graph import Graph
    from harness.scene import Scene
    from playwright.sync_api import expect
    from studio.library import install
    from studio.state import Sheet
    from test_plates_ui import tap, tools

    scene = Scene(900, 600, "Label")
    label = scene.layer("caption", "note", "Label")
    label.text("Label", 450, 300, 18, "244C68")
    label.frame = label.bounds
    with install(tmp_path, Sheet(graph=Graph.model_validate(scene))) as (_, folder):
        pass
    tools(page, "panels")
    for slot in range(2):
        page.locator(".plate-sources select").nth(slot).select_option(folder.name)
    width = page.get_by_label("Width (mm)")
    width.fill("183")
    page.get_by_label("Letters (pt)").fill("7")
    page.get_by_label("Labels (pt)").fill("6")
    tap(page, "Save new plate")
    expect(page.locator("#art #folio-B")).to_be_attached()
    page.locator("[data-panel=export]").click()
    panel = page.locator("#margin")
    expect(panel).to_contain_text("Panel letters 7 pt")
    expect(panel).to_contain_text("Type 6–7 pt")
    tap(page, "Preview export")
    expect(page.locator("#proof img")).to_have_attribute(
        "alt", "Export preview · Saved layout"
    )
    page.locator("#delivery-mode").select_option("print")
    expect(page.locator("#proof img")).to_have_count(0)
    expect(width).to_have_value("183")
    expect(panel).to_contain_text("no checkout")
    width.fill("91.5")
    expect(panel).to_contain_text("Panel letters 3.5 pt")
    tap(page, "Publication proof")
    expect(width).to_have_value("183")
    expect(panel).to_contain_text("Panel letters 7 pt")
    width.fill("91.5")
    expect(panel).to_contain_text("Type 3–3.5 pt")
