"""Check both source-review panels from the same entry points as a Studio user."""

from pathlib import Path

import test_desktop_flow
from test_studio_readers import drawing

page = test_desktop_flow.page
pytestmark = test_desktop_flow.pytestmark


def test_compare_difference_filter_and_confirm(page, tmp_path: Path):
    from playwright.sync_api import expect

    page.set_default_timeout(45000)
    page.locator("nav [data-panel=files]").click()
    page.get_by_text("Slide and recognition settings", exact=True).click()
    page.get_by_label("Recognize text (OCR)").uncheck()
    page.locator('input[accept*=".png"]').first.set_input_files(
        {"name": "marks.png", "mimeType": "image/png", "buffer": drawing()}
    )
    expect(page.locator("#art [data-key^=obj_]").first).to_be_visible()
    page.locator("nav [data-panel=review]").click()
    page.get_by_role("button", name="Compare and verify regions", exact=True).click()
    expect(page.locator("#proof canvas")).to_have_count(2)
    page.get_by_role("button", name="Show difference").click()
    expect(page.get_by_text("Absolute RGB difference", exact=True)).to_be_visible()
    page.locator(".r14-panel select").first.select_option("unnamed")
    page.get_by_label("Select obj_002", exact=True).check()
    page.get_by_label("I compared each selected item with its source").check()
    page.screenshot(path=tmp_path / "regions.png")
    page.get_by_role("button", name="Confirm selected", exact=True).click()
    expect(page.locator(".r14-summary")).to_have_text("All items confirmed by author")
    page.get_by_text("Review handoff", exact=True).click()
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download review JSON").click()
    assert downloaded.value.suggested_filename == "review-v2.json"
    page.locator("#undo").click()
    expect(page.locator("#revision")).to_contain_text("1")


def test_citation_confirmation_and_reflow(page, tmp_path: Path):
    from playwright.sync_api import expect

    page.set_default_timeout(45000)
    page.locator("nav [data-panel=files]").click()
    page.get_by_role("button", name="Start with a manuscript", exact=True).click()
    page.locator('input[accept*=".docx"]').first.set_input_files(
        {
            "name": "source.txt",
            "mimeType": "text/plain",
            "buffer": b"AA activates BB. BB inhibits CC.",
        }
    )
    page.locator("#contact button").first.click()
    expect(page.locator("#art [data-key=edge-1]")).to_be_visible()
    page.locator("nav [data-panel=review]").click()
    page.get_by_role("button", name="Review decisions and captions", exact=True).click()
    expect(page.locator(".r14-claim")).to_contain_text("activates")
    page.get_by_label("I compared each selected item with its source").check()
    page.get_by_role("button", name="Confirm selected", exact=True).click()
    expect(page.locator(".r14-summary")).to_contain_text("1 pending")
    page.get_by_text("Reflow with decisions", exact=True).click()
    page.get_by_role("combobox", name="Layout", exact=True).select_option("landscape")
    page.get_by_role("button", name="Preview", exact=True).click()
    expect(page.locator("#proof img")).to_be_visible()
    page.screenshot(path=tmp_path / "citation.png")
    page.get_by_role("button", name="Use layout", exact=True).click()
    expect(page.locator("#revision")).to_contain_text("3")
    expect(page.locator(".r14-summary")).to_contain_text("1 pending")


def test_busy_regions_and_reference_only_chart(page, tmp_path: Path):
    from io import BytesIO

    from PIL import Image, ImageDraw
    from playwright.sync_api import expect

    page.set_default_timeout(45000)
    page.locator("nav [data-panel=tools]").click()
    page.locator("[data-tool=reconstruct]").click()
    choose = page.get_by_label("Inspect a local schematic", exact=True)
    chart = Image.new("RGB", (480, 320), "white")
    pen = ImageDraw.Draw(chart)
    pen.line((40, 20, 40, 285, 462, 285), "black", width=3)
    for x in range(60, 451, 42):
        pen.line((x, 285, x, 295), "black", width=2)
    for y in range(33, 269, 31):
        pen.line((30, y, 40, y), "black", width=2)
    stream = BytesIO()
    chart.save(stream, format="PNG")
    choose.set_input_files(
        {"name": "reference.png", "mimeType": "image/png", "buffer": stream.getvalue()}
    )
    expect(page.locator(".r14-region img")).to_be_visible(timeout=20000)
    expect(page.get_by_role("button", name="Create coarse draft")).to_have_count(0)
    choose.set_input_files(
        {"name": "marks.png", "mimeType": "image/png", "buffer": drawing()}
    )
    expect(page.locator(".r14-grid button")).to_have_count(9, timeout=20000)
    page.locator('[data-region="B2"]').click()
    expect(page.locator(".r14-region")).to_contain_text("B2 ·")
    expect(page.locator(".r14-region canvas")).to_be_visible()
    page.screenshot(path=tmp_path / "tiles.png")
    page.get_by_label("Read text locally").uncheck()
    page.get_by_role("button", name="Create coarse draft").click()
    expect(page.locator("#proof canvas")).to_have_count(2, timeout=25000)
