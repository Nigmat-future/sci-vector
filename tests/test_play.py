"""Test the static site as served at a project subpath, without a web server."""

import os
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from harness.graph import Graph
from PIL import Image
from pptx import Presentation

SITE = Path(__file__).resolve().parents[1] / "docs/play"
ORIGIN = "https://editor.test/sci-vector/"
pytestmark = pytest.mark.skipif(
    not os.environ.get("SCI_VECTOR_BROWSER"),
    reason="Run with SCI_VECTOR_BROWSER=chrome",
)


@pytest.fixture
def page():
    from playwright.sync_api import sync_playwright

    errors = []

    def static(route):
        url = urlparse(route.request.url)
        path = (
            SITE / (url.path.removeprefix("/sci-vector/") or "index.html")
        ).resolve()
        if (
            url.hostname != "editor.test"
            or not path.is_relative_to(SITE)
            or not path.is_file()
        ):
            errors.append(route.request.url)
            route.abort()
        else:
            route.fulfill(path=path)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ["SCI_VECTOR_BROWSER"])
        tab = browser.new_page(
            viewport={"width": 1440, "height": 900}, reduced_motion="reduce"
        )
        tab.on("pageerror", lambda error: errors.append(str(error)))
        tab.route("**/*", static)
        tab.set_default_timeout(15000)
        yield tab
        browser.close()
        assert errors == []


def download(page, file: Path, *, detail=False):
    page.locator("#export").click()
    page.locator("#only" if detail else '[value="full"]').check()
    with page.expect_download() as result:
        page.locator(f'[data-format="{file.suffix[1:]}"]').click()
    result.value.save_as(file)
    assert file.stat().st_size > 0
    return file


def check_deck(file, layers, shapes):
    with ZipFile(file) as deck:
        assert deck.testzip() is None
        assert not any(n.startswith("ppt/media/") for n in deck.namelist())
        xml = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert len(xml.findall(".//{*}sp")) == shapes
        assert xml.find(".//{*}pic") is None
    assert len(Presentation(file).slides[0].shapes) == layers
    return xml


def test_vesicle(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN)
    expect(page.locator("#desk")).to_have_attribute("aria-busy", "false")
    assert page.locator("#layers path").count() == 2497
    assert page.locator("#closeup path").count() == 475
    page.locator("#prompt").fill("Make the second receptor teal and move it up 20 px.")
    page.locator("#run").click()
    expect(page.locator("#export")).to_be_disabled()
    receptor = page.locator('#layers [data-id="receptor-2"]')
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 -20)")
    page.keyboard.press("Escape")
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 0)")
    page.locator("#run").click()
    page.locator("#run").click()
    page.locator("#hide").click()
    expect(receptor).to_be_hidden()
    page.locator("#undo").click()
    expect(receptor).to_be_visible()
    page.locator("#scene").press("Shift+ArrowRight")
    page.keyboard.press("Control+z")
    expect(receptor).to_have_attribute("transform", "matrix(1 0 0 1 0 -20)")
    page.locator("#part").select_option("1")
    page.locator('[aria-label="Purple"]').click()
    item = page.locator("#closeup [data-part='1']")
    assert "#8045B5" in [item.get_attribute(k) for k in ("fill", "stroke")]
    check_deck(download(page, tmp_path / "full.pptx"), 10, 2498)
    page.locator("#unfold").click()
    expect(page.locator("#amount")).to_have_value("1000")
    check_deck(download(page, tmp_path / "unfolded.pptx", detail=True), 475, 475)
    graph = Graph.model_validate_json(
        download(page, tmp_path / "detail.json", detail=True).read_bytes()
    )
    assert len(graph.layers) == 475 and graph.layers[1].id == "part-002"
    png = download(page, tmp_path / "detail.png", detail=True)
    with Image.open(png) as image:
        assert image.size == (2 * graph.w, 2 * graph.h)
        assert image.getextrema()[3] == (0, 255)
    page.locator("#reset").click()
    expect(page.locator("#amount")).to_have_value("0")
    page.locator("#prompt").fill("Hide everything.")
    page.locator("#run").click()
    expect(page.locator("#status")).to_contain_text("Keep at least one")
    expect(page.locator("#export")).to_be_enabled()


def test_studies(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN + "studies.html")
    page.locator("#tracing svg").first.wait_for()
    page.locator("#original").click()
    expect(page.locator("#source")).to_be_visible()
    page.locator("#original").click()
    page.locator("#tracing g").filter(has_text="10").first.click()
    expect(page.locator("#words input")).to_have_value("10")
    page.locator("#words input").fill("12")
    page.locator("#paints [aria-label='Teal']").click()
    expect(page.locator("#fragment text")).to_have_text("12")
    page.locator("#isolate").click()
    figure = Graph.model_validate_json(
        download(page, tmp_path / "part.json", detail=True).read_bytes()
    )
    assert len(figure.layers) == 1
    marks = figure.layers[0].marks
    assert any(m.stroke == "1A878B" or m.fill == "1A878B" for m in marks)
    xml = check_deck(download(page, tmp_path / "part.pptx", detail=True), 1, len(marks))
    assert "12" in [t.text for t in xml.findall(".//{*}t")]
    page.locator("#reset").click()
    expect(page.locator("#fragment text")).to_have_text("10")
    for i in range(6):
        case = page.locator("#index button").nth(i)
        case.click()
        expect(case).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#export")).to_be_enabled()
        svg = ET.parse(download(page, tmp_path / f"case-{i}.svg"))
        assert svg.findall(".//{*}text")
        assert (
            len(svg.findall(".//{*}g")) == page.locator("#selected option").count() + 1
        )


@pytest.mark.parametrize(
    "path,ready", [("", "#desk[aria-busy=false]"), ("studies.html", "#tracing svg")]
)
def test_layout(page, path, ready):
    page.goto(ORIGIN + path)
    page.locator(ready).first.wait_for()
    page.evaluate("document.fonts.ready")
    for w, h in [
        (1440, 900),
        (1280, 720),
        (820, 790),
        (768, 1024),
        (390, 844),
        (320, 640),
    ]:
        page.set_viewport_size({"width": w, "height": h})
        assert page.evaluate("document.documentElement.scrollWidth") == w
        assert page.evaluate("""() => {
          const left = document.querySelector('.identity').getBoundingClientRect();
          const right = document.querySelector('nav').getBoundingClientRect();
          return left.right <= right.left && right.right <= innerWidth;
        }""")
        if w > 800:
            assert page.evaluate("document.documentElement.scrollHeight") == h


def test_navigation_and_export_bounds(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(ORIGIN)
    page.locator("#desk[aria-busy=false]").wait_for()
    page.locator("#unfold").click()
    page.locator("#part").select_option("20")
    page.locator("#prompt").fill("Hide the RNA strand.")
    page.locator("#run").click()
    page.locator("#cancel").click()
    expect(page.locator("#amount")).to_have_value("1000")
    expect(page.locator("#part")).to_have_value("20")
    page.locator("#prompt").fill("Move the second receptor up 150 px.")
    page.locator("#run").click()
    expect(page.locator("#status")).to_contain_text("beyond the page")
    page.locator("#prompt").fill("Make the second receptor teal.")
    page.locator("#run").click()
    page.locator("#run").click()
    page.locator(".study-link").click()
    page.locator("#index button").nth(2).click()
    expect(page.locator("#words input")).to_have_value("W")
    page.locator("#words input").fill("Work")
    page.locator("#words input").press("Enter")
    fragment = page.locator("#fragment svg")
    assert fragment.evaluate("""s => {
      const b=s.querySelector('text').getBBox();
      return b.x>0 && b.x+b.width < s.viewBox.baseVal.width;
    }""")
    png = download(page, tmp_path / "work.png", detail=True)
    with Image.open(png) as image:
        bounds = image.getbbox()
        assert bounds and bounds[0] > 0 and bounds[2] < image.width
    page.locator(".study-link").click()
    expect(page.locator("#undo")).to_be_enabled()
    expect(page.locator('[aria-label="Teal"]')).to_have_attribute(
        "aria-pressed", "true"
    )
    page.locator(".study-link").click()
    expect(page.locator("#words input")).to_have_value("Work")
