"""The molecule page. Specimens open offline. The live engine needs a network."""

import gzip
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from zipfile import ZipFile

import pytest
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs/play"
ORIGIN = "https://nigmat-future.github.io/sci-vector/"
browser = pytest.mark.skipif(
    not os.environ.get("SCI_VECTOR_BROWSER"),
    reason="Run with SCI_VECTOR_BROWSER=chrome",
)


def test_the_engine_package_matches_the_sources() -> None:
    """A stale package would draw differently from the command."""
    scripts = ROOT / "sci-vector" / "scripts"
    with ZipFile(SITE / "engine.pyz") as archive:
        names = set(archive.namelist())
        assert "structures/library.py" in names and "harness/scene.py" in names
        assert {
            f"structures/{p.name}" for p in (scripts / "structures").glob("*.py")
        } <= names
        for name in names:
            source = ROOT / "tools" / name if "/" not in name else scripts / name
            assert archive.read(name).decode() == source.read_text(encoding="utf-8"), (
                f"{name} changed. Run tools/build_molecules.py --engine-only."
            )


def test_the_engine_needs_nothing_the_browser_lacks() -> None:
    code = (
        "import sys, types\n"
        "for n in ('resvg_py','reportlab','vtracer','onnxruntime','pptx','certifi','uvicorn'):\n"
        "    sys.modules[n] = None\n"
        f"sys.path[:0] = [{str(ROOT / 'sci-vector' / 'scripts')!r}, {str(ROOT / 'tools')!r}]\n"
        "import page_engine; print(len(page_engine.looks()))"
    )
    import subprocess

    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr[-800:]


@pytest.fixture
def page():
    from playwright.sync_api import sync_playwright

    errors = []

    def static(route):
        url = urlparse(route.request.url)
        path = (SITE / url.path.removeprefix("/sci-vector/")).resolve()
        if (
            route.request.url.startswith(ORIGIN)
            and path.is_relative_to(SITE)
            and path.is_file()
        ):
            route.fulfill(path=path)
        else:
            errors.append(route.request.url)
            route.abort()

    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel=os.environ["SCI_VECTOR_BROWSER"])
        tab = chrome.new_page(
            viewport={"width": 1440, "height": 900}, reduced_motion="reduce"
        )
        tab.on("pageerror", lambda error: errors.append(str(error)))
        tab.route("**/*", static)
        tab.set_default_timeout(15000)
        yield tab
        chrome.close()
        assert errors == []


def ready(page, address="molecules.html"):
    page.goto(ORIGIN + address)
    page.locator("#art svg").wait_for()


@browser
def test_specimens_open_without_the_engine(page):
    ready(page)
    shelf = json.loads((SITE / "molecules/shelf.json").read_text(encoding="utf-8"))
    assert page.locator("#shelf button").count() == len(shelf["shelf"])
    for item in shelf["shelf"]:
        page.locator(f"#shelf [data-id='{item['id']}']").click()
        page.locator("#code", has_text=item["id"]).wait_for()
        for look, _ in shelf["looks"]:
            page.locator(f"#looks [data-look='{look}']").click()
            page.locator(f"#looks [data-look='{look}'][aria-pressed='true']").wait_for()
            path = SITE / "molecules" / f"{item['id'].lower()}-{look}.svz"
            source = json.loads(gzip.decompress(path.read_bytes()))
            marks = sum(
                len(layer["marks"])
                for layer in source["graph"]["layers"]
                if layer["role"] == "node"
            )
            assert marks > 0
            assert page.locator("#art path[data-part]").count() == marks, path.name
            assert page.locator("#parts button").count() >= 1
    query = parse_qs(urlparse(page.url).query)
    assert query["id"] == [shelf["shelf"][-1]["id"]]


@browser
def test_a_part_changes_colour_alone_and_exports_as_native_shapes(page, tmp_path):
    ready(page, "molecules.html?id=1A3N&look=cutout")
    page.locator("#code", has_text="1A3N").wait_for()
    fills = "() => [...document.querySelectorAll('#art path[data-part]')].map(p => [p.dataset.part, p.getAttribute('fill')])"
    before = page.evaluate(fills)
    row = page.locator("#parts button").first
    name = row.get_attribute("data-part")
    row.click()
    page.locator("#inks .tone").nth(1).click()
    after = page.evaluate(fills)
    assert len(before) == len(after)
    changed = {a[0] for a, b in zip(before, after, strict=True) if a != b}
    assert changed == {name}
    page.locator("#export").click()
    with page.expect_download() as event:
        page.locator("[data-format=pptx]").click()
    path = tmp_path / "molecule.pptx"
    event.value.save_as(path)
    (slide,) = Presentation(path).slides
    assert slide.shapes and not any(s.shape_type == 13 for s in slide.shapes)
    page.locator("#reset").click()
    assert page.evaluate(fills) == before


@browser
def test_the_spotlight_falls_on_featured_parts_and_follows_the_selection(page):
    fills = "() => [...document.querySelectorAll('#art path[data-part]')].map(p => [p.dataset.part, p.getAttribute('fill'), p.getAttribute('stroke')])"
    for look in ("poster", "bricks", "layered", "mesh"):
        ready(page, f"molecules.html?id=1A3N&look={look}")
        page.locator(f"#looks [data-look='{look}'][aria-pressed='true']").wait_for()
        path = SITE / "molecules" / f"1a3n-{look}.svz"
        table = json.loads(gzip.decompress(path.read_bytes()))["spotlight"]
        before = page.evaluate(fills)

        def check(featured, look=look, before=before, table=table):
            seen = set()
            for (part, *old), (_, *new) in zip(
                before, page.evaluate(fills), strict=True
            ):
                lit = part.startswith(featured)
                seen.add(lit)
                for a, b in zip(old, new, strict=True):
                    if a and a != "none":
                        assert b == "#" + table[a[1:]][lit], (look, part)
            assert seen == {True, False}

        switch = page.locator("#spotlight")
        switch.click()
        assert switch.get_attribute("aria-pressed") == "true"
        check("Heme")
        page.locator("#parts button", has_text="Beta globin").click()
        check("Beta globin")
        page.locator("#inks .tone").nth(1).click()
        beta = {f for p, f, _ in page.evaluate(fills) if p.startswith("Beta")}
        assert "#2459B6" in beta  # an own colour beats the spotlight colour
        page.locator("#reset").click()
        switch.click()
        assert page.evaluate(fills) == before


@browser
def test_turning_previews_the_backbone_and_asks_before_a_download(page):
    ready(page)
    plate = page.locator("#plate")
    box = plate.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 90, y, steps=4)
    page.locator("#backbone").wait_for()
    page.mouse.up()
    assert page.locator("#redraw").is_visible()
    assert "MB" in page.locator("#status").inner_text()
    plate.focus()
    page.keyboard.press("Escape")
    assert page.locator("#backbone").is_hidden()
    page.keyboard.press("ArrowRight")
    assert page.locator("#backbone").is_visible()


@browser
def test_wrong_entries_are_explained_without_a_request(page):
    ready(page)
    page.locator("#entry").fill("cell")
    page.locator("#draw").click()
    assert "PDB ID" in page.locator("#status").inner_text()


@browser
@pytest.mark.parametrize("width", [360, 768, 1100])
def test_nothing_overflows_on_smaller_screens(page, width):
    page.set_viewport_size({"width": width, "height": 800})
    ready(page)
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.skipif(
    not os.environ.get("SCI_VECTOR_ONLINE"),
    reason="Downloads 40 MB. Run with SCI_VECTOR_ONLINE=1",
)
@browser
def test_the_engine_draws_an_entry_and_turns_it(page):
    page.unroute("**/*")

    def own(route):
        url = urlparse(route.request.url)
        route.fulfill(path=SITE / url.path.removeprefix("/sci-vector/"))

    page.route(ORIGIN + "**", own)
    page.context.route(ORIGIN + "**", own)
    page.set_default_timeout(90000)
    ready(page)
    page.locator("#entry").fill("1lyz")
    page.locator("#draw").click()
    page.locator("#code", has_text="1LYZ").wait_for()
    assert "10.1016" in page.locator("#source").inner_text()
    assert page.locator("#looks [aria-pressed=true]").inner_text() == "Ribbon"
    before = page.locator("#art svg").inner_html()
    page.locator("#plate").press("ArrowRight")
    page.locator("#plate").press("Enter")
    page.wait_for_url("**&turn=*")
    assert page.locator("#art svg").inner_html() != before
    assert not page.locator("#backbone").is_visible()
