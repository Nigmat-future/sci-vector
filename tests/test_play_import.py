"""Open Studio files in Chrome with networking disabled after the static page loads."""

import gzip
import json
from copy import deepcopy
from xml.etree import ElementTree as ET

import test_play as demo
from harness.graph import Graph
from PIL import Image

page = demo.page
pytestmark = demo.pytestmark


def study():
    with gzip.open(demo.SITE / "studies/binary.svz") as file:
        return json.load(file)["graph"]


def open_graph(tab, data):
    payload = data if isinstance(data, bytes) else json.dumps(data).encode()
    tab.locator("#file").set_input_files(
        {"name": "graph.json", "mimeType": "application/json", "buffer": payload}
    )


def download(tab, path):
    tab.locator("#export").click()
    with tab.expect_download() as event:
        tab.locator(f"[data-format={path.suffix[1:]}]").click()
    event.value.save_as(path)
    return path


def test_studio_round_trip_and_offline_exports(page, tmp_path):
    from playwright.sync_api import expect

    data = study()
    data["title"] = "Private <script> & β"
    data["poster"] = True
    node = data["layers"][1]
    node.update(id="export", owner="author", plane=3)
    node["marks"][1].update(owner="export", family="cjk", bold=True)
    data["layers"][10].update(source="export", target="obj_002")
    original = Graph.model_validate(data)
    # Chrome asks for the tab icon after the load event. Wait for it here so the
    # request log below starts once the page has everything it needs.
    with page.expect_request(demo.ORIGIN + "icon.svg"):
        page.goto(demo.ORIGIN + "import.html#codex")
    page.evaluate("document.fonts.ready")
    assert not page.locator("#ai-edit, #assistant").count()
    assert not page.evaluate(
        "performance.getEntriesByType('resource').some(r => /assistant|model|link\\.js/.test(r.name))"
    )
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    page.context.set_offline(True)
    open_graph(page, original.model_dump_json().encode())
    expect(page.locator("#text")).to_have_value("8")
    expect(page.locator("#title")).to_have_text(data["title"])
    assert page.locator("#export").count() == 1
    assert not page.locator("#art script").count()
    result = download(page, tmp_path / "original.json")
    assert Graph.model_validate_json(result.read_bytes()) == original

    page.locator("#text").fill("β & 细胞")
    page.locator("#text").press("Enter")
    page.locator('[aria-label="Teal"]').click()
    page.locator("#art").press("Shift+ArrowRight")
    page.locator("#next").click()
    page.keyboard.press("Control+z")
    expect(page.locator("#position")).to_have_text("Δx 0 · Δy 0")
    expect(page.locator("#text")).to_have_value("β & 细胞")
    page.keyboard.press("Control+Shift+z")
    expect(page.locator("#position")).to_have_text("Δx 10 · Δy 0")
    page.locator("#reset").click()
    expect(page.locator("#text")).to_have_value("8")
    page.locator("#undo").click()
    result = download(page, tmp_path / "edited.json")
    edited = Graph.model_validate_json(result.read_bytes())
    assert edited.poster and edited.title == original.title
    assert (
        edited.layers[:1] + edited.layers[2:]
        == original.layers[:1] + original.layers[2:]
    )
    ring, text = edited.layers[1].marks
    old_ring, old_text = original.layers[1].marks
    assert ring.fill == "1A878B" and ring.stroke == old_ring.stroke
    assert text.text == edited.layers[1].label == "β & 细胞"
    assert text.fill == old_text.fill and text.owner == "export" and text.bold
    assert text.family == "cjk" and edited.layers[1].plane == 3
    assert ring.box.x == old_ring.box.x + 10
    assert edited.layers[1].frame.x == original.layers[1].frame.x + 10
    for before, after in zip(old_ring.ops, ring.ops, strict=True):
        op, *points = before
        assert after == (op, *((x + 10, y) for x, y in points))

    svg = ET.parse(download(page, tmp_path / "edited.svg"))
    assert svg.find(".//{*}text").text == text.text
    assert svg.find(".//{*}script") is None and svg.find(".//{*}rect") is None
    assert len(svg.findall(".//{*}g")) == len(edited.layers)
    with Image.open(download(page, tmp_path / "edited.png")) as image:
        assert image.size == (2 * original.w, 2 * original.h)
        assert image.convert("RGB").getextrema()[0] == (0, 255)
    xml = demo.check_deck(
        download(page, tmp_path / "edited.pptx"),
        len(edited.layers),
        sum(len(o.marks) for o in edited.layers),
    )
    assert text.text in [t.text for t in xml.findall(".//{*}t")]
    assert requests == []
    assert page.evaluate("sessionStorage.length + localStorage.length") == 0
    page.locator("#file").set_input_files(result)
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#text")).to_have_value(text.text)


def test_drag_and_edit_an_individual_mark(page, tmp_path):
    from playwright.sync_api import expect

    data = study()
    node = data["layers"][2]
    extra = deepcopy(node["marks"][1])
    extra["box"]["y"] += 50
    extra["text"] = "B"
    node["marks"].append(extra)
    page.goto(demo.ORIGIN + "import.html")
    open_graph(page, data)
    item = page.locator("#art g").nth(2).locator("text").first
    item.wait_for()
    x, y, k = item.evaluate("""e => {
        const r = e.getBoundingClientRect();
        return [r.x + r.width / 2, r.y + r.height / 2, e.getScreenCTM().a];
    }""")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - k * 20, y + k * 12, steps=3)
    page.mouse.up()
    expect(page.locator("#position")).to_have_text("Δx -20 · Δy 12")
    page.locator("#undo").click()
    page.locator("#detail text").last.click()
    expect(page.locator("#text")).to_have_value("B")
    page.locator("#text").fill("C")
    page.locator("#text").press("Enter")
    page.locator('[aria-label="Purple"]').click()
    page.locator("#name").fill("Two labels")
    page.locator("#name").press("Enter")
    expect(page.locator("#redo")).to_be_disabled()
    graph = Graph.model_validate_json(
        download(page, tmp_path / "mixed.json").read_bytes()
    )
    assert graph.layers[2].label == "Two labels"
    assert graph.layers[2].marks[:2] == Graph.model_validate(data).layers[2].marks[:2]
    assert graph.layers[2].marks[2].text == "C"
    assert graph.layers[2].marks[2].fill == "8045B5"


def test_bad_file_cannot_replace_the_open_drawing_or_run_markup(page, tmp_path):
    from playwright.sync_api import expect

    data = study()
    page.goto(demo.ORIGIN + "import.html")
    oversized = tmp_path / "oversized.json"
    with oversized.open("wb") as file:
        file.truncate(32 * 1024 * 1024 + 1)
    page.locator("#file").set_input_files(oversized)
    expect(page.locator("#notice.error")).to_contain_text("32 MiB")
    open_graph(page, b"{not JSON")
    expect(page.locator("#notice.error")).to_contain_text("UTF-8 JSON")
    expect(page.locator("#export")).to_be_disabled()
    open_graph(page, data)
    page.locator("#art svg").wait_for()
    page.locator("#art").press("ArrowRight")
    bad = [
        {"format": "sci-vector.graph/2"},
        {"layers": []},
        {"w": 32768, "h": 32768},
        {"layers": [data["layers"][1]] * 2},
        {"__proto__": {"onload": "alert(1)"}},
    ]
    for field, value in [
        ("fill", "url(https://example.invalid/paint)"),
        ("ops", [["M", [1, 2]], ["C", [1, 2]]]),
        ("ops", [["M", ["0", 2]]]),
        ("opacity", 2),
        ("box", {"x": -1, "y": 0, "w": -1, "h": 2}),
        ("name", "name\x00"),
        ("text", "path and text"),
        ("href", "https://example.invalid/"),
    ]:
        layer = deepcopy(data["layers"][1])
        layer["marks"][0][field] = value
        bad.append({"layers": [layer]})
    for invalid in bad:
        open_graph(page, {**data, **invalid})
        expect(page.locator("#status.error")).to_be_visible()
        expect(page.locator("#undo")).to_be_enabled()
    result = Graph.model_validate_json(
        download(page, tmp_path / "kept.json").read_bytes()
    )
    assert result.layers[1].frame.x == data["layers"][1]["frame"]["x"] + 1


def test_sparse_stroke_and_large_canvas_guard(page, tmp_path):
    from playwright.sync_api import expect

    frame = {"x": 1, "y": 1, "w": 48, "h": 48}
    line = {
        "name": "Line",
        "box": frame,
        "fill": None,
        "stroke": "000000",
        "ops": [["M", [1, 1]], ["L", [49, 49]]],
    }
    data = {
        "format": "sci-vector.graph/1",
        "title": "Large page",
        "w": 4500,
        "h": 3200,
        "layers": [
            {
                "id": "constructor",
                "label": "",
                "frame": frame,
                "role": "edge",
                "marks": [line],
            }
        ],
    }
    page.goto(demo.ORIGIN + "import.html")
    open_graph(page, data)
    expect(page.locator("#channel")).to_have_value("stroke")
    expect(page.locator("#art path")).to_have_attribute("stroke-width", "1")
    page.locator("#art").press("Shift+ArrowLeft")
    expect(page.locator("#undo")).to_be_disabled()
    page.locator('[aria-label="Blue"]').click()
    page.locator("#export").click()
    page.locator("[data-format=png]").click()
    expect(page.locator("#saving")).to_contain_text("too large")
    page.keyboard.press("Escape")
    line["stroke"] = "2459B6"
    saved = download(page, tmp_path / "large.json")
    assert json.loads(saved.read_bytes()) == data


def test_vesicle_export_reopens_and_navigation_fits(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN)
    expect(page.locator("#desk")).to_have_attribute("aria-busy", "false")
    expect(page.locator("#ai-edit")).to_be_enabled()
    file = demo.download(page, tmp_path / "vesicle.json")
    page.evaluate("document.fonts.ready")
    for width in (1440, 961, 820, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 790})
        expect(page.locator('header [href="molecules.html"]')).to_be_visible()
        expect(page.locator('header [href="import.html"]')).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth") == width
    page.locator('header [href="import.html"]').click()
    expect(page.locator("#file")).to_be_enabled()
    page.locator("#file").set_input_files(file)
    expect(page.locator("#art path")).to_have_count(2498)
    for width in (320, 390, 768, 820, 1440):
        page.set_viewport_size({"width": width, "height": 790})
        assert page.evaluate("document.documentElement.scrollWidth") == width
    copy = download(page, tmp_path / "copy.json")
    assert json.loads(copy.read_bytes()) == json.loads(file.read_bytes())
    page.locator(".identity").click()
    expect(page.locator("#ai-edit")).to_be_enabled()
    page.locator("#ai-edit").click()
    expect(page.locator("#assistant")).to_be_visible()
    expect(page.locator("#api-key")).to_have_value("")
