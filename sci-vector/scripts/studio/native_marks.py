"""Small, reversible operations on individual PowerPoint elements."""

from __future__ import annotations

import lxml.etree as ET
from harness.graph import ObjectLayer

from .ooxml import NI, A, identity
from .pigment import dye
from .state import EditError, Step
from .transform import connector_points


def attach(shape: ET._Element, edge: ObjectLayer, unit: float) -> None:
    """Patch the signed extents of a connector, keeping both site references and styles."""
    xf = shape.find("p:spPr/a:xfrm", NI)
    geom = shape.find("p:spPr/a:prstGeom", NI)
    kind = geom.get("prst", "") if geom is not None else "line"
    if (
        xf is None
        or int(xf.get("rot", "0")) % (360 * 60000)
        or shape.find("p:spPr/a:custGeom", NI) is not None
        or not (
            kind in {"line", "lineInv", "straightConnector1"}
            or kind.startswith(("bentConnector", "curvedConnector"))
        )
    ):
        raise EditError(
            f"{edge.id}: adjust rotated or custom connectors in PowerPoint."
        )
    off, ext = xf.find("a:off", NI), xf.find("a:ext", NI)
    if off is None or ext is None:
        raise EditError("PowerPoint connector transform is incomplete.")
    a, b = connector_points(edge)
    for i, (axis, flip) in enumerate((("x", "flipH"), ("y", "flipV"))):
        first, last = round(a[i] * unit), round(b[i] * unit)
        off.set(axis, str(min(first, last)))
        ext.set("c" + axis, str(abs(first - last)))
        if first != last:
            if (first > last) != (axis == "y" and kind == "lineInv"):
                xf.set(flip, "1")
            else:
                xf.attrib.pop(flip, None)


def position(shape: ET._Element, step: Step, unit: float) -> None:
    xf = shape.find("*/a:xfrm", NI)
    if xf is None:
        xf = shape.find("p:xfrm", NI)
    if xf is None:
        raise EditError(
            "This shape inherits its position. Edit it in the master first."
        )
    off, ext = xf.find("a:off", NI), xf.find("a:ext", NI)
    if off is None or ext is None:
        raise EditError("PowerPoint transform is incomplete.")
    for axis, d in (("x", step.dx), ("y", step.dy)):
        length = "c" + axis
        size = int(ext.attrib[length])
        delta = round(unit * d + size * (1 - step.factor) * 0.5)
        off.set(axis, str(int(off.attrib[axis]) + delta))
        if step.factor != 1 and size:
            ext.set(length, str(max(1, round(size * step.factor))))
    if step.degrees:
        degrees = (int(xf.get("rot", "0")) + round(step.degrees * 60000)) % (
            360 * 60000
        )
        xf.set("rot", str(degrees))


def _paint(shape: ET._Element, base: str, target: str) -> None:
    containers = shape.findall(".//p:spPr", NI) + shape.findall(".//p:grpSpPr", NI)
    has_paint = any(
        p.find("a:solidFill", NI) is not None
        or p.find("a:gradFill", NI) is not None
        or p.find("a:ln/a:solidFill", NI) is not None
        for p in containers
    )
    if not has_paint:
        containers = shape.findall(".//a:rPr", NI) + shape.findall(".//a:defRPr", NI)
    count = 0
    for props in containers:
        for path in ("a:solidFill", "a:gradFill/a:gsLst/a:gs", "a:ln/a:solidFill"):
            for node in props.findall(path, NI):
                for clr in node:
                    if clr.tag == f"{{{A}}}srgbClr" and clr.get("val"):
                        clr.set("val", dye(clr.attrib["val"], base, target))
                        count += 1
                    elif clr.tag == f"{{{A}}}schemeClr":
                        clr.tag = f"{{{A}}}srgbClr"
                        clr.set("val", target)
                        count += 1
    if not count:
        raise EditError(
            "No explicit native color. Pictures and inherited styles must be edited in PowerPoint."
        )


def _runs(shape: ET._Element, text: list[tuple[str, float]]) -> list[ET._Element]:
    """Map visible marks only when a run-for-run match can be established."""
    runs = [t for t in shape.findall(".//a:t", NI) if (t.text or "").strip()]
    if [r.text for r in runs] != [value for value, _ in text]:
        raise EditError(
            "Wrapped, hidden or generated text cannot be mapped to native runs. Edit in PowerPoint."
        )
    return runs


def _resize_text(
    shape: ET._Element, text: list[tuple[str, float]], factor: float, unit: float
) -> None:
    if not text or shape.find(".//p:txBody", NI) is None:
        return
    for r, (_, size) in zip(_runs(shape, text), text, strict=True):
        parent = r.getparent()
        if parent is None or parent.tag != f"{{{A}}}r":
            raise EditError("Resize fields in PowerPoint.")
        props = parent.find("a:rPr", NI)
        if props is None:
            props = ET.Element(f"{{{A}}}rPr")
            parent.insert(0, props)
        native = props.get("sz")
        value = round(factor * (int(native) if native else size * unit / 127))
        if not 100 <= value <= 400000:
            raise EditError("The requested size exceeds PowerPoint font limits.")
        props.set("sz", str(value))


def revise(
    shape: ET._Element,
    step: Step,
    unit: float,
    base: str,
    text_index: int,
    text: list[tuple[str, float]],
) -> None:
    """Keep the slide, shape identity, z-order and link targets intact."""
    match step.op:
        case "move" | "scale" | "rotate" | "duplicate":
            position(shape, step, unit)
            if step.factor != 1:
                _resize_text(shape, text, step.factor, unit)
                for line in shape.findall(".//a:ln[@w]", NI):
                    width = round(int(line.attrib["w"]) * step.factor)
                    if not 0 <= width <= 20116800:
                        raise EditError(
                            "The requested stroke exceeds PowerPoint limits."
                        )
                    line.set("w", str(width))
        case "recolor":
            if step.color:
                _paint(shape, base, step.color)
        case "rename":
            identity(shape).set("name", step.ids[0] + "  ·  " + step.text[:112])
        case "opacity":
            colors = shape.findall(".//a:solidFill/*", NI) + shape.findall(
                ".//a:gs/*", NI
            )
            if not colors:
                raise EditError("No native fill supports this opacity.")
            for clr in colors:
                for item in list(clr):
                    if ET.QName(item).localname in {"alpha", "alphaMod", "alphaOff"}:
                        clr.remove(item)
                ET.SubElement(clr, f"{{{A}}}alpha", val=str(round(step.alpha * 100000)))
        case "text":
            runs = _runs(shape, text)
            if not 0 <= text_index < len(runs):
                raise EditError("No unambiguous native text run.")
            parent = runs[text_index].getparent()
            if parent is None or parent.tag != f"{{{A}}}r":
                raise EditError("Edit fields in PowerPoint.")
            runs[text_index].text = step.text
        case "lock" | "unlock" | "hide" | "show" | "front" | "back" | "delete":
            return
