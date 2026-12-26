"""Interoperability contract for the editable scene."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.design import Design
from harness.exports import svg_text
from harness.layout import draw
from harness.scene import Scene
from harness.spec import load_spec


def specimen() -> Scene:
    scene = Scene(960, 640, "Evidence & editing")
    layer = scene.layer("node-a", "node", "细胞 A")
    layer.oval(205, 121, 57, 12, "17AD4C", "A91227", 1.5, 0.6, 0.02)
    layer.text("A & β", 50, 45, 17, "272229")
    return scene


def test_frozen_commands_keep_their_wire_format_and_control_points():
    from harness.graph import Graph
    from harness.scene import Box, _box_for, d_path

    ops = [("M", (-0.0001, 0)), ("L", (5, 4)), ("C", (-3, 7), (12, -4), (2, 1)), ("Z",)]
    assert _box_for(ops) == Box(-3, -4, 15, 11)
    assert d_path(ops) == "M-0 0 L5 4 C-3 7 12 -4 2 1 Z"
    scene = Scene(120, 120, "α")
    scene.layer("node", "node", "β").path("curve", ops, "111111")
    graph = Graph.model_validate(scene)
    data = graph.model_dump_json()
    assert (
        '"ops":[["M",[-0.0001,0.0]],["L",[5.0,4.0]],["C",[-3.0,7.0],[12.0,-4.0],[2.0,1.0]],["Z"]]'
        in data
    )
    assert Graph.model_validate_json(data) == graph


@pytest.mark.parametrize("v", [float("nan"), float("inf"), -1000001, 1000001])
def test_bad_interior_control_point_is_never_ignored(v):
    from harness.scene import _box_for

    with pytest.raises(ValueError, match="unbounded"):
        _box_for([("M", (0, 0)), ("C", (2, 1), (v, 5), (6, 7))])


@pytest.mark.parametrize(
    "bad", [[], [[]], ["X"], ["M"], ["Z", [1, 2]], ["L", [0, 1e7]], ["C", [1, 2]]]
)
def test_command_dispatch_rejects_malformed_json_and_python_records(bad):
    import json

    from harness.graph import Graph

    value = Graph.model_validate(specimen()).model_dump(mode="json")
    value["layers"][0]["marks"][0]["ops"].append(bad)
    with pytest.raises(ValueError):
        Graph.model_validate(value)
    with pytest.raises(ValueError):
        Graph.model_validate_json(json.dumps(value))


def test_paths_text_and_opacity_survive_roundtrip(tmp_path: Path) -> None:
    from studio.document import load_scene, save_scene

    scene = specimen()
    path = tmp_path / "graph.json"
    save_scene(scene, path)
    assert svg_text(load_scene(path)) == svg_text(scene)
    with pytest.raises(FileExistsError):
        save_scene(scene, path)


def test_all_example_scene_marks_survive(tmp_path: Path) -> None:
    from studio.document import load_scene, save_scene

    folder = ROOT / "examples/harness"
    for stem in ["retrieval", "cell-states", "recognition"]:
        design = folder / f"{stem}-design.json"
        plan = (
            Design.model_validate_json(design.read_bytes())
            if design.exists()
            else Design()
        )
        scene = draw(load_spec(folder / f"{stem}.json"), plan)
        path = tmp_path / f"{stem}.json"
        save_scene(scene, path)
        assert svg_text(load_scene(path)) == svg_text(scene)


@pytest.mark.parametrize(
    "case", ["duplicate", "nan", "injection", "bad_id", "bad_cubic"]
)
def test_invalid_graph_fails_before_creating_file(case: str, tmp_path: Path) -> None:
    from studio.document import save_scene

    scene = specimen()
    layer = scene.layers[0]
    mark = layer.marks[0]
    if case == "duplicate":
        scene.layers.append(layer)
    if case == "nan":
        mark.width = float("nan")
    if case == "injection":
        mark.fill = '02AB17"/><invalid x="'
    if case == "bad_id":
        layer.id = "../../escape"
    if case == "bad_cubic":
        mark.ops = [("M", (0, 0)), ("C", (0, 1))]
    with pytest.raises(ValueError):
        save_scene(scene, tmp_path / "graph.json")
    assert not (tmp_path / "graph.json").exists()
