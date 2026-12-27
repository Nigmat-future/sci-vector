"""Browser workflows for editable source objects and publication artwork."""

import test_play_molecules as play

page = play.page
pytestmark = play.browser


def cisplatin(page):
    page.goto(play.ORIGIN + "chemistry.html?cid=5702198&view=ball")
    page.wait_for_selector("#art #site-1")


def test_measure_and_filter(page):
    cisplatin(page)
    page.locator("#art #site-1").click(force=True)
    assert page.locator("#inspect").evaluate("d => d.open")
    page.click("#unpick")
    page.select_option("#atomList", "0")
    page.select_option("#atomList", "1")
    value = page.inner_text("#selectedSites").split(" · ")[-1]
    assert value.endswith(" Å")
    page.click("#pin")
    page.check("#poly")
    assert page.locator("#art #coordination").count() == 1
    page.focus("#stage")
    page.keyboard.press("ArrowRight")
    assert page.text_content("#art #reading-0") == value
    page.select_option("#atomList", "0")
    page.fill("#atomText", "Pt*")
    page.click("#paintAtoms")
    assert page.text_content("#art #atom-label-0") == "Pt*"
    page.click("#hideAtoms")
    assert page.locator("#art #measure-0").count() == 0
    page.click("#reveal")
    assert page.text_content("#art #reading-0") == value
    page.check("#shell")
    assert page.locator("#art #coordination").count() == 1
    page.click("#undoPin")
    assert page.locator("#art #measure-0").count() == 0


def test_geometry_known_coordinates(page):
    cisplatin(page)
    checks = page.evaluate("""async () => {
      const {measure,geometry} = await import('./chemistry/analysis.js');
      const atoms = [[1,0,0],[0,0,0],[0,1,0],[0,1,1]].map(p => ['C','C',...p]);
      const shape = (...rays) => geometry({atoms:[['M','M',0,0,0],...rays.map(p => ['A','A',...p])],
        center:0,sphere:new Set(Array.from({length:rays.length+1},(_,i)=>i))});
      const tet = shape([1,1,1],[-1,-1,1],[-1,1,-1],[1,-1,-1]);
      const oct = shape([1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]);
      const other = shape([1,0,0],[0,1,0],[0,0,1],[1,1,0]);
      let invalid = false;
      try { measure([...atoms,['C','C',0,2,0]],[0,1,2,4]); } catch { invalid = true; }
      return [measure(atoms,[0,1]),measure(atoms,[0,1,2]),measure(atoms,[0,1,2,3]),
        tet.faces.length,oct.faces.length,other,invalid];
    }""")
    assert checks == ["1.00 Å", "90.0°", "-90.0°", 4, 8, None, True]


def test_linked_chemistry_plate(page, tmp_path):
    from pptx import Presentation

    cisplatin(page)
    page.check("#plate")
    for width in (183, 89):
        page.select_option("#plateWidth", str(width))
        assert page.locator("#art g[id$='-caption']").count() == 4
        first = page.locator("#art #B-site-1 path").first
        before = first.get_attribute("d")
        page.focus("#stage")
        page.keyboard.press("ArrowUp")
        assert first.get_attribute("d") != before
        for fmt in ("svg", "pptx"):
            page.click("#export")
            with page.expect_download() as pending:
                page.click(f"#choices [data-format={fmt}]")
            file = tmp_path / ("plate." + fmt)
            pending.value.save_as(file)
            if fmt == "svg":
                text = file.read_text()
                assert f"{width}mm" in text
                assert "Coordination sphere" in text
            else:
                deck = Presentation(file)
                assert abs(deck.slide_width.mm - width) < 0.01
                assert len(deck.slides[0].shapes) >= 40


def test_csv_boundaries(page):
    page.goto(play.ORIGIN + "import.html?new=1")
    page.wait_for_selector("#art text")
    assert page.evaluate(r"""async () => {
      const {table,plotSample,changes} = await import('./table.js');
      const {plot} = await import('./plot.js');
      const {validateGraph} = await import('./import-graph.js');
      const invalid = ['label,value\nA,NaN','label,value\nA,','label,value\nA,1\nA,2',
        'label,value\n"x,1','label,value,low\nA,1,0','label,value,low,high\nA,1,2,3',
        'label,value,unit\nA,1,mg\nB,2,g','label,value\nA,1e999','label,value\nA,1e-300',
        'label,value\n'+Array.from({length:33},(_,i)=>i+',1').join('\n')];
      for (const csv of invalid) {
        try { table({...plotSample,csv}); return false; } catch {}
      }
      const next = {...plotSample,csv:'\uFEFFid,label,value\r\nC,"A, B",-2.5\r\nA,"C""D",0\r\nE,New,2e-4'};
      const rows = table(next).rows;
      if (rows[0].label!=='A, B' || rows[1].label!=='C"D' || rows[2].value!==0.0002) return false;
      for (const csv of [next.csv,'label,value\n零,0','label,value\nA,1\nB,1']) {
        validateGraph(plot({...next,csv,style:'bars'}).graph);
        validateGraph(plot({...next,csv}).graph);
      }
      const diff = changes(plotSample,next).join(' ');
      return ['Unit','Axis','Added E','Removed B','Row order'].every(t => diff.includes(t));
    }""")


def test_editable_csv_revision(page, tmp_path):
    from harness.graph import Graph
    from playwright.sync_api import expect
    from test_play_import import download

    page.goto(play.ORIGIN + "import.html?new=1")
    page.click("#science")
    dialog = page.locator(".science-dialog")
    dialog.locator("[name=kind]").select_option("plot")
    dialog.locator("[name=heading]").fill("Daily counts")
    dialog.locator("input[type=file]").set_input_files(
        {
            "name": "counts.csv",
            "mimeType": "text/csv",
            "buffer": b"id,label,value,low,high,unit\nx,North,8,6,9,n\ny,South,7,5,10,n",
        }
    )
    expect(dialog.locator(".science-result")).to_contain_text("2 rows")
    dialog.locator(".solid").click()
    panel = page.locator("#research")
    expect(panel.locator("textarea")).to_have_value(
        "id,label,value,low,high,unit\nx,North,8,6,9,n\ny,South,7,5,10,n"
    )
    original = Graph.model_validate_json(
        download(page, tmp_path / "old.json").read_bytes()
    )
    panel.locator("textarea").fill("label,value,low,high\nNorth,8,10,5")
    expect(panel.locator(".science-message")).to_contain_text("low ≤")
    expect(panel.locator(".solid")).to_be_disabled()
    panel.locator("textarea").fill("id,label,value,unit\nx,North,12,n\nz,West,8,n")
    expect(panel.locator(".plot-diff")).to_contain_text("Added z")
    expect(panel.locator(".plot-diff")).to_contain_text("Removed y")
    expect(panel.locator(".solid")).to_be_disabled()
    panel.locator("[name=style]").select_option("bars")
    panel.locator("[name=min]").fill("2")
    expect(panel.locator(".science-message")).to_contain_text("zero")
    panel.locator("[name=min]").fill("")
    panel.locator(".plot-review input").check()
    panel.locator(".solid").click()
    expect(page.locator("#art")).to_contain_text("West")
    new = Graph.model_validate_json(download(page, tmp_path / "new.json").read_bytes())
    assert original.layers[0] == new.layers[0]
    assert any(mark.name == "Bar" for layer in new.layers for mark in layer.marks)
    page.click("#undo")
    expect(page.locator("#art")).to_contain_text("South")
    expect(page.locator("#art")).not_to_contain_text("West")


def test_box_select_and_colour_bond(page):
    cisplatin(page)
    art = page.locator("#art svg")
    rect = art.bounding_box()
    page.keyboard.down("Shift")
    page.mouse.move(rect["x"] + 1, rect["y"] + 1)
    page.mouse.down()
    page.mouse.move(rect["x"] + rect["width"] - 1, rect["y"] + rect["height"] - 1)
    page.mouse.up()
    page.keyboard.up("Shift")
    assert page.locator("#site-overlay .site-ring").count() == 22
    page.click("#unpick")
    path = art.locator("#link-1 path").first
    before = path.get_attribute("stroke")
    page.locator("#art #link-1").click(force=True)
    assert page.locator("#paintBond").is_enabled()
    page.click("#paintBond")
    assert path.get_attribute("stroke") != before
    page.click("#resetBond")
    assert path.get_attribute("stroke") == before
