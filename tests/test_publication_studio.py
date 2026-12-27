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
