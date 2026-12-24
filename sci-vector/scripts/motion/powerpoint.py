"""Editable DrawingML keyframes with PowerPoint Morph and a standard fade fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import lxml.etree as ET
from harness.exports import DML, PPT, points_size, write_powerpoint
from harness.scene import Scene
from pptx import Presentation

from .timeline import Pose, Timeline, Track

MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
P159 = "http://schemas.microsoft.com/office/powerpoint/2015/09/main"
NS = {"a": DML, "p": PPT, "mc": MC, "p14": P14, "p159": P159}


@dataclass
class _Slide:
    poses: dict[str, Pose]
    cue: str
    morph: float = 0
    hold: float = 0


def _plan(timeline: Timeline, tracks: dict[str, Track]) -> list[_Slide]:
    def sample(t, before=False):
        return {k: track.at(t, before=before) for k, track in tracks.items()}

    slides = [_Slide(sample(0), timeline.caption_at(0))]

    def interval(a, b):
        if len(slides) > 500:
            raise ValueError("Use fewer keyframes for a deck of at most 500 slides.")
        last = slides[-1]
        poses = sample(b, before=True)
        # Office takes the shortest rotation. Split turns so direction is preserved.
        if any(
            abs(poses[k].rotation - prev.rotation) > 150
            for k, prev in last.poses.items()
        ):
            middle = (a + b) / 2
            if not a < middle < b:
                raise ValueError("Separate rotation keys farther apart.")
            interval(a, middle)
            interval(middle, b)
            return
        if poses == last.poses:
            last.hold += b - a
        else:
            slides.append(_Slide(poses, last.cue, morph=b - a))
        # Text changes and discrete keys are cuts, never a slow crossfade of words.
        after, cue = sample(b), timeline.caption_at(b)
        if after != poses or cue != last.cue:
            slides.append(_Slide(after, cue))

    times = timeline.times()
    for a, b in pairwise(times):
        interval(a, b)
    if len(slides) > 500:
        raise ValueError("Use fewer keyframes for a deck of at most 500 slides.")
    return slides


def _transition(slide, step: _Slide, final: bool):
    attrs = {"advClick": "1"}
    if not final:
        attrs["advTm"] = str(round(1000 * step.hold))
    if not step.morph:
        ET.SubElement(slide, f"{{{PPT}}}transition", attrs)
        return
    alternate = ET.SubElement(slide, f"{{{MC}}}AlternateContent", nsmap=NS)
    choice = ET.SubElement(alternate, f"{{{MC}}}Choice", Requires="p159")
    transition = ET.SubElement(choice, f"{{{PPT}}}transition", attrs)
    transition.set(f"{{{P14}}}dur", str(max(1, round(1000 * step.morph))))
    ET.SubElement(transition, f"{{{P159}}}morph", option="byObject")
    fallback = ET.SubElement(alternate, f"{{{MC}}}Fallback")
    fade = ET.SubElement(fallback, f"{{{PPT}}}transition", attrs, spd="fast")
    ET.SubElement(fade, f"{{{PPT}}}fade")


def _transform(shape, pose: Pose, pivot, unit):
    """Native groups keep their child coordinate system and editable local curves."""
    group = shape.tag == f"{{{PPT}}}grpSp"
    xfrm = shape.find("p:grpSpPr/a:xfrm" if group else "p:spPr/a:xfrm", NS)
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    w, h = int(ext.get("cx")), int(ext.get("cy"))
    center = ((int(off.get("x")) + w / 2) / unit, (int(off.get("y")) + h / 2) / unit)
    x, y = pose.point(*center, pivot)
    w, h = max(1, round(w * pose.scale)), max(1, round(h * pose.scale))
    ext.set("cx", str(w))
    ext.set("cy", str(h))
    off.set("x", str(round(x * unit - w / 2)))
    off.set("y", str(round(y * unit - h / 2)))
    xfrm.set("rot", str(round((pose.rotation % 360) * 60000)))
    # In desktop PowerPoint the group transform scales coordinates, but
    # line weights and font sizes remain absolute, even during Morph.
    if pose.scale != 1:
        for tag, attr, floor in (("ln", "w", 1), ("rPr", "sz", 100)):
            for prop in shape.iter(f"{{{DML}}}{tag}"):
                if attr in prop.attrib:
                    value = max(floor, round(int(prop.get(attr)) * pose.scale))
                    if value > (20116800 if tag == "ln" else 400000):
                        raise ValueError(
                            "Scaled stroke or text exceeds PowerPoint limits."
                        )
                    prop.set(attr, str(value))


def _slide_xml(source, step, final, layers, tracks, cues, unit):
    slide = ET.fromstring(source)
    tree = slide.find("p:cSld/p:spTree", NS)
    objects = tree.xpath("./p:sp|./p:grpSp", namespaces=NS)
    for shape, layer in zip(objects, layers, strict=True):
        if layer.id in cues and cues[layer.id] != step.cue:
            tree.remove(shape)
            continue
        # "!!" forces identity matching across slides in PowerPoint's Selection Pane.
        name = shape.find(".//p:cNvPr", NS)
        name.set("name", "!!" + layer.id)
        name.set("descr", layer.label)
        pose = step.poses.get(layer.id, Pose())
        if layer.id in tracks:
            _transform(shape, pose, tracks[layer.id].pivot, unit)
        children = shape.findall("p:sp", NS) or [shape]
        for child, mark in zip(children, layer.marks, strict=True):
            opacity = mark.opacity * pose.opacity
            if opacity < 1:
                for color in child.iter(f"{{{DML}}}srgbClr"):
                    alpha = color.find("a:alpha", NS)
                    if alpha is None:
                        alpha = ET.SubElement(color, f"{{{DML}}}alpha")
                    alpha.set("val", str(round(100000 * opacity)))
    _transition(slide, step, final)
    return ET.tostring(slide, encoding="UTF-8", xml_declaration=True, standalone=True)


def write_deck(
    scene: Scene,
    timeline: Timeline,
    tracks: dict[str, Track],
    cues: dict[str, str],
    path: Path,
) -> int:
    slides = _plan(timeline, tracks)
    layers = [layer for layer in scene.layers if layer.marks]
    unit = points_size(scene)[2] * 12700
    shell = BytesIO()
    with TemporaryDirectory(dir=path.parent) as scratch:
        single = Path(scratch) / "base.pptx"
        write_powerpoint(scene, single)
        deck = Presentation(str(single))
    for _ in slides[1:]:
        deck.slides.add_slide(deck.slide_layouts[6])
    deck.save(shell)
    # Duplicate only the native shape XML. python-pptx owns all slide relationships.
    with ZipFile(shell) as base, ZipFile(path, "x", ZIP_DEFLATED) as target:
        source = base.read("ppt/slides/slide1.xml")
        for name in base.namelist():
            match = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", name)
            if match:
                i = int(match[1]) - 1
                data = _slide_xml(
                    source, slides[i], i == len(slides) - 1, layers, tracks, cues, unit
                )
            else:
                data = base.read(name)
            target.writestr(name, data)
    return len(slides)
