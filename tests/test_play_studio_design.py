"""Exercise the Studio workspace against the same static files as the existing editor tests."""

from xml.etree import ElementTree as ET

import pytest
import test_play as demo
from harness.graph import Graph
from pptx import Presentation
from test_play_import import download, open_graph

page = demo.page
pytestmark = demo.pytestmark
editor = demo.ORIGIN + "import.html"
example = editor + "?plate=vesicle"


def request(page, text):
    page.fill("#request", text)
    page.press("#request", "Enter")


def test_local_edit_preview_review_and_undo(page):
    from playwright.sync_api import expect

    page.goto(editor)
    page.click("#specimen")
    expect(page.locator("#subject option:checked")).to_have_text("Receptor 2")
    expect(page.locator(".in-key")).to_have_count(4)
    expect(page.locator("#count")).to_have_text("2 / 5")
    expect(page.locator("#channel")).to_have_value("shade")
    page.click("#next")
    expect(page.locator("#count")).to_have_text("3 / 5")
    page.click("#prev")
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    page.context.set_offline(True)
    request(page, "Make the receptor green")
    expect(page.locator("#confirm-edit")).to_be_hidden()
    expect(page.locator("#status")).to_contain_text("Several layers")
    request(page, "把第二个受体改成绿色")
    expect(page.locator("#apply-edit")).to_be_focused()
    expect(page.locator("#trial-art [id]")).to_have_count(0)
    expect(page.locator("#trial-art [stroke='#12825B']").first).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#trial-art svg")).to_have_count(0)
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#colour-value")).to_have_text("#2459B6")
    request(page, "Make the second receptor green")
    page.keyboard.press("Enter")
    expect(page.locator("#colour-value")).to_have_text("#12825B")
    page.click("#review-changes")
    expect(page.locator("#change-count")).to_have_text("1 changed item")
    expect(page.locator("#differences")).to_contain_text("Receptor 2")
    expect(page.locator("#pair svg")).to_have_count(2)
    page.locator("#divider").fill("73")
    assert "27%" in page.locator("#original-art").evaluate(
        "el => getComputedStyle(el).clipPath"
    )
    page.click("#edit-change")
    page.click("#undo")
    expect(page.locator("#colour-value")).to_have_text("#2459B6")
    page.click("#redo")
    expect(page.locator("#colour-value")).to_have_text("#12825B")
    page.click("#project-title")
    expect(page.locator("#continue")).to_contain_text("Vesicle in section")
    page.keyboard.press("Delete")
    page.click("#continue")
    expect(page.locator("#count")).to_have_text("2 / 5")
    expect(page.locator("#colour-value")).to_have_text("#12825B")
    assert page.evaluate("localStorage.length + sessionStorage.length") == 0
    assert requests == []


def test_key_visibility_and_real_proof_exports(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(example)
    page.click(".in-key [aria-label='Hide Receptors']")
    expect(page.locator("#art [data-key^=receptor][display=none]")).to_have_count(5)
    page.click(".in-key [aria-label='Show Receptors']")
    page.click("#show-layers")
    page.fill("#find-layer", "receptor-2")
    page.click("#layer-list [aria-label='Lock Receptor 2']")
    request(page, "Make the second receptor green")
    expect(page.locator("#status")).to_contain_text("Unlock")
    expect(page.locator("#confirm-edit")).to_be_hidden()
    page.click("#layer-list [aria-label='Unlock Receptor 2']")
    page.click("#key-mode")
    request(page, "Hide RNA")
    page.click("#apply-edit")
    expect(page.locator("#art [data-key=rna]")).to_be_hidden()
    request(page, "显示 RNA")
    page.click("#apply-edit")
    expect(page.locator("#art [data-key=rna]")).to_be_visible()
    page.click("#labels")
    expect(page.locator("#art [data-key=sv-section-a]")).to_be_hidden()
    page.click("#export")
    proof = page.locator("#print-preview")
    expect(proof.locator("g")).to_have_count(15)
    wide = proof.bounding_box()["width"]
    page.click("[data-mm='89']")
    assert proof.bounding_box()["width"] == pytest.approx(wide * 89 / 183, abs=1)
    expect(page.locator("#print-caption")).to_contain_text("below 6 pt")
    proof.locator(".small-type", has_text="Not to scale").click()
    expect(page.locator("#download")).to_be_hidden()
    expect(page.locator("#subject option:checked")).to_have_text("Figure note")
    expect(page.locator("#text")).to_have_value("Schematic illustration · Not to scale")
    data = Graph.model_validate_json(
        download(page, tmp_path / "example.json").read_bytes()
    )
    assert len(data.layers) == 15
    svg = ET.parse(download(page, tmp_path / "example.svg")).getroot()
    assert svg.get("width") == "89mm"
    assert svg.find(".//{*}rect") is None
    assert svg.find(".//*[@class='small-type']") is None
    assert svg.find(".//{*}g[@id='sv-section-a']") is not None
    deck = download(page, tmp_path / "example.pptx")
    assert Presentation(deck).slide_width == 89 * 36000
    demo.check_deck(deck, len(data.layers), sum(len(o.marks) for o in data.layers))


def test_resume_last_layer_without_new_version_or_redirecting_explicit_links(page):
    from playwright.sync_api import expect

    page.goto(example)
    page.click("#projects")
    page.get_by_text("Enable local saving", exact=True).click()
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.get_by_role("button", name="Close projects").click()
    page.click("#next")
    expect(page.locator("#count")).to_have_text("3 / 5")
    page.reload()
    expect(page.locator("#subject option:checked")).to_have_text("Receptor 3")
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.click("#projects")
    expect(page.locator("#project-library")).to_contain_text("History (1)")
    page.keyboard.press("Escape")
    page.goto(editor + "?new=1")
    expect(page.locator("#art text")).to_have_text("Figure title")
    page.click("#projects")
    page.get_by_text("Turn off local saving", exact=True).click()
    expect(page.locator("#project-state")).to_have_text("Autosave off")
    page.reload()
    expect(page.locator("#welcome")).to_be_visible()
    expect(page.locator("#project-state")).to_have_text("Autosave off")
    expect(page.locator("#art svg")).to_have_count(0)


def test_responsive_controls_and_untrusted_layer_ids(page):
    from playwright.sync_api import expect

    page.goto(editor)
    mark = {
        "box": {"x": 10, "y": 10, "w": 80, "h": 20},
        "name": "Text",
        "text": "Some text",
        "size": 10,
        "fill": "111111",
    }
    layer = {
        "id": "export",
        "role": "node",
        "frame": mark["box"],
        "label": "My text",
        "marks": [mark],
    }
    open_graph(
        page,
        {
            "format": "sci-vector.graph/1",
            "w": 100,
            "h": 50,
            "title": "My figure",
            "layers": [layer],
        },
    )
    expect(page.locator("#art text")).to_be_visible()
    for width in [320, 360, 390, 540, 768, 820, 960, 1240, 1440, 2560]:
        page.set_viewport_size({"width": width, "height": 840})
        page.evaluate(
            "new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))"
        )
        assert page.evaluate("document.documentElement.scrollWidth") == width
        assert page.locator("#bar").evaluate("e => e.scrollWidth <= e.clientWidth")
    page.set_viewport_size({"width": 360, "height": 820})
    page.click("#view-menu")
    expect(page.locator("#science")).to_be_visible()
    page.keyboard.press("Escape")
    request(page, "Make this blue")
    box = page.locator("#confirm-edit").bounding_box()
    assert 0 <= box["x"] <= 360 - box["width"]
    page.click("#apply-edit")
    page.click("#review-changes")
    expect(page.locator("#export")).to_have_count(1)
    expect(page.locator("#comparison svg [id]")).to_have_count(0)
    page.keyboard.press("Escape")
    page.click("#export")
    expect(page.locator("#export")).to_have_count(1)
    expect(page.locator("#print-preview text")).to_have_text("Some text")


def test_source_and_individual_paint_options(page):
    from playwright.sync_api import expect

    page.goto(editor + "?plate=paired")
    page.click("#provenance summary")
    expect(page.locator("#source-kind")).to_have_text("PDB 1AOI")
    expect(page.locator("#origin-note")).to_contain_text("10.1038/38444")
    expect(page.locator("#origin-note a")).to_have_attribute(
        "href", "https://www.rcsb.org/structure/1AOI"
    )
    expect(page.locator("#source-preview svg g")).to_have_count(1)
    page.goto(example)
    page.select_option("#channel", "stroke")
    page.click('[aria-label="Teal"]')
    expect(page.locator("#channel")).to_have_value("stroke")
    expect(page.locator("#colour-value")).to_have_text("#1A878B")
    page.click("#undo")
    page.click('[aria-label="Green"]')
    expect(page.locator("#channel")).to_have_value("shade")
    expect(page.locator("#colour-value")).to_have_text("#12825B")
    assert page.locator("#detail path").evaluate_all(
        "paths => new Set(paths.map(p => p.getAttribute('fill'))).size > 10"
    )
