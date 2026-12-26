"""Offline regression checks shared by the two rotatable structure editors."""

import json

import pytest
import test_play_molecules as play

page = play.page
pytestmark = play.browser


def open_structure(page, crystal):
    from playwright.sync_api import expect

    requests = []
    page.on("request", lambda r: requests.append(r.url.removeprefix(play.ORIGIN)))
    if crystal:
        page.goto(play.ORIGIN + "crystals.html")
        page.get_by_role("button", name="Crystal packing").click()
        page.locator("#hydrogen").check()
        assert not {"files.js", "drawing.js", "cod.js"}.intersection(requests)
        return page.locator("#after .art"), 252, 264

    play.ready(page, "chemistry.html")
    assert requests.count("chemistry/ocl/openchemlib.js") == 1
    assert not {
        "chemistry/model.js",
        "crystal/looks.js",
        "chemistry/ocl/resources.json",
    }.intersection(requests)
    page.locator("[data-mode=smiles]").click()
    page.locator("#entry").fill("C" * 40)
    page.locator("#entry").press("Enter")
    expect(page.locator("#subject")).to_have_text("Custom structure")
    page.locator("[data-view=ball]").click()
    expect(page.locator("#method")).to_contain_text("Computed conformer", timeout=25000)
    assert requests.count("chemistry/ocl/resources.json") == 1
    return page.locator("#art"), 122, 121


@pytest.mark.parametrize("crystal", [True, False], ids=["packing", "3d"])
def test_drag_repeat_and_export(page, crystal):
    art, sites, links = open_structure(page, crystal)
    stage = page.locator("#stage")
    assert stage.get_attribute("tabindex") == "0"
    initial = art.locator("svg").element_handle()
    assert initial.get_attribute("aria-label")
    path = art.locator("#site-1 path").first.element_handle()
    start = path.get_attribute("d")
    box = stage.bounding_box()
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    page.mouse.click(x, y)
    assert initial.evaluate("svg => svg.isConnected")
    page.mouse.down()
    page.mouse.move(x + 56, y - 23, steps=4)
    page.evaluate("() => new Promise(requestAnimationFrame)")
    assert path.evaluate("p => p.isConnected") and path.get_attribute("d") != start
    assert art.locator("[id^=site-]").count() == sites
    assert art.locator("[id^=link-]").count() == links
    if not crystal:
        stage.dispatch_event("pointercancel", {"pointerId": 1})
    page.mouse.up()
    assert not stage.evaluate("el => el.classList.contains('held')")
    assert art.locator("#site-1 path").first.get_attribute("d") != start

    # Every angle increment must survive, but one burst takes just one redraw.
    assert stage.evaluate("""async stage => {
        const root = stage.getRootNode(), art = root.querySelector('#after .art, #art');
        const turn = repeat => {
            for (let i=0; i<6; i++) stage.dispatchEvent(new KeyboardEvent('keydown',
                {key:'ArrowLeft', shiftKey:true, repeat}));
        };
        root.querySelector('#reset').click();
        turn(false);
        const expected = art.firstElementChild.cloneNode(true);
        root.querySelector('#reset').click();
        let draws = 0;
        const observer = new MutationObserver(changes => draws += changes.length);
        observer.observe(art, {childList:true});
        turn(true);
        await new Promise(requestAnimationFrame);
        observer.disconnect();
        return draws === 1 && expected.isEqualNode(art.firstElementChild);
    }""")

    # Export before the queued rotation runs. Its final paths must exactly
    # match an independent render of the downloaded editable graph.
    if crystal:
        page.locator("#save summary").click()
    previous = art.locator("#site-1 path").first.get_attribute("d")
    with page.expect_download() as download:
        stage.evaluate("""stage => {
            const root = stage.getRootNode();
            stage.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowUp', repeat:true}));
            root.querySelector('#export')?.click();
            root.querySelector('[data-fmt=json], [data-format=json]').click();
        }""")
    graph = json.loads(download.value.path().read_bytes())
    assert art.locator("#site-1 path").first.get_attribute("d") != previous
    assert art.evaluate(
        """async (art, graph) => {
        const {vector} = await import('./drawing.js');
        return art.firstElementChild.innerHTML === vector(graph).innerHTML;
    }""",
        graph,
    )
    assert sum(layer["id"].startswith("site-") for layer in graph["layers"]) == sites
    assert sum(layer["id"].startswith("link-") for layer in graph["layers"]) == links


def test_comparison_only_repaints_the_changed_style(page):
    art, sites, _ = open_structure(page, True)
    page.locator("#compare").click()
    reference = page.locator("#before .art svg").element_handle()
    page.locator(".look").nth(1).click()
    assert reference.evaluate("svg => svg.isConnected")
    assert page.locator("[id^=ref-site-]").count() == sites
    assert art.locator("[id^=site-]").count() == sites
    page.locator("#compare").click()
    assert not reference.evaluate("svg => svg.isConnected")


def test_thermal_labels_return_after_interrupted_drag(page):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    page.get_by_role("button", name="Thermal ellipsoids").click()
    labels = page.locator("#after .art [id^=label-]")
    expected = labels.all_text_contents()
    assert len(expected) == 13
    stage = page.locator("#stage")
    box = stage.bounding_box()
    page.mouse.move(box["x"] + 64, box["y"] + 64)
    page.mouse.down()
    page.mouse.move(box["x"] + 93, box["y"] + 81)
    expect(labels).to_have_count(0)
    stage.dispatch_event("lostpointercapture", {"pointerId": 1})
    page.mouse.up()
    expect(labels).to_have_text(expected)


def test_dense_stereo_labels_survive_restyling(page):
    from playwright.sync_api import expect

    play.ready(page, "chemistry.html")
    page.locator("[data-mode=smiles]").click()
    page.locator("#entry").fill("C" + "[C@H](O)C" * 65 + "N")
    page.locator("#entry").press("Enter")
    expect(page.locator("#subject")).to_have_text("Custom structure")
    page.locator("#cip").check()
    art = page.locator("#art")
    labels = art.locator("text")
    before = labels.all_text_contents()
    assert sum(label in ("R", "S") for label in before) == 65
    page.locator("[data-look=sketch]").click()
    assert labels.all_text_contents() == before
    assert "NaN" not in art.inner_html()
