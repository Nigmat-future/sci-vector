"""Review actual source pixels, ink boundaries and transcription as separate evidence."""

from __future__ import annotations

from math import dist
from typing import Literal

from harness.graph import Identifier, ObjectLayer
from harness.routing import arrow
from harness.scene import Layer, line_ops
from narratives.layouts import set_terminal
from reconstruction.checks import check_text
from reconstruction.model import Point

from ._assembly import link_kind
from .pigment import primary
from .readers140_store import Bound, File, Vote, checksum, publish, status
from .state import EditError


class Route(Bound):
    id: Identifier
    tail: Point
    tip: Point
    kind: Literal["arrow", "inhibition", "line"]


def indications(report: dict) -> dict:
    arrows = {a["id"]: {"kind": "arrow", **a} for a in report["arrows"]}
    arrows.update({a["id"]: a for a in report.get("terminals", [])})
    return arrows


def _words(
    row: dict, route: dict | None, words: list, leaders: dict
) -> tuple[list, list]:
    evidence, checks = [], []
    basis = row["name_basis"]
    if basis == "proximity":
        evidence.append(
            f"Caption {row['name_source']} aligned across {row['caption_gap_px']} px"
        )
    if basis == "repeat":
        evidence.extend(
            [f"Similar silhouette to {row['name_source']}", "Repeated internal colours"]
        )
    if basis == "manual":
        evidence.append("Name supplied in a correction")
    for word in words:
        way = word["association"]
        evidence.append(f"{word['id']} · {way} · {word['method']}")
        if way == "leader":
            tips = leaders.get(word["leader_id"], {}).get("tips", [])
            evidence.append(
                f"Leader endpoint {tips[0]}"
                if len(tips) == 1
                else "Leader endpoint unresolved"
            )
        checks.extend(check_text(word["text"]))
    if route:
        checks.append(
            "Compare tail, tip, direction and terminal (arrow or inhibition bar)"
        )
    if row["geometry"] in ("line", "branched shape", "contour") and not route:
        checks.append("Look for a faint arrowhead, inhibition bar or leader")
    return evidence, checks


def image_rows(file: File) -> list[dict]:
    result = []
    report, sheet = file.review, file.sheet
    layers, hidden = sheet.objects, sheet.invisible
    routes = indications(report)
    manual = report.get("reviewed_routes", {})
    simplified = {entry["id"] for entry in report["simplified"]}
    leaders = {entry["id"]: entry for entry in report.get("leaders", [])}
    for row in report["objects"]:
        key = row["id"]
        obj = layers.get(key)
        words = [w for w in report["labels"] if w["layer_id"] == key]
        route = routes.get(key)
        evidence, checks = _words(row, route, words, leaders)
        checks.extend(row["reasons"])
        for family in report.get("families", []):
            if key in family["ids"]:
                evidence.append(f"Similar geometry · {family['geometry']}")
                evidence.append(f"Repeated paint · {family['color']}")
                break
        count = sum(len(m.ops) for m in obj.marks) if obj else 0
        shapes = len(obj.marks) if obj else 0
        area = row.get("working_pixels", 0)
        dense = (
            key in simplified
            or row["method"] == "texture"
            or shapes > 80
            or count > 4000
        )
        complexity = (
            "simplified" if key in simplified else "dense" if dense else "normal"
        )
        signature = checksum(
            [obj.model_dump() if obj else None, key in hidden, row, words]
        )
        progress, vote = status(file, key, signature)
        risks = (
            ["Layer is missing or hidden. Restore it before checking."]
            if not obj or key in hidden
            else []
        )
        if obj:
            for m in obj.marks:
                if m.text:
                    checks.extend(check_text(m.text))
        result.append(
            {
                "id": key,
                "stable": key,
                "label": obj.label if obj else row["name"],
                "basis": row["name_basis"],
                "unnamed": bool(
                    obj
                    and row["name_basis"] == "geometry"
                    and obj.label.startswith(row["name"])
                ),
                "complexity": complexity,
                "shapes": shapes,
                "commands": count,
                "pixels": area,
                "guidance": (
                    "Retrace this layer only. If the budget is exceeded, crop this cluster with its labels."
                    if key in simplified
                    else "Inspect the coarse grouping, then split or gather only the region you need."
                    if dense
                    else ""
                ),
                "evidence": evidence,
                "words": words,
                "checks": list(dict.fromkeys(checks)),
                "risks": risks,
                "route": route,
                "adjusted": manual.get(key),
                "terminal": (link_kind(obj) if obj else None),
                "bounds": row["box"],
                "status": progress,
                "note": vote.note if vote else "",
                "signature": signature,
            }
        )
    # Failed OCR must not disappear merely because it owns no editable layer.
    for i, word in enumerate(report.get("rejected", []), 1):
        key = f"unread-{i}"
        signature = checksum(word)
        progress, vote = status(file, key, signature)
        result.append(
            {
                "id": key,
                "stable": key,
                "label": word.get("text") or "Unresolved lettering",
                "basis": "rejected",
                "unnamed": True,
                "complexity": "unread",
                "evidence": [],
                "words": [],
                "route": None,
                "bounds": word["box"],
                "checks": [
                    "Check the source pixels. Record a reason if this is not text."
                ],
                "status": progress,
                "note": vote.note if vote else "",
                "risks": [],
                "signature": signature,
            }
        )
    return result


def replace_route(file: File, change: Route) -> dict:
    """Change a checked source connector without tracing or editing any neighbour."""
    file.guard(change)
    sheet = file.sheet
    item = indications(file.review).get(change.id)
    obj = sheet.objects.get(change.id)
    if not item or not obj or obj.id in sheet.locked | sheet.invisible:
        raise EditError("Choose a visible, unlocked source arrow or bar.")
    tail, tip = change.tail, change.tip
    if dist(tail, tip) < 6 or any(
        x >= sheet.graph.w or y >= sheet.graph.h for x, y in (tail, tip)
    ):
        raise EditError("Place two distinct endpoints inside the source.")
    width = next((m.width for m in obj.marks if m.name == "Route" and m.stroke), 3.0)
    ink = primary(obj)
    layer = Layer(obj.id, obj.role, obj.label, obj.frame.box())
    a, b = item["tail"], item["tip"]
    if dist(a, tip) + dist(b, tail) < dist(a, tail) + dist(b, tip):
        a, b = b, a
        source, target = item.get("target", ""), item.get("source", "")
    else:
        source, target = item.get("source", ""), item.get("target", "")
    if max(dist(tail, a), dist(tip, b)) <= max(5, 0.08 * dist(a, b)):
        layer.source, layer.target = source, target
    if not layer.source or not layer.target:
        layer.role = "arrow"
    if change.kind == "line":
        layer.path("Line", line_ops([tail, tip]), stroke=ink, width=width)
    else:
        arrow(layer, [tail, tip], ink, width, 1)
        if change.kind == "inhibition":
            set_terminal(layer, False, width / 3.35)
    layer.marks.extend(m.mark() for m in obj.marks if m.text)
    layer.frame = layer.bounds
    replacement = ObjectLayer.model_validate(layer)
    layers = tuple(
        replacement if it.id == change.id else it for it in sheet.graph.layers
    )
    updated = sheet.model_copy(
        update={
            "graph": sheet.graph.model_copy(update={"layers": layers}),
            "review": sheet.review | {obj.id},
        }
    )
    votes = dict(file.ledger.votes)
    votes[obj.id] = Vote(
        status="changed",
        signature="",
        note=f"{change.kind} from {tail} to {tip}. Verify against source.",
    )
    ledger = file.ledger.model_copy(update={"votes": votes})
    routes = dict(file.review.get("reviewed_routes", {}))
    routes[obj.id] = {"tail": tail, "tip": tip, "kind": change.kind}
    return publish(
        file,
        ledger,
        f"Correct {change.kind} · {obj.id}",
        sheet=updated,
        report=file.review | {"reviewed_routes": routes},
    )
