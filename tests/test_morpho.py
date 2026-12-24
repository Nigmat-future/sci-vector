"""The entomology plate must survive both Studio edits and native slide export."""

from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from harness.exports import DML, PPT, write_powerpoint
from harness.graph import Graph
from harness.scene import Box
from studio.edit import apply
from studio.morpho import specimen
from studio.pigment import primary
from studio.plate import PAPER
from studio.state import Sheet, Step


@pytest.fixture(scope="module")
def morpho() -> Graph:
    return Graph.model_validate(specimen())


def test_morpho_graph_roundtrip(morpho: Graph) -> None:
    scene = Graph.model_validate_json(morpho.model_dump_json()).scene()
    assert Graph.model_validate(scene) == morpho
    assert (scene.w, scene.h, scene.title) == (1420, 1140, "Blue morpho")
    assert scene.get("paper").marks[0].fill == PAPER
    assert [layer.id for layer in scene.layers] == [
        "paper",
        "hindwing-left",
        "hindwing-right",
        "forewing-left",
        "forewing-right",
        "antenna-left",
        "antenna-right",
        "abdomen",
        "thorax",
        "head",
    ]
    for layer in scene.layers:
        assert layer.frame == layer.bounds
        assert not layer.bounds.outside(Box(0, 0, scene.w, scene.h))
        assert all(mark.ops and not mark.text for mark in layer.marks)
        if layer.id != "paper":
            assert layer.role == "node" and layer.label
            assert len(layer.marks) > 1


@pytest.mark.parametrize("part", ["forewing", "hindwing"])
def test_morpho_wing_edits_are_local(morpho: Graph, part: str) -> None:
    before = Sheet(graph=morpho)
    key = f"{part}-left"
    original = before.objects[key]
    base = primary(original)
    assert any(m.name == "Structural blue" and m.fill == base for m in original.marks)
    result = apply(
        before,
        [
            Step(op="move", ids=(key,), dx=17),
            Step(op="recolor", ids=(key,), color="8352B9"),
        ],
    )
    assert result.changed == (key,)
    after = result.sheet.objects[key]
    assert after.frame.x == pytest.approx(original.frame.x + 17)
    assert any(m.fill == "8352B9" for m in after.marks)
    assert all(
        result.sheet.objects[k] == obj for k, obj in before.objects.items() if k != key
    )


def test_morpho_native_powerpoint(morpho: Graph, tmp_path: Path) -> None:
    dest = tmp_path / "morpho.pptx"
    write_powerpoint(morpho.scene(), dest)
    with ZipFile(dest) as deck:
        assert not any(name.startswith("ppt/media/") for name in deck.namelist())
        slide = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
    ns = {"p": PPT, "a": DML}
    assert slide.find(".//p:pic", ns) is None
    assert slide.find(".//a:blip", ns) is None
    assert len(slide.findall(".//a:custGeom", ns)) == sum(
        len(l.marks) for l in morpho.layers
    )
    groups = slide.findall(".//p:spTree/p:grpSp", ns)
    for group, layer in zip(groups, morpho.layers[1:], strict=True):
        name = group.find("p:nvGrpSpPr/p:cNvPr", ns)
        assert name is not None and name.get("name", "").startswith(layer.id + " ")
        assert len(group.findall("p:sp", ns)) == len(layer.marks)
