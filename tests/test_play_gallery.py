"""A published drawing can be remixed, saved, reopened and edited offline."""

import gzip
import json

import pytest
import test_play as demo
from harness.graph import Graph
from test_play_import import download, open_graph, study

page = demo.page
browser = demo.pytestmark
SITE = demo.SITE


def test_gallery_files_and_sources():
    shelf = json.loads((SITE / "molecules/shelf.json").read_text())
    for item in shelf["shelf"]:
        for look, _ in shelf["looks"]:
            assert (SITE / "molecules" / f"{item['id'].lower()}-{look}.svz").is_file()
    for name in ("paired", "membrane", "leaf"):
        with gzip.open(SITE / f"plates/{name}.svz") as archive:
            record = json.load(archive)
        assert (SITE / f"plates/{name}.png").stat().st_size
        figure = Graph.model_validate(record["graph"])
        assert len(figure.layers) > 5
        assert any(m.text for l in figure.layers for m in l.marks)
        if name == "paired":
            assert record["record"]["pdb"] == "1AOI"
            assert record["record"]["doi"]
        else:
            assert "schematic" in record["record"]["note"].lower()


@browser
def test_remix_a_plate_and_reopen_the_edit(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "gallery.html")
    expect(page.locator("#remix")).to_have_attribute(
        "href", "import.html?plate=1AOI&look=layered"
    )
    expect(page.locator("#index button")).to_have_count(11)
    page.select_option("#looks", "cutout")
    expect(page.locator("#remix")).to_have_attribute(
        "href", "import.html?plate=1AOI&look=cutout"
    )
    page.click('#index [data-id="paired"]')
    expect(page.locator("#name")).to_contain_text("Nucleosome in two views")
    expect(page.locator("#sources")).to_contain_text("PDB 1AOI")
    with page.expect_download() as event:
        page.click('[data-format="pptx"]')
    path = tmp_path / "plate.pptx"
    event.value.save_as(path)
    marks = page.locator("#print path,#print text").count()
    demo.check_deck(path, page.locator("#print g").count(), marks)
    for name in ("leaf", "membrane"):
        page.click(f'#index [data-id="{name}"]')
        expect(page.locator("#remix")).to_have_attribute(
            "href", "import.html?plate=" + name
        )
        expect(page.locator("#sources")).to_contain_text("schematic")
    for w in (320, 390, 816, 980, 1440):
        page.set_viewport_size({"width": w, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth") == w
    page.click("#remix")
    page.wait_for_selector("#art svg")
    page.click("#add-text")
    page.fill("#text", "Test annotation β")
    page.press("#text", "Enter")
    page.click("#page-size")
    page.select_option("#sizes", "1200,1200")
    page.click("#resize button")
    graph = Graph.model_validate_json(
        download(page, tmp_path / "page.json").read_bytes()
    )
    assert graph.w == graph.h == 1200
    assert graph.layers[-1].marks[0].text == "Test annotation β"
    open_graph(page, graph.model_dump_json().encode())
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#art")).to_contain_text("Test annotation β")


@browser
def test_insert_select_group_align_and_undo(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "import.html?new=1")
    page.click("#add")
    page.select_option("#plate-list", "1A3N")
    page.select_option("#plate-look", "cutout")
    page.click("#place")
    page.wait_for_selector("#insert", state="hidden")
    count = page.locator("#art g").count()
    assert count > 2
    expect(page.locator("#picked")).to_have_text(f"{count - 1} selected")
    page.press("#art", "Shift+ArrowRight")
    page.select_option("#arrange", "merge")
    expect(page.locator("#art g")).to_have_count(2)
    page.click("#undo")
    expect(page.locator("#art g")).to_have_count(count)
    page.click("#redo")
    page.select_option("#arrange", "duplicate")
    expect(page.locator("#art g")).to_have_count(3)
    page.click("#multi")
    page.select_option("#subject", index=1)
    expect(page.locator("#picked")).to_have_text("2 selected")
    page.select_option("#arrange", "left")
    graph = Graph.model_validate_json(
        download(page, tmp_path / "group.json").read_bytes()
    )
    assert graph.layers[1].frame.x == pytest.approx(graph.layers[2].frame.x)
    assert graph.layers[1].id != graph.layers[2].id
    page.select_option("#arrange", "remove")
    expect(page.locator("#art g")).to_have_count(1)
    page.click("#undo")
    expect(page.locator("#art g")).to_have_count(3)


@browser
def test_connected_editor_requires_review_and_keeps_undo(page):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "connected.html?new=1")
    page.click("#ai-edit")
    page.check('input[name="provider"][value="codex"]')
    page.select_option("#transfer", "copy")
    page.fill("#instruction", "Rename the title")
    page.fill("#pasted", '{"edits":[{"id":"title","labels":["New legend"]}]}')
    page.click("#propose")
    expect(page.locator("#ai-figure")).to_contain_text("New legend")
    expect(page.locator("#text")).to_have_value("Figure title")
    page.click("#accept")
    expect(page.locator("#text")).to_have_value("New legend")
    page.click("#undo")
    expect(page.locator("#text")).to_have_value("Figure title")


@browser
def test_duplicate_remaps_arrow_endpoints_and_rejects_partial_delete(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "import.html?new=1")
    page.click("#add")
    data = study()
    data["layers"][0]["source"] = data["layers"][1]["id"]
    page.locator("#second").set_input_files(
        {
            "name": "graph.json",
            "mimeType": "application/json",
            "buffer": json.dumps(data).encode(),
        }
    )
    page.wait_for_selector("#insert", state="hidden")
    result = json.loads(download(page, tmp_path / "pasted.json").read_bytes())
    assert result["layers"][1]["source"] == result["layers"][2]["id"]
    page.select_option("#subject", index=2)
    page.select_option("#arrange", "remove")
    expect(page.locator("#status")).to_contain_text("references")
    expect(page.locator("#art g")).to_have_count(len(result["layers"]))


@browser
def test_gallery_does_not_load_addresses_from_links(page):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "import.html?plate=../private.json")
    expect(page.locator("#notice")).to_contain_text("Unknown drawing")
    expect(page.locator("#export")).to_be_disabled()


@browser
def test_molecule_link_and_handoff_include_only_deliberate_edits(page):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "molecules.html?id=1A3N&look=cutout")
    expect(page.locator("#code")).to_have_text("1A3N")
    page.locator("#parts button").first.click()
    page.locator("#inks .tone").nth(1).click()
    page.click("#spotlight")
    before = page.locator("#art svg").inner_html()
    assert "ink." in page.url and "focus=1" in page.url
    page.reload()
    expect(page.locator("#code")).to_have_text("1A3N")
    expect(page.locator("#spotlight")).to_have_attribute("aria-pressed", "true")
    assert page.locator("#art svg").inner_html() == before
    page.click("#export")

    def serve(route):
        from urllib.parse import urlparse

        path = urlparse(route.request.url).path.removeprefix("/sci-vector/")
        asset = (SITE / path).resolve()
        if not asset.is_relative_to(SITE) or not asset.is_file():
            return route.abort()
        route.fulfill(path=asset)

    page.context.route(demo.ORIGIN + "**", serve)
    with page.context.expect_page() as opened:
        page.click("#compose-figure")
    editor = opened.value
    expect(editor.locator("#art svg")).to_be_visible()
    assert editor.url == demo.ORIGIN + "import.html"
    fills = "paths => paths.map(p => p.getAttribute('fill'))"
    assert editor.locator("#art path").evaluate_all(fills) == page.locator(
        "#art path"
    ).evaluate_all(fills)
    editor.close()


@browser
def test_marquee_moves_only_enclosed_layers_and_can_be_undone(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "import.html?new=1")
    page.click("#add-text")
    x, y, scale = page.locator("#art svg").evaluate(
        "s=>{const m=s.getScreenCTM();return [m.e,m.f,m.a]}"
    )
    page.mouse.move(x + 45 * scale, y + 10 * scale)
    page.mouse.down()
    page.mouse.move(x + 1550 * scale, y + 550 * scale, steps=3)
    page.mouse.up()
    expect(page.locator("#picked")).to_have_text("2 selected")
    page.press("#art", "ArrowDown")
    moved = Graph.model_validate_json(
        download(page, tmp_path / "moved.json").read_bytes()
    )
    page.click("#undo")
    old = Graph.model_validate_json(download(page, tmp_path / "old.json").read_bytes())
    for a, b in zip(moved.layers, old.layers, strict=True):
        assert a.frame.y == pytest.approx(b.frame.y + 1)


@browser
def test_connection_probe_excludes_all_drawing_data(page):
    from playwright.sync_api import expect

    requests = []

    def provider(route):
        requests.append(route.request.post_data_json)
        route.fulfill(json={"choices": [{"message": {"content": "OK"}}]})

    page.route(demo.ENDPOINT + "/**", provider)
    page.goto(demo.ORIGIN + "connected.html?plate=membrane")
    page.click("#ai-edit")
    page.fill("#api-base", demo.ENDPOINT)
    page.fill("#api-model", "test-model")
    page.fill("#api-key", "dummy-key")
    page.fill("#instruction", "PRIVATE change this label")
    page.check("#include-image")
    assert not requests
    page.click("#test-model")
    expect(page.locator("#ai-status")).to_contain_text("returned text")
    assert requests == [
        {
            "model": "test-model",
            "messages": [
                {"role": "system", "content": "Reply only with OK."},
                {"role": "user", "content": '{"instruction":"Connection test"}'},
            ],
        }
    ]
    page.click("#model-close")
    expect(page.locator("#api-key")).to_have_value("")
    expect(page.locator("#undo")).to_be_disabled()
