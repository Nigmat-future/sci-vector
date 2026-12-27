"""The two browser studies use the same plates and geometry as Studio."""

import gzip
import json
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
import test_play as play
from pptx import Presentation
from pypdf import PdfReader
from studio import moire, section_series

page = play.page
plates = play.SITE / "section-plates"


def test_lattice_sources_and_model():
    web = play.SITE.parents[1] / "sci-vector/scripts/studio/web"
    for name in ("moire-plate.js", "moire-plate.css"):
        assert (play.SITE / name).read_text("utf8") == (web / name).read_text("utf8")
    model = json.loads((play.SITE / "moire-model.json").read_text())
    assert model == json.loads(json.dumps(moire.model()))


def test_nine_print_plates_and_three_decks():
    for i, (cut, offset) in enumerate(section_series.CUTS.items(), 1):
        with gzip.open(plates / f"{cut}.svz") as data:
            packed = json.load(data)
        frame = packed["frame"]
        assert frame["name"] == cut and frame["offset"] == offset
        visible = cut == "deep"
        assert bool(frame["marker_source_xy"]) == visible
        for finish in ("original", "focused", "etched"):
            raw = "".join(
                packed["paths"][part] if isinstance(part, int) else part
                for part in packed["styles"][finish]
            )
            svg = ET.fromstring(raw)
            assert svg.get("width") == "183mm" and svg.find(".//{*}image") is None
            assert (svg.find("./{*}g[@id='cargo-marker']") is not None) == visible
            assert frame["status"] in raw and ("Hatching" in raw) == (
                finish == "etched"
            )
            pdf = PdfReader(plates / f"{cut}-{finish}.pdf").pages[0]
            assert float(pdf.mediabox.width) * 25.4 / 72 == pytest.approx(183, abs=0.01)
            assert frame["status"] in pdf.extract_text() and not list(pdf.images)
            with ZipFile(plates / f"{finish}.pptx") as deck:
                assert not any(n.startswith("ppt/media/") for n in deck.namelist())
                slide = deck.read(f"ppt/slides/slide{i}.xml")
                assert frame["status"].encode() in slide and b"detail-heads" in slide
                assert (b"cargo-marker" in slide) == visible
                assert (b"Hatching" in slide) == (finish == "etched")
                assert b"Schematic" in deck.read(f"ppt/notesSlides/notesSlide{i}.xml")


def download(page, tmp_path, fmt):
    with page.expect_download(timeout=30000) as event:
        page.locator(f"[data-format={fmt}]").click()
    path = tmp_path / event.value.suggested_filename
    event.value.save_as(path)
    return path


def check_widths(page):
    for w in (1440, 1024, 801, 768, 390, 320):
        page.set_viewport_size({"width": w, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


@play.pytestmark
def test_sections_and_downloads(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN)
    page.get_by_role("link", name="Sections", exact=True).click()
    expect(page.locator("#visibility")).to_have_text("Cargo 06 in view")
    page.locator("#inspect").click()
    check_widths(page)
    expect(page.locator("#frame img")).to_be_visible()
    page.locator("#inspect").click()
    page.locator("[value=middle]").click()
    expect(page.locator("#visibility")).to_have_text("Cargo 06 hidden")
    page.locator("[value=original]").click()
    expect(page.locator("[data-format=pdf]")).to_be_enabled()
    pdf = download(page, tmp_path, "pdf")
    assert pdf.name == "vesicle-middle.pdf"
    assert pdf.read_bytes() == (plates / "middle-original.pdf").read_bytes()
    page.locator("[value=shallow]").click()
    page.locator("[value=etched]").click()
    page.reload()
    expect(page.locator("#frame img")).to_have_attribute(
        "alt", "Shallow vesicle cut with 3× detail. Cargo 06 hidden."
    )
    svg = download(page, tmp_path, "svg")
    assert svg.name == "vesicle-shallow.svg"
    assert b"Hatching" in svg.read_bytes() and b"cargo-marker" not in svg.read_bytes()
    deck = download(page, tmp_path, "pptx")
    assert deck.read_bytes() == (plates / "etched.pptx").read_bytes()


@play.pytestmark
def test_retry_and_switch_while_a_section_loads(page):
    from playwright.sync_api import expect

    page.route("**/deep.svz", lambda route: route.fulfill(status=503), times=1)
    page.goto(play.ORIGIN + "sections.html?cut=unknown&style=unknown")
    expect(page.locator("#retry")).to_be_visible()
    expect(page.locator("[data-format=svg]")).to_be_disabled()
    page.locator("#retry").click()
    expect(page.locator("#visibility")).to_have_text("Cargo 06 in view")
    pending = []
    page.route("**/middle.svz", lambda route: pending.append(route))
    with page.expect_request("**/middle.svz"):
        page.locator("[value=middle]").click()
    page.locator("[value=shallow]").click()
    img = page.locator("#frame img")
    expect(img).to_be_visible()
    with page.expect_response("**/middle.svz"):
        pending[0].fulfill(path=plates / "middle.svz")
    page.locator("[value=focused]").click()
    expect(img).to_have_attribute(
        "alt", "Shallow vesicle cut with 3× detail. Cargo 06 hidden."
    )


@play.pytestmark
def test_moire_layers_scale_and_rotation(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "moire.html")
    reading = page.locator(".moire-reading")
    slider = page.locator("#angle")
    ruler = page.locator(".moire-ruler")
    expect(reading).to_contain_text("11.46")
    check_widths(page)
    slider.fill("9")
    expect(reading).to_contain_text("6.37")
    expect(ruler).to_be_visible()
    slider.fill("0.1")
    expect(reading).to_contain_text("field diameter")
    expect(ruler).to_be_hidden()
    slider.press("Home")
    expect(reading).to_contain_text("no finite moiré length")
    expect(page.locator("#formula")).to_be_hidden()
    page.locator("[value=upper]").click()
    slider.fill("7.4")
    page.locator("[value=lower]").click()
    page.reload()
    expect(page.locator("#degrees")).to_have_text("7.4°")
    expect(slider).to_be_disabled()
    expect(ruler).to_be_hidden()
    file = download(page, tmp_path, "pptx")
    assert file.name == "moire-7.4deg.pptx"
    slide = Presentation(file).slides[0]
    lower, upper = list(slide.shapes)[:2]
    assert lower.name == "Lower lattice" and lower.rotation == 0
    assert upper.name == "Upper lattice" and upper.rotation == 7.4
    assert (lower.left, lower.top, lower.width, lower.height) == (
        upper.left,
        upper.top,
        upper.width,
        upper.height,
    )
    assert "Exported at 7.4°" in slide.notes_slide.notes_text_frame.text
    page.locator("#restore").click()
    expect(slider).to_be_enabled()
    expect(reading).to_contain_text("11.46")
