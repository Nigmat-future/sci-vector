"""Exercise the release tools in the real local Studio with Chromium on Windows."""

import test_desktop_flow
import test_structure_atlas

page = test_desktop_flow.page
coords = test_structure_atlas.coords
pytestmark = test_desktop_flow.pytestmark


def tools(page, name):
    page.locator("nav [data-panel=tools]").click()
    page.locator(f"#margin [data-tool={name}]").click()


def tap(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def test_press_and_multi_panel_proof(page, tmp_path):
    from harness.graph import save_scene
    from harness.scene import Scene
    from playwright.sync_api import expect

    page.set_default_timeout(60000)
    scene = Scene(900, 600, "Test marks")
    text = scene.layer("tiny-label", "note", "Tiny label")
    text.text("Before", 450, 350, 10, "273A41")
    text.frame = text.bounds
    line = scene.layer("thin-line", "node", "Guide")
    line.line([(100, 300), (800, 300)], "1642B3", 0.2)
    line.frame = line.bounds
    graph = tmp_path / "marks.json"
    save_scene(scene, graph)
    page.locator("nav [data-panel=files]").click()
    page.locator('#margin input[type=file][accept*=".json"]').first.set_input_files(
        graph
    )
    expect(page.locator("#art #tiny-label")).to_be_attached(timeout=30000)
    page.locator("[data-panel=export]").click()
    tap(page, "Publication proof")
    page.get_by_label("Resolution (dpi)").fill("150")
    tap(page, "Check source layers")
    expect(page.get_by_text("89.00 ×", exact=False)).to_be_visible(timeout=45000)
    page.get_by_label("Widen fine strokes").check()
    page.get_by_label("Enlarge small type").check()
    tap(page, "Preview corrections")
    expect(page.locator("#proof img")).to_have_attribute("alt", "Proposed corrections")
    tap(page, "Discard preview")
    tap(page, "Preview corrections")
    tap(page, "Apply one revision")
    expect(page.locator("#revision")).to_contain_text("2", timeout=30000)
    expect(page.get_by_label("Resolution (dpi)")).to_have_value("150")
    expect(page.get_by_label("Widen fine strokes")).to_have_count(0)
    tap(page, "Run Colour Proof")
    expect(page.locator("#proof img")).to_have_attribute(
        "alt", "Six colour views", timeout=60000
    )
    page.screenshot(path=tmp_path / "colour.png")
    tap(page, "Loss map")
    expect(page.locator("#proof img")).to_have_attribute("alt", "Loss map")
    tap(page, "Back to artwork")
    page.get_by_label("Proof type").select_option("matrix")
    tap(page, "Build Journal Sheet")
    expect(page.locator("#margin .finding")).to_have_count(3, timeout=90000)
    expect(page.get_by_text("PDF p. 3", exact=False)).to_be_visible()
    tools(page, "panels")
    page.get_by_role("combobox", name="Panels", exact=True).select_option("2")
    page.locator(".plate-sources select").nth(1).select_option(index=0)
    tap(page, "Preview layout")
    expect(page.locator("#proof img")).to_have_attribute(
        "alt", "Multi-panel proof", timeout=60000
    )
    page.screenshot(path=tmp_path / "panels.png")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.screenshot(path=tmp_path / "panels-narrow.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    tap(page, "Save new plate")
    expect(page.locator("#art #folio-B")).to_be_attached(timeout=45000)


def test_offline_assembly_and_linked_projection(page, tmp_path, coords):
    from playwright.sync_api import expect

    page.set_default_timeout(60000)
    tools(page, "atlas")
    page.get_by_role("combobox", name="Drawing", exact=True).select_option("optics")
    page.get_by_label("Part 1", exact=True).fill("Aperture ring")
    tap(page, "Closed preview")
    expect(page.locator("#proof img")).to_have_attribute("alt", "Closed preview")
    tap(page, "Open preview")
    expect(page.locator("#proof img")).to_have_attribute("alt", "Open preview")
    page.screenshot(path=tmp_path / "assembly.png")
    page.get_by_role("combobox", name="Drawing", exact=True).select_option("atlas")
    page.get_by_label("Local coordinates").set_input_files(coords)
    expect(page.get_by_label("Author chain & copy")).to_be_visible(timeout=60000)
    page.get_by_label("Author chain & copy").select_option("H@1")
    page.get_by_label("Author range · optional").fill("3-13")
    page.get_by_label("Angles (°)").fill("0")
    page.get_by_label("Add overview, detail and exploded view").check()
    tap(page, "Draw editable atlas")
    expect(page.locator("#proof img")).to_have_attribute("alt", "Atlas", timeout=150000)
    tap(page, "Show linked views")
    expect(page.locator("#proof img")).to_have_attribute("alt", "Linked views")
    page.screenshot(path=tmp_path / "linked.png")
    page.get_by_label("Author range · optional").fill("3-14")
    expect(page.locator(".plate-stale")).to_contain_text("all three linked views")
    expect(page.locator("#proof img")).to_have_count(0)
