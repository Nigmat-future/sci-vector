"""Visibility comes from the final depth buffer, independent of layer order."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import test_desktop_flow
import test_workbench

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))

from quick import PROFILES, recommend
from spatial.examples import EXAMPLES, oval
from spatial.geometry import frame
from spatial.model import Camera, Cut, Extrusion, Light, Recipe
from spatial.render import draw
from spatial.visibility import MIN_PIXELS

page = test_desktop_flow.page
local = test_workbench.local
RAW = {"Content-Type": "application/octet-stream"}


@pytest.mark.parametrize("key", EXAMPLES)
@pytest.mark.parametrize("purpose", PROFILES)
def test_starters_are_readable_without_moving_objects(key, purpose):
    original = EXAMPLES[key]()
    decision = recommend(original, purpose, use_finish=True)
    views = decision["views"]
    assert Recipe.model_validate(decision["recipe"]).items == original.items
    checked = views if key == "cell" else [views[decision["selected"]]]
    assert len(views) == 3 and MIN_PIXELS == 24
    for view in checked:
        assert not view.get("error") and not view["missing"]
        assert not view["visibility"]["issues"]


def test_cell_quadrants_and_default_view():
    recipe = EXAMPLES["cell"]()
    beads = [item for item in recipe.items if item.id.startswith("granule-")]
    assert len(beads) == 28
    basis = frame(recipe.cuts[0])
    coords = np.array([item.center for item in beads]) @ basis.T
    assert np.all(coords[:, 2] > recipe.cuts[0].offset)
    for x in (-1, 1):
        for y in (-1, 1):
            assert ((x * coords[:, 0] > 0) & (y * coords[:, 1] > 0)).sum() == 7
    pixels = {}
    _, report = draw(recipe, draft=True, coverage=pixels)
    assert not report["visibility"]["issues"] and min(pixels.values()) >= 24


def buried(case):
    common = {
        "title": "Section test",
        "camera": Camera(azimuth=18, elevation=19, span=10),
        "light": Light(shadows=False),
    }
    bead = oval("bead", "颗粒 5", (0, 1.18, -0.3), (0.42,) * 3, "F7B62C", cut=False)
    if case == 0:
        outer = oval(
            "host",
            "Host",
            (0, 0, 0),
            (3.4, 2.7, 3),
            "A1BAB8",
            rotation=(25, -15, 9),
            scale=1.12,
        )
        bead = bead.model_copy(update={"parent": "host"})
        return Recipe(
            **common,
            items=[outer, bead],
            cuts=[Cut(azimuth=10, elevation=25, offset=0.05)],
        )
    if case == 1:
        prism = Extrusion(
            kind="extrusion",
            id="slab",
            label="Slab",
            thickness=6,
            profile=[(-3, -3), (3, -3), (3, 3), (-3, 3)],
        )
        front = oval(
            "front", "Foreground", (0, -0.86, 0), (1.3,) * 3, "43563B", cut=False
        )
        return Recipe(
            **common, items=[prism, front, bead], cuts=[Cut(azimuth=0, elevation=0)]
        )
    outer = oval("shell", "Host", (0, 0, 0), (3,) * 3, "A1BAB8")
    bead = bead.model_copy(update={"cut": True})
    return Recipe(
        **common,
        items=[outer, bead],
        cuts=[Cut(azimuth=0, elevation=0), Cut(azimuth=90, elevation=0, offset=-0.8)],
    )


@pytest.mark.parametrize("case", range(3))
def test_propose_only_then_confirm(local, case):
    # A rotated, scaled parent, foreground obstruction and a two-plane wedge.
    recipe = buried(case)
    raw = recipe.model_dump_json().encode()
    info = local.post("/api/spatial/preview", content=raw, headers=RAW).json()
    issues = info["visibility"]["issues"]
    assert [(row["id"], row["reason"]) for row in issues] == [("bead", "hidden")]
    assert "颗粒 5 (bead)" in info["visibility"]["message"]
    result = local.post("/api/spatial/surface?item=bead", content=raw, headers=RAW)
    assert result.status_code == 200, result.text[:300]
    proposal = result.json()
    assert "<svg" in proposal["svg"] and not proposal["visibility"]["issues"]
    assert proposal["exempted"] == recipe.items[-1].cut
    moved = Recipe.model_validate(proposal["recipe"])
    assert moved.items[-1].center != recipe.items[-1].center
    assert moved.items[:-1] == recipe.items[:-1]
    assert moved.cuts == recipe.cuts and moved.camera == recipe.camera
    assert not local.get("/api/projects").json()
    saved = local.post(
        "/api/import?kind=json", content=json.dumps(proposal["recipe"]), headers=RAW
    ).json()
    assert "bead" in {o["id"] for o in saved["objects"]}
    assert not any("bead" in warning for warning in saved["warnings"])


def test_tiny_detail_and_intentionally_hidden_subtree(local):
    hidden = oval("off", "Off", (0, 0, 0), (1,) * 3, "DAB012", visible=False)
    child = oval("child", "Hidden child", (0, 0, 0), (1,) * 3, "DAB012", parent="off")
    tiny = oval("tiny", "Small detail", (1, 0, 0), (0.05,) * 3, "BB7711")
    subject = oval("main", "Main", (-1, 0, 0), (0.8,) * 3, "4F7B91")
    recipe = Recipe(title="Details", items=[hidden, child, subject, tiny])
    for draft in (True, False):
        _, record = draw(recipe, draft=draft)
        issues = record["visibility"]["issues"]
        assert [r["id"] for r in issues] == ["tiny"]
        assert issues[0]["draft_pixels"] < MIN_PIXELS
    for query, source in [
        ("tiny", recipe.model_dump_json().encode()),
        ("bad", buried(0).model_dump_json().encode()),
        ("bead", b" " * 1_048_577),
    ]:
        response = local.post(
            "/api/spatial/surface?item=" + query, content=source, headers=RAW
        )
        assert response.status_code == 400
    assert not local.get("/api/projects").json()


def test_view_suggestion_names_hidden_parts_and_preserves_coordinates():
    recipe = buried(0)
    result = recommend(recipe)
    selected = result["views"][result["selected"]]
    assert selected["missing"] == ["bead"]
    assert "颗粒 5" in selected["visibility"]["message"]
    assert Recipe.model_validate(result["recipe"]).items == recipe.items


@test_desktop_flow.pytestmark
def test_locate_cancel_and_copy(page, tmp_path):
    from playwright.sync_api import expect

    raw = buried(0).model_dump_json().encode()
    files = page.locator("nav [data-panel=files]")
    files.click()
    page.locator("input[accept*='.png']").set_input_files(
        {"name": "section.json", "mimeType": "application/json", "buffer": raw}
    )
    expect(page.locator('#art [data-key="host"]')).to_be_visible(timeout=25000)
    (source,) = list(tmp_path.glob("*/scene.json"))
    assert source.read_bytes() == raw
    files.click()
    page.get_by_role("button", name="2.5D scene", exact=True).click()
    modal = page.locator("dialog.spatial")
    modal.get_by_role("button", name="颗粒 5 · bead").click()
    expect(modal.locator(".sp-marker")).to_be_visible()
    expect(modal.get_by_label("Layer name", exact=True)).to_have_value("颗粒 5")
    move = modal.get_by_role("button", name="Move to cut surface")
    move.click()
    review = page.locator("dialog.sp-move")
    expect(review.locator("figure svg")).to_have_count(2, timeout=15000)
    review.get_by_role("button", name="Cancel move").click()
    expect(review).to_have_count(0)
    assert list(tmp_path.glob("*/scene.json")) == [source]
    with page.expect_download() as result:
        modal.get_by_role("button", name="Save recipe").click()
    assert json.loads(result.value.path().read_bytes()) == json.loads(raw)
    page.set_viewport_size({"width": 390, "height": 844})
    move.click()
    confirm = review.get_by_role("button", name="Create moved copy")
    expect(confirm).to_be_visible(timeout=15000)
    assert review.evaluate("d=>d.scrollWidth<=d.clientWidth")
    confirm.click()
    expect(modal).to_have_count(0, timeout=35000)
    expect(page.locator('#art [data-key="bead"]')).to_be_visible(timeout=25000)
    assert source.read_bytes() == raw
    (copy,) = set(tmp_path.glob("*/scene.json")) - {source}
    lineage = json.loads((copy.parent / "lineage.json").read_bytes())
    assert lineage == {"parent": source.parent.name, "revision": 1}
