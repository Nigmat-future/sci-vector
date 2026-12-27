"""Linked plates use the same CIF projection for hits, UI, export and reopening."""

import json
import xml.etree.ElementTree as ET
from hashlib import sha256

import pytest
import test_desktop_flow as desktop
import test_play_molecules as play
from harness.graph import load_graph
from pptx import Presentation
from pydantic import ValidationError
from pypdf import PdfReader
from studio.crystal import LinkedViews
from studio.delivery import deliver, sync
from studio.history import index
from test_crystals import CIF, upload

page = play.page
studio_page = desktop.page


def test_selection_schema():
    data = {
        "site": {"label": "O1", "position": [0.5, 0.6, 0.7], "offset": [0, -1, 0]},
        "scope": "instance",
        "cell": 1,
        "width": 183,
    }
    assert LinkedViews.model_validate(data).site.offset == (0, -1, 0)
    for change in (
        {"cell": 2},
        {"width": 90},
        {"scope": "guess"},
        {"site": dict(data["site"], position=[0, 0, 1])},
        {"site": dict(data["site"], offset=[0, 0, 0.2])},
    ):
        with pytest.raises(ValidationError):
            LinkedViews.model_validate({**data, **change})


def option(host, setting, value):
    host.locator(f'[data-setting="{setting}"][data-value="{value}"]').click()


def site(host, view, label):
    return host.locator(f'#linkedArt [data-view="{view}"][data-site="{label}"]')


def exact(host):
    return host.locator('#linkedArt [data-exact="true"]').evaluate_all(
        "nodes=>nodes.map(n=>n.dataset.view)"
    )


@play.browser
def test_three_views_follow_instances_and_copies(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    page.locator("#linkSites").click()
    expect(page.locator("#linkName")).to_have_text("O1")
    expect(page.locator("#linkCounts")).to_contain_text("Absent · 12 copies")
    assert exact(page) == ["molecule", "thermal"]
    assert site(page, "packing", "O1").count() == 12

    # The plate, not a cached overlay, carries the marks.
    def rings():
        return page.locator('#linkedArt #packing path[stroke="#416877" i]').count()

    assert rings() == 12
    option(page, "scope", "instance")
    assert rings() == 0
    option(page, "cell", 1)
    assert exact(page) == ["molecule", "thermal", "packing"]
    option(page, "scope", "all")
    assert rings() == 11
    site(page, "thermal", "O3").click()
    expect(page.locator("#linkName")).to_have_text("O3")
    page.locator("#linkUndo").click()
    expect(page.locator("#linkName")).to_have_text("O1")
    page.locator("#linkRedo").click()
    expect(page.locator("#linkName")).to_have_text("O3")
    option(page, "cell", 0)
    site(page, "packing", "O1").first.click()
    assert exact(page) == ["packing"]
    option(page, "cell", 1)
    assert exact(page) == []
    expect(page.locator("#linkedSite option:checked")).to_contain_text("outside")
    option(page, "cell", 0)
    assert exact(page) == ["packing"]
    site(page, "molecule", "O1").click()
    assert exact(page) == ["molecule", "thermal"]
    for mm in (89, 183):
        option(page, "width", mm)
        for fmt in ("json", "pptx", "svg"):
            page.locator("#save summary").click()
            with page.expect_download() as download:
                page.locator("[data-fmt=" + fmt + "]").click()
            download.value.save_as(tmp_path / ("linked." + fmt))
        pres = Presentation(tmp_path / "linked.pptx")
        assert pres.slide_width == mm * 36000
        assert (
            ET.parse(tmp_path / "linked.svg").getroot().get("width") == str(mm) + "mm"
        )
        graph = load_graph(tmp_path / "linked.json")
        assert graph.w == mm * 10
        assert len(pres.slides[0].shapes) == len(graph.layers)
        assert [obj.id for obj in graph.layers if obj.role == "node"] == [
            "molecule",
            "thermal",
            "packing",
        ]
    page.set_viewport_size({"width": 390, "height": 820})
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    page.locator("#linkSites").click()
    expect(page.locator("#stage")).to_be_visible()
    expect(page.locator("#after .art [id^=site-]")).to_have_count(13)


@play.browser
def test_changing_source_and_missing_displacement_data(page):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "crystals.html")
    page.locator("#linkSites").click()
    option(page, "cell", 1)
    upload(page, CIF + CIF.replace("neighbour", "other").replace("C1", "F1"))
    expect(page.locator("#code")).to_have_text("data_neighbour")
    expect(page.locator("#linkedTools")).to_be_hidden()
    page.locator("#linkSites").click()
    expect(page.locator("#note")).to_contain_text("No thermal view")
    assert page.locator("#linkedArt #thermal").count() == 0
    expect(page.locator("#linkName")).to_have_text("C1")
    page.locator("#specimen").select_option("1")
    expect(page.locator("#linkedTools")).to_be_hidden()
    page.locator("#linkSites").click()
    expect(page.locator("#linkName")).to_have_text("F1")
    expect(page.locator("#linkUndo")).to_be_disabled()
    expect(page.locator('[data-setting=cell][data-value="0"]')).to_have_attribute(
        "aria-pressed", "true"
    )


@play.browser
def test_saved_plate_reopens_and_office_round_trip(studio_page, tmp_path):
    from playwright.sync_api import expect

    p = studio_page
    expect(p.locator("#spinner")).to_be_hidden()
    p.locator("button[data-panel=files]").last.click()
    p.get_by_role("button", name="Crystal structure · CIF").click()
    editor = p.locator('dialog[aria-label="Crystal drawing"]')
    editor.locator("#linkSites").click()
    option(editor, "scope", "instance")
    option(editor, "cell", 1)
    site(editor, "thermal", "O3").click()
    reopen = p.get_by_role("button", name="Change crystal style or view")
    visited = set()
    for mm in (183, 89):
        option(editor, "width", mm)
        editor.locator("#commit").click()
        expect(editor).to_be_hidden(timeout=30000)
        expect(reopen).to_be_visible()
        (metadata,) = set(tmp_path.glob("*/structure.json")) - visited
        visited.add(metadata)
        saved = json.loads(metadata.read_text("utf8"))
        folder = metadata.parent
        assert (
            saved["sha256"]
            == sha256((folder / "structure.cif").read_bytes()).hexdigest()
        )
        pin = saved["settings"]["linked"]
        assert pin["site"]["label"] == "O3" and pin["scope"] == "instance"
        assert pin["width"] == mm and pin["cell"] == 1
        files = tmp_path / str(mm)
        deliver(folder, files)
        doc = Presentation(files / "figure.pptx")
        assert doc.slide_width == mm * 36000
        assert (
            abs(
                float(PdfReader(files / "figure.pdf").pages[0].mediabox.width)
                * 25.4
                / 72
                - mm
            )
            < 0.001
        )
        assert ET.parse(files / "figure.svg").getroot().get("width") == str(mm) + "mm"
        assert (files / "figure.png").read_bytes().startswith(b"\x89PNG")
        p.reload()
        reopen.click()
        expect(editor.locator("#linkName")).to_have_text("O3")
        assert exact(editor) == ["molecule", "thermal", "packing"]
        expect(
            editor.locator("[data-setting=scope][data-value=instance]")
        ).to_have_attribute("aria-pressed", "true")
        # A manual edit must move the target rings with their panel and
        # preserve all other groups when compared with the export baseline.
        if mm == 89:
            packed = next(
                s for s in doc.slides[0].shapes if s.name.startswith("packing ")
            )
            assert any(o.name == "Instance pin" for o in packed.shapes)
            packed.left += 12700
            doc.save(files / "moved.pptx")
            sync(folder, files / "moved.pptx", expected=1)
            assert set(index(folder).current.changed) == {"packing"}


@pytest.mark.parametrize(
    "mm,height,office_size",
    [(89, 147, (3203575, 5292725)), (183, 129, (6588125, 4643438))],
)
def test_powerpoint_page_rounding_is_not_a_paper_edit(
    tmp_path, mm, height, office_size
):
    """Desktop PowerPoint saves these EMU pairs without moving any shapes."""
    from harness.graph import Graph
    from harness.scene import Box, Scene
    from studio.crystal import FORMAT
    from studio.history import directory, start
    from studio.state import EditError, Sheet

    project, files = tmp_path / "plate", tmp_path / "out"
    scene = Scene(mm * 10, height * 10, "Linked views")
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, scene.w, scene.h), "FAFAF8")
    scene.layer("packing", "node", "Packing").oval(400, 410, 20, 20, "415973")
    start(
        project, Sheet(graph=Graph.model_validate(scene), locked=frozenset({"paper"}))
    )
    linked = {
        "site": {"label": "O1", "position": [0, 0, 0], "offset": [0, 0, 0]},
        "scope": "instance",
        "cell": 0,
        "width": mm,
    }
    (project / "structure.json").write_text(
        json.dumps({"format": FORMAT, "settings": {"linked": linked}}), encoding="utf8"
    )
    deliver(project, files)
    doc = Presentation(files / "figure.pptx")
    doc.slide_width, doc.slide_height = office_size
    manual = files / "manual.pptx"
    doc.save(manual)
    with pytest.raises(EditError, match="No supported PowerPoint changes"):
        sync(project, manual, expected=1)
    doc.slide_height += 12700
    doc.save(manual)
    with pytest.raises(EditError, match="dimensions changed"):
        sync(project, manual, expected=1)
    doc.slide_height = office_size[1]
    paper, packing = doc.slides[0].shapes
    paper.left += 12700
    doc.save(manual)
    with pytest.raises(EditError, match="locked objects: paper"):
        sync(project, manual, expected=1)
    paper.left -= 12700
    packing.left += 25400
    doc.save(manual)
    assert set(sync(project, manual, expected=1).current.changed) == {"packing"}
    assert (directory(project, 2) / "source.pptx").read_bytes() == manual.read_bytes()
    deliver(project, tmp_path / "second")
    again = Presentation(tmp_path / "second/figure.pptx")
    again.slides[0].shapes[1].top += 12700
    again.save(manual)
    assert set(sync(project, manual, expected=2).current.changed) == {"packing"}
