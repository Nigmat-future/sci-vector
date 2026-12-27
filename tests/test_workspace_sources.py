"""Offline transfers between real source pages and an isolated Studio receiver."""

import gzip
import json
import re
from urllib.parse import urlparse

import pytest
import test_play as play
from harness.graph import Graph

page = play.page
pytestmark = play.pytestmark

RECEIVER = """<!doctype html><meta charset="utf-8"><script type="module">
import { receiveArtwork, launchSource } from './bridge.js';
window.received = [];
receiveArtwork((item) => {
  window.received.push(item.source);
  window.item = item;
});
window.launch = launchSource;
</script>"""


@pytest.fixture
def offline_tabs(page):
    errors = []

    def serve(route):
        url = route.request.url
        path = urlparse(url).path.removeprefix("/sci-vector/")
        asset = (play.SITE / path).resolve()
        if (
            url.startswith(play.ORIGIN)
            and asset.is_relative_to(play.SITE)
            and asset.is_file()
        ):
            return route.fulfill(path=asset)
        errors.append(url)
        route.abort()

    page.context.route("**/*", serve)
    page.context.on(
        "page", lambda p: p.on("pageerror", lambda e: errors.append(str(e)))
    )
    yield page
    assert errors == []


@pytest.fixture
def workspace(offline_tabs):
    def stub(route):
        route.fulfill(body=RECEIVER, content_type="text/html")

    url = play.ORIGIN + "import.html"
    offline_tabs.context.route(url, stub)
    offline_tabs.route(url, stub)
    offline_tabs.goto(url)
    offline_tabs.wait_for_function("window.launch !== undefined")
    return offline_tabs


def launch(editor, address, insert=True):
    from playwright.sync_api import expect

    with editor.expect_popup() as opened:
        editor.evaluate("([url, insert]) => { launch(url, insert) }", [address, insert])
    source = opened.value
    expect(source.locator("#studio")).to_have_text(
        "Insert into Figure" if insert else "Open in Studio"
    )
    expect(source.locator("#studio")).to_be_enabled(timeout=20000)
    return source


def independent_tab(page, address):
    with page.context.expect_page() as opened:
        page.evaluate(
            "url => window.open(url, '_blank', 'noopener')", play.ORIGIN + address
        )
    return opened.value


def send(source, editor, insert=True):
    previous = editor.evaluate("received.length")
    source.locator("#studio").click()
    editor.wait_for_function("n => received.length > n", arg=previous)
    assert editor.evaluate("item.insert") is insert
    assert re.fullmatch(
        r"[A-Za-z][A-Za-z0-9 ._-]{0,63}", editor.evaluate("item.source")
    )
    return editor.evaluate("""() => {
      const {title, layers} = item.graph;
      const marks = layers.flatMap(l => l.marks);
      return {title, ids: layers.map(l => l.id), text: marks.filter(m => m.text).map(m => m.text),
              paths: marks.filter(m => !m.text).length, commands: marks.reduce((n,m) => n+(m.ops?.length||0),0)};
    }""")


def test_standalone_opens_new_editor_and_other_editors_stay_untouched(workspace):
    from playwright.sync_api import expect

    tab = independent_tab(workspace, "chemistry.html")
    tab.locator("#samples [data-cid='5950']").click()
    tab.locator("#cip").check()
    tab.locator("#clear").check()
    with tab.expect_popup() as opened:
        tab.get_by_role("button", name="Open in Studio").click()
    editor = opened.value
    editor.wait_for_function("window.item !== undefined")
    assert editor.url == play.ORIGIN + "import.html"
    assert editor.evaluate("item.insert") is False
    graph = Graph.model_validate(editor.evaluate("item.graph"))
    assert "PubChem CID 5950" in graph.title
    assert "paper" not in {layer.id for layer in graph.layers}
    assert any(m.text == "S" for layer in graph.layers for m in layer.marks)
    expect(tab.locator("#status")).to_have_text("Opened in Studio.")
    assert workspace.evaluate("received") == []


def test_source_is_bound_to_the_launching_tab_and_rejections_are_local(workspace):
    from playwright.sync_api import expect

    other = independent_tab(workspace, "import.html")
    other.wait_for_function("window.launch !== undefined")
    source = launch(workspace, "studies.html")
    source.locator("#words input").first.fill("Edited label")
    source.locator("#isolate").click()
    detail = send(source, workspace)
    assert len(detail["ids"]) == 1 and "Edited label" in detail["text"]
    assert "Wikimedia Commons revision" in detail["title"]
    source.locator("#isolate").click()
    full = send(source, workspace)
    assert len(full["ids"]) > 2 and "Edited label" in full["text"]
    assert other.evaluate("received") == []
    assert workspace.evaluate(
        """() => ['https://example.com/gallery.html', '../index.html', 'import.html'].every(url => {
            try { launch(url, true); return false } catch { return true }
        })"""
    )
    gallery = launch(other, "gallery.html?plate=leaf", insert=False)
    expect(gallery.locator("#name")).to_have_text("Inside a leaf")
    assert send(gallery, other, insert=False)["title"] == "Inside a leaf"
    assert workspace.evaluate("received.length") == 2


def test_crystal_projection_and_linked_plates(workspace):
    source = launch(workspace, "crystals.html")
    source.locator("#stage").press("ArrowLeft")
    source.locator(".look").nth(3).click()
    result = send(source, workspace)
    assert "Darkfield" in result["title"] and "site-1" in result["ids"]
    assert result["paths"] == source.locator("#after .art path").count()
    source.locator("#linkSites").click()
    source.locator('[data-setting="width"][data-value="89"]').click()
    linked = send(source, workspace)
    assert {"molecule", "packing", "source"}.issubset(linked["ids"])
    assert workspace.evaluate("item.graph.w") == 890


def test_molecule_colours_and_vesicle_visibility(workspace):
    mol = launch(workspace, "molecules.html?id=1A3N&look=cutout")
    mol.locator("#code", has_text="1A3N").wait_for()
    mol.locator("#parts button").first.click()
    mol.locator("#inks .tone").nth(1).click()
    mol.locator("#spotlight").click()
    assert "1A3N" in send(mol, workspace)["title"]
    assert workspace.evaluate(
        "item.graph.layers.flatMap(l => l.marks.map(m => m.fill ? '#' + m.fill : 'none'))"
    ) == mol.locator("#art path").evaluate_all(
        "paths => paths.map(p => p.getAttribute('fill'))"
    )
    vesicle = launch(workspace, "index.html")
    vesicle.locator("#hide").click()
    result = send(vesicle, workspace)
    assert "receptor-2" not in result["ids"] and result["commands"] > 100000
    vesicle.locator("#undo").click()
    vesicle.locator("#unfold").click()
    assert len(send(vesicle, workspace)["ids"]) == 475


def test_current_cut_preserves_all_paths_live_labels_and_marker(workspace):
    source = launch(workspace, "sections.html?cut=deep&style=etched")
    for cut, style in (
        ("deep", "etched"),
        ("middle", "original"),
        ("shallow", "focused"),
    ):
        source.locator(f"#cuts [value={cut}]").click()
        source.locator(f"#styles [value={style}]").click()
        result = send(source, workspace)
        with gzip.open(play.SITE / "section-plates" / f"{cut}.svz") as data:
            packed = json.load(data)
        paths = [
            packed["paths"][i] for i in packed["styles"][style] if isinstance(i, int)
        ]
        assert result["paths"] == len(paths)
        assert result["commands"] == sum(len(re.findall("[MLCZ]", d)) for d in paths)
        assert packed["frame"]["status"] in result["text"]
        assert "detail-heads" in result["ids"]
        assert ("cargo-marker" in result["ids"]) == (cut == "deep")


def test_moire_angle_visibility_and_ruler(workspace):
    source = launch(workspace, "moire.html")
    source.locator("#angle").fill("7.4")
    result = send(source, workspace)
    assert {"lower", "upper", "detail-lower", "detail-upper", "ruler"}.issubset(
        result["ids"]
    )
    assert "7.4°" in result["title"] and "L" in result["text"]
    assert workspace.evaluate("""() => {
      const first = id => item.graph.layers.find(l => l.id === id).marks[0].ops[0][1];
      return first('upper')[0] !== first('lower')[0];
    }""")
    source.locator("#angle").fill("0")
    assert "ruler" not in send(source, workspace)["ids"]
    source.locator("[value=lower]").click()
    ids = send(source, workspace)["ids"]
    assert "lower" in ids and "upper" not in ids and "detail-upper" not in ids


def test_real_studio_receives_a_plate_then_inserts_and_undoes(offline_tabs):
    from playwright.sync_api import expect

    offline_tabs.goto(play.ORIGIN + "moire.html?angle=9")
    with offline_tabs.expect_popup() as opened:
        offline_tabs.locator("#studio").click()
    studio = opened.value
    expect(studio.locator("#title")).to_contain_text("9°")
    initial = studio.locator("#art g").count()
    studio.locator("#show-assets").click()
    with studio.expect_popup() as selected:
        studio.locator("#sources button", has_text="Sections").click()
    section = selected.value
    section.locator("#styles [value=etched]").click()
    section.get_by_role("button", name="Insert into Figure").click()
    expect(studio.locator("#art")).to_contain_text("Cargo 06 in view", timeout=20000)
    assert studio.locator("#art g").count() == initial + 30
    studio.locator("#undo").click()
    expect(studio.locator("#art g")).to_have_count(initial)


def test_oversize_crystal_preserves_sites_and_requires_consent(workspace):
    prompts = []

    def decide(dialog):
        prompts.append(dialog.message)
        if len(prompts) == 1:
            dialog.dismiss()
        else:
            dialog.accept()

    workspace.on("dialog", decide)
    result = workspace.evaluate("""async () => {
        const { crystalArtwork } = await import('./crystal-studio.js');
        const { validateGraph } = await import('./import-graph.js');
        const box = {x: 1, y: 1, w: 2, h: 2};
        const shape = {name:'Site', box, fill:'123456', ops:[['M',[1,1]],['L',[3,3]]]};
        const light = {...shape, name:'Light 1'};
        const layers = Array.from({length:4001}, (_,i) => ({
          id:'site-'+i, role:'node', label:'Site '+i, frame:box, marks:[shape,light]
        }));
        const graph = {format:'sci-vector.graph/1', w:10, h:10, title:'Test packing', layers};
        const cancelled = !crystalArtwork(graph);
        const count = g => g.layers.flatMap(l => l.marks).length;
        const grouped = count(validateGraph(crystalArtwork(graph).graph));
        for(const l of layers) l.marks.push(...Array(7).fill(light));
        const reduced = validateGraph(crystalArtwork(graph).graph);
        return [cancelled, grouped, count(reduced), count(graph)];
    }""")
    assert result == [True, 8002, 4001, 36009]
    assert "group" in prompts[0].lower() and "shading" in prompts[-1]


@pytest.mark.parametrize("app", ["chemistry", "crystals", "molecules"])
def test_reopen_original_viewer(offline_tabs, app):
    from playwright.sync_api import expect

    source = offline_tabs
    address = app + ".html"
    if app == "chemistry":
        address += "?cid=5702198&view=ball"
    source.goto(play.ORIGIN + address)
    if app == "chemistry":
        source.check("#plate")
        source.select_option("#plateWidth", "89")
    elif app == "crystals":
        source.locator("#hydrogen").check()
        source.locator("#stage").press("ArrowRight")
    else:
        source.locator("#shelf [data-id='1IGT']").click()
        expect(source.locator("#code")).to_have_text("1IGT")
    with source.expect_popup() as opened:
        source.click("#studio")
    studio = opened.value
    expect(studio.locator("#revise-source")).to_have_text("Edit in " + app.title(), timeout=20000)
    studio.click("#projects")
    studio.get_by_text("Enable local saving", exact=True).click()
    expect(studio.locator("#project-state")).to_have_text("Saved locally")
    studio.reload()
    studio.click("#projects")
    studio.get_by_text("Recover last save", exact=True).click()
    with studio.expect_popup() as revision:
        studio.click("#revise-source")
    viewer = revision.value
    expect(viewer.locator("#studio")).to_have_text("Update in Studio")
    if app == "chemistry":
        expect(viewer.locator("#plate")).to_be_checked()
        expect(viewer.locator("#plateWidth")).to_have_value("89")
        viewer.uncheck("#plate")
        viewer.check("#shell")
    elif app == "crystals":
        expect(viewer.locator("#hydrogen")).to_be_checked()
        viewer.locator("#hydrogen").uncheck()
    else:
        expect(viewer.locator("#code")).to_have_text("1IGT")
        viewer.locator("#shelf [data-id='1AOI']").click()
        expect(viewer.locator("#code")).to_have_text("1AOI")
    previous = studio.locator("#art path").count()
    viewer.click("#studio")
    expect(studio.locator("#undo")).to_be_enabled(timeout=20000)
    assert studio.locator("#art path").count() != previous
    studio.click("#undo")
    assert studio.locator("#art path").count() == previous
    # The other tab still has a revision token from before Update and Undo.
    viewer.click("#studio")
    expect(studio.locator("#undo")).to_be_disabled()
    expect(studio.locator("#redo")).to_be_enabled()


def test_confirm_before_overwriting_manual_changes(offline_tabs):
    from playwright.sync_api import expect

    source = offline_tabs
    source.goto(play.ORIGIN + "chemistry.html?ccd=QPT&view=ball")
    with source.expect_popup() as opened:
        source.click("#studio")
    studio = opened.value
    expect(studio.locator("#revise-source")).to_have_text("Edit in Chemistry")
    studio.locator("#art").press("ArrowRight")
    expect(studio.locator("#research")).to_contain_text("Hand edits detected")
    with studio.expect_popup() as revision:
        studio.click("#revise-source")
    viewer = revision.value
    viewer.check("#shell")
    count = studio.locator("#art path").count()
    studio.once("dialog", lambda confirm: confirm.dismiss())
    viewer.click("#studio")
    expect(viewer.locator("#status")).to_contain_text("Update cancelled")
    assert studio.locator("#art path").count() == count
    studio.once("dialog", lambda confirm: confirm.accept())
    viewer.click("#studio")
    expect(viewer.locator("#status")).to_contain_text("Updated in Studio")
    assert studio.locator("#art path").count() < count
