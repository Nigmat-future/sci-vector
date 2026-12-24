"""Build one offline document. Only generated geometry is inserted as markup."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path

import lxml.etree as ET
from harness.exports import SVG

from .timeline import Timeline, Track


def _digest(source: str) -> str:
    return base64.b64encode(hashlib.sha256(source.encode()).digest()).decode()


def player(svg: str, timeline: Timeline, tracks: dict[str, Track]) -> str:
    template = Path(__file__).with_name("player.html").read_text(encoding="utf8")
    drawing = ET.fromstring(svg.encode("utf8"))
    aspect = float(drawing.get("width")) / float(drawing.get("height"))
    template = template.replace("{{ASPECT}}", str(aspect))
    drawing.set("id", "diagram")
    drawing.set("role", "img")
    drawing.set("aria-describedby", "caption")
    title = drawing.findtext(f"{{{SVG}}}title") or "Scientific figure"
    # A composed plate already has its own masthead and title.
    if any(
        g.get("ph-label") == "Sci Vector" and g.get("id", "").startswith("imprint")
        for g in drawing.findall(f"{{{SVG}}}g")
    ):
        template = template.replace("<header>", "<header hidden>")
    # Keep author IDs as data, never as HTML names, CSS selectors or JS properties.
    data = []
    for i, layer in enumerate(drawing.findall(f"{{{SVG}}}g")):
        key = layer.attrib.pop("id")
        layer.set("data-layer-id", key)
        for mark in layer:
            mark.attrib.pop("id", None)
        if key in tracks:
            track = tracks[key]
            data.append({"index": i, "pivot": track.pivot, "frames": track.frames})

    config = json.dumps(
        {
            "duration": timeline.duration,
            "times": timeline.times(),
            "tracks": data,
            "captions": [cue.model_dump() for cue in timeline.captions],
        },
        allow_nan=False,
        separators=(",", ":"),
    ).translate(str.maketrans({"<": r"\u003c", ">": r"\u003e", "&": r"\u0026"}))
    cues = "".join(
        f'<li><button type="button" data-start="{cue.start}">'
        f"<time>{int(cue.start // 60)}:{int(cue.start % 60):02d}</time>"
        f"<span>{escape(cue.text)}</span></button></li>"
        for cue in timeline.captions
    )
    values = {
        "TITLE": escape(title),
        "SVG": ET.tostring(drawing, encoding="unicode"),
        "CONFIG": config,
        "CUES": cues,
        "HIDDEN": "" if cues else "hidden",
        "STYLE_HASH": _digest(template.split("<style>")[1].split("</style>")[0]),
        "SCRIPT_HASH": _digest(template.split("<script>")[1].split("</script>")[0]),
    }
    # A single substitution pass also leaves literal template tokens in labels alone.
    return re.sub(r"{{([A-Z_]+)}}", lambda m: values[m[1]], template)
