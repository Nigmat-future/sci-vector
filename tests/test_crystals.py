"""The shared crystal editor is exercised offline in both browser hosts."""

import json
from pathlib import Path

import test_desktop_flow as desktop
import test_play_molecules as play
from harness.graph import load_graph
from studio.crystal import CrystalView
from studio.native import import_slide

studio_page = desktop.page
page = play.page
LOOKS = (
    "Porcelain",
    "Facets",
    "Engraving",
    "Darkfield",
    "Poster",
    "Notation",
    "Enamel",
    "Blueprint",
    "Halftone",
    "Cut paper",
    "Chrome",
    "Soft clay",
)
CIF = """data_neighbour
_cell_length_a 10
_cell_length_b 9
_cell_length_c 8
_cell_angle_alpha 90
_cell_angle_beta 95
_cell_angle_gamma 90
loop_
_space_group_symop_id
_space_group_symop_operation_xyz
7 'x, y, z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
C1 C 0.94(1) 0.5 0.5
C2 C 0.08 0.5 0.5
loop_
_geom_bond_atom_site_label_1
_geom_bond_atom_site_label_2
_geom_bond_distance
_geom_bond_site_symmetry_1
_geom_bond_site_symmetry_2
C1 C2 1.40(2) . 7_655
"""


def test_web_assets_match_studio():
    root = Path(__file__).resolve().parents[1]
    source = root / "sci-vector/scripts/studio/web/crystal"
    for f in source.iterdir():
        if f.suffix in (".js", ".css"):
            assert f.read_bytes() == (play.SITE / "crystal" / f.name).read_bytes(), (
                "Run tools/build_crystals.py"
            )
    assert 'href="crystals.html"' in (play.SITE / "molecules.html").read_text(
        encoding="utf8"
    )
    assert (
        CrystalView(
            block=0,
            view=0,
            turn=(0, 0, 0, 1),
            focus="",
            size=100,
            contacts=True,
            hydrogens=False,
        ).look
        == "porcelain"
    )


def upload(tab, text):
    tab.locator("#upload").set_input_files(
        {"name": "test.cif", "buffer": text.encode(), "mimeType": "text/plain"}
    )


@play.browser
def test_styles_turn_and_export(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    expect(page.locator("#subject")).to_have_text("Aspirin")
    expect(page.locator(".look[aria-pressed=true] span")).to_have_text("Porcelain")
    expect(page.locator(".look span")).to_have_text(list(LOOKS))
    page.locator("#stage").press("ArrowLeft")
    initial = page.locator("#after .art").inner_html()
    page.locator("#legend .swatch").first.click()
    page.locator("#legend .swatch").first.click()
    for i in range(12):
        page.locator(".look").nth(i).click()
        expect(page.locator("#after .art [id^=site-]")).to_have_count(13)
        expect(page.locator("#after .art [id^=link-]")).to_have_count(13)
    page.locator(".look").first.click()
    assert page.locator("#after .art").inner_html() == initial
    page.locator("#compare").click()
    expect(page.locator("#before .label")).to_contain_text("Porcelain")
    expect(page.locator("#after .label")).to_contain_text("Darkfield")
    page.locator("#compare").click()
    for fmt in ("json", "pptx", "svg", "png"):
        page.locator("#save summary").click()
        with page.expect_download() as download:
            page.locator("[data-fmt=" + fmt + "]").click()
        download.value.save_as(tmp_path / ("crystal." + fmt))
    graph = load_graph(tmp_path / "crystal.json")
    assert "Darkfield" in graph.title
    assert set(import_slide(tmp_path / "crystal.pptx").objects) == {
        l.id for l in graph.layers
    }
    assert (tmp_path / "crystal.png").read_bytes().startswith(b"\x89PNG")
    assert b"<svg" in (tmp_path / "crystal.svg").read_bytes()
    page.locator("#hydrogen").check()
    expect(page.locator("#after .art [id^=site-]")).to_have_count(21)
    expect(page.locator(".look[aria-pressed=true] span")).to_have_text("Darkfield")


@play.browser
def test_packing_and_ellipsoids(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    views = page.locator("#views button")
    expect(views).to_have_text(["Molecule", "Crystal packing", "Thermal ellipsoids"])
    art = page.locator("#after .art")
    bonds = art.locator('[aria-label*="H-bond"]')
    expect(page.locator("#contactRow")).to_be_hidden()
    expect(page.locator("#accentRow")).to_be_hidden()

    # Six whole dimers, each with two O-H...O contacts across an inversion centre.
    views.nth(1).click()
    expect(art.locator("[id^=site-]")).to_have_count(12 * 13)
    expect(art.locator("[id^=cell-]")).to_have_count(12)
    expect(art.locator("[id^=axis-]")).to_have_text(["o", "a", "b", "c"])
    expect(bonds).to_have_count(12)
    assert "H-bond · 2.635 Å" in bonds.first.get_attribute("aria-label")
    expect(page.locator("#contactRow")).to_have_text("Hydrogen bonds")
    expect(page.locator("#note")).to_contain_text("130°")
    # One dimer keeps the palette. The others fade toward the page.
    full = """el => [...el.querySelectorAll('[id^=site-]')].filter(site =>
      site.querySelector('[fill="#445778" i],[fill="#E35741" i]')).length"""
    expect(page.locator("#accentRow")).to_have_text("Highlight one group")
    assert art.evaluate(full) == 26
    page.locator("#accent").uncheck()
    assert art.evaluate(full) < 26
    page.locator("#accent").check()
    assert art.evaluate(full) == 26
    page.locator("#contacts").uncheck()
    expect(bonds).to_have_count(0)
    page.locator("#contacts").check()
    chosen = """el => [...el.querySelectorAll('[id^=site-]')].filter(site =>
      site.querySelector('[fill="#E35741" i]')).map(site =>
      site.getAttribute('aria-label'))"""
    oxygens = art.evaluate(chosen)
    page.locator("#hydrogen").check()
    expect(views.nth(1)).to_have_attribute("aria-pressed", "true")
    expect(bonds).to_have_count(12)
    # Showing H does not move the highlight.
    assert len(oxygens) == 8
    assert [s.split(" · ")[0] for s in oxygens] == [
        s.split(" · ")[0] for s in art.evaluate(chosen)
    ]
    assert "H8" in bonds.first.get_attribute("aria-label")
    export(page, tmp_path, "packing")

    views.nth(2).click()
    expect(art.locator("[id^=site-]")).to_have_count(21)
    expect(art.locator("[id^=label-]")).to_have_count(13)
    expect(page.locator("#note")).to_contain_text("50% probability")
    expect(page.locator("#fit")).to_be_hidden()
    page.locator("#hydrogen").uncheck()
    expect(art.locator("[id^=site-]")).to_have_count(13)
    for i in range(12):
        page.locator(".look").nth(i).click()
        expect(art.locator("[id^=site-]")).to_have_count(13)
    before = art.inner_html()
    page.locator("#stage").press("ArrowUp")
    assert art.inner_html() != before
    assert "(50%)" in export(page, tmp_path, "ellipsoids").title
    views.first.click()
    expect(page.locator("#fit")).to_be_visible()

    # One inversion completes the benzene ring, so its three copies share a number.
    page.locator('[data-cod="4501704"]').click()
    page.get_by_role("button", name="Thermal ellipsoids").click()
    labels = art.locator("[id^=label-]")
    expect(labels).to_have_count(6)
    assert sorted(labels.all_text_contents()) == [
        "C1", "C1#1", "C2", "C2#1", "C3", "C3#1",
    ]  # fmt: skip
    expect(page.locator("#note")).to_contain_text("#1 −x, −y, −z")


def export(page, folder, name):
    """Save both editable formats and check that they hold the same objects."""
    for fmt in ("json", "pptx"):
        page.locator("#save summary").click()
        with page.expect_download() as download:
            page.locator("[data-fmt=" + fmt + "]").click()
        download.value.save_as(folder / f"{name}.{fmt}")
    graph = load_graph(folder / f"{name}.json")
    slide = import_slide(folder / f"{name}.pptx")
    assert set(slide.objects) == {layer.id for layer in graph.layers}
    return graph


# A threefold axis turns the tensor by 120 degrees, so copies cannot share it.
TRIGONAL = """data_trigonal
_cell_length_a 9
_cell_length_b 9
_cell_length_c 7
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 120
loop_
_space_group_symop_operation_xyz
'x, y, z'
'-y, x-y, z'
'-x+y, -x, z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_U_iso_or_equiv
C1 C 0.3 0.1 0.2 0.04
O1 O 0.43333 0.1 0.2 0.03
loop_
_atom_site_aniso_label
_atom_site_aniso_U_11
_atom_site_aniso_U_22
_atom_site_aniso_U_33
_atom_site_aniso_U_23
_atom_site_aniso_U_13
_atom_site_aniso_U_12
C1 0.09 0.02 0.03 0.004 0.002 0.02
O1 0.03 0.03 0.03 0 0 0.015
loop_
_geom_bond_atom_site_label_1
_geom_bond_atom_site_label_2
_geom_bond_distance
C1 O1 1.2
"""


@play.browser
def test_displacement_follows_symmetry(page):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    copies = page.evaluate(
        """async text => {
        const load = name => import(new URL('crystal/' + name, location.href).href);
        const [{readBlocks}, {crystal, neighbours, copy, frac, sub, norm}, {tensor, shape}] =
            await Promise.all(['cif.js', 'network.js', 'thermal.js'].map(load));
        const c = crystal(readBlocks(text)[0]);
        return c.vertices.filter(v => v.label === 'C1').map(v => {
            const [[n]] = [...neighbours(copy(v), () => true)];
            const d = c.xyz(sub(frac(n), v.frac)).map((x, _, a) => x / norm(a));
            const u = tensor(v);
            const along = d.reduce((s, x, i) => s + x * u[i].reduce((t, y, j) => t + y * d[j], 0), 0);
            return {u, along, axes: shape(v).axes.map(a => norm(a)).sort()};
        });
    }""",
        TRIGONAL,
    )
    assert len(copies) == 3
    # Here y runs along b* and z along c*, so U22 and U33 carry over directly.
    first = copies[0]["u"]
    assert abs(first[2][2] - 0.03) < 1e-9
    assert abs(first[1][1] - 0.02) < 1e-9
    assert abs(copies[0]["u"][0][0] - copies[1]["u"][0][0]) > 0.01
    for item in copies:
        assert abs(item["along"] - copies[0]["along"]) < 1e-6
        for one, other in zip(item["axes"], copies[0]["axes"], strict=True):
            assert abs(one - other) < 1e-6

    views = page.locator("#views")
    upload(page, TRIGONAL)
    expect(views).to_contain_text("Thermal ellipsoids")
    # Unusable displacement values never keep the coordinates from opening.
    for value, note in (
        ("?", "Isotropic"),
        ("-0.09", "dots: C1"),
        ("bad", "Isotropic"),
    ):
        upload(page, TRIGONAL.replace("C1 0.09", "C1 " + value))
        page.get_by_role("button", name="Thermal ellipsoids").click()
        expect(page.locator("#note")).to_contain_text(note)
        expect(page.locator("#after .art [id^=site-]")).to_have_count(2)
    upload(page, CIF)
    expect(page.locator("#code")).to_have_text("data_neighbour")
    expect(views).not_to_contain_text("Thermal ellipsoids")


@play.browser
def test_blocks_images_and_invalid_values(page):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    text = (
        CIF
        + CIF.replace("neighbour", "chain").replace(". 7_655", "7_455 .")
        + "C1 C1 10 . 7_655\n"
    )
    upload(page, text)
    expect(page.locator("#specimen option")).to_have_count(2)
    expect(page.locator("#after .art [id^=link-]")).to_have_count(1)
    page.locator("#specimen").select_option("1")
    expect(page.locator("#views")).to_contain_text("1D chain")
    page.get_by_role("button", name="1D chain").click()
    assert page.locator("#after .art [id^=site-]").count() > 2
    for old, new, why in [
        ("7_655", "10_655", "symmetry"),
        ("1.40(2)", "3", "distance"),
        ("x, y, z", "x*y, y, z", "symmetry"),
        ("0.08", "?", "fractional"),
    ]:
        upload(page, CIF.replace(old, new))
        expect(page.locator("#message")).to_contain_text(why)
        expect(page.locator("#code")).to_have_text("data_chain")


@play.browser
def test_crystal_source_survives_style_changes(studio_page, tmp_path):
    from playwright.sync_api import expect

    p = studio_page
    expect(p.locator("#spinner")).to_be_hidden()
    p.locator("button[data-panel=files]").last.click()
    p.get_by_role("button", name="Crystal structure · CIF").click()
    editor = p.locator('dialog[aria-label="Crystal drawing"]')
    expect(editor.locator(".look[aria-pressed=true] span")).to_have_text("Porcelain")
    with p.expect_file_chooser() as pick:
        editor.locator("#pick").click()
    pick.value.set_files(
        {"name": "unit.cif", "buffer": CIF.encode(), "mimeType": "text/plain"}
    )
    expect(editor.locator("#code")).to_have_text("data_neighbour")
    editor.locator(".look").nth(1).click()
    editor.locator("#stage").press("ArrowRight")
    editor.locator("#commit").click()
    reopen = p.get_by_role("button", name="Change crystal style or view")
    expect(reopen).to_be_visible()
    before = next(tmp_path.glob("*/structure.json"))
    record = json.loads(before.read_text(encoding="utf8"))
    assert record["settings"]["look"] == "facet"
    assert record["settings"]["turn"] != [0, 0, 0, 1]
    p.reload()
    reopen.click()
    expect(editor.locator(".look[aria-pressed=true] span")).to_have_text("Facets")
    editor.locator(".look").nth(3).click()
    editor.locator("#commit").click()
    expect(editor).to_have_count(0)
    (after,) = [p for p in tmp_path.glob("*/structure.json") if p != before]
    changed = json.loads(after.read_text(encoding="utf8"))
    assert record["sha256"] == changed["sha256"]
    assert changed["settings"] == dict(record["settings"], look="halo")
    assert json.loads(before.read_text(encoding="utf8")) == record
    assert (
        json.loads(after.with_name("lineage.json").read_text())["parent"]
        == before.parent.name
    )


@play.browser
def test_ellipsoids_reopen_in_studio(studio_page, tmp_path):
    from playwright.sync_api import expect

    p = studio_page
    expect(p.locator("#spinner")).to_be_hidden()
    p.locator("button[data-panel=files]").last.click()
    p.get_by_role("button", name="Crystal structure · CIF").click()
    editor = p.locator('dialog[aria-label="Crystal drawing"]')
    tab = editor.get_by_role("button", name="Thermal ellipsoids")
    tab.click()
    editor.locator("#commit").click()
    reopen = p.get_by_role("button", name="Change crystal style or view")
    expect(reopen).to_be_visible()
    expect(p.locator("#art #label-1")).to_contain_text("C1")
    record = json.loads(next(tmp_path.glob("*/structure.json")).read_text("utf8"))
    assert record["settings"]["view"] == 2
    reopen.click()
    expect(tab).to_have_attribute("aria-pressed", "true")
    expect(editor.locator("#fit")).to_be_hidden()


@play.browser
def test_packing_highlight_is_saved(studio_page, tmp_path):
    from playwright.sync_api import expect

    p = studio_page
    expect(p.locator("#spinner")).to_be_hidden()
    p.locator("button[data-panel=files]").last.click()
    p.get_by_role("button", name="Crystal structure · CIF").click()
    editor = p.locator('dialog[aria-label="Crystal drawing"]')
    editor.get_by_role("button", name="Crystal packing").click()
    editor.locator("#accent").uncheck()
    editor.locator("#commit").click()
    reopen = p.get_by_role("button", name="Change crystal style or view")
    expect(reopen).to_be_visible()
    record = json.loads(next(tmp_path.glob("*/structure.json")).read_text("utf8"))
    assert record["settings"]["accent"] is False
    reopen.click()
    expect(editor.locator("#accent")).not_to_be_checked()


def lookup(tab, key):
    tab.locator("#entry").fill(key)
    tab.locator("#entry").press("Enter")


def tagged(tag, name="neighbour"):
    return CIF.replace("data_neighbour", f"data_{name}\n{tag}")


@play.browser
def test_ccdc_chooses_the_matching_block_and_remembers_only_on_request(page):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    lookup(page, "CCDC 2222222")
    expect(page.locator("#official")).to_have_attribute(
        "href",
        "https://www.ccdc.cam.ac.uk/services/structures?pid=ccdc:2222222&sid=SciVector",
    )
    first = tagged("_database_code_depnum_ccdc_archive 'CCDC 1111111'")
    second = tagged(
        "_database_code_depnum_ccdc_archive 'CCDC 2222222'\n"
        "_audit_block_doi 10.5517/ccdc.test",
        "second",
    )
    upload(page, first)
    expect(page.locator("#result")).to_contain_text("does not contain")
    expect(page.locator("#subject")).to_have_text("Aspirin")
    upload(page, first + second)
    expect(page.locator("#specimen")).to_have_value("1")
    expect(page.locator("#code")).to_have_text("CCDC 2222222")
    page.reload()
    lookup(page, "CCDC 2222222")
    expect(page.locator("#official")).to_be_visible()
    upload(page, first + second)
    page.locator("#saved").click()
    page.locator("#remember").click()
    expect(page.locator("#savedList div")).to_have_count(1)
    page.reload()
    lookup(page, "https://doi.org/10.5517/CCDC.TEST")
    expect(page.locator("#specimen")).to_have_value("1")
    lookup(page, "1111111")
    expect(page.locator("#code")).to_have_text("CCDC 1111111")
    page.locator("#saved").click()
    page.locator("#savedList button").last.click()
    expect(page.locator("#savedList div")).to_have_count(0)
    page.reload()
    lookup(page, "CCDC 2222222")
    expect(page.locator("#official")).to_be_visible()


@play.browser
def test_cod_id_lookup_and_mismatches(page):
    from playwright.sync_api import expect

    calls = []
    row = {"file": 2006278, "cif_text": tagged("_cod_database_code 2006278")}

    def mirror(route):
        calls.append(route.request.url)
        route.fulfill(
            json={"rows": [{"row": row, "truncated_cells": []}]},
            headers={"Access-Control-Allow-Origin": "https://nigmat-future.github.io"},
        )

    page.route("https://datasets-server.huggingface.co/**", mirror)
    page.goto(play.ORIGIN + "crystals.html")
    for code, name in (
        ("2300557", "Sucrose"),
        ("4501704", "Benzene"),
        ("7050900", "Aspirin"),
        ("7050897", "Aspirin"),
    ):
        lookup(page, code)
        expect(page.locator("#subject")).to_have_text(name)
        expect(page.locator("#code")).to_have_text("COD " + code)
    for invalid in ("COD 123", "https://example.com/test.cif", "10.1234/paper"):
        lookup(page, invalid)
        expect(page.locator("#result")).to_contain_text("seven-digit")
        expect(page.locator("#official")).to_be_hidden()
    assert not calls
    lookup(page, "COD 2006278")
    expect(page.locator("#code")).to_have_text("COD 2006278")
    assert len(calls) == 1 and calls[0].endswith("&offset=13925&length=1")
    page.locator(".look").last.click()
    page.locator("#stage").press("ArrowUp")
    lookup(page, "COD 2006278")
    expect(page.locator("#result")).to_contain_text("already open")
    assert len(calls) == 1
    lookup(page, "COD 2001546")
    expect(page.locator("#result")).to_contain_text("mismatched")
    row["file"] = 2001546
    lookup(page, "COD 2001546")
    expect(page.locator("#result")).to_contain_text("does not contain")
    expect(page.locator("#code")).to_have_text("COD 2006278")
    expect(page.locator(".look[aria-pressed=true] span")).to_have_text("Soft clay")
    lookup(page, "COD 9999999")
    expect(page.locator("#result")).to_contain_text("outside")
    page.locator("#useCCDC").click()
    expect(page.locator("#database")).to_have_value("CCDC")
    expect(page.locator("#official")).to_contain_text("Open CCDC")
    assert len(calls) == 3


@play.browser
def test_studio_requests_only_the_public_number(studio_page, monkeypatch):
    from playwright.sync_api import expect
    from studio import crystal

    calls = []

    def fetch(code):
        calls.append(code)
        return tagged("_cod_database_code " + code)

    monkeypatch.setattr(crystal, "fetch_cod", fetch)
    p = studio_page
    expect(p.locator("#spinner")).to_be_hidden()
    p.locator("button[data-panel=files]").last.click()
    p.get_by_role("button", name="Crystal structure · CIF").click()
    editor = p.locator('dialog[aria-label="Crystal drawing"]')
    lookup(editor, "CCDC 2006278")
    expect(editor.locator("#official")).to_be_visible()
    assert not calls
    lookup(editor, "COD 2006278")
    expect(editor.locator("#code")).to_have_text("COD 2006278")
    expect(editor.locator("#saved")).to_be_hidden()
    assert calls == ["2006278"]


def test_cod_transport_matches_the_requested_record(monkeypatch):
    from io import BytesIO

    import pytest
    from studio.crystal import MAX_CIF, fetch_cod
    from studio.state import EditError

    body = tagged("_cod_database_code 2006278").encode()
    calls = []

    class Response(BytesIO):
        length = len(body)
        status = 200

    class Connection:
        def __init__(self, host, **kwargs):
            assert host == "www.crystallography.net" and kwargs["timeout"] <= 30

        def request(self, method, path, **kwargs):
            calls.append((method, path))

        def getresponse(self):
            return Response(body)

        def close(self):
            pass

    monkeypatch.setattr("http.client.HTTPSConnection", Connection)
    for value in [
        "CCDC 1234567",
        "foo",
        "1234567/other",
        "2006278\n",
        "０００１２３４",
    ]:
        with pytest.raises(EditError):
            fetch_cod(value)
    assert not calls
    assert fetch_cod("2006278") == body.decode()
    assert calls == [("GET", "/cod/2006278.cif")]
    with pytest.raises(EditError, match="match"):
        fetch_cod("2006279")
    Response.length = MAX_CIF + 1
    with pytest.raises(EditError, match="16 MiB"):
        fetch_cod("2006278")
    Response.status = 302
    with pytest.raises(EditError, match="302"):
        fetch_cod("2006278")
