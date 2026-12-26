"""The depth, paint, interchange and Studio paths must agree about a section."""

from __future__ import annotations

import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from textwrap import dedent
from zipfile import ZipFile

import numpy as np
import pytest
import test_desktop_flow
import test_workbench
from composition.scene import build
from harness.exports import svg_text
from harness.graph import Graph, load_graph
from pptx import Presentation
from spatial.depth import surfaces
from spatial.examples import EXAMPLES, oval
from spatial.geometry import Body, View, frame
from spatial.model import Camera, Cut, Extrusion, Light, Recipe
from spatial.render import draw

local = test_workbench.local
page = test_desktop_flow.page
RAW = {"Content-Type": "application/octet-stream"}


def sphere(**kwargs):
    return oval("shell", "Envelope", (0, 0, 0), (2, 2, 2), "5588AA", **kwargs)


def recipe(*parts, **options):
    return Recipe(
        title="Study",
        camera=Camera(azimuth=0, elevation=0, span=6),
        w=600,
        h=600,
        items=parts or [sphere()],
        **options,
    )


def front(r):
    view = View.camera(r, 301)
    s = next(surfaces(view, [Body.build(r.items[0])], r.cuts))
    z = np.full((301, 301), -np.inf)
    z[s.region] = s.z
    return z


def test_parallel_projection_of_large_point_clouds():
    # Isolate native crashes and stalls so the rest of the suite can still run.
    probe = dedent("""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        import numpy as np
        from spatial.geometry import View

        barrier = Barrier(2)
        def project(seed):
            rng = np.random.default_rng(seed)
            basis, _ = np.linalg.qr(rng.normal(size=(3, 3)))
            view = View(basis, rng.normal(size=3), 0.25, 640, 480)
            points = rng.normal(size=(100_000, 3))
            x, y, z = ((points[:32] - view.origin) @ basis.T).T
            expected = (x * 4 + 319.5, 239.5 - y * 4, z)
            for _ in range(32):
                barrier.wait(timeout=10)
                result = view.project(points)
                np.testing.assert_allclose([a[:32] for a in result], expected, atol=1e-12)

        with ThreadPoolExecutor(2) as pool:
            list(pool.map(project, range(2)))
    """)
    subprocess.run(
        [sys.executable, "-X", "faulthandler", "-c", probe],
        cwd=Path(__file__).resolve().parents[1] / "sci-vector/scripts",
        check=True,
        timeout=40,
    )


def test_cap_shell_and_wedge():
    cut = Cut(azimuth=0, elevation=0)
    assert front(recipe())[150, 150] == pytest.approx(2)
    assert front(recipe(cuts=[cut]))[150, 150] == pytest.approx(0)
    z = front(recipe(sphere(wall=0.5), cuts=[cut]))
    assert z[150, 150] == pytest.approx(-1.5)
    assert z[150, 240] == pytest.approx(0)
    wedge = front(recipe(cuts=[cut, Cut(azimuth=90, elevation=0)]))
    assert wedge[150, 125] > 1.9
    assert wedge[150, 175] == pytest.approx(0)
    assert front(recipe(sphere(cut=False), cuts=[cut]))[150, 150] == pytest.approx(2)


def test_full_ground_and_camera_match_uncached_serial_draw(monkeypatch):
    from spatial import render

    model = Recipe(
        title="Ground",
        w=600,
        h=600,
        camera=Camera(elevation=30, span=7),
        light=Light(ground=-2),
        items=[sphere()],
    )
    actual_coverage, serial_coverage = {}, {}
    actual = draw(model, coverage=actual_coverage)
    assert actual[0].get("shadow").marks
    monkeypatch.setattr(render, "MAX_SAMPLE_BYTES", 0)
    monkeypatch.setattr(render, "SHADOW_ROWS", 4096)
    serial = render.Projection(model, reuse=True)
    assert not serial.samples
    assert actual == render.paint_view(serial, model, serial_coverage)
    assert actual_coverage == serial_coverage


def test_hollow_shell_depth_and_normals_across_strips():
    cut = Cut(azimuth=0, elevation=0)
    r = recipe(sphere(wall=0.5), cuts=[cut])
    view = View.camera(r, 301)
    body = Body.build(r.items[0])
    s = next(surfaces(view, [body], r.cuts))
    depth = next(surfaces(view, [body], r.cuts, depth_only=True))
    np.testing.assert_array_equal(depth.z, s.z)
    np.testing.assert_array_equal(depth.section, s.section)
    radius2 = s.x**2 + s.y**2
    cavity = radius2 < 1.5**2
    rim = (radius2 > 1.5**2) & (radius2 < 2**2)
    z = -np.sqrt(1.5**2 - radius2[cavity])
    np.testing.assert_allclose(s.z[cavity], z, atol=1e-10)
    normal = -np.column_stack([s.x[cavity], -z, s.y[cavity]]) / 1.5
    np.testing.assert_allclose(s.normal[cavity], normal, atol=1e-7)
    assert not s.section[cavity].any() and s.section[rim].all()
    assert np.all(s.z[rim] == 0) and np.all(s.normal[rim] == frame(cut)[2])


def test_concave_prism_caps_and_parallel_rays():
    prism = Extrusion(
        kind="extrusion",
        id="p",
        label="Block",
        rotation=(90, 0, 0),
        profile=[(-2, -2), (2, -2), (2, 2), (0, 2), (0, 0), (-2, 0)],
        thickness=3,
    )
    uncut = front(recipe(prism))
    assert uncut[200, 190] == pytest.approx(1.5)
    assert not np.isfinite(uncut[100, 110])
    cap = front(recipe(prism, cuts=[Cut(azimuth=0, elevation=0, offset=0.25)]))
    assert np.allclose(cap[np.isfinite(uncut)], 0.25)
    with pytest.raises(ValueError):
        Body.build(
            prism.model_copy(update={"profile": [(-2, -1), (2, 1), (2, -1), (-2, 1)]})
        )


@pytest.mark.parametrize("key", list(EXAMPLES))
def test_scene_kit_and_replay(key):
    r = EXAMPLES[key]()
    assert Recipe.model_validate_json(r.model_dump_json()) == r
    assert np.allclose(frame(r.camera) @ frame(r.camera).T, np.eye(3))
    art, source = draw(r, draft=True)
    Graph.model_validate(art)
    assert source["origin"] == "schematic"
    assert any(
        mark.name.startswith("Section") for obj in art.layers for mark in obj.marks
    )
    assert "<image" not in svg_text(art)
    assert len(art.layers) > 5


def test_shadow_and_occlusion_rebuild_after_moving():
    behind = oval("back", "Back", (0, 0, 0), (2, 2, 2), "128564")
    front = oval("front", "Front", (0, -3, 0), (0.5,) * 3, "D58248")
    r = recipe(behind, front, light=Light(azimuth=0, elevation=12))
    a, _ = draw(r, draft=True)
    b, _ = draw(
        recipe(
            behind, front.model_copy(update={"center": (2.2, -3, 0)}), light=r.light
        ),
        draft=True,
    )
    assert a.get("back").marks != b.get("back").marks
    assert a.get("front").bounds != b.get("front").bounds
    r = recipe(behind, front.model_copy(update={"center": (0, 0, 0)}))
    c, source = draw(r, draft=True)
    assert not source["items"][1]["layers"]
    assert [layer.id for layer in c.layers] == ["paper", "back"]


def test_translucent_crossings_and_distinct_finishes():
    r = recipe(
        oval("left", "A", (-0.6, 0, 0), (1.6,) * 3, "58BBAA", opacity=0.45),
        oval("right", "B", (0.6, 0, 0), (1.6,) * 3, "CC5566", opacity=0.60),
    )
    scene, source = draw(r, draft=True)
    Graph.model_validate(scene)
    assert any(len(o["layers"]) == 2 for o in source["items"])
    assert all(
        m.opacity in (0.45, 0.6) for layer in scene.layers[1:] for m in layer.marks
    )
    styles = [
        "etching",
        "cyanotype",
        "gilt",
        "gouache",
        "nacre",
        "paper",
        "porcelain",
        "stipple",
    ]
    assert len(
        {svg_text(draw(recipe(finish=style), draft=True)[0]) for style in styles}
    ) == len(styles)


def test_native_groups_round_trip(tmp_path):
    data = recipe(sphere(wall=0.45), cuts=[Cut(azimuth=0, elevation=0)])
    path = tmp_path / "input.json"
    path.write_bytes(data.model_dump_json().encode())
    out = tmp_path / "set"
    build(path, out, azimuth=12, finish="porcelain")
    assert load_graph(out / "graph.json").layers[-1].id == "shell"
    assert (out / "figure.pdf").read_bytes().startswith(b"%PDF")
    original = Recipe.model_validate_json((out / "scene.json").read_bytes())
    assert original.camera.azimuth == 12 and original.finish == "porcelain"
    assert (
        draw(original)[0].get("shell").marks
        == load_graph(out / "graph.json").scene().get("shell").marks
    )
    with ZipFile(out / "figure.pptx") as z:
        assert not any(name.startswith("ppt/media/") for name in z.namelist())
    deck = Presentation(out / "figure.pptx")
    part = deck.slides[0].shapes[-1]
    assert part.name.startswith("shell") and len(part.shapes) > 1
    x = part.left
    part.left = x + 12700
    copy = BytesIO()
    deck.save(copy)
    assert Presentation(copy).slides[0].shapes[-1].left == x + 12700


@pytest.mark.parametrize(
    "bad",
    [
        {"items": [sphere(), sphere()]},
        {
            "items": [
                {
                    "kind": "mesh",
                    "id": "bad",
                    "label": "Bad",
                    "vertices": [[0, 0, 0]] * 4,
                    "faces": [[0, 1, 2]] * 4,
                }
            ]
        },
        {"camera": {"span": 0}},
        {"cuts": [{}] * 4},
        {"file": "unrelated.json"},
        {"items": [{**sphere().model_dump(), "wall": 2}]},
    ],
)
def test_invalid_inputs(bad):
    with pytest.raises(ValueError):
        Recipe.model_validate({**recipe().model_dump(), **bad})


def test_parent_transform_and_rim_rebuild():
    from spatial.geometry import rim_heads, world_objects

    parent = sphere(rotation=(0, 0, 90), scale=2, wall=0.3, heads=16)
    child = oval("child", "Child", (1, 0, 0), (0.2,) * 3, "BB6725", parent="shell")
    with pytest.raises(ValueError, match="earlier"):
        recipe(child, parent)
    r = recipe(parent, child, cuts=[Cut(azimuth=0, elevation=0, offset=1)])
    (shell, _), (little, axes) = list(world_objects(r))
    assert np.allclose(little.item.center, (0, 2, 0))
    assert np.allclose(axes[0], (0, -0.5, 0))
    beads = list(rim_heads(shell, r.cuts))
    assert len(beads) == 32
    assert all(np.isclose(o.item.center[1], -1) for o in beads)
    assert not list(rim_heads(shell, []))
    assert not list(rim_heads(shell, [Cut(offset=5)]))


def test_private_preview_and_import(local):
    choices = local.get("/api/spatial/examples").json()
    assert choices.keys() == EXAMPLES.keys()
    original = recipe().model_dump_json().encode()
    response = local.post("/api/spatial/preview", content=original, headers=RAW)
    assert response.status_code == 200, response.text[:240]
    assert response.json()["axes"] == [[1, 0, 0], [0, 0, 1]]
    assert local.get("/api/projects").json() == []
    for raw in [b"{}", original + b" " * 1048576, b'{"title":"x","items":[]}']:
        assert (
            local.post("/api/spatial/preview", content=raw, headers=RAW).status_code
            == 400
        )
    project = local.post("/api/import?kind=json", content=original, headers=RAW).json()
    url = "/api/projects/" + project["key"]
    assert project["scene"] and local.get(url + "/scene").content == original
    assert local.get(url + "/scene?spatial=true").json()["items"][0]["heads"] == 0
    assert any(o["id"] == "shell" for o in project["objects"])
    again = local.post(
        "/api/projects/" + project["key"] + "/deliver",
        json={"mode": "office", "expected": 1},
    )
    assert again.status_code == 200


@test_desktop_flow.pytestmark
def test_spatial_controls(page, tmp_path):
    from playwright.sync_api import expect

    page.locator("nav [data-panel=files]").click()
    page.get_by_role("button", name="2.5D scene", exact=True).click()
    modal = page.get_by_role("dialog")
    save = modal.get_by_role("button", name="Create new figure")
    expect(save).to_be_enabled(timeout=30000)
    modal.screenshot(path=tmp_path / "desktop.png")
    modal.get_by_role("slider", name="Azimuth (°)").press("ArrowRight")
    expect(save).to_be_enabled()
    modal.get_by_role("button", name="Section", exact=True).click()
    modal.get_by_role("slider", name="Offset").press("ArrowRight")
    expect(save).to_be_enabled()
    modal.get_by_role("button", name="Light", exact=True).click()
    modal.get_by_label("Cast shadows").uncheck()
    expect(save).to_be_enabled()
    box = modal.locator('[data-object="nucleolus"]').bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 32, y + 12, steps=3)
    page.mouse.up()
    expect(modal.get_by_label("Position X")).to_be_visible()
    expect(save).to_be_enabled()
    with page.expect_download() as download:
        modal.get_by_role("button", name="Save recipe").click()
    captured = json.loads(download.value.path().read_bytes())
    assert captured["camera"]["azimuth"] == 17
    assert captured["cuts"][0]["offset"] == pytest.approx(0.4)
    assert not captured["light"]["shadows"]
    assert captured["items"][3]["center"][0] != -0.34
    page.set_viewport_size({"width": 390, "height": 844})
    expect(save).to_be_visible()
    assert modal.evaluate("d=>d.scrollWidth<=d.clientWidth")
    modal.screenshot(path=tmp_path / "mobile.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    save.click()
    expect(modal).to_have_count(0, timeout=60000)
    expect(page.locator('#art [data-key="nucleus"]')).to_be_visible(timeout=25000)
    page.locator("nav [data-panel=files]").click()
    page.get_by_role("button", name="2.5D scene", exact=True).click()
    expect(modal.get_by_label("Starting scene")).to_have_value("original")
    expect(save).to_be_enabled()
    expect(modal.get_by_role("slider", name="Azimuth (°)")).to_have_value("17")
    menu = modal.get_by_label("Starting scene")
    menu.select_option("new")
    expect(save).to_be_enabled()
    modal.get_by_role("button", name="Object", exact=True).click()
    modal.get_by_label("New part").select_option("extrusion")
    modal.get_by_role("button", name="Add object").click()
    expect(save).to_be_enabled()
    expect(modal.get_by_label("Thickness")).to_be_visible()
    menu.select_option("vesicle")
    expect(save).to_be_enabled()
    modal.get_by_role("button", name="Section", exact=True).click()
    modal.get_by_role("button", name="Add plane").click()
    expect(save).to_be_enabled()
    expect(modal.get_by_text("Plane 2", exact=True)).to_be_visible()
    menu.select_option("new")
    expect(save).to_be_enabled()
    modal.get_by_role("button", name="Object", exact=True).click()
    assert (
        modal.locator("select")
        .filter(has_text="Ellipsoid · part-1")
        .first.locator("option")
        .count()
        == 2
    )
