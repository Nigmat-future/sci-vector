"""Exercise browser project storage in the same offline fixture as the editor."""

import json

import test_play as demo

page = demo.page
pytestmark = demo.pytestmark
URL = demo.ORIGIN + "project-test"
HTML = """<!doctype html>
<meta http-equiv="Content-Security-Policy" content="default-src 'none';
    style-src 'self'; font-src 'self'; script-src 'self'; frame-src 'self';
    img-src blob:; connect-src 'none'">
<link rel="stylesheet" href="play.css">
<link rel="stylesheet" href="projects.css">
<button id="projects">Projects</button>
<span id="project-state" role="status"></span>
"""
INIT = """async () => {
  const { createProjects } = await import('./projects.js');
  const { titleLayer } = await import('./arrange.js');
  window.drawing = null;
  window.errors = [];
  window.projectsAPI = createProjects({
    snapshot: () => drawing,
    restore: async (data) => {
      if (data.meta.reject) return false;
      window.drawing = data;
      return true;
    },
    notice: (text, error) => { if (error) errors.push(text); }
  });
  window.begin = async () => {
    window.drawing = {
      graph: {format: 'sci-vector.graph/1', w: 600, h: 360, title: 'Private β',
        layers: [titleLayer(600, 360, 'One'), {...titleLayer(600, 360, 'Hidden'), id: 'other'}]},
      meta: {hidden: ['other'], locked: ['title'], groups: {title: ['A']},
        sources: {title: 'Local <img src=x>', other: 'Another source'}, widthMM: 89}
    };
    return projectsAPI.start();
  };
  window.edit = (text) => {
    drawing.graph.layers[0].marks[0].text = text;
    projectsAPI.changed();
  };
}"""


def setup(tab):
    tab.route(URL, lambda r: r.fulfill(content_type="text/html", body=HTML))
    tab.goto(URL)
    tab.evaluate(INIT)


def click(tab, name):
    tab.get_by_role("button", name=name, exact=True).click()


def enable(tab):
    from playwright.sync_api import expect

    tab.evaluate("begin()")
    click(tab, "Projects")
    click(tab, "Enable local saving")
    expect(tab.locator("#project-state")).to_have_text("Saved locally")
    click(tab, "Close projects")


def test_consent_offline_history_recovery_and_clear(page):
    from playwright.sync_api import expect

    setup(page)
    assert not page.evaluate("begin()")
    assert not page.evaluate("projectsAPI.saved()")
    page.keyboard.press("Control+s")
    expect(page.locator("#project-library")).to_be_visible()
    assert page.evaluate("indexedDB.databases()") == []
    assert page.evaluate("sessionStorage.length + localStorage.length") == 0
    click(page, "Enable local saving")
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    expect(page.locator(".project-entry canvas")).to_be_visible()
    expect(page.locator(".project-entry")).to_contain_text("Local <img src=x>")
    assert not page.locator("#project-library img").count()
    page.keyboard.press("Escape")
    page.context.set_offline(True)
    page.evaluate("edit('Two')")
    assert not page.evaluate("projectsAPI.saved()")
    page.keyboard.press("Control+s")
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.evaluate("edit('Three')")
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.context.set_offline(False)
    page.reload()
    page.evaluate(INIT)
    expect(page.locator("#project-state")).to_have_text("Recovery available")
    assert page.evaluate("drawing") is None
    click(page, "Projects")
    click(page, "Recover last save")
    expect(page.locator("#project-library")).to_be_hidden()
    assert page.evaluate("drawing.graph.layers[0].marks[0].text") == "Three"
    assert page.evaluate("projectsAPI.saved()")
    click(page, "Projects")
    click(page, "History (3)")
    expect(page.locator(".project-summary")).to_contain_text("1 changed")
    page.get_by_label("First version").select_option("2")
    page.locator("summary").first.click()
    expect(page.locator("details").first).to_contain_text("Another source")
    for width in (320, 390, 768, 1440):
        page.set_viewport_size({"width": width, "height": 720})
        assert page.locator("#project-library").evaluate(
            "(d) => d.scrollWidth <= d.clientWidth"
        )
    click(page, "Restore as copy")
    expect(page.locator("#project-library")).to_be_hidden()
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    assert page.evaluate("drawing.graph.layers[0].marks[0].text") == "One"
    click(page, "Projects")
    expect(page.locator(".project-entry")).to_have_count(2)
    click(page, "History (3)")
    page.once("dialog", lambda d: d.accept())
    click(page, "Delete older versions")
    expect(page.get_by_role("button", name="History (1)")).to_have_count(2)
    click(page, "Turn off local saving")
    expect(page.locator("#project-state")).to_have_text("Autosave off")
    click(page, "Close projects")
    page.evaluate("edit('Unsaved')")
    assert not page.evaluate("projectsAPI.flush()")
    click(page, "Projects")
    page.once("dialog", lambda d: d.dismiss())
    click(page, "Delete all local projects")
    expect(page.locator(".project-entry")).to_have_count(2)
    page.once("dialog", lambda d: d.accept())
    click(page, "Delete all local projects")
    expect(page.locator(".project-entry")).to_have_count(0)
    assert not page.evaluate("projectsAPI.saved()")
    assert not page.evaluate("errors")


def test_private_file_and_storage_denied(page, tmp_path):
    from playwright.sync_api import expect

    page.add_init_script("""for (const field of ['localStorage','sessionStorage','indexedDB'])
      Object.defineProperty(window, field, {get() {throw new Error('denied')}})""")
    setup(page)
    assert not page.evaluate("begin()")
    page.context.set_offline(True)
    expect(page.locator("#project-state")).to_have_text("Storage unavailable")
    click(page, "Projects")
    with page.expect_download() as event:
        click(page, "Download private project")
    path = tmp_path / "figure.project.json"
    event.value.save_as(path)
    data = json.loads(path.read_bytes())
    original = page.evaluate("drawing")
    assert data == {"format": "sci-vector.play-project/1", **original}
    page.evaluate("drawing.graph.title = 'Keep this'")
    upload = page.locator("#project-library input")
    cases = [
        {**data, "format": "sci-vector.play-project/2"},
        {**data, "graph": {**data["graph"], "layers": []}},
        {**data, "meta": {"reject": True}},
        {**data, "__proto__": {}},
    ]
    for count, invalid in enumerate(cases, 1):
        upload.set_input_files(
            {
                "name": "bad.json",
                "mimeType": "application/json",
                "buffer": json.dumps(invalid).encode(),
            }
        )
        page.wait_for_function("(n) => errors.length === n", arg=count)
        assert page.evaluate("drawing.graph.title") == "Keep this"
    upload.set_input_files(path)
    expect(page.locator("#project-library")).to_be_hidden()
    assert page.evaluate("drawing") == original
    assert not page.evaluate("projectsAPI.saved()")


def other_document(page):
    # Another document on the same origin shares the IndexedDB transactions.
    page.evaluate(
        """url => {
      const frame = document.createElement('iframe');
      frame.src = url;
      document.body.append(frame);
    }""",
        URL,
    )
    page.frame_locator("iframe").locator("#projects").wait_for()
    other = page.frames[1]
    other.evaluate(INIT)
    return other


def test_other_tab_cannot_opt_in_an_already_open_drawing(page):
    from playwright.sync_api import expect

    setup(page)
    other = other_document(page)
    assert not other.evaluate("begin()")
    enable(page)
    click(other, "Projects")
    expect(other.locator(".project-entry")).to_have_count(1)
    expect(other.locator("#project-state")).to_have_text("Autosave off")
    click(other, "Close projects")
    assert not other.evaluate("edit('Private'); projectsAPI.flush()")
    click(page, "Projects")
    expect(page.locator(".project-entry")).to_have_count(1)


def test_concurrent_edit_does_not_replace_a_newer_version(page):
    from playwright.sync_api import expect

    setup(page)
    enable(page)
    other = other_document(page)
    click(other, "Projects")
    click(other, "Recover last save")
    expect(other.locator("#project-library")).to_be_hidden()
    assert other.evaluate("projectsAPI.saved()")
    assert page.evaluate("edit('First tab'); projectsAPI.flush()")
    assert not other.evaluate("edit('Other tab'); projectsAPI.flush()")
    assert not other.evaluate("projectsAPI.saved()")
    assert "another tab" in other.evaluate("errors.at(-1)")
    click(other, "Projects")
    click(other, "Save a copy")
    expect(other.locator(".project-entry")).to_have_count(2)
    assert other.evaluate("projectsAPI.saved()")
    click(page, "Projects")
    expect(page.locator(".project-entry")).to_have_count(2)
    click(page, "History (2)")
    click(page, "Open project")
    expect(page.locator("#project-library")).to_be_hidden()
    assert page.evaluate("drawing.graph.layers[0].marks[0].text") == "First tab"


def test_history_bound_and_atomic_write_failure(page):
    from playwright.sync_api import expect

    setup(page)
    enable(page)
    page.evaluate("""async () => {
      for (let i = 1; i <= 14; ++i) {
        edit(String(i));
        await projectsAPI.flush();
      }
    }""")
    click(page, "Projects")
    expect(page.get_by_role("button", name="History (12)")).to_be_visible()
    click(page, "Close projects")
    page.evaluate("""() => {
      const put = IDBObjectStore.prototype.put;
      IDBObjectStore.prototype.put = function (data, key) {
        if (key === 'index') throw new DOMException('Full', 'QuotaExceededError');
        return put.call(this, data, key);
      };
      edit('Could not write');
    }""")
    assert not page.evaluate("projectsAPI.flush()")
    assert not page.evaluate("projectsAPI.saved()")
    assert "storage is full" in page.evaluate("errors.at(-1)")
    page.reload()
    page.evaluate(INIT)
    click(page, "Projects")
    click(page, "Recover last save")
    expect(page.locator("#project-library")).to_be_hidden()
    assert page.evaluate("drawing.graph.layers[0].marks[0].text") == "14"


def test_deleted_project_stays_deleted_even_after_an_edit_or_pagehide(page):
    from playwright.sync_api import expect

    setup(page)
    enable(page)
    click(page, "Projects")
    page.once("dialog", lambda d: d.accept())
    click(page, "Delete")
    expect(page.locator(".project-entry")).to_have_count(0)
    expect(page.locator("#project-state")).to_have_text("Autosave paused")
    click(page, "Close projects")
    assert not page.evaluate("projectsAPI.saved()")
    page.evaluate("edit('Retained in memory'); dispatchEvent(new Event('pagehide'))")
    assert not page.evaluate("projectsAPI.flush()")
    click(page, "Projects")
    expect(page.locator(".project-entry")).to_have_count(0)
    click(page, "Save a copy")
    expect(page.locator(".project-entry")).to_have_count(1)
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    assert page.evaluate("projectsAPI.saved()")


def test_editor_restores_private_layers_and_connected_has_no_library(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(demo.ORIGIN + "import.html")
    expect(page.locator("#blank")).to_be_enabled()
    page.locator("#blank").click()
    page.locator("#add-text").click()
    page.locator("#text").fill("Private note")
    page.locator("#text").press("Control+s")
    click(page, "Enable local saving")
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    click(page, "Close projects")
    page.locator("#layer-list [aria-label^='Hide ']").first.click()
    page.locator("#layer-list [aria-label^='Lock ']").first.click()
    page.keyboard.press("Control+s")
    expect(page.locator("#project-state")).to_have_text("Saved locally")
    page.reload()
    page.locator("#projects").click()
    click(page, "Recover last save")
    expect(page.locator("#project-library")).to_be_hidden()
    expect(page.locator("#layer-list [aria-label^='Show ']")).to_have_count(1)
    expect(page.locator("#layer-list [aria-label^='Unlock ']")).to_have_count(1)
    page.locator("#projects").click()
    with page.expect_download() as event:
        click(page, "Download private project")
    path = tmp_path / "hidden.project.json"
    event.value.save_as(path)
    data = json.loads(path.read_bytes())
    assert data["graph"]["layers"][-1]["marks"][0]["text"] == "Private note"
    assert data["meta"]["hidden"] == data["meta"]["locked"]
    page.goto(demo.ORIGIN + "connected.html")
    expect(page.locator("#blank")).to_be_enabled()
    expect(page.locator("#projects")).to_be_hidden()
    expect(page.locator("#project-library")).to_have_count(0)
