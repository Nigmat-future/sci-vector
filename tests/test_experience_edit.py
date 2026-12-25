"""Continuity and deliberate selection from the desktop user's perspective."""

import json

import test_desktop_flow
import test_workbench

local = test_workbench.local
page = test_desktop_flow.page
RAW = {"Content-Type": "application/octet-stream"}


def test_recovery_scope_and_concurrent_writers(local, tmp_path):
    a, b = test_workbench.create(local), test_workbench.create(local)
    url = a + "/recovery/cell"
    recipe = local.get("/api/spatial/examples").json()["cell"]
    recipe["camera"]["azimuth"] = 31

    def write(**options):
        body = {"revision": 1, "recipe": recipe, **options}
        return local.post(url, content=json.dumps(body), headers=RAW)

    token = write().json()["token"]
    assert local.get(b + "/recovery").json() == {}
    assert local.get(a + "/recovery").json()["cell"]["token"] == token
    assert local.get(url).json()["recipe"] == recipe
    assert write().status_code >= 400
    assert write(token=token, revision=2).status_code >= 400
    assert write(token=token, recipe={"file": "C:/test.json"}).status_code >= 400
    assert local.get(url).json()["token"] == token
    assert write(token=token).json()["token"] != token
    assert local.get(a).json()["revision"] == 1
    assert local.get(a + "/recovery/invalid").status_code >= 400


def test_camera_branch_preserves_flat_edits(local):
    from test_spatial import recipe

    source = recipe().model_dump(mode="json")
    endpoint = "/api/import?kind=json"
    initial = local.post(endpoint, content=json.dumps(source), headers=RAW).json()
    key = initial["key"]
    url = "/api/projects/" + key
    edit = {"op": "recolor", "ids": ["shell"], "color": "3344AA"}
    result = local.post(url + "/edit", json={"expected": 1, "steps": [edit]})
    assert result.status_code == 200
    assert result.json()["changed"] == ["shell"]
    flat = local.get(url + "/art").content
    next_view = local.get(url + "/scene?spatial=true").json()
    next_view["camera"]["azimuth"] = 30
    rerender = endpoint + "&parent=" + key + "&revision="
    assert (
        local.post(
            rerender + "1", content=json.dumps(next_view), headers=RAW
        ).status_code
        >= 400
    )
    new_doc = local.post(
        rerender + "2", content=json.dumps(next_view), headers=RAW
    ).json()
    assert new_doc["key"] != key
    assert new_doc["lineage"] == {"parent": key, "revision": 2}
    assert local.get(url + "/art").content == flat
    assert local.get(url + "/scene?spatial=true").json() == source
    new_url = "/api/projects/" + new_doc["key"]
    assert local.get(new_url + "/scene?spatial=true").json() == next_view
    assert local.get(new_url + "/art").content != flat


def test_palette_is_opt_in(local):
    assert local.get("/api/palette").json() == {"colors": []}
    data = {"colors": ["000000", "34B7DF"]}
    assert local.post("/api/palette", json=data).json() == data
    assert local.post("/api/palette", json={"colors": ["<svg/>"]}).status_code >= 400
    assert (
        local.post("/api/palette", json={"colors": ["336699"] * 13}).status_code >= 400
    )
    assert local.get("/api/palette").json() == data


@test_desktop_flow.pytestmark
def test_history_recovery_and_comparison(page):
    from playwright.sync_api import expect

    modal = page.get_by_role("dialog")

    def action(label):
        return modal.get_by_role("button", name=label, exact=True)

    def open_scene():
        page.locator("nav [data-panel=files]").click()
        page.get_by_role("button", name="2.5D scene", exact=True).click()
        expect(action("Create new figure")).to_be_enabled(timeout=30000)

    open_scene()
    rotation = modal.get_by_role("slider", name="Azimuth (°)")
    rotation.press("ArrowRight")
    expect(rotation).to_have_value("17")
    action("Undo spatial edit").click()
    expect(rotation).to_have_value("16")
    action("Redo spatial edit").click()
    expect(rotation).to_have_value("17")
    action("Reset Azimuth (°)").click()
    expect(rotation).to_have_value("16")
    page.keyboard.press("Control+z")
    expect(rotation).to_have_value("17")
    action("Close").click()
    expect(modal).to_have_count(0)
    # Hold the receipt for the recent-project write while opening the editor.
    page.add_init_script("""
        const send = window.fetch.bind(window);
        window.fetch = async (...args) => {
          const result = await send(...args);
          if (String(args[0]).endsWith('/remember')) {
            document.documentElement.dataset.pendingRecent = 'true';
            await new Promise(resolve => { window.resumeRecent = resolve });
          }
          return result;
        };
    """)
    page.reload()
    expect(page.locator("#art #receptor-1")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("data-pending-recent", "true")
    assert page.locator("html").get_attribute("aria-busy") != "true"
    open_scene()
    page.evaluate("window.resumeRecent()")
    action("Restore draft").click()
    expect(rotation).to_have_value("17")
    action("Compare").click()
    expect(page.locator(".sp-before svg")).to_be_visible(timeout=20000)
    action("Compare").click()
    expect(page.locator(".sp-before")).to_be_hidden()
    action("Suggest view").click()
    expect(page.locator(".sp-target")).to_contain_text("Suggested view", timeout=60000)
    expect(action("Create new figure")).to_be_enabled(timeout=30000)


@test_desktop_flow.pytestmark
def test_deliberate_targets_and_personal_palette(page):
    from playwright.sync_api import expect

    page.get_by_role("button", name="Membrane receptors", exact=True).first.click()
    page.locator("#strip").get_by_role("button", name="Properties").click()
    panel = page.locator("#margin")
    locations = panel.locator(".target-pick")
    expect(locations.first).to_be_visible()
    locations.last.click()
    expect(panel.locator(".target-pick[aria-pressed=true]")).to_have_count(1)
    panel.get_by_text("Personal palette", exact=True).click()
    panel.get_by_role("button", name="Save selection colors").click()
    expect(panel.locator(".personal-colors .swatch")).to_have_count(1)
    panel.get_by_role("button", name="Select similar").click()
    assert panel.locator(".target-pick[aria-pressed=true]").count() > 1
    panel.get_by_role("button", name="Only this object").click()
    expect(panel.locator(".target-pick[aria-pressed=true]")).to_have_count(1)
    panel.get_by_role("button", name="Lock other layers").click()
    expect(panel.get_by_role("button", name="Lock other layers")).to_be_disabled()
    expect(page.locator("#undo")).to_be_enabled()
