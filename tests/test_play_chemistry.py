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
