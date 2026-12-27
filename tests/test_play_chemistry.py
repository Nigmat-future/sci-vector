"""Offline checks for the local structure editor and its PubChem boundary."""

from zipfile import ZipFile

import test_play_molecules as play
from pptx import Presentation

page = play.page
pytestmark = play.browser


def ready(tab):
    play.ready(tab, "chemistry.html")
    assert tab.locator("#subject").text_content() == "Aspirin"


def enter(tab, mode, value):
    tab.locator(f'[data-mode="{mode}"]').click()
    tab.locator("#entry").fill(value)
    tab.locator("#entry").press("Enter")
    tab.locator("#stage[aria-busy]").wait_for(state="detached")


def test_local_structures_and_validation(page):
    from playwright.sync_api import expect

    ready(page)
    assert page.locator(".look").count() == 6
    for smiles, formula in (
        ("c1ccccc1", "C₆H₆"),
        ("CCO", "C₂H₆O"),
        ("[NH4+]", "H₄N⁺"),
        ("[Na+].[Cl-]", "ClNa"),
    ):
        enter(page, "smiles", smiles)
        expect(page.locator("#formula")).to_have_text(formula)
        assert not page.locator("#source").get_attribute("href")
    expect(page.locator("[data-view=ball]")).to_be_disabled()
    for invalid in ("C1CCC", "C(C", "CC..O", "CC(C)(C)(C)C", "C>>CO"):
        enter(page, "smiles", invalid)
        expect(page.locator("#status")).to_contain_text("Still showing")
        expect(page.locator("#notation")).to_have_text("[Na+].[Cl-]")
    enter(page, "name", "CC(=O)Oc1ccccc1C(=O)O")
    expect(page.locator("#formula")).to_have_text("C₉H₈O₄")
    expect(page.locator("[data-mode=smiles]")).to_have_attribute("aria-pressed", "true")


def test_stereo_and_editable_pptx(page, tmp_path):
    ready(page)
    page.locator("#cip").check()
    for smiles, label in (
        ("F/C=C/F", "E"),
        ("F/C=C\\F", "Z"),
        ("C[C@@H](C(=O)O)N", "S"),
        ("C[C@H](C(=O)O)N", "R"),
    ):
        enter(page, "smiles", smiles)
        assert label in page.locator("#art text").all_text_contents()
    assert page.locator('#art [id^="wedge-"]').count() > 0
    for button in page.locator(".look").all():
        button.click()
        assert "R" in page.locator("#art text").all_text_contents()
    page.locator("#clear").check()
    assert not page.locator("#art #paper").count()
    page.locator("#export").click()
    with page.expect_download() as file:
        page.locator("[data-format=pptx]").click()
    path = tmp_path / "alanine.pptx"
    file.value.save_as(path)
    with ZipFile(path) as z:
        assert z.testzip() is None
        assert not any(f.startswith("ppt/media/") for f in z.namelist())
    shapes = Presentation(path).slides[0].shapes
    assert any(getattr(s, "text", "") == "R" for s in shapes)
    assert any(s.name.startswith("wedge-") for s in shapes)


def test_model_views_and_styles(page):
    from playwright.sync_api import expect

    ready(page)
    page.locator("[data-view=ball]").click()
    expect(page.locator("#method")).to_contain_text("Computed conformer", timeout=25000)
    assert page.locator("[data-look=porcelain]").get_attribute("aria-pressed") == "true"
    sites = page.locator('#art [id^="site-"]')
    bonds = page.locator('#art [id^="link-"]')
    assert sites.count() == bonds.count() == 21
    page.locator("#hydrogen").uncheck()
    assert sites.count() == bonds.count() == 13
    page.locator("#hydrogen").check()
    initial = page.locator("#art").inner_html()
    page.locator("#stage").press("ArrowLeft")
    assert initial != page.locator("#art").inner_html()
    page.locator("#reset").click()
    assert initial == page.locator("#art").inner_html()
    assert page.locator(".look").count() == 13
    for name in ("ball", "space"):
        page.locator(f"[data-view={name}]").click()
        for button in page.locator(".look").all():
            button.click()
            assert button.get_attribute("aria-pressed") == "true"
            assert sites.count() == 21
            assert bonds.count() == (21 if name == "ball" else 0)
            assert "NaN" not in page.locator("#art").inner_html()
    page.locator('[data-view="2d"]').click()
    assert page.locator(".look").count() == 6


def test_pubchem_identity_and_local_edit(page):
    from playwright.sync_api import expect

    calls = []

    def pubchem(route):
        calls.append(route.request.url)
        route.fulfill(
            json={
                "PropertyTable": {
                    "Properties": [{"Title": "Ethanol", "CID": 702, "SMILES": "CCO"}]
                }
            },
            headers={"Access-Control-Allow-Origin": "*"},
        )

    page.route("https://pubchem.ncbi.nlm.nih.gov/**", pubchem)
    ready(page)
    enter(page, "name", "ethanol")
    expect(page.locator("#subject")).to_have_text("Ethanol")
    enter(page, "cid", "2244")
    expect(page.locator("#status")).to_contain_text("did not return")
    expect(page.locator("#subject")).to_have_text("Ethanol")
    enter(page, "name", "CID 702")
    expect(page.locator("#source")).to_contain_text("702")
    page.locator("#edit").click()
    expect(page.locator("#editor canvas").first).to_be_visible()
    page.locator("#blank").click()
    page.locator("#apply").click()
    expect(page.locator("#sketchError")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#subject")).to_have_text("Ethanol")
    page.locator("#edit").click()
    page.locator("#apply").click()
    expect(page.locator("#source")).to_have_text("Local sketch")
    expect(page.locator("#formula")).to_have_text("C₂H₆O")
    assert [url.split("/compound/")[1].split("/property/")[0] for url in calls] == [
        "name/ethanol",
        "cid/2244",
        "cid/702",
    ]


# Isomeric SMILES from PubChem CIDs 123591, 441071, 14969 and 56843331.
FULLERENE = (
    "C12=C3C4=C5C6=C1C7=C8C9=C1C%10=C%11C(=C29)C3=C2C3=C4C4=C5C5=C9C6=C7C6=C7C8=C"
    "1C1=C8C%10=C%10C%11=C2C2=C3C3=C4C4=C5C5=C%11C%12=C(C6=C95)C7=C1C1=C%12C5=C%1"
    "1C4=C3C3=C5C(=C81)C%10=C23"
)
STRYCHNINE = "C1CN2CC3=CCO[C@H]4CC(=O)N5[C@H]6[C@H]4[C@H]3C[C@H]2[C@@]61C7=CC=CC=C75"
VANCOMYCIN = (
    "C[C@H]1[C@H]([C@@](C[C@@H](O1)O[C@@H]2[C@H]([C@@H]([C@H](O[C@H]2OC3=C4C=C5C="
    "C3OC6=C(C=C(C=C6)[C@H]([C@H](C(=O)N[C@H](C(=O)N[C@H]5C(=O)N[C@@H]7C8=CC(=C(C"
    "=C8)O)C9=C(C=C(C=C9O)O)[C@H](NC(=O)[C@H]([C@@H](C1=CC(=C(O4)C=C1)Cl)O)NC7=O)"
    "C(=O)O)CC(=O)N)NC(=O)[C@@H](CC(C)C)NC)O)Cl)CO)O)O)(C)N)O"
)
SEMAGLUTIDE = (
    "CC[C@H](C)[C@@H](C(=O)N[C@@H](C)C(=O)N[C@@H](CC1=CNC2=CC=CC=C21)C(=O)N[C@@H]"
    "(CC(C)C)C(=O)N[C@@H](C(C)C)C(=O)N[C@@H](CCCNC(=N)N)C(=O)NCC(=O)N[C@@H](CCCNC"
    "(=N)N)C(=O)NCC(=O)O)NC(=O)[C@H](CC3=CC=CC=C3)NC(=O)[C@H](CCC(=O)O)NC(=O)[C@H"
    "](CCCCNC(=O)COCCOCCNC(=O)COCCOCCNC(=O)CC[C@H](C(=O)O)NC(=O)CCCCCCCCCCCCCCCCC"
    "(=O)O)NC(=O)[C@H](C)NC(=O)[C@H](C)NC(=O)[C@H](CCC(=O)N)NC(=O)CNC(=O)[C@H](CC"
    "C(=O)O)NC(=O)[C@H](CC(C)C)NC(=O)[C@H](CC4=CC=C(C=C4)O)NC(=O)[C@H](CO)NC(=O)["
    "C@H](CO)NC(=O)[C@H](C(C)C)NC(=O)[C@H](CC(=O)O)NC(=O)[C@H](CO)NC(=O)[C@H]([C@"
    "@H](C)O)NC(=O)[C@H](CC5=CC=CC=C5)NC(=O)[C@H]([C@@H](C)O)NC(=O)CNC(=O)[C@H](C"
    "CC(=O)O)NC(=O)C(C)(C)NC(=O)[C@H](CC6=CN=CN6)N"
)


def test_crowded_projections_and_native_3d(page):
    from playwright.sync_api import expect

    ready(page)
    for smiles, formula, atoms, bonds in (
        (FULLERENE, "C₆₀", 60, 90),
        (STRYCHNINE, "C₂₁H₂₂N₂O₂", 47, 53),
    ):
        enter(page, "smiles", smiles)
        expect(page.locator("#formula")).to_have_text(formula)
        expect(page.locator("#share")).to_be_hidden()
        assert page.evaluate("""async s => {
            const {Molecule} = await import('./chemistry/ocl/openchemlib.js');
            const {checkedLayout} = await import('./chemistry/validate.js');
            const original = Molecule.fromSmiles(s, {smartsMode: 'smiles'});
            const identity = original.getIDCode();
            const model = checkedLayout(Molecule, original);
            model.validate();
            return model.getIDCode() === identity && model.getAllAtoms() === original.getAllAtoms();
        }""", smiles)
        page.locator("[data-view=ball]").click()
        expect(page.locator("#method")).to_contain_text("Computed conformer", timeout=30000)
        assert page.locator('#art [id^="site-"]').count() == atoms
        assert page.locator('#art [id^="link-"]').count() == bonds
        assert "NaN" not in page.locator("#art").inner_html()


def test_large_diagrams_cancel_and_limits(page):
    from playwright.sync_api import expect

    ready(page)
    enter(page, "smiles", VANCOMYCIN)
    expect(page.locator("#formula")).to_have_text("C₆₆H₇₅N₉O₂₄Cl₂")
    page.locator("[data-view=ball]").click()
    expect(page.locator("#status")).to_contain_text("90 seconds")
    page.locator("#cancel").click()
    expect(page.locator("#export")).to_be_enabled()
    expect(page.locator('[data-view="2d"]')).to_have_attribute("aria-pressed", "true")
    enter(page, "smiles", SEMAGLUTIDE)
    expect(page.locator("#method")).to_contain_text("291 explicit atoms")
    expect(page.locator("[data-view=ball]")).to_be_disabled()
    assert page.locator("#art path").count() > 290
    enter(page, "smiles", "C" * 321)
    expect(page.locator("#status")).to_contain_text("320 explicit atoms")
    expect(page.locator("#notation")).to_have_text(SEMAGLUTIDE)
    enter(page, "smiles", "N.N.Cl[Pt]Cl")
    expect(page.locator("[data-view=space]")).to_be_disabled()
    expect(page.locator("#method a")).to_have_attribute("href", "crystals.html")


def test_cid_links_aliases_and_local_privacy(page):
    from playwright.sync_api import expect

    calls = []

    def resolve(route):
        cid = int(route.request.url.split("/cid/")[1].split("/")[0])
        calls.append(cid)
        compound = {"CID": cid, "Title": "Fullerene", "SMILES": FULLERENE}
        route.fulfill(
            json={"PropertyTable": {"Properties": [compound]}},
            headers={"Access-Control-Allow-Origin": "*"},
        )

    page.route("https://pubchem.ncbi.nlm.nih.gov/**", resolve)
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
      value: {writeText: async value => { window.shared = value; }}
    });""")
    play.ready(page, "chemistry.html?cid=123591&other=omit#omit")
    expect(page.locator("#formula")).to_have_text("C₆₀")
    page.locator("#share").click()
    assert page.evaluate("window.shared") == play.ORIGIN + "chemistry.html?cid=123591"
    for name in ("C60", "C₆₀", "LSD", "DMT", "士的宁"):
        enter(page, "name", name)
    assert calls == [123591, 123591, 123591, 5761, 6089, 441071]
    enter(page, "smiles", "CCO")
    expect(page.locator("#share")).to_be_hidden()
    assert page.url == play.ORIGIN + "chemistry.html"
    enter(page, "smiles", "C60")
    expect(page.locator("#status")).to_contain_text("Still showing")
    play.ready(page, "chemistry.html?cid=0&cid=123591")
    expect(page.locator("#status")).to_contain_text("Invalid compound link")
    assert len(calls) == 6
