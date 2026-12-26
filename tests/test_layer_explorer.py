"""Standalone graph viewer. Set SCI_VECTOR_BROWSER=chrome for the offline UI test."""

import os
from xml.etree import ElementTree as ET

import pytest
from figure_tools.layer_explorer import Graph, build, render


def graph():
    from harness.scene import Box, Scene

    s = Scene(600, 400, "A & B </title><script>throw 1</script>")
    s.layer("ground", "ground", "Paper").rect(Box(0, 0, 600, 400), "FEFEFE")
    s.layer("name", "node", 'Alpha "A" <unsafe>').rect(Box(30, 30, 250, 280), "E39051")
    s.layer("query", "node", "Beta • 贝塔").rect(Box(355, 55, 185, 255), "007762")
    return Graph.model_validate(s)


def test_standalone_escapes_authored_content():
    page = render(graph(), language="zh")
    assert '<html lang="zh-CN">' in page
    assert page.count("<script>") == 1
    header, content = page.split("</header>")
    assert header.count("<svg ") == 1 and header.count("<path ") == 4
    assert content.count("<svg ") == 1
    assert "A &amp; B &lt;/title&gt;" in page
    assert "Alpha &quot;A&quot; &lt;unsafe&gt;" in page
    assert "Beta • 贝塔" in page
    assert 'src="' not in page
    assert "default-src 'none'" in page


def test_graph_validation_and_no_overwrite(tmp_path):
    src = tmp_path / "graph.json"
    dest = tmp_path / "nested" / "view.html"
    src.write_text(graph().model_dump_json(), encoding="utf8")
    assert build(tmp_path, dest) == dest
    original = dest.read_bytes()
    with pytest.raises(FileExistsError):
        build(src, dest, language="zh")
    assert dest.read_bytes() == original
    with pytest.raises(ValueError, match="html"):
        build(src, tmp_path / "out.json")
    with pytest.raises(ValueError, match="en or zh"):
        render(graph(), language="x")
    src.write_text('{"format":"unsupported"}', encoding="utf8")
    with pytest.raises(ValueError):
        build(src, tmp_path / "malformed.html")
    assert not (tmp_path / "malformed.html").exists()


def test_empty_layers():
    with pytest.raises(ValueError, match="one layer"):
        render(Graph(title="Blank", w=100, h=100, layers=[]))


@pytest.mark.skipif(
    not os.getenv("SCI_VECTOR_BROWSER"), reason="Set SCI_VECTOR_BROWSER=chrome"
)
def test_offline_browser(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    dest = tmp_path / "lesson.html"
    dest.write_text(render(graph()), encoding="utf8")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ["SCI_VECTOR_BROWSER"])
        page = browser.new_page(viewport={"width": 1250, "height": 850}, offline=True)
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: requests.append(req.url))
        page.set_default_timeout(6000)
        page.goto(dest.as_uri())

        def ui(key):
            return page.locator(f'[data-c="{key}"]')

        expect(page.locator("button.row")).to_have_count(3)
        page.locator(".art g#name path").click()
        expect(ui("selected")).to_have_text('Alpha "A" <unsafe>')
        ui("isolate").click()
        expect(page.locator(".art g#query")).to_be_hidden()
        ui("focus").click()
        assert page.locator(".art svg").get_attribute("viewBox") != "0 0 600 400"
        ui("query").fill("贝塔")
        expect(page.locator(".row:visible")).to_have_count(1)
        ui("query").press("Enter")
        expect(ui("selected")).to_have_text("Beta • 贝塔")
        expect(page.locator(".art g#query")).to_be_visible()
        with page.expect_download() as single:
            ui("save").click()
        cropped = ET.parse(single.value.path()).getroot()
        assert [g.get("id") for g in cropped.findall("{*}g")] == ["query"]
        page.keyboard.press("Escape")
        expect(page.locator(".art g:visible")).to_have_count(3)
        ui("query").fill("no match")
        expect(ui("empty")).to_be_visible()
        ui("reset").click()
        with page.expect_download() as entire:
            ui("save").click()
        assert len(ET.parse(entire.value.path()).getroot().findall("{*}g")) == 3
        ui("quiz").click()
        expect(ui("options").locator("button")).to_have_count(2)
        expect(ui("list")).to_be_hidden()
        ui("options").locator("button").first.click()
        expect(page.locator(".correct")).to_have_count(1)
        ui("next").click()
        expect(ui("next")).to_be_disabled()
        page.keyboard.press("Escape")
        ui("lang").click()
        expect(ui("listTitle")).to_have_text("图层索引")
        page.set_viewport_size({"width": 390, "height": 825})
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert not errors
        assert not [r for r in requests if not r.startswith(("file:", "blob:"))]
        browser.close()
