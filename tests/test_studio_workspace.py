"""Opt-in Chrome coverage of Studio's workspace, using the local desktop fixture."""

import test_desktop_flow

pytestmark = test_desktop_flow.pytestmark
page = test_desktop_flow.page


def test_workspace_layout_and_preferences(page):
    from playwright.sync_api import expect

    index = page.locator("#navigator")
    margin = page.locator("#margin")
    viewport = page.locator("#viewport")
    grip = page.locator("#resize-left")
    before = index.bounding_box()["width"]
    right = margin.bounding_box()["width"]
    box = grip.bounding_box()
    page.mouse.move(box["x"] + 5, box["y"] + 25)
    page.mouse.down()
    page.mouse.move(box["x"] + 55, box["y"] + 25)
    page.mouse.up()
    assert index.bounding_box()["width"] == before + 50
    page.locator("#resize-right").press("ArrowLeft")
    assert margin.bounding_box()["width"] == right + 12
    expect(page.locator("#revision")).to_have_text("Fig. 1")
    plate = page.locator("#art > svg")
    art = plate.inner_html()
    for control in ("theme", "grid", "rulers"):
        page.locator(f"#{control}-toggle").click()
    expect(page.locator("#workspace-guides")).to_be_visible()
    expect(page.locator("#art")).to_have_css("color", "rgb(23, 29, 42)")
    expect(page.locator("#page-size")).to_have_text("1420 × 1140 px")
    assert plate.inner_html() == art
    page.locator("#zoom-in").click()
    expect(page.locator("#fit")).to_have_text("125%")
    page.wait_for_function(
        """() => {
            const art = document.querySelector('#art > svg');
            const paper = document.querySelector('#workspace-paper').getBoundingClientRect();
            return Math.abs(paper.width - art.getScreenCTM().a * art.viewBox.baseVal.width) < 1;
        }"""
    )
    page.locator("#fit").click()
    expect(page.locator("#fit")).to_have_text("100%")
    page.locator("#toggle-right").click()
    expect(margin).to_be_hidden()
    width = viewport.bounding_box()["width"]
    page.keyboard.press("Shift+f")
    expect(index).to_be_hidden()
    assert viewport.bounding_box()["width"] > width
    page.keyboard.press("Escape")
    expect(index).to_be_visible()
    expect(margin).to_be_hidden()
    page.locator("[data-panel=review]").click()
    expect(margin).to_be_visible()
    page.reload()
    expect(page.locator("#art #receptor-1")).to_be_visible(timeout=30000)
    assert index.bounding_box()["width"] == before + 50
    assert margin.bounding_box()["width"] == right + 12
    for control in ("theme", "grid", "rulers"):
        expect(page.locator(f"#{control}-toggle")).to_have_attribute(
            "aria-pressed", "true"
        )
    grip.press("Enter")
    assert index.bounding_box()["width"] == before


def test_workspace_index_and_project_history(page):
    from playwright.sync_api import expect

    search = page.locator("#index-query")
    page.keyboard.press("/")
    expect(search).to_be_focused()
    search.fill("Membrane receptors")
    expect(page.locator("#index-items [data-layer]")).to_have_count(5)
    search.fill("receptor-2")
    expect(page.locator("#index-summary")).to_contain_text("1 match")
    search.press("ArrowDown")
    row = page.locator("#index-items [data-layer=receptor-2]")
    expect(row).to_be_focused()
    row.press("Enter")
    expect(row).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#margin h2")).to_have_text("Edit selection")
    expect(page.locator("#margin .subtitle")).to_have_text("receptor-2")
    page.locator("#clear-query").click()
    page.locator("[data-layer=receptor-1]").click(modifiers=["Shift"])
    expect(page.locator("#margin .subtitle")).to_have_text("2 objects")
    page.locator("[data-index=assets]").click()
    search.fill("neuron")
    page.locator("#index-items button").first.click()
    expect(page.locator("#margin [data-key=neuron]")).to_be_focused()
    page.locator("#open-history").click()
    expect(page.locator("#margin h2")).to_have_text("Version history")
    page.locator("#project-title").click()
    page.get_by_text("Blank figure", exact=True).click()
    page.get_by_label("Title", exact=True).fill("Second local figure")
    page.get_by_role("button", name="Create figure", exact=True).click()
    expect(page.locator("#project-title")).to_have_text("Second local figure")
    page.locator("[data-index=recent]").click()
    recent = page.locator("#index-items .project-link[aria-pressed=false]")
    expect(recent).to_have_count(1)
    page.wait_for_function(
        """() => document.querySelector('#index-items [aria-pressed=false] img')?.naturalWidth > 0"""
    )
    recent.click()
    expect(page.locator("#art #receptor-2")).to_be_visible(timeout=30000)
    assert "Second local figure" not in page.evaluate("JSON.stringify(localStorage)")


def test_workspace_at_narrow_widths(page):
    from playwright.sync_api import expect

    page.evaluate("document.fonts.ready")
    for width in (1280, 1081, 1024, 861, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 810})
        # ResizeObserver clamps the two column widths during the first paint.
        page.evaluate(
            "new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"
        )
        expect(page.locator("#toggle-left")).to_have_attribute(
            "aria-expanded", "true" if width > 1080 else "false"
        )
        if width <= 860:
            expect(page.locator(".table #fit")).to_be_visible()
        else:
            expect(page.locator("footer #fit")).to_be_visible()
        if width == 1081:
            viewport = page.locator("#viewport")
            before = viewport.bounding_box()
            viewport.press("Escape")
            expect(page.locator("#strip .selection")).to_have_count(0)
            assert before == viewport.bounding_box()
            page.locator("#index-items [data-layer=receptor-2]").click()
            assert before == viewport.bounding_box()
        if width == 861:
            page.locator("#resize-right").press("End")
            assert page.locator("#viewport").bounding_box()["width"] >= 420
            page.locator("#resize-right").press("Enter")
        for selector in (".mast", "nav", ".table", "#margin", "footer"):
            assert page.locator(selector).evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1"
            ), (width, selector)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.locator("#navigator")).to_be_hidden()
    page.locator("#toggle-left").click()
    expect(page.locator("#index-query")).to_be_visible()
    page.locator("[data-layer=receptor-1]").click()
    expect(page.locator("#margin h2")).to_be_visible()
    expect(page.locator("#navigator")).to_be_hidden()
    page.locator("#focus-mode").click()
    expect(page.locator("#margin")).to_be_hidden()
    page.locator("#request").fill("Make the receptor blue")
    page.locator("#request").press("Enter")
    expect(page.locator("#margin .edit-plan")).to_be_visible()
