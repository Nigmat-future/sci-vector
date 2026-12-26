"""Colour map uses Studio's revision-checked editor and local SVG preview."""

import json

import test_desktop_flow
import test_workbench

page = test_desktop_flow.page
local = test_workbench.local
browser = test_desktop_flow.pytestmark


def test_palette_assets_and_atomic_edit(local):
    html = local.get("/").text
    assert 'data-panel="palette"' in html
    for asset in ("palette.js", "palette.css"):
        assert local.get("/assets/" + asset).status_code == 200
    doc = local.post("/api/new", json={"kind": "sample"}).json()
    base = "/api/projects/" + doc["key"]
    before = local.get(base + "/art").content
    batch = {
        "expected": doc["revision"],
        "steps": [
            {"op": "recolor", "ids": ["receptor-1", "receptor-2"], "color": "EC8519"},
            {"op": "recolor", "ids": ["rna"], "color": "EB633D"},
        ],
    }
    preview = local.post(base + "/edit", json={**batch, "preview": True}).json()
    assert set(preview["changed"]) == {"receptor-1", "receptor-2", "rna"}
    assert local.get(base + "/art").content == before
    result = local.post(base + "/edit", json=batch).json()
    assert result["revision"] == 2
    assert local.post(base + "/edit", json=batch).status_code == 400
    rollback = local.post(base + "/jump", json={"expected": 2, "target": "undo"})
    assert rollback.status_code == 200
    assert local.get(base + "/art").content == before


def colours(page):
    page.locator("nav [data-panel=palette]").click()
    return page.get_by_role("button", name="Preview colours")


def receptor(page, color, number=1):
    return page.locator(f'#art #receptor-{number} [stroke="#{color}"]').first


@browser
def test_preview_cancel_single_revision_and_proof(page):
    from playwright.sync_api import expect

    preview = colours(page)
    expect(preview).to_be_disabled()
    expect(page.locator(".map-status")).to_contain_text("0 of 9 layers")
    expect(page.locator(".map-colour")).to_have_count(5)
    page.get_by_role("button", name="Restore #EB633D").hover()
    expect(page.locator("#art .map-match")).to_have_count(5)
    page.get_by_role("button", name="Lagoon").click()
    expect(page.locator("#proposal")).to_be_visible(timeout=30000)
    expect(page.locator("#art .map-match")).to_have_count(0)
    color = page.get_by_label("Replacement for #EB633D", exact=True).input_value()
    assert color != "EB633D"
    for i in range(1, 6):
        expect(receptor(page, color, i)).to_be_attached()
    expect(page.locator("#revision")).to_have_text("Fig. 1")
    page.get_by_label("Greyscale proof").check()
    expect(page.locator("#art")).to_have_css("filter", "grayscale(1)")
    page.keyboard.press("Escape")
    expect(page.locator("#proposal")).to_be_hidden()
    expect(receptor(page, color)).not_to_be_attached()
    expect(page.locator("#revision")).to_have_text("Fig. 1")
    preview.click()
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_have_text("Fig. 2", timeout=30000)
    expect(page.locator("#art")).to_have_css("filter", "none")
    expect(receptor(page, color)).to_be_attached()
    page.locator("#undo").click()
    expect(page.locator("#revision")).to_have_text("Fig. 1", timeout=30000)
    expect(receptor(page, "EB633D")).to_be_attached()
    page.locator("#redo").click()
    expect(receptor(page, color)).to_be_attached(timeout=30000)


@browser
def test_exact_map_roundtrip_and_invalid_entries(page, tmp_path):
    from playwright.sync_api import expect

    preview = colours(page)
    hexbox = page.get_by_label("Replacement for #EB633D", exact=True)
    hexbox.fill("#ff")
    expect(preview).to_be_disabled()
    expect(hexbox).to_have_attribute("aria-invalid", "true")
    hexbox.fill("#2459b6")
    expect(preview).to_be_enabled()
    with page.expect_download() as result:
        page.get_by_role("button", name="Save map").click()
    path = tmp_path / "map.json"
    result.value.save_as(path)
    mapping = json.loads(path.read_bytes())
    assert mapping == {"format": "sci-vector.palette/1", "colors": {"EB633D": "2459B6"}}
    page.get_by_role("button", name="Reset", exact=True).click()
    expect(preview).to_be_disabled()
    picker = page.locator(".colour-map input[type=file]")
    picker.set_input_files(path)
    expect(hexbox).to_have_value("2459B6")
    mapping["colors"]["bad"] = False
    path.write_text(json.dumps(mapping), encoding="utf-8")
    picker.set_input_files(path)
    expect(page.locator("#message")).to_contain_text("Choose a colour map")
    expect(hexbox).to_have_value("2459B6")
    preview.click()
    expect(receptor(page, "2459B6")).to_be_attached(timeout=30000)
    hexbox.fill("FF0000")
    expect(page.locator("#proposal")).to_be_hidden()
    expect(receptor(page, "2459B6")).not_to_be_attached()
    page.get_by_role("button", name="Restore #EB633D").click()
    expect(preview).to_be_disabled()


@browser
def test_selection_does_not_change_matching_layers_elsewhere(page):
    from playwright.sync_api import expect

    page.locator("#request").fill("Lock the first receptor")
    page.locator("#request").press("Enter")
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_have_text("Fig. 2")
    colours(page)
    expect(page.locator(".map-status")).to_contain_text("0 of 8 layers")
    page.get_by_role("button", name="Selection", exact=True).click()
    expect(page.locator(".map-status")).to_contain_text("No editable artwork")
    page.locator("#request").fill("Make the second receptor blue")
    page.locator("#request").press("Enter")
    page.locator("#cancel").click()
    preview = colours(page)
    page.get_by_role("button", name="Selection", exact=True).click()
    expect(page.locator(".map-status")).to_contain_text("0 of 1 layer")
    page.get_by_label("Replacement for #EB633D", exact=True).fill("2459B6")
    preview.click()
    expect(receptor(page, "2459B6", 2)).to_be_attached()
    for i in (1, 3, 4, 5):
        expect(receptor(page, "EB633D", i)).to_be_attached()
    page.locator("nav [data-panel=figure]").click()
    expect(page.locator("#proposal")).to_be_hidden()
    expect(receptor(page, "EB633D", 2)).to_be_attached()
