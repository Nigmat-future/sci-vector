"""Opt-in real Chromium smoke test for the offline workbench."""

import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))


pytestmark = pytest.mark.skipif(
    not os.environ.get("SCI_VECTOR_BROWSER"),
    reason="Run with SCI_VECTOR_BROWSER=chrome",
)


@pytest.fixture
def page(tmp_path: Path):
    import socket
    import threading

    import uvicorn
    from playwright.sync_api import expect, sync_playwright
    from studio.service import application

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(40)
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(application(tmp_path), log_level="warning", ws="none")
        )
        runner = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        runner.start()
        try:
            with (
                sync_playwright() as tools,
                tools.chromium.launch(
                    channel=os.environ["SCI_VECTOR_BROWSER"]
                ) as browser,
            ):
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.set_default_timeout(13000)
                pending = set()
                failures = []
                page.on("request", pending.add)
                page.on("requestfinished", pending.discard)
                page.on("requestfailed", lambda r: failures.append((r.url, r.failure)))
                try:
                    page.goto(origin)
                    # First use builds and saves the entire sample before painting it.
                    expect(page.locator("#art #receptor-1")).to_be_visible(
                        timeout=60000
                    )
                except Exception as exc:
                    urls = [r.url for r in pending if not r.failure]
                    exc.add_note(f"Studio startup: {urls=}, {failures=}, {errors=}")
                    raise
                assert not errors
                yield page
                assert not errors
        finally:
            server.should_exit = True
            runner.join(timeout=12)
            assert not runner.is_alive(), "Studio server failed to stop"


def test_studio_in_browser(page) -> None:
    from playwright.sync_api import expect

    page.get_by_role("button", name="Membrane receptors", exact=True).first.click()
    expect(page.locator(".swatch").first).to_be_empty()
    page.get_by_role("button", name="Make a detail plate").click()
    subject = page.get_by_role("combobox", name="Enlarge")
    subject.select_option("receptor-2")
    expect(page.get_by_label("Detail label")).to_have_value("Receptor 2")
    page.keyboard.press("Escape")
    original = page.locator("#art #receptor-1").bounding_box()
    page.evaluate("""() => {
        const shell = document.querySelector('#art #shell');
        window.shellDetached = false;
        const observer = new MutationObserver(records => {
            for (const row of records) for (const gone of row.removedNodes)
                if (gone === shell || gone.contains(shell)) window.shellDetached = true;
        });
        observer.observe(document.querySelector('#art'), {childList: true, subtree: true});
    }""")
    page.locator("#request").fill("Make the second receptor blue")
    page.locator("#request").press("Enter")
    blue = page.locator('#art #receptor-2 [stroke="#2459B6"]')
    expect(blue.first).to_be_attached()
    assert page.locator("#art #receptor-1").bounding_box() == original
    expect(page.locator("#revision")).to_contain_text("1")
    page.locator("#cancel").click()
    expect(blue).to_have_count(0)
    page.locator("#request").press("Enter")
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_contain_text("2")
    expect(page.locator("body")).not_to_contain_text(re.compile(r"[\u4e00-\u9fff]"))
    page.locator("#inspect").click()
    expect(page.locator("#art #receptor-1")).not_to_be_visible()
    expect(page.locator("#art #receptor-2")).to_be_visible()
    page.get_by_role("button", name="Make a detail plate").click()
    expect(page.locator("#delivery-mode")).to_have_value("detail")
    page.get_by_label("Detail label").fill("Membrane receptor")
    page.get_by_role("button", name="Preview plate").click()
    expect(page.locator("#proof img")).to_have_attribute(
        "alt", re.compile("Membrane receptor")
    )
    page.keyboard.press("Escape")
    expect(page.locator("#proof")).not_to_be_visible()
    expect(page.locator("#art #receptor-1")).not_to_be_visible()
    page.locator("[data-panel=export]").click()
    expect(page.locator("input[type=checkbox]").first).to_be_checked()
    page.keyboard.press("Escape")
    expect(page.locator("#art #receptor-1")).to_be_visible()
    page.locator("nav [data-panel=figure]").click()
    page.locator("#undo").click()
    expect(page.locator("#revision")).to_contain_text("1")
    expect(blue).to_have_count(0)
    page.locator("#redo").click()
    expect(page.locator("#revision")).to_contain_text("2")
    expect(blue.first).to_be_attached()
    page.locator("#undo").click()
    expect(page.locator("#revision")).to_contain_text("1")
    assert not page.evaluate("window.shellDetached")
    page.locator("[data-panel=components]").click()
    preview = page.locator("[data-key=neuron] img")
    expect(preview).to_have_attribute("src", re.compile("^blob:"))
    medium = preview.get_attribute("src")
    with page.expect_response(
        lambda response: "/icons/neuron?style=atlas&detail=3" in response.url
    ):
        page.get_by_role("combobox", name="Detail", exact=True).select_option("3")
    expect(preview).to_have_attribute("src", re.compile("^blob:"))
    assert preview.get_attribute("src") != medium
    page.locator("[data-key=neuron]").click()
    expect(page.locator("#art #neuron-1")).to_be_visible(timeout=13000)
    page.locator("[data-panel=export]").click()
    page.locator("#deliver").click()
    expect(page.locator("#files")).to_contain_text("figure.pptx", timeout=60000)
    with page.expect_download() as retrieved:
        page.get_by_role("button", name="figure.pptx").click()
    assert retrieved.value.suggested_filename == "figure.pptx"
    from zipfile import ZipFile

    with ZipFile(retrieved.value.path()) as archive:
        assert b"neuron-1" in archive.read("ppt/slides/slide1.xml")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(page.locator("#request")).to_have_attribute(
        "placeholder", "Describe an edit"
    )


def test_describe_preview_discard_and_save(page) -> None:
    from playwright.sync_api import expect

    page.locator("[data-panel=motion]").click()
    prompt = page.get_by_label("Describe motion")
    prompt.fill("Highlight the first receptor")
    before = page.locator("#scrub").get_attribute("max")
    for action in ("Discard preview", "Save sequence"):
        page.get_by_role("button", name="Preview sequence").click()
        expect(page.locator("#margin")).to_contain_text("Unsaved preview")
        page.locator("#scrub").fill("0.3")
        expect(page.locator("#art #receptor-1")).to_have_attribute(
            "transform", re.compile("scale")
        )
        page.get_by_role("button", name=action).click()
        expect(page.locator("#margin")).not_to_contain_text("Unsaved preview")
        if action == "Discard preview":
            expect(page.locator("#scrub")).to_have_attribute("max", before)
    page.keyboard.press("Escape")
    page.locator("[data-panel=motion]").click()
    expect(page.locator("#margin")).to_contain_text("1 layer track.")


def test_reply_preview_and_filtered_revision(page):
    import json

    from playwright.sync_api import expect
    from test_studio_readers import drawing, exchange, parts

    page.locator("nav [data-panel=files]").click()
    page.get_by_text("Slide and recognition settings").click()
    page.get_by_role("checkbox", name="Recognize text (OCR)").uncheck()
    page.locator("input[accept*='.png']").set_input_files(
        {"name": "pair.png", "mimeType": "image/png", "buffer": drawing()}
    )
    expect(page.locator("#art #obj_002")).to_be_visible(timeout=18000)
    page.locator("[data-panel=review]").click()
    page.get_by_text("Read objects and labels", exact=True).click()
    with page.expect_download() as event:
        page.get_by_role("button", name="Download question").click()
    envelope = exchange(event.value.path().read_bytes(), pictures=True)
    envelope["reply"] = {"parts": parts()}
    page.locator('#margin input[accept^=".json"]').set_input_files(
        {
            "name": "reply.json",
            "mimeType": "application/json",
            "buffer": json.dumps(envelope).encode(),
        }
    )
    expect(page.locator("#proof polygon")).to_have_count(2)
    page.get_by_role("checkbox", name="Right").uncheck()
    expect(page.locator("#proof polygon:visible")).to_have_count(1)
    page.get_by_role("button", name="Apply selected").click()
    expect(page.locator("#proof")).to_be_hidden()
    expect(page.locator("#margin .project-link").filter(has_text="Left")).to_have_count(
        1
    )
    expect(
        page.locator("#margin .project-link").filter(has_text="Right")
    ).to_have_count(0)
    page.locator("#undo").click()
    expect(page.locator("#redo")).to_be_enabled()


def test_review_source_before_choosing_a_composition(page):
    from playwright.sync_api import expect
    from test_studio_readers import ARTICLE

    page.locator("nav [data-panel=files]").click()
    page.get_by_role("button", name="Start with a manuscript").click()
    page.locator('#margin input[accept*=".docx"]').set_input_files(ARTICLE)
    proposals = page.locator(".source-arrows > label.check")
    expect(proposals.first).to_be_visible(timeout=25000)
    total = proposals.count()
    assert total >= 2
    page.locator(".source-arrows details summary").first.click()
    expect(page.locator(".source-arrows .passage").first).to_be_visible()
    proposals.first.locator("input").uncheck()
    expect(page.locator("#contact button").first).to_be_disabled()
    page.get_by_role("button", name="Redraw four compositions").click()
    expect(proposals).to_have_count(total - 1, timeout=25000)
    page.get_by_role("button", name="Restore previous draft").click()
    expect(proposals).to_have_count(total, timeout=25000)
    # Correct an arrow in place, see the check, and put it back.
    first = page.locator(".source-arrows > details").first
    if first.get_attribute("open") is None:
        first.locator("summary").click()
    before = proposals.first.inner_text()
    first.get_by_role("button", name="Reverse direction").click()
    expect(proposals.first).not_to_have_text(before)
    page.get_by_role("button", name="Redraw four compositions").click()
    expect(first.locator("summary")).to_contain_text("Check this arrow", timeout=25000)
    first.get_by_role("button", name="Reverse direction").click()
    expect(proposals.first).to_have_text(before)
    page.get_by_role("button", name="Redraw four compositions").click()
    expect(first.locator("summary")).not_to_contain_text(
        "Check this arrow", timeout=25000
    )
    proposals.first.locator("input").uncheck()
    page.get_by_role("button", name="Redraw four compositions").click()
    expect(proposals).to_have_count(total - 1, timeout=25000)
    expect(page.locator("#contact button").first).to_be_enabled()
    page.locator("#contact button").first.click()
    expect(page.locator("#art g[data-key^=edge-]")).to_have_count(total - 1)


def test_cite_a_qualified_sentence_with_no_automatic_arrows(page):
    from playwright.sync_api import expect

    page.locator("nav [data-panel=files]").click()
    page.get_by_role("button", name="Start with a manuscript").click()
    page.locator('#margin input[accept*=".docx"]').set_input_files(
        {
            "name": "source.txt",
            "mimeType": "text/plain",
            "buffer": b"Overview. AA may activate BB.",
        }
    )
    page.get_by_text("Cite a sentence", exact=True).click()
    page.get_by_role("searchbox").fill("activate")
    expect(page.locator(".citation .passage")).to_have_text("AA may activate BB.")
    page.get_by_label("From subject").fill("AA")
    page.get_by_label("Relation wording").fill("may activate")
    page.get_by_label("To subject").fill("BB")
    page.get_by_label("Qualified claim (dashed)").check()
    page.get_by_role("button", name="Check and add arrow").click()
    expect(page.locator(".source-arrows > label.check")).to_have_text(
        "AA may activate BB", timeout=25000
    )
    page.locator("#contact button").first.click()
    expect(page.locator("#art g[data-key^=edge-]")).to_have_count(1)


def test_gather_by_outline_and_undo(page, tmp_path: Path) -> None:
    from PIL import Image, ImageDraw
    from playwright.sync_api import expect

    picture = tmp_path / "pair.png"
    im = Image.new("RGB", (640, 400), "white")
    draw = ImageDraw.Draw(im)
    draw.ellipse((150, 135, 270, 265), fill="#25878C")
    draw.ellipse((370, 135, 490, 265), fill="#375CC1")
    im.save(picture)
    page.locator("nav [data-panel=files]").click()
    page.get_by_text("Slide and recognition settings").click()
    page.get_by_role("checkbox", name="Recognize text (OCR)").uncheck()
    page.locator("input[accept*='.png']").set_input_files(picture)
    expect(page.locator("#art #obj_002")).to_be_visible(timeout=18000)
    page.locator("[data-panel=review]").click()
    page.get_by_role("button", name="Outline an object").click()
    page.get_by_label("Name for this object").fill("Pair")
    for x, y in [(100, 100), (550, 100), (550, 300), (100, 300)]:
        xy = page.locator("#art svg").evaluate(
            "(s,p)=>{const a=new DOMPoint(...p).matrixTransform(s.getScreenCTM());return [a.x,a.y]}",
            [x, y],
        )
        page.mouse.click(*xy)
    page.get_by_role("button", name="Gather shapes").click()
    expect(page.locator("#margin .project-link").filter(has_text="Pair")).to_have_count(
        1
    )
    expect(page.locator("#art [data-key^=obj_]")).to_have_count(1)
    page.locator("#undo").click()
    expect(page.locator("#art [data-key^=obj_]")).to_have_count(2)


def test_unfold_selected_paths_without_changing_the_project(page) -> None:
    from playwright.sync_api import expect

    page.emulate_media(reduced_motion="reduce")
    page.locator("[data-panel=export]").click()
    page.locator("#delivery-mode").select_option("unfold")
    page.get_by_role("combobox", name="Group", exact=True).select_option("receptor-2")
    expect(page.get_by_label("Plate title")).to_have_value("A membrane receptor")
    page.get_by_role("button", name="Preview animation").click()
    expect(page.locator("#proof svg > g[transform]")).to_have_count(475, timeout=24000)
    expect(page.locator("#proof [id]")).to_have_count(0)
    expect(page.locator("#scrub")).to_have_value("4")
    part = page.locator("#proof svg > g[transform]").first
    first = part.bounding_box()
    page.get_by_role("button", name="Reset view").click()
    expect(page.locator("#scrub")).to_have_value("0")
    assert (
        page.locator("#proof svg > g").nth(3).bounding_box()["height"]
        > first["height"] * 5
    )
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_text("Pause")
    page.keyboard.press("Escape")
    expect(page.locator("#proof")).to_be_hidden()
    expect(page.locator("#revision")).to_contain_text("1")
    expect(page.locator("#art #receptor-2")).to_be_visible()


def test_paper_to_review_motion_and_preflight(page) -> None:
    from playwright.sync_api import expect

    page.locator("nav [data-panel=files]").click()
    page.get_by_role("button", name="Start with a manuscript").click()
    page.get_by_role("button", name="Use an example").click()
    page.get_by_role("button", name="Draw four compositions").click()
    expect(page.locator("#contact img")).to_have_count(4, timeout=18000)
    page.locator("#contact button").nth(1).click()
    expect(page.locator("#art #node-1")).to_be_visible()
    page.locator("[data-panel=review]").click()
    page.locator("#margin .project-link").filter(has_text="chloroplast").first.click()
    expect(page.locator(".passage").first).to_contain_text("plant cell")
    page.locator("[data-panel=motion]").click()
    page.locator("#sequence").select_option("highlight")
    page.get_by_role("button", name="Replace sequence").click()
    expect(page.locator("#scrub")).to_have_attribute("max", "4")
    page.locator("#scrub").fill("2")
    expect(page.locator("#art #node-4")).to_have_attribute(
        "transform", re.compile(r"scale\(1\.18\)")
    )
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_text("Pause")
    page.locator("#play").click()
    page.get_by_role("button", name="Reset view").click()
    assert page.locator("#art #node-4").get_attribute("transform") is None
    page.locator("#animate").click()
    expect(page.locator("#files")).to_contain_text("animation.html", timeout=18000)
    page.locator("[data-panel=export]").click()
    page.locator("#delivery-mode").select_option("print")
    page.locator("#profile").select_option("nature-double")
    page.locator("#preflight").click()
    expect(page.locator("#preflight-result")).to_contain_text("183.0")
    page.locator("#deliver").click()
    expect(page.locator("#files")).to_contain_text("figure.tiff", timeout=30000)


def test_raster_split_compare_and_undo(page, tmp_path: Path) -> None:
    from PIL import Image, ImageDraw
    from playwright.sync_api import expect

    picture = tmp_path / "pair.png"
    im = Image.new("RGB", (640, 400), "white")
    ImageDraw.Draw(im).rectangle((150, 130, 490, 270), fill="#25878C")
    im.save(picture)
    page.locator("nav [data-panel=files]").click()
    page.get_by_text("Slide and recognition settings").click()
    page.get_by_role("checkbox", name="Recognize text (OCR)").uncheck()
    page.locator("input[accept*='.png']").set_input_files(picture)
    expect(page.locator("#art #obj_001")).to_be_visible(timeout=18000)
    page.locator("#compare").click()
    expect(page.locator("#compare-art img")).to_be_visible()
    page.locator("#compare").click()
    page.locator("[data-panel=review]").click()
    page.locator("#margin .project-link").first.click()
    page.locator("#split").click()
    box = page.locator("#art #obj_001").bounding_box()
    assert box
    for fraction in (0.25, 0.75):
        page.mouse.click(
            box["x"] + box["width"] * fraction, box["y"] + box["height"] * 0.5
        )
    expect(page.locator("#art #obj_002")).to_be_visible(timeout=14000)
    page.locator("#undo").click()
    expect(page.locator("#art #obj_002")).to_have_count(0)
    expect(page.locator("#revision")).to_have_text("Fig. 1")


def test_revisions_reuse_unmodified_objects_and_avoid_control_id_collisions(
    page, tmp_path: Path
):
    from harness.graph import save_scene
    from harness.scene import Scene
    from playwright.sync_api import expect

    scene = Scene(760, 440, "Two objects")
    scene.layer("apply", "node", "Circle").oval(160, 210, 64, 64, "993942")
    scene.layer("request", "node", "Oval").oval(450, 210, 84, 64, "ECAB32")
    graph = tmp_path / "graph.json"
    save_scene(scene, graph)
    page.locator("nav [data-panel=files]").click()
    page.locator("input[accept*='.png']").set_input_files(graph)
    other = page.locator('[data-key="request"]')
    expect(other).to_be_visible()
    handle = other.element_handle()

    def change(command, revision):
        page.locator("#request").fill(command)
        page.locator("#request").press("Enter")
        expect(page.locator("#apply")).to_have_count(1)
        page.locator("#apply").click()
        expect(page.locator("#revision")).to_have_text("Fig. " + str(revision))
        assert handle.evaluate("n=>n.isConnected")

    change("Make the circle blue", 2)
    expect(page.locator('[data-key="apply"] [fill="#2459B6"]')).to_be_visible()
    change("Hide circle", 3)
    expect(page.locator('[data-key="apply"]')).to_have_count(0)
    change("Show circle", 4)
    expect(page.locator('[data-key="apply"]')).to_be_visible()
    change("Duplicate circle", 5)
    expect(page.locator('[data-key="apply-copy-1"]')).to_be_visible()
    change("Delete apply-copy-1", 6)
    expect(page.locator('[data-key="apply-copy-1"]')).to_have_count(0)


def test_command_clarification_and_atomic_undo(page):
    from playwright.sync_api import expect

    request = page.locator("#request")
    request.fill("Make the receptor blue and move it up 12 px.")
    request.press("Enter")
    expect(page.locator(".edit-plan")).to_contain_text("Which object?")
    expect(page.locator("#apply")).to_be_hidden()
    expect(page.locator("#revision")).to_contain_text("1")
    page.locator(".edit-plan").get_by_role(
        "button", name="Receptor 2", exact=True
    ).click()
    expect(page.locator(".plan-list li")).to_have_count(2)
    expect(page.locator(".plan-list")).to_contain_text("12 px up")
    expect(page.locator(".edit-plan")).to_contain_text("9 unchanged")
    expect(page.locator("#revision")).to_contain_text("1")
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_contain_text("2")
    expect(page.locator("#art #receptor-2 [stroke='#2459B6']").first).to_be_attached()
    page.locator("#undo").click()
    expect(page.locator("#revision")).to_contain_text("1")
    expect(page.locator("#art #receptor-2 [stroke='#2459B6']")).to_have_count(0)
    request.fill("Make the receptor teal")
    request.press("Enter")
    expect(page.locator(".edit-plan")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".edit-plan")).to_have_count(0)
    expect(page.locator("#proposal")).to_be_hidden()
    expect(page.locator("#revision")).to_contain_text("1")


def test_spotlight_switch_on_a_molecule(page, tmp_path: Path) -> None:
    from playwright.sync_api import expect
    from test_structures import cif, rod

    source = tmp_path / "rod.cif"
    source.write_text(cif(rod()), encoding="utf8")
    expect(page.get_by_label("Spotlight")).to_have_count(0)
    page.locator("nav [data-panel=files]").click()
    page.get_by_text("Draw a molecular structure").click()
    page.get_by_label("Drawing style").select_option("cutout")
    page.locator('input[accept=".cif,.mmcif"]').set_input_files(source)
    pick = page.get_by_role("combobox", name="Spotlight")
    expect(pick).to_have_value("")
    names = pick.locator("option").all_inner_texts()
    assert names[0] == "Off" and len(names) == 3

    colours = """() => Object.fromEntries([...document.querySelectorAll('#art g[data-key]')]
      .map(g => [g.dataset.key, [...g.querySelectorAll('[fill]')].map(n => n.getAttribute('fill'))]))"""
    before = page.evaluate(colours)
    pick.select_option(label=names[1])
    expect(page.locator("#revision")).to_contain_text("2")
    after = page.evaluate(colours)
    assert all(after[k] != before[k] for k in before)

    # The switch on the selection moves the light, then puts it out.
    _, second = before
    page.locator(f'#art [data-key="{second}"] path').first.click(force=True)
    switch = page.locator("#strip").get_by_role("button", name="Spotlight")
    chosen = page.locator("#strip .selection strong").inner_text()
    expect(switch).to_have_attribute("aria-pressed", str(names[1] == chosen).lower())
    if names[1] != chosen:
        expect(page.locator(".swatch").last).to_be_disabled()
        switch.click()
    expect(switch).to_have_attribute("aria-pressed", "true")
    expect(pick.locator("option:checked")).to_have_text(chosen)
    expect(page.locator(".swatch").last).to_be_enabled()
    switch.click()
    expect(switch).to_have_attribute("aria-pressed", "false")
    expect(pick).to_have_value("")
    assert page.evaluate(colours) == before
