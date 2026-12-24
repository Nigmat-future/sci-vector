"""Offline object grouping from measured paint, callouts and repeated artwork."""

from __future__ import annotations

import json

import cv2
import numpy as np
from PIL import Image
from reconstruction import correct, reconstruct, select
from reconstruction.grouping import group_paint
from reconstruction.model import Part, State, Stroke, part_id
from reconstruction.scene import assemble
from reconstruction.source import attach_labels


def _drawing(count=1):
    """Separate fine partitions of an irregular, two-paint, outlined glyph."""
    index = np.zeros((195, 70 + count * 155), np.uint16)
    rgb = np.full((*index.shape, 3), 255, np.uint8)
    parts = {}
    for i in range(count):
        x = 105 + 155 * i
        k = 2 * i + 1
        cv2.ellipse(index, (x, 115), (59, 37), 0, 0, 360, k, -1)
        yy, xx = np.nonzero(index == k)
        right = xx > x + 8 * np.sin(yy * 0.09)
        index[yy[right], xx[right]] = k + 1
        rgb[index == k] = (60, 168, 157)
        rgb[index == k + 1] = (238, 147, 68)
        cv2.ellipse(rgb, (x, 115), (57, 35), 0, 0, 360, (32, 34, 48), 4)
        parts[k], parts[k + 1] = Part("paint"), Part("paint")
    rgba = cv2.cvtColor(rgb, cv2.COLOR_RGB2RGBA)
    return State(
        index.shape[::-1],
        "local.png",
        "",
        "",
        rgba,
        rgb.copy(),
        rgb,
        index,
        index.copy(),
        np.zeros_like(index),
        "FFFFFF",
        parts,
        [],
        [],
        [],
        "off",
        False,
        len(parts) + 1,
    )


def _leader(state, x, text):
    word_id = f"label_{len(state.labels) + 1:03d}"
    box = [x - 35, 10, x + 35, 29]
    state.labels.append(
        {
            "id": word_id,
            "box": box,
            "text": text,
            "method": "ocr",
            "size": 14,
            "bold": False,
            "fill": "#333333",
            "x": x - 30,
            "y": 25,
            "confidence": 0.99,
        }
    )
    stroke = Stroke(
        [[(x, 32), (x, 109)]], 2, "#252525", label=tuple(box), tips=[(x, 110)]
    )
    key = state.add(Part("leader", stroke=stroke, lifted=True))
    line = np.s_[32:110, x - 1 : x + 1]
    state.under[line] = state.index[line]
    state.index[line] = key
    return part_id(key)


def _assemble(state):
    group_paint(state)
    attach_labels(state)
    return assemble(state)


def _item(result, point):
    (key,) = select(result, point=point)
    return next(o for o in result.report["objects"] if o["id"] == key)


def test_keyline_clicks_stay_together_without_flattening_the_source(tmp_path):
    state = _drawing()
    atoms = state.atoms.copy()
    leader = _leader(state, 79, "Vesicle")
    result = _assemble(state)
    obj = _item(result, (64, 120))
    assert obj["method"] == "enclosure" and obj["fragments"] == 2
    assert obj["name"] == "Vesicle"
    assert (
        select(result, point=(148, 120))
        == select(result, point=(46, 115))
        == [obj["id"]]
    )
    assert select(result, point=(79, 95)) == [leader]
    assert state.under[95, 79] == obj["index_value"]
    np.testing.assert_array_equal(atoms, state.atoms)
    assert len(result.scene.get(obj["id"]).marks) >= 3
    # The unmodified raster also reconstructs without a supplied partition.
    path = tmp_path / "irregular.png"
    Image.fromarray(state.original).save(path)
    raw = reconstruct(path, ocr=False)
    assert select(raw, point=(64, 120)) == select(raw, point=(148, 120))
    assert select(raw, point=(64, 120))


def test_distinct_leader_tips_and_independent_insets_veto_grouping():
    state = _drawing()
    _leader(state, 75, "Front")
    _leader(state, 138, "Back")
    result = _assemble(state)
    assert _item(result, (68, 120))["name"] == "Front"
    assert _item(result, (129, 120))["name"] == "Back"
    state = _drawing()
    key = state.add(Part("paint"))
    cv2.circle(state.index, (72, 117), 13, key, -1)
    state.atoms = state.index.copy()
    state.rgb[state.index == key] = [101, 99, 157]
    result = _assemble(state)
    assert select(result, point=(72, 117)) != select(result, point=(133, 120))


def test_repeated_design_requires_shape_and_position_not_palette():
    state = _drawing(3)
    _leader(state, 70, "Complex")
    # Same outline and colours, but reversed interiors.
    state.rgb[state.index == 5] = (238, 147, 68)
    state.rgb[state.index == 6] = (60, 168, 157)
    cv2.ellipse(state.rgb, (415, 115), (57, 35), 0, 0, 360, (32, 34, 48), 4)
    result = _assemble(state)
    original = _item(result, (84, 126))
    repeat = _item(result, (255, 126))
    assert repeat["name"] == "Complex" and repeat["name_basis"] == "repeat"
    assert repeat["name_source"] == original["id"] != repeat["id"]
    assert repeat["needs_review"] and not repeat["labels"]
    assert _item(result, (415, 126))["name_basis"] == "geometry"
    assert result.scene.get(repeat["id"]).label == repeat["name"]
    manual = correct(
        result, [{"op": "rename", "ids": [repeat["id"]], "name": "Verified"}]
    )
    assert _item(manual, (255, 126))["name"] == "Verified"
    edits = [
        {"op": "detach", "ids": ["label_001"]},
        {"op": "split", "ids": [original["id"]], "points": [[65, 116], [132, 116]]},
    ]
    after = correct(result, edits)
    assert after.report["labels"][0]["association"] == "manual"
    assert _item(after, (255, 126))["name_basis"] == "geometry"
    assert select(after, point=(66, 120)) != select(after, point=(142, 120))
    replay = correct(result, json.loads(json.dumps(after.report["corrections"])))
    np.testing.assert_array_equal(after.index, replay.index)
    assert after.report == replay.report


def test_competing_printed_names_do_not_propagate():
    state = _drawing(3)
    _leader(state, 70, "Alpha")
    _leader(state, 222, "Beta")
    result = _assemble(state)
    assert _item(result, (415, 126))["name_basis"] == "geometry"


def test_arrow_and_rejected_letters_inside_outline_remain_independent():
    state = _drawing()
    arrow = state.add(Part("paint"))
    cv2.fillPoly(
        state.index,
        [
            np.array(
                [
                    [64, 112],
                    [124, 112],
                    [124, 104],
                    [143, 115],
                    [124, 126],
                    [124, 118],
                    [64, 118],
                ]
            )
        ],
        arrow,
    )
    state.rgb[state.index == arrow] = [162, 37, 177]
    glyph = state.add(Part("paint"))
    state.index[130:141, 94:99] = glyph
    state.rgb[state.index == glyph] = [32, 34, 48]
    state.atoms = state.index.copy()
    state.rejected.append({"text": "I", "box": [92, 128, 102, 144]})
    result = _assemble(state)
    assert select(result, point=(77, 115)) == [part_id(arrow)]
    assert result.report["arrows"][0]["id"] == part_id(arrow)
    assert select(result, point=(95, 133)) == [part_id(glyph)]


def test_small_tip_requires_a_clear_centre_and_manual_choice_wins():
    state = _drawing()
    line = _leader(state, 74, "Detail")
    # A small inset dominates the centre and 5x5, but only 49 of 81 pixels
    # in the wider neighbourhood. The surrounding body must not own the label.
    key = state.add(Part("paint"))
    state.index[110:114, 71:78] = key
    state.index[107:110, 71:73] = key
    state.index[107:110, 75:78] = key
    state.under[107:110, 73:75] = key
    state.atoms[107:114, 71:78] = key
    state.rgb[107:114, 71:78] = [23, 140, 220]
    result = _assemble(state)
    word = result.report["labels"][0]
    assert word["leader_id"] == line and word["layer_id"] == part_id(key)
    manual = correct(result, [{"op": "attach", "ids": [word["id"], part_id(2)]}])
    assert manual.report["labels"][0]["layer_id"] == part_id(2)
    assert manual.report["labels"][0]["association"] == "manual"


def test_a_border_and_one_solid_fill_do_not_justify_a_name():
    state = _drawing(2)
    state.rgb[(state.index > 0) & (state.rgb.max(2) > 100)] = (103, 127, 201)
    _leader(state, 80, "Ligand")
    result = _assemble(state)
    assert _item(result, (250, 112))["name_basis"] == "geometry"
