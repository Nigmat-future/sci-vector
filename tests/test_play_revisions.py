"""Exercise measurement links, revision safety and printable layouts in Browser Studio."""

import json

import test_play as play
import test_workspace_sources as sources

page = play.page
offline_tabs = sources.offline_tabs
pytestmark = play.pytestmark


def private(page, path):
    page.click("#projects")
    with page.expect_download() as d:
        page.get_by_text("Download private project", exact=True).click()
    d.value.save_as(path)
    page.keyboard.press("Escape")
    return json.loads(path.read_bytes())


def paired(source):
    from playwright.sync_api import expect

    source.goto(play.ORIGIN + "chemistry.html?cid=5702198&view=ball")
    source.wait_for_selector("#art #site-1")
    source.locator("#inspect summary").click()
    source.select_option("#distance-digits", "3")
    for n in [8, 7, 1, 2]:
        source.select_option("#atomList", "0")
        source.select_option("#atomList", str(n))
        source.click("#pin")
    expect(source.locator("#reading-0")).to_have_text("2.300 Å")
    source.select_option("#atomList", "8")
    source.select_option("#atomList", "0")
    expect(source.locator("#pin")).to_be_disabled()
    with source.expect_popup() as opened:
        source.click("#studio")
    studio = opened.value
    studio.set_default_timeout(9000)
    studio.click("#research summary")
    expect(studio.locator(".distance-rows button")).to_have_count(4)
    studio.get_by_role("button", name="Insert distance plot").click()
    expect(studio.locator("#research")).to_contain_text("match this chart")
    return studio


def test_linked_distance_update(offline_tabs, tmp_path):
    from playwright.sync_api import expect

    studio = paired(offline_tabs)
    studio.locator(".distance-rows button").first.click()
    expect(studio.locator("#art .distance-site")).to_have_count(2)
    with studio.expect_download() as csv:
        studio.get_by_role("button", name="Download saved rows").click()
    assert "2.299698" in csv.value.path().read_text(encoding="utf8")
    path = tmp_path / "source.project.json"
    saved = private(studio, path)
    model, chart = saved["meta"]["studies"]
    assert chart["recipe"]["distance"]["key"] == model["key"]
    assert not chart["edited"] and not model["edited"]
    assert "2.300" in studio.locator("#art").inner_text()
    studio.reload()
    studio.click("#projects")
    studio.locator("#project-library input").set_input_files(path)
    with studio.expect_popup() as popup:
        studio.click("#revise-source")
    viewer = popup.value
    viewer.locator("#inspect summary").click()
    expect(viewer.locator("#distance-digits")).to_have_value("3")
    viewer.click("#undoPin")
    viewer.click("#studio")
    expect(viewer.locator("#status")).to_contain_text("Updated in Studio")
    studio.get_by_text("Review changed distances").click()
    expect(studio.locator("#research .plot-diff")).to_contain_text("PT1–N2")
    expect(studio.locator("#research .solid")).to_be_disabled()
    studio.click("#export")
    studio.once("dialog", lambda d: d.dismiss())
    studio.click("[data-format=svg]")
    expect(studio.locator("#download")).to_be_visible()
    studio.keyboard.press("Escape")
    studio.locator("#research .plot-review input").check()
    studio.click("#research .solid")
    updated = private(studio, tmp_path / "updated.project.json")
    assert len(updated["meta"]["studies"][1]["recipe"]["csv"].splitlines()) == 4
    studio.click("#undo")
    expect(studio.locator("#research")).to_contain_text("Distances changed")
    assert private(studio, tmp_path / "undo.json")["meta"]["studies"][1] == chart
    studio.once("dialog", lambda d: d.accept())
    studio.get_by_text("Detach as independent chart").click()
    expect(studio.locator("#research textarea")).to_be_visible()


def test_revise_rows_by_id(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "import.html?new=1")
    page.click("#science")
    box = page.locator(".science-dialog")
    box.locator("[name=kind]").select_option("plot")
    box.locator("[name=style]").select_option("profile")
    box.locator("[name=interval]").select_option("95% CI")
    box.locator(".row-colors summary").click()
    box.locator("input[type=color]").nth(1).fill("#bf4422")
    box.locator(".axis-lock").click()
    expect(box.locator("[name=min]")).not_to_have_value("")
    box.locator(".solid").click()
    chart = page.locator("#research")
    old = private(page, tmp_path / "old.project.json")
    original = old["meta"]["studies"][0]["recipe"]
    assert original["colors"] == [["B", "BF4422"]]
    assert original["interval"] == "95% CI"
    csv = original["csv"].splitlines()
    chart.locator("textarea").fill("\n".join([csv[0], csv[2].replace("5.8", "5.80"), csv[1], csv[3]]))
    expect(chart.locator(".plot-diff")).to_contain_text("Row order changed")
    expect(chart.locator(".plot-diff")).to_contain_text("5.80")
    chart.locator(".plot-review input").check()
    chart.locator(".solid").click()
    new = private(page, tmp_path / "new.project.json")
    assert new["meta"]["studies"][0]["recipe"]["min"] == original["min"]
    layers = new["graph"]["layers"]
    assert any(l["label"].startswith("B ·") and
               any(m.get("fill") == "BF4422" for m in l["marks"]) for l in layers)
    assert any(m.get("text") == "5.80" for l in layers for m in l["marks"])
    assert any(m.get("name") == "Profile" for l in layers for m in l["marks"])
    chart.locator("[name=style]").select_option("lollipop")
    chart.locator("[name=min]").fill("1")
    expect(chart.locator(".science-message")).not_to_be_empty()
    chart.locator(".axis-lock").click()
    chart.locator(".plot-review input").check()
    chart.locator(".solid").click()
    stems = private(page, tmp_path / "stems.json")
    assert sum(m.get("name") == "Stem" for l in stems["graph"]["layers"] for m in l["marks"]) == 3


def test_distance_identity_and_visibility(page):
    page.goto(play.ORIGIN + "import.html?new=1")
    assert page.evaluate("""async () => {
      const { pinTable, distanceStatus } = await import('./distances.js');
      const model = {key:crypto.randomUUID(), recipe:{kind:'viewer',app:'chemistry',view:'ball',
        spatial:{atoms:[['A','C',0,0,0],['B','O',1.2345,0,0],['C','H',0,1,0]],edges:[]},
        edits:{measures:[[0,1],[1,0],[0,2],[1,0,2]],hidden:[]}}};
      const first = pinTable(model);
      const chart = first.recipe;
      if(first.angles !== 1 || first.duplicates !== 1 || first.rows.length !== 2 ||
         chart.csv.split('\\n').length !== 2 || !first.rows[1].hidden ||
         pinTable(model,chart,true).recipe.csv.split('\\n').length !== 3) return false;
      model.recipe.turn = [1,0,0,0];
      if(distanceStatus(chart,model).issue || !distanceStatus(chart,null).issue) return false;
      model.recipe.spatial.atoms[1][2] += 0.1;
      if(!distanceStatus(chart,model).notes.length) return false;
      model.recipe.spatial.atoms.reverse();
      return distanceStatus(chart,model).issue.includes('identities changed');
    }""")
