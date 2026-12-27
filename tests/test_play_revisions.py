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
    studio.locator("#research .axis-lock").click()
    expect(studio.locator("#research .plot-diff")).to_contain_text(
        "Keep these axis limits"
    )
    studio.locator("#research .plot-review input").check()
    studio.click("#research .solid")
    path = tmp_path / "source.project.json"
    saved = private(studio, path)
    model, chart = saved["meta"]["studies"]
    assert chart["recipe"]["distance"]["key"] == model["key"]
    assert not chart["edited"] and not model["edited"]
    assert chart["recipe"]["min"] and chart["recipe"]["max"]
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
    for bound in ("min", "max"):
        assert updated["meta"]["studies"][1]["recipe"][bound] == chart["recipe"][bound]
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
    chart.locator("textarea").fill(
        "\n".join([csv[0], csv[2].replace("5.8", "5.80"), csv[1], csv[3]])
    )
    expect(chart.locator(".plot-diff")).to_contain_text("Row order changed")
    expect(chart.locator(".plot-diff")).to_contain_text("5.80")
    chart.locator(".plot-review input").check()
    chart.locator(".solid").click()
    new = private(page, tmp_path / "new.project.json")
    assert new["meta"]["studies"][0]["recipe"]["min"] == original["min"]
    layers = new["graph"]["layers"]
    assert any(
        l["label"].startswith("B ·")
        and any(m.get("fill") == "BF4422" for m in l["marks"])
        for l in layers
    )
    assert any(m.get("text") == "5.80" for l in layers for m in l["marks"])
    assert any(m.get("name") == "Profile" for l in layers for m in l["marks"])
    chart.locator("[name=style]").select_option("lollipop")
    chart.locator("[name=min]").fill("1")
    expect(chart.locator(".science-message")).not_to_be_empty()
    chart.locator(".axis-lock").click()
    chart.locator(".plot-review input").check()
    chart.locator(".solid").click()
    stems = private(page, tmp_path / "stems.json")
    assert (
        sum(
            m.get("name") == "Stem"
            for l in stems["graph"]["layers"]
            for m in l["marks"]
        )
        == 3
    )


def test_print_layout_and_safe_copies(offline_tabs, tmp_path):
    from playwright.sync_api import expect
    from pptx import Presentation
    from test_play_import import download

    studio = paired(offline_tabs)
    original = private(studio, tmp_path / "paired.json")
    studio.select_option("#arrange", "publication")
    studio.fill("#layout-gap", "25")
    expect(studio.locator("#apply-layout")).to_be_disabled()
    studio.fill("#layout-gap", "4")
    studio.keyboard.press("Escape")
    assert private(studio, tmp_path / "cancel.json") == original
    for width in (89, 183):
        studio.select_option("#arrange", "publication")
        studio.select_option("#layout-width", str(width))
        studio.check("#layout-letters")
        expect(studio.locator("#layout-result")).to_contain_text("2 panels")
        expect(studio.locator("#layout-preview svg")).to_be_visible()
        studio.click("#apply-layout")
        expect(studio.locator("#publication")).to_be_hidden()
        new = private(studio, tmp_path / f"full-{width}.json")
        assert new["meta"]["widthMM"] == width
        assert new["meta"]["studies"] == original["meta"]["studies"]
        labels = [l for l in new["graph"]["layers"] if l["role"] == "panel-letters"]
        assert len(labels) == 1
        assert [m["text"] for m in labels[0]["marks"]] == ["A", "B"]
        studio.click("#export")
        expect(studio.locator("#proof-review summary")).to_contain_text("No flags")
        studio.keyboard.press("Escape")
        art = download(studio, tmp_path / f"linked-{width}.svg").read_text(
            encoding="utf8"
        )
        assert f'width="{width}mm"' in art and "2.300" in art
        assert "distance-site" not in art and "id,label,value" not in art
        assert original["meta"]["studies"][0]["key"] not in art
        deck = Presentation(download(studio, tmp_path / f"linked-{width}.pptx"))
        assert deck.slide_width == width * 36000
        assert len(deck.slides[0].shapes) > 20
        if width == 89:
            studio.click("#undo")
            assert private(studio, tmp_path / "prior.json") == original
            studio.click("#redo")
    studio.press("#art", "Control+a")
    studio.select_option("#arrange", "duplicate")
    studies = private(studio, tmp_path / "copied.json")["meta"]["studies"]
    assert len(studies) == 4
    assert studies[0]["key"] != studies[2]["key"]
    assert studies[2]["key"] == studies[3]["recipe"]["distance"]["key"]
    assert studies[0]["key"] == studies[1]["recipe"]["distance"]["key"]


def test_preflight_and_layout_guards(page):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "import.html?new=1")
    page.click("#add-text")
    page.fill("#type-size", "3")
    page.locator("#type-size").press("Tab")
    page.click("#export")
    page.select_option("#print-size", "89")
    page.click("#proof-review summary")
    finding = page.locator("#proof-review button", has_text="Small text").first
    expect(finding).to_be_visible()
    finding.click()
    expect(page.locator("#download")).to_be_hidden()
    expect(page.locator("#type-size")).to_have_value("3")
    page.set_viewport_size({"width": 360, "height": 820})
    page.select_option("#arrange", "publication")
    assert page.locator("#publication").evaluate(
        "(d) => d.scrollWidth <= d.clientWidth + 1"
    )
    page.keyboard.press("Escape")
    assert page.evaluate("""async () => {
      const { publication, inspectFigure } = await import('./publication.js');
      const { titleLayer, stateOf } = await import('./arrange.js');
      const first = stateOf(titleLayer(800,800,'Label'));
      first.batch = 'one';
      const second = structuredClone(first);
      second.layer.id = 'two';
      second.batch = 'two';
      second.x = 400;
      const states = [first,second];
      const issues = inspectFigure({w:800,h:800},states,89);
      if (!issues.some(f=>f.message.includes('overlap')) ||
          !issues.some(f=>f.message.includes('beyond'))) return false;
      second.locked = true;
      try {
        publication({w:800,h:800}, states,new Set([0,1]),{
          width:89, gap:3, margin:4, columns:1, all:true, labels:false, autoHeight:true,
        });
        return false;
      } catch(e) { return e.message.includes('unlock') && second.x === 400; }
    }""")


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
      const fixed = pinTable(model,chart,false,true).recipe;
      model.recipe.spatial.atoms[1][2] = 15;
      if (!distanceStatus(fixed,model).issue.includes('axis')) return false;
      if (!pinTable(model,fixed,false,false).recipe) return false;
      model.recipe.spatial.atoms.reverse();
      return distanceStatus(chart,model).issue.includes('identities changed');
    }""")
