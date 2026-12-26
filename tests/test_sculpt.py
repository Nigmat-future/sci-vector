"""Sculpted scenes: the fields, the light, the paths and what the review can catch."""

from __future__ import annotations

import json
import re
import sys
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1] / "sci-vector"
sys.path.insert(0, str(ROOT / "scripts"))

from harness.exports import render_png, svg_text
from harness.graph import Graph
from sci_vector import main
from sculpt import (
    Cloud,
    Part,
    ball,
    bore,
    cli,
    cloud,
    critic,
    egg,
    merge,
    protein,
    smin,
    spline,
    wash,
    wave,
)
from sculpt.cli import READY, load
from sculpt.critic import closeups, review
from sculpt.march import (
    EMPTY,
    SUN,
    Eye,
    Lamp,
    Sheet,
    blur,
    blur_surface,
    frame,
    march,
    recess,
    surface_batches,
    walk,
)
from sculpt.wash import INKS, back_to_front, draw, fit, overlaps


def quiet(_):
    pass


def eye(size=160, span=6):
    return Eye(frame(0, 0), np.zeros(3), span / size, size, size)


def ground(r=1.0):
    return Part(
        "ball", "Ball", "coral", lambda p: ball(p, (0, 0, 0), r), ((-r,) * 3, (r,) * 3)
    )


def test_rays_meet_a_ball_where_they_should():
    sheet = march(ground(), eye())
    z = np.full((160, 160), EMPTY)
    z[sheet.at] = sheet.z
    assert z[80, 80] == pytest.approx(1, abs=0.01)
    assert z[80, 101] == pytest.approx(np.sqrt(1 - (21.5 * 6 / 160) ** 2), abs=0.02)
    assert z[80, 120] < EMPTY / 2
    middle = sheet.n[80 - sheet.box[1], 80 - sheet.box[0]]
    assert middle @ (0, -1, 0) == pytest.approx(1, abs=0.01)


def test_walk_keeps_ray_indices_when_hits_and_misses_drop_out():
    part, view = ground(), eye()
    x = np.array([80, 85, 120, 72, 104, 81])
    y = np.full_like(x, 80)
    start = np.float32([EMPTY, 3, 2, 0.5, 1.5, 2])
    expected = [
        walk(part, view, x[i : i + 1], y[i : i + 1], t, -2, 0.004, 0.004)[0]
        for i, t in enumerate(start)
    ]
    assert expected[0] == expected[2] == EMPTY and expected[3] == 0.5
    np.testing.assert_array_equal(
        walk(part, view, x, y, start, -2, 0.004, 0.004), expected
    )


def test_fixed_wave_seeds_repeat_but_generators_advance():
    p = np.float32([[1, 2, 3], [0.3, -0.5, 0.6]])
    for size, seed in [(2.4, 3), (1.2, 3), (1.2, 4), (2.4, 3)]:
        rng = np.random.default_rng(seed)
        fixed = wave(p, size, seed)
        np.testing.assert_array_equal(fixed, wave(p, size, rng))
        assert not np.array_equal(fixed, wave(p, size, rng))


def test_sparse_lighting_matches_the_whole_grid_across_empty_rows(monkeypatch):
    # An empty band, many surface pixels, and a lone pixel at the bottom.
    h, w = 240, 300
    y, x = np.mgrid[:h, :w]
    mask = (y >= 80) & (y < 160) & (x % 3 != 0)
    mask[-1, -1] = True
    part = ground()
    view = Eye(frame(17, 32), np.zeros(3), 0.012, 320, 260)
    lamp = Lamp([part], SUN, size=120)
    p = view.rays(x + 7, y + 9)
    dense = lamp.on(p)
    sparse = np.zeros_like(dense)
    for band, at, spin in surface_batches(mask, 5):
        sparse[band][at] = lamp.on(p[band], at=at, spin=spin)
    assert np.any(sparse)
    np.testing.assert_array_equal(sparse, np.where(mask, dense, 0))

    rng = np.random.default_rng(7)
    depth = rng.uniform(-0.3, 0.3, (view.h, view.w)).astype(np.float32)
    z = np.where(mask, 0, EMPTY).astype(np.float32)
    n = (mask[..., None] * view.basis[2]).astype(np.float32)
    sheet = Sheet(part, (7, 9, w + 7, h + 9), z, n)
    batched = recess(sheet, depth, view, 0.32)

    def whole_grid(mask, seed):
        spin = np.random.default_rng(seed).uniform(0, 2 * np.pi, mask.shape)
        yield slice(0, len(mask)), (y, x), spin.astype(np.float32)

    monkeypatch.setattr("sculpt.march.surface_batches", whole_grid)
    assert np.any(batched)
    np.testing.assert_array_equal(batched, recess(sheet, depth, view, 0.32))


def test_surface_blur_reuses_the_buffer_and_keeps_holes_empty():
    rng = np.random.default_rng(17)
    mask = rng.random((145, 103)) > 0.3
    mask[30:80] = False
    values = rng.random(mask.shape, dtype=np.float32) * mask
    expected = blur(values, 2.1) / np.maximum(1e-3, blur(mask.astype(np.float32), 2.1))
    blur_surface(values, mask, 2.1)
    np.testing.assert_array_equal(values, np.where(mask, expected, 0))


def test_banded_lighting_and_grain_match_the_whole_sheet(monkeypatch):
    part = ground()
    view = Eye(frame(15, 27), np.zeros(3), 0.016, 189, 147)
    sheet = march(part, view)
    lamp = Lamp([part], SUN, size=120)
    depth = np.full((view.h, view.w), EMPTY, np.float32)
    depth[sheet.at] = sheet.z
    page = wash.Page(1.6, sheet.box)
    wash.light(sheet, depth, view, lamp, 0.4)
    values, grain = sheet.value.copy(), page.grain(3)
    assert wash.paint(sheet, sheet.z > EMPTY / 2, 1.6, 3)
    np.testing.assert_array_equal(sheet.value, values)

    monkeypatch.setattr(wash, "bands", lambda h: [slice(0, h)])
    wash.light(sheet, depth, view, lamp, 0.4)
    np.testing.assert_array_equal(sheet.value, values)
    np.testing.assert_array_equal(page.grain(3), grain)


def test_flat_face_breaks_ties_like_sorted_triples_and_ignores_hidden_normals():
    n = np.zeros((131, 9, 3), np.float32)
    n[:, :2, 1] = 1
    n[:, 2:4, 0] = -1
    n[:, 4:, 2] = 1
    seen = np.ones(n.shape[:2], bool)
    seen[:, 4:] = False
    sheet = Sheet(
        ground(), (0, 0, 9, 131), np.zeros_like(seen, np.float32), n, seen=seen
    )
    keys, count = np.unique(
        np.round(n[seen] * 40).astype(int), axis=0, return_counts=True
    )
    expected = seen & (np.abs(n - keys[count.argmax()] / 40).max(-1) < 0.03)
    np.testing.assert_array_equal(critic._flat_face(sheet), expected)
    assert seen[:, :4].all()


@pytest.mark.parametrize("shape", [(129, 97), (39, 29), (103, 78)])
def test_banded_lab_conversion_keeps_transparency_and_the_last_row(shape):
    rgba = np.random.default_rng(9).integers(256, size=(129, 97, 4), dtype=np.uint8)
    output = BytesIO()
    Image.fromarray(rgba).save(output, "PNG")
    png = output.getvalue()
    rgb = np.asarray(critic._opaque(png), np.float32) / 255
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    full = cv2.resize(lab, shape[::-1], interpolation=cv2.INTER_AREA)
    np.testing.assert_array_equal(critic._colour_channels(png, shape), full[..., 1:])


def test_carving_exposes_a_marked_flat_face():
    part = ground()
    part.carve = lambda p: -p[:, 1]
    sheet = march(part, eye())
    row, col = 80 - sheet.box[1], 80 - sheet.box[0]
    assert sheet.z[row, col] == pytest.approx(0, abs=0.01)
    assert sheet.cut[row, col]


def test_a_sampled_line_is_a_smooth_tube_and_beads_stay_apart():
    line = np.column_stack([np.linspace(-1, 1, 21), np.zeros(21), np.zeros(21)])
    p = np.column_stack(
        [np.linspace(-0.9, 0.9, 200), np.full(200, 0.4), np.zeros(200)]
    ).astype(np.float32)
    assert np.ptp(Cloud(line, 0.2)(p)) < 1e-3
    beads = Cloud(line[::5], 0.1)
    assert beads(np.float32([[0.25, 0, 0]]))[0] == pytest.approx(0.15, abs=1e-3)


def test_fillets_pieces_and_open_ends():
    p = np.float32([[0, 0, 0], [3, 0, 0]])
    a, b = ball(p, (-1, 0, 0), 1), ball(p, (1, 0, 0), 1)
    assert smin(a, b, 0.4)[0] < min(a[0], b[0])
    assert merge(a, b)[1].tolist() == [0, 1]
    line = spline([(0, 0, 0), (2, 0, 0)], 0.05)
    carve, pick = bore(line, 0.3)
    assert carve(np.float32([[0.2, 0, 0]]))[0] > 0  # Hollow just inside the mouth.
    assert carve(np.float32([[0.2, 0, 0.28]]))[0] < 0  # The wall is kept.
    assert pick(np.float32([[0.2, 0, 0.0]]))[0] == 1


def pictured(parts, **more):
    plan = (
        dict(title="Study", parts=parts, span=8, floor=-1.4, scale=0.4, log=quiet)
        | more
    )
    scene, sheets, view = draw(**plan)
    png = render_png(svg_text(scene), scene.w)
    return scene, {
        n["check"]: n for n in review(scene, sheets, view, plan["floor"], png)
    }


def test_the_review_tells_eggs_and_stickers_from_forms():
    bare = [
        Part(
            f"egg-{i}",
            "Egg",
            "coral",
            lambda p: egg(p, (1.2, 0.9, 0.9)),
            ((-1.3,) * 3, (1.3,) * 3),
            at=(2.7 * i - 2.7, 0, 0.6),
        )
        for i in range(3)
    ]
    _, notes = pictured(bare)
    assert not notes["bare ellipsoids"]["ok"]
    assert notes["floating parts"]["value"] == ["egg-0", "egg-1", "egg-2"]
    lumpy = [
        protein(
            f"p-{i}",
            "Protein",
            (2.7 * i - 2.7, 0, -0.35),
            1.0,
            "violet",
            seed=i,
            lobes=11,
        )
        for i in range(3)
    ]
    scene, notes = pictured(lumpy)
    assert notes["bare ellipsoids"]["ok"] and notes["floating parts"]["ok"]
    Graph.model_validate(scene)
    assert "<image" not in svg_text(scene) and "Gradient" not in svg_text(scene)
    assert {x.id for x in scene.layers} == {"paper", "shadow", "p-0", "p-1", "p-2"}


def test_fine_beads_are_painted_over_the_part_they_sit_on():
    block = Part(
        "block",
        "Block",
        "shell",
        lambda p: ball(p, (0, 0, 0), 1.5),
        ((-1.5,) * 3, (1.5,) * 3),
    )
    dots = np.array([(np.sin(a), -1.0, np.cos(a)) for a in np.linspace(0, 6, 14)])
    scene, _ = pictured([cloud("dots", "Dots", dots * 1.06, 0.12, "coral"), block])
    order = [x.id for x in scene.layers]
    assert order.index("dots") > order.index("block")


@pytest.mark.parametrize("name", READY)
def test_ready_subjects_describe_a_whole_scene(name):
    plan = load(name)
    ids = [p.id for p in plan["parts"]]
    assert len(ids) == len(set(ids)) >= 10
    for p in plan["parts"]:
        for ink in (p.ink, *(i for _, i in p.inks)):
            assert ink in INKS or re.fullmatch(r"([0-9A-F]{6} ){2,}[0-9A-F]{6}", ink)
        # Extra light may be given for the first inks only.
        assert len(p.lift) == 1 + len(p.inks)


def test_a_wall_seen_almost_edge_on_has_no_holes():
    def slab(p):
        return np.abs(p[:, 2]) - 0.05

    ends = ((-3, -3, -0.05), (3, 3, 0.05))
    part = Part("wall", "Wall", "coral", slab, ends, relax=0.6)
    tilt, step = np.radians(1.5), 1 / 300
    sheet = march(part, Eye(frame(0, 1.5), np.zeros(3), step, 120, 120))
    rows = (sheet.z > EMPTY / 2).all(1).sum()
    assert rows * step == pytest.approx(6 * np.sin(tilt) + 0.1 * np.cos(tilt), rel=0.03)


def test_a_copy_of_a_ready_subject_can_be_changed(tmp_path):
    source = ROOT / "scripts/sculpt/subjects/vesicle.py"
    text = source.read_text(encoding="utf-8")
    copy = tmp_path / "mine.py"
    copy.write_text(text.replace('"coral"', '"steel"'), encoding="utf-8")
    inks = {p.id: p.ink for p in load(str(copy))["parts"]}
    assert INKS[load("vesicle")["parts"][-2].ink] == INKS["coral"]
    assert INKS[inks["cargo-6"]] == INKS["steel"]


def test_wrong_ids_and_files_stop_early():
    with pytest.raises(ValueError, match="own id"):
        draw("Twice", [ground(), ground()], log=quiet)
    with pytest.raises(ValueError, match="build"):
        load("nothing.txt")


def test_the_example_in_the_guide_draws(tmp_path, monkeypatch, capsys):
    guide = (ROOT / "references/sculpt.md").read_text(encoding="utf-8")
    subject = tmp_path / "sac.py"
    subject.write_text(
        re.search(r"```python\n(.*?)```", guide, re.S)[1], encoding="utf-8"
    )
    out = tmp_path / "draft"
    monkeypatch.setattr(
        sys,
        "argv",
        ["sci_vector.py", "sculpt", str(subject), "--draft", "-o", str(out)],
    )
    assert not main()
    assert json.loads(capsys.readouterr().out)["look_at"]
    assert {f.name for f in out.iterdir()} == {
        "figure.png",
        "closeups.png",
        "report.json",
    }
    # Every ink the guide names exists.
    named = re.search(r"Inks, dark to light: (.*)", guide)[1]
    words = {w for group in re.findall(r"`([a-z ]+)`", named) for w in group.split()}
    assert len(words) > 30 and words <= set(INKS)


def test_a_subject_without_a_camera_fills_the_page():
    part = ground()
    part.at = np.array([5.0, 2.0, -1.0])
    basis = frame(25, 40)
    span, target = fit([part], basis, 400, 300)
    assert span == pytest.approx(2 / 0.84, rel=0.03)
    assert (basis @ (np.array(target) - part.at))[:2] == pytest.approx([0, 0], abs=0.03)
    # With a chosen target the farthest edge decides.
    wider, _ = fit([part], basis, 400, 300, target=part.at + basis[1])
    assert wider == pytest.approx(4 / 0.84, rel=0.03)


def test_colours_may_be_a_list_and_open_sides_are_not_a_fault():
    part = Part("a", "A", ["#7E2E20", "#D8805E", "#FAE0CC"], ground().f, ground().box)
    assert part.ink == "7E2E20 D8805E FAE0CC"
    scene, sheets, view = draw("Study", [part], span=1.6, scale=0.3, log=quiet)
    png = render_png(svg_text(scene), scene.w)
    for sides, ok in ((), False), (cli.SIDES, True):
        notes = {
            n["check"]: n["ok"] for n in review(scene, sheets, view, None, png, sides)
        }
        assert notes["framing"] is ok


def test_a_failed_powerpoint_test_keeps_the_drawing(tmp_path, monkeypatch, capsys):
    from harness import gate

    subject = tmp_path / "one.py"
    subject.write_text(
        "from sculpt import Part, ball\n"
        "def build():\n"
        "    f = lambda p: ball(p, (0, 0, 0), 1)\n"
        "    return dict(title='One', w=320, h=240, parts=[Part('a', 'A', 'coral', f, ((-1,) * 3, (1,) * 3))])\n"
    )
    answers = [AttributeError("<unknown>.Open"), dict(application="PowerPoint")]

    def office(scene, folder):
        assert (folder / "figure.pptx").is_file() and scene.layers
        if isinstance(answer := answers.pop(0), Exception):
            raise answer
        return answer

    monkeypatch.setattr(gate, "verify_office", office)
    out = tmp_path / "out"

    def call(*args):
        monkeypatch.setattr(sys, "argv", ["sci_vector", "sculpt", *map(str, args)])
        return main()

    assert call(subject, "--verify", "-o", out) == 1
    report = json.loads((out / "report.json").read_text("utf-8"))
    assert not report["office"]["ok"] and "Open" in report["office"]["error"]
    drawn = (out / "figure.pptx").read_bytes()
    assert call(out, "--verify") == 0
    report = json.loads((out / "report.json").read_text("utf-8"))
    assert report["office"]["ok"] and report["parts"]
    assert (out / "figure.pptx").read_bytes() == drawn
    assert call(subject, "--draft", "--only", "b", "-o", tmp_path / "no")
    assert "No part is called b. Use: a." in capsys.readouterr().err


def test_closeups_of_a_transparent_drawing_stay_on_white(tmp_path):
    plan = dict(span=4, scale=0.3, paper=None, log=quiet)
    scene, sheets, view = draw("Study", [ground()], **plan)
    closeups(
        render_png(svg_text(scene), scene.w), sheets, view, tmp_path / "c.png", ["ball"]
    )
    assert Image.open(tmp_path / "c.png").getpixel((4, 4)) == (255, 255, 255)


@pytest.mark.parametrize("name", ["vesicle", "tissue"])
def test_moving_a_part_leaves_no_large_hole(name):
    plan = load(name)
    basis = frame(plan["azimuth"], plan["elevation"])
    view = Eye(basis, np.array(plan["target"], float), plan["span"] / 240, 320, 240)
    sheets = [s for p in plan["parts"] if (s := march(p, view)) is not None]
    over, order = overlaps(sheets), back_to_front(sheets)
    assert sorted(order) == list(range(len(sheets)))
    for k, i in enumerate(order):
        size = (sheets[i].z > EMPTY / 2).sum()
        cut = over[i, order[k + 1 :]].max(initial=0)
        assert size < 60 or cut < 0.4 * size, sheets[i].part.id
