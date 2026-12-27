"""Public metal structures, geometry and the boundary with private input."""

import json
import math
from zipfile import ZipFile

import test_play_molecules as play
from pptx import Presentation
from test_play_chemistry import enter

page = play.page
CASES = [
    (7611, "二茂铁", "COD 7033930", "Fe", 21, 30, 11, 10),
    (5702198, "顺铂", "CCD CPT", "Pt", 11, 10, 5, 4),
    (4973, "血红素", "CCD HEM", "Fe", 75, 82, 43, 4),
    (12085802, "叶绿素 a", "CCD CLA", "Mg", 137, 145, 65, 4),
    (165339223, "维生素 B12", "PDB 1N4A", "Co", 93, 104, 93, 6),
]


def test_reference_geometry():
    records = json.loads((play.SITE / "chemistry/complexes.json").read_bytes())
    assert len(records) == len(CASES)
    for (cid, _, _, metal, count, links, heavy, degree), record in zip(CASES, records):
        sites, bonds = record["atoms"], record["bonds"]
        assert record["cid"] == cid and len(sites) == count and len(bonds) == links
        assert len({p[0] for p in sites}) == count
        assert sum(p[1] != "H" for p in sites) == heavy
        (center,) = [i for i, site in enumerate(sites) if site[1] == metal]
        donors = {}
        for a, b, kind in bonds:
            if center not in (a, b):
                assert kind not in ("coordination", "eta5")
                continue
            assert kind == ("eta5" if cid == 7611 else "coordination")
            site = sites[b if a == center else a]
            donors[site[0]] = [x - y for x, y in zip(site[2:], sites[center][2:])]
        assert len(donors) == degree
        lengths = {label: math.hypot(*xyz) for label, xyz in donors.items()}

        def angle(a, b, donors=donors, lengths=lengths):
            dot = sum(x * y for x, y in zip(donors[a], donors[b]))
            return math.degrees(math.acos(dot / lengths[a] / lengths[b]))

        if cid == 7611:
            assert all(2.02 < d < 2.07 for d in lengths.values())
            for n in range(6, 11):
                assert donors[f"C{n}"] == [-x for x in donors[f"C{n}'"]]
        elif metal == "Pt":
            assert 85 < angle("CL1", "CL2") < 95
            assert 85 < angle("N1", "N2") < 95
            assert all(
                max(angle(n, cl) for cl in ("CL1", "CL2")) > 170 for n in ("N1", "N2")
            )
            assert abs(lengths["CL1"] - 2.30) < 0.01
            assert abs(lengths["N1"] - 2.02) < 0.01
        elif metal == "Co":
            assert sorted(donors) == ["C1A", "N21", "N22", "N23", "N24", "N3B"]
            assert 2.19 < lengths["N3B"] < 2.20 and angle("N3B", "C1A") > 160
        else:
            assert sorted(donors) == ["NA", "NB", "NC", "ND"]
            assert all(1.99 < d < 2.18 for d in lengths.values())


@play.browser
def test_five_models_and_spheres_offline(page):
    from playwright.sync_api import expect

    requests = []
    page.on("request", lambda req: requests.append(req.url))
    play.ready(page, "chemistry.html")
    sites = page.locator("#art [id^=site-]")
    edges = page.locator("#art [id^=link-]")
    for cid, alias, source, metal, count, links, heavy, degree in CASES:
        enter(page, "name", alias)
        expect(page.locator("#source")).to_contain_text(str(cid))
        expect(page.locator("#method")).to_contain_text(source)
        assert "Computed" not in page.locator("#art svg").get_attribute("aria-label")
        assert sites.count() == count and edges.count() == links
        assert page.locator("#hydrogen").is_visible() == (count != heavy)
        if count != heavy:
            page.locator("#hydrogen").uncheck()
            assert sites.count() == heavy
            page.locator("#hydrogen").check()
        page.locator("#shell").check()
        assert sites.count() == degree + 1
        assert edges.count() == (20 if cid == 7611 else degree)
        page.locator("#legend button", has_text=metal).click()
        original = page.locator("#art").inner_html()
        page.locator("#stage").press("ArrowUp")
        assert original != page.locator("#art").inner_html()
        page.locator("#reset").click()
        assert original == page.locator("#art").inner_html()
        page.locator("[data-view=space]").click()
        assert not edges.count() and sites.count() == degree + 1
        page.locator("[data-look=halo]").click()
        assert page.locator("#art svg").evaluate("""svg => {
            const {width, height} = svg.viewBox.baseVal;
            return [...svg.querySelectorAll('[id^=site-]')].every(atom => {
                const b = atom.getBBox();
                return b.x >= 0 && b.y >= 0 && b.x + b.width <= width && b.y + b.height <= height;
            });
        }""")
        page.locator("[data-look=porcelain]").click()
        page.locator("#shell").uncheck()
        assert sites.count() == count
        page.locator('[data-view="2d"]').click()
        expect(page.locator("#shell")).to_be_hidden()
        expect(page.locator("#method")).to_contain_text("2D fragments")
        page.locator("[data-view=ball]").click()
        assert edges.count() == links
    assert not any("resources.json" in url or "pubchem" in url for url in requests)
    for width in (320, 390, 820):
        page.set_viewport_size({"width": width, "height": 890})
        assert page.evaluate("document.documentElement.scrollWidth") == width


@play.browser
def test_public_identity_export_and_edit(page, tmp_path):
    from playwright.sync_api import expect

    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async value => { window.shared = value; }}
    });""")
    play.ready(page, "chemistry.html?cid=5702198&view=space&other=omit#omit")
    assert page.locator("[data-view=space]").get_attribute("aria-pressed") == "true"
    page.locator("[data-view=ball]").click()
    page.locator("#share").click()
    assert (
        page.evaluate("window.shared")
        == play.ORIGIN + "chemistry.html?cid=5702198&view=ball"
    )
    page.locator("#export").click()
    with page.expect_download() as file:
        page.locator("[data-format=pptx]").click()
    path = tmp_path / "platinum.pptx"
    file.value.save_as(path)
    with ZipFile(path) as z:
        assert not any(f.startswith("ppt/media/") for f in z.namelist())
    deck = Presentation(path)
    assert (
        "CCD CPT" in deck.core_properties.title
        and "cis chlorides" in deck.core_properties.title
    )
    assert sum(s.name.startswith("site-") for s in deck.slides[0].shapes) == 11
    page.locator("#edit").click()
    page.locator("#apply").click()
    expect(page.locator("#source")).to_have_text("Local sketch")
    expect(page.locator("[data-view=ball]")).to_be_disabled()
    assert page.url == play.ORIGIN + "chemistry.html"
    enter(page, "name", "B12")
    expect(page.locator("#method")).to_contain_text("PDB 1N4A")
    enter(page, "smiles", "N.N.Cl[Pt]Cl")
    expect(page.locator("#share")).to_be_hidden()
    expect(page.locator("[data-view=space]")).to_be_disabled()
    expect(page.locator("#source")).to_have_text("Local SMILES")


# Minimal table with a deliberately misplaced hydrogen. Its removal must not
# change the coordination graph or mask an invalid heavy-atom bond.
CCD = """data_TST
_chem_comp.id TST
_chem_comp.name 'Test ligand'
_chem_comp.pdbx_release_status REL
_chem_comp.pdbx_ideal_coordinates_details MetalCoord
loop_
_chem_comp_atom.comp_id
_chem_comp_atom.atom_id
_chem_comp_atom.type_symbol
_chem_comp_atom.pdbx_model_Cartn_x_ideal
_chem_comp_atom.pdbx_model_Cartn_y_ideal
_chem_comp_atom.pdbx_model_Cartn_z_ideal
TST CU CU 0 0 0
TST N1 N 0 2 0
TST N2 N 0 -2 0
TST H1 H 0 12 0
loop_
_chem_comp_bond.comp_id
_chem_comp_bond.atom_id_1
_chem_comp_bond.atom_id_2
_chem_comp_bond.value_order
_chem_comp_bond.pdbx_metal_coordination_flag
TST CU N1 SING Y
TST CU N2 SING Y
TST N1 H1 SING N
"""


@play.browser
def test_ccd_requires_explicit_geometry(page):
    from playwright.sync_api import expect

    calls = []

    def ligand(route):
        calls.append(route.request.url)
        route.fulfill(body=CCD, headers={"Access-Control-Allow-Origin": "*"})

    page.route("https://files.rcsb.org/**", ligand)
    play.ready(page, "chemistry.html?ccd=TST")
    expect(page.locator("#method")).to_contain_text("heavy atoms only")
    assert page.locator("#art [id^=site-]").count() == 3
    expect(page.locator('[data-view="2d"]')).to_be_disabled()
    expect(page.locator("#edit")).to_be_disabled()
    expect(page.locator("#structure")).to_be_hidden()
    enter(page, "ccd", "../TST")
    expect(page.locator("#status")).to_contain_text("ligand ID")
    enter(page, "name", "CCD:XYZ")
    expect(page.locator("#status")).to_contain_text("Still showing Test ligand")
    expect(page.locator("#edit")).to_be_disabled()
    assert calls == [
        f"https://files.rcsb.org/ligands/download/{k}.cif" for k in ("TST", "XYZ")
    ]
    assert page.evaluate(
        """async text => {
        const {readLigand} = await import('./chemistry/ligand.js');
        return [
          text.replace('MetalCoord', '?'), text.replace('N2 SING Y','N2 SING N'),
          text.replace('N1 N 0','N1 N ?'), text.replace('N2 N 0','N2 N 20'),
          text.replace('CU N2','CU N1'), text.replace('CU N2','CU Z9')
        ].every(raw => {
            try { readLigand(raw,'TST'); return false; } catch { return true; }
        });
    }""",
        CCD,
    )
    page.locator('#complexes [data-cid="7611"]').click()
    expect(page.locator("#edit")).to_be_enabled()
    expect(page.locator("#method")).to_contain_text("COD 7033930")
    assert page.url == play.ORIGIN + "chemistry.html?cid=7611&view=ball"


@play.browser
def test_named_library_matches_its_drawings(page):
    play.ready(page, "chemistry.html")
    result = page.evaluate("""async () => {
        const {library} = await import('./chemistry/ligand-names.js');
        const {loadIndexed} = await import('./chemistry/ligand.js');
        const {classify} = await import('./chemistry/lookup.js');
        const {referenceFor} = await import('./chemistry/complexes.js');
        const {prepareModel, drawModel, materials} = await import('./chemistry/model.js');
        const {still} = await import('./crystal/projection.js');
        const {validateGraph} = await import('./import-graph.js');
        const metals = new Set();
        for (const item of library.values()) {
            const query = classify(item.name, 'name');
            const id = referenceFor(query)?.id;
            if (id ? (id === '1N4A' ? 'CNC' : id) !== item.id :
                !query.matches?.some(m => m.id === item.id)) throw Error(item.id);
            const {spatial} = await loadIndexed(item);
            metals.add(item.metal);
            for (const shell of [true, false]) {
                const model = prepareModel(spatial, true, shell);
                const graph = drawModel(model, materials[0], {turn:still, title:item.name});
                validateGraph(graph);
                const expected = shell ? item.contacts + 1 : spatial.atoms.length;
                if (graph.layers.filter(l => l.role === 'node').length !== expected)
                    throw Error(item.id);
            }
        }
        return [library.size, metals.size];
    }""")
    assert result == [447, 19]


@play.browser
def test_metal_names_links_and_export(page, tmp_path):
    from playwright.sync_api import expect

    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
        value: {writeText: async value => {window.shared = value;}}
    });""")
    requests = []
    page.on("request", lambda req: requests.append(req.url))
    play.ready(page, "chemistry.html")
    sites = page.locator("#art [id^=site-]")
    enter(page, "name", "N.N.Cl[Pt]Cl")
    expect(page.locator("#source")).to_have_text("Local SMILES")
    assert not any("ligand-models" in url for url in requests)
    for name, code, count, degree in (
        ("卡铂", "QPT", 25, 4),
        ("叶绿素 b", "CHL", 136, 4),
        ("  Cr(acac)₃", "AC9", 43, 6),
        ("六氨合钴（Ⅲ）", "NCO", 25, 6),
        ("[Fe(CN)₆]³⁻", "FC6", 13, 6),
        ("铁氰根", "FC6", 13, 6),
        (" CARBOplatin ", "QPT", 25, 4),
    ):
        enter(page, "name", name)
        expect(page.locator("#source")).to_contain_text("CCD " + code)
        expect(page.locator("#method")).to_contain_text(f"{degree} contacts")
        expect(page.locator("#matches")).to_be_hidden()
        expect(page.locator("#edit")).to_be_disabled()
        assert sites.count() == count
        if code in ("FC6", "NCO"):
            assert (
                page.locator("#formula")
                .text_content()
                .endswith("³⁻" if code == "FC6" else "³⁺")
            )
        page.locator("#shell").check()
        assert sites.count() == degree + 1
    assert sum("ligand-models" in url for url in requests) == 1
    page.locator("#export").click()
    with page.expect_download() as file:
        page.locator("[data-format=pptx]").click()
    path = tmp_path / "carboplatin.pptx"
    file.value.save_as(path)
    deck = Presentation(path)
    assert "CCD QPT" in deck.core_properties.title
    assert "Coordination sphere only" in deck.core_properties.title
    assert sum(s.name.startswith("site-") for s in deck.slides[0].shapes) == 5
    assert sum(s.name.startswith("link-") for s in deck.slides[0].shapes) == 4
    page.locator("#shell").uncheck()
    page.locator("#hydrogen").uncheck()
    assert sites.count() == 13
    page.locator("[data-view=space]").click()
    page.locator("#share").click()
    link = page.evaluate("window.shared")
    assert link == play.ORIGIN + "chemistry.html?ccd=QPT&view=space"
    page.goto(link)
    expect(page.locator("#source")).to_contain_text("CCD QPT")
    expect(page.locator("[data-view=space]")).to_have_attribute("aria-pressed", "true")
    assert not any("pubchem" in url or "rcsb.org" in url for url in requests)


@play.browser
def test_candidates_keep_distinct_complexes_separate(page):
    from playwright.sync_api import expect

    play.ready(page, "chemistry.html")
    field = page.locator("#entry")
    results = page.locator("#matches button")
    field.fill("cyanocob")
    expect(results).to_contain_text(["6 contacts · PDB 1N4A"])
    field.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator("#method")).to_contain_text("PDB 1N4A")
    enter(page, "ccd", "cnc")
    expect(page.locator("#method")).to_contain_text("5 contacts")
    enter(page, "name", "Ru(bpy)2dppz")
    expect(page.locator("#source")).to_contain_text("CCD CNC")
    expect(results).to_have_count(2)
    expect(results).to_contain_text(["Delta-", "Lambda-"])
    expect(results.first).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator("#source")).to_contain_text("CCD RLB")
    enter(page, "name", "Δ-[Ru(bpy)2dppz]2+")
    expect(page.locator("#source")).to_contain_text("CCD R1Z")
    page.set_viewport_size({"width": 320, "height": 870})
    field.fill("叶绿素")
    expect(results.first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 320
    field.press("ArrowUp")
    page.keyboard.press("Escape")
    expect(field).to_be_focused()
    expect(page.locator("#matches")).to_be_hidden()
    enter(page, "name", "钒酸根")
    expect(results).to_contain_text(["O3V", "O4V"])
    results.last.click()
    expect(page.locator("#source")).to_contain_text("CCD VO4")
    assert page.evaluate("""async () => {
        const {classify} = await import('./chemistry/lookup.js');
        const avoided = ['Oxaliplatin','奥沙利铂','亚铁氰根','六氰合铁(II)酸根',
            'desferrioxamine B','六氨合钴(II)','Cobalt(II) phthalocyanine'];
        return avoided.every(term => !classify(term,'name').matches)
            && classify('carboplatin','smiles').mode === 'smiles'
            && classify('SMILES:[Fe(CN)6]3-', 'name').mode === 'smiles';
    }""")


@play.browser
def test_bad_library_cannot_substitute_a_similar_metal(page):
    from playwright.sync_api import expect

    records = json.loads((play.SITE / "chemistry/ligand-models.json").read_bytes())
    page.route(
        "**/ligand-models.json",
        lambda route: route.fulfill(json={"QPT": records["CPT"]}),
    )
    play.ready(page, "chemistry.html")
    enter(page, "name", "卡铂")
    expect(page.locator("#status")).to_contain_text("Could not load this 3D reference")
    expect(page.locator("#subject")).to_have_text("Aspirin")


@play.browser
def test_cancel_library_then_search_an_unlisted_name(page):
    from playwright.sync_api import expect

    calls = []

    def missing(route):
        calls.append(route.request.url)
        route.fulfill(status=404, headers={"Access-Control-Allow-Origin": "*"})

    page.route("https://pubchem.ncbi.nlm.nih.gov/**", missing)
    play.ready(page, "chemistry.html")
    # Hold the first response, even after cancellation, to detect a late redraw.
    page.evaluate("""() => {
        const fetch = window.fetch;
        window.fetch = async (...args) => {
            if (!String(args[0]).endsWith('ligand-models.json')) return fetch(...args);
            const response = await fetch(args[0]);
            document.body.dataset.responseHeld = 'yes';
            return new Promise(resolve => window.release = () => resolve(response));
        };
    }""")
    page.locator("#entry").fill("卡铂")
    page.locator("#entry").press("Enter")
    page.locator("body[data-response-held]").wait_for()
    page.locator("#cancel").click()
    enter(page, "name", "oxaliplatin")
    page.evaluate("window.release()")
    expect(page.locator("#status")).to_contain_text("No matching PubChem compound")
    assert len(calls) == 1 and "/name/oxaliplatin/" in calls[0]
    enter(page, "smiles", "CCO")
    expect(page.locator("#source")).to_have_text("Local SMILES")
