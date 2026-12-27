"""Keep an existing deck as the authority for unsupported art and off-slide parts."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import lxml.etree as ET
from harness.exports import write_powerpoint
from harness.graph import Graph, ObjectLayer
from harness.scene import Scene
from office_reader import read_slide

from .edit import Result, apply
from .native_marks import attach, position, revise
from .ooxml import NI, SlideXML, identity, rewrite
from .pigment import primary
from .state import EditError, Native, Sheet, Step


def import_slide(
    path: Path,
    slide: int = 1,
    *,
    width: int | None = None,
    reference_page: tuple[int, int] | None = None,
) -> Sheet:
    found = read_slide(path, slide, width=width, reference_page=reference_page)
    if len(set(found.shape_ids.values())) != len(found.shape_ids):
        raise EditError("PowerPoint IDs repeat. Save a fresh copy before editing.")
    meta = Native(
        part=found.part,
        slide=slide,
        page_emu=found.page_emu,
        shape_ids=found.shape_ids,
        connectors=frozenset(found.connectors),
    )
    immutable = frozenset(
        o.id for o in found.scene.layers if o.id not in found.shape_ids
    )
    return Sheet(
        graph=Graph.model_validate(found.scene),
        native=meta,
        warnings=tuple(found.warnings),
        locked=immutable,
    )


def _render_elements(
    objects: list[ObjectLayer], graph: Graph, native: Native
) -> list[ET._Element]:
    """Compile just newly added objects at the source slide's physical width."""
    if not objects:
        return []
    scene = Scene(graph.w, graph.h, graph.title, layers=[o.layer() for o in objects])
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "insert.pptx"
        write_powerpoint(scene, path, width_mm=native.page_emu[0] / 36000)
        with ZipFile(path) as package:
            block = SlideXML(package.read("ppt/slides/slide1.xml"))
    return [block.element(raw) for raw in block.fragments().values()]


def _assign(block: SlideXML, shape: ET._Element, old_id: int | None = None) -> int:
    top = identity(shape)
    for node in shape.iterfind(".//p:cNvPr", NI):
        block.last_id += 1
        node.set("id", str(old_id if node is top and old_id else block.last_id))
    return int(top.attrib["id"])


def _text_index(obj: ObjectLayer, step: Step) -> int:
    if step.mark is None:
        return 0
    return sum(bool(mark.text) for mark in obj.marks[: step.mark])


def patch_deck(
    source: Path, target: Path, before: Sheet, result: Result, steps: Sequence[Step]
) -> Sheet:
    """Copy an entire package, changing only explicitly selected drawing elements."""
    native = before.native
    if native is None:
        raise EditError("Expected a native slide.")
    # A later edit may change the parent after a copy was taken. Replay those
    # batches in order, keeping intermediate packages out of the journal.
    if len(steps) > 1 and any(s.op == "duplicate" for s in steps):
        with TemporaryDirectory() as tmp:
            for pos, step in enumerate(steps):
                dest = (
                    target if pos == len(steps) - 1 else Path(tmp) / f"step-{pos}.pptx"
                )
                change = apply(before, [step])
                before = patch_deck(source, dest, before, change, [step])
                source = dest
        return before
    with ZipFile(source) as package:
        if package.getinfo(native.part).file_size > 96_000_000:
            raise EditError("Split the source slide before editing.")
        block = SlideXML(package.read(native.part))
    pieces = block.fragments()
    ids = native.shape_ids.copy()
    old, new = before.objects, result.sheet.objects
    anchors = set(ids.values())
    if not anchors <= pieces.keys():
        raise EditError("PowerPoint shape IDs no longer match the source slide.")
    units = native.page_emu[0] / before.graph.w
    invisible = result.sheet.invisible
    changed = {k for k in result.changed if k in old}
    # A generated export omits hidden layers. Materialise their curves only
    # when they first become visible after a manual PowerPoint round trip.
    absent = changed - ids.keys()
    if absent - before.invisible:
        raise EditError("An edited layer cannot be mapped to its PowerPoint object.")
    replaced = (absent & new.keys()) - invisible
    rerouted = set()
    for key in changed & ids.keys():
        ident = ids[key]
        if key not in new:
            if ident in block.references:
                raise EditError(
                    f"{key} is animated. Hide it or remove its animation in PowerPoint first."
                )
            del ids[key]
            continue
        if key in result.dependent and old[key] != new[key]:
            if key in native.connectors:
                rerouted.add(key)
            else:
                replaced.add(key)
                continue
        related = [
            s
            for s in steps
            if key in s.ids
            and s.op
            not in {"duplicate", "front", "back", "hide", "show", "lock", "unlock"}
        ]
        if (
            not related
            and key not in rerouted
            and (key in invisible) == (key in before.invisible)
        ):
            if old[key] != new[key]:
                replaced.add(key)
            continue
        shape = block.element(pieces[ident])
        if key in rerouted:
            attach(shape, new[key], units)
        base = primary(old[key])
        text = [(m.text, m.size) for m in old[key].marks if m.text]
        for step in related:
            if step.op == "rename":
                step = step.model_copy(update={"ids": (key,)})
            run_number = _text_index(old[key], step)
            revise(shape, step, units, base, run_number, text)
            if step.op == "text":
                text[run_number] = (step.text, text[run_number][1])
            if step.op == "scale":
                text = [(value, size * step.factor) for value, size in text]
            if step.color:
                base = step.color
        nv = identity(shape)
        if key in invisible:
            nv.set("hidden", "1")
        else:
            nv.attrib.pop("hidden", None)
        pieces[ident] = ET.tostring(shape, encoding="utf-8", with_tail=False)
    additions = []
    for key, obj in new.items():
        if key in replaced:
            additions.append(obj)
        if key in old:
            continue
        parent = key.rpartition("-copy-")[0]
        action = next(
            (s for s in steps if s.op == "duplicate" and parent in s.ids), None
        )
        if action is None or parent not in ids:
            additions.append(obj)
            continue
        shape = block.element(pieces[ids[parent]])
        nv = identity(shape)
        nv.set("name", key + "  ·  " + obj.label[:112])
        nv.attrib.pop("hidden", None)
        if not action.dx and not action.dy:
            action = action.model_copy(update={"dx": 22, "dy": 22})
        position(shape, action, units)
        ids[key] = _assign(block, shape)
        pieces[ids[key]] = ET.tostring(shape, encoding="utf-8", with_tail=False)
    for obj, shape in zip(
        additions, _render_elements(additions, result.sheet.graph, native), strict=True
    ):
        ids[obj.id] = _assign(block, shape, ids.get(obj.id))
        if obj.id in invisible:
            identity(shape).set("hidden", "1")
        pieces[ids[obj.id]] = ET.tostring(shape, encoding="utf-8", with_tail=False)
    order = [ids[o] for o in new if o in ids]
    payload = block.rebuild(pieces, order, anchors)
    rewrite(source, target, native.part, payload)
    graph = result.sheet.graph
    if visible := rerouted - invisible:
        projected = import_slide(target, native.slide, width=graph.w)
        current = projected.objects
        if not visible <= projected.connectors:
            raise EditError(
                "PowerPoint connector identity changed. No changes were saved."
            )
        graph = graph.model_copy(
            update={
                "layers": tuple(
                    current[o.id] if o.id in visible else o for o in graph.layers
                )
            }
        )
    return result.sheet.model_copy(
        update={
            "graph": graph,
            "native": native.model_copy(
                update={
                    "shape_ids": ids,
                    "connectors": frozenset(native.connectors & ids.keys()),
                }
            ),
        }
    )
