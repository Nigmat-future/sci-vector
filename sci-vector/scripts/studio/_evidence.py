"""How far a reconstructed picture supports the names on its shapes.

Ask before editing by a name inferred from position, a repeated design,
uncertain lettering or a pointer without a traced endpoint.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from harness.sources import read_json

from .library import inside
from .state import EditError, Sheet

_LIMIT = 8 * 1024 * 1024
_TONE = 24
_PARTS = 4096


@dataclass(frozen=True)
class Evidence:
    """Guessed names, and unnamed shapes that look like a named one.

    A name printed on a `traced` picture means the thing drawn there, not the ink of
    the word.
    """

    guessed: frozenset[str] = frozenset()
    alike: Mapping[str, frozenset[str]] = field(default_factory=dict)
    traced: bool = False


def _tone(item: Mapping[str, Any]) -> tuple[int, ...]:
    return tuple(bytes.fromhex(str(item["color"]).removeprefix("#")))


def _background(item: Mapping[str, Any], canvas: list[int]) -> bool:
    """A field that runs off the page on two sides holds text without being named by it."""
    x, y, r, b = item["ink_box"]
    w, h = canvas
    return (x <= 0.005 * w) + (y <= 0.005 * h) + (r >= 0.995 * w) + (
        b >= 0.995 * h
    ) >= 2


def _clear_tip(item: Mapping[str, Any], tips: Sequence[Sequence[float]]) -> bool:
    """A leader stopping at a contour may have been cut short by that contour."""
    if len(tips) != 1 or len(tips[0]) != 2:
        return False
    x, y = tips[0]
    left, top, right, bottom = item["ink_box"]
    # Require a small inset in source pixels, even for a confident OCR word.
    inset = min(4, max(1, min(right - left, bottom - top) * 0.03))
    return min(x - left, right - x, y - top, bottom - y) >= inset


def weigh(report: Mapping[str, Any], sheet: Sheet) -> Evidence:
    """A name given by the reader needs no more questions."""
    layers = sheet.objects
    links = {label["id"]: label for label in report["labels"]}
    tips = {line["id"]: line["tips"] for line in report.get("leaders", ())}
    items = [
        item
        for item in report["objects"]
        if item["role"] == "node"
        and item["id"] in layers
        and layers[item["id"]].label == item["name"]
    ]
    guessed = set()
    for item in report["objects"]:
        key = item["id"]
        if (
            item.get("name_basis") not in ("label", "repeat", "proximity")
            or item["role"] == "label"
            or key in sheet.revised
            or key not in layers
            or layers[key].label != item["name"]
        ):
            continue
        if item["name_basis"] in ("repeat", "proximity"):
            guessed.add(key)
            continue
        for ref in item["labels"]:
            word = links[ref]
            way = word["association"]
            if way == "manual":
                continue
            if (
                way == "aligned"
                or (way == "inside" and _background(item, report["canvas"]))
                or (
                    way == "leader"
                    and not _clear_tip(item, tips.get(word.get("leader_id"), []))
                )
                or (word.get("method") == "ocr" and word["confidence"] < 0.9)
            ):
                guessed.add(key)
    alike = {}
    if len(items) <= _PARTS:
        plain = [i for i in items if i["name_basis"] == "geometry"]
        for item in items:
            if item["name_basis"] == "geometry":
                continue
            tone, size = _tone(item), item["working_pixels"]
            twins = frozenset(
                other["id"]
                for other in plain
                if other["geometry"] == item["geometry"]
                and 0.4 * size <= other["working_pixels"] <= 2.5 * size
                and max(abs(a - b) for a, b in zip(tone, _tone(other))) <= _TONE
            )
            if twins:
                alike[item["id"]] = twins
    return Evidence(frozenset(guessed), alike, traced=True)


def name_evidence(folder: Path, sheet: Sheet) -> Evidence:
    """Read the review of a reconstructed picture. Any other figure has given names."""
    if not sheet.reference or sheet.native:
        return Evidence()
    fallback = Evidence(traced=(folder / "original.png").is_file())
    try:
        path = inside(folder, sheet.reference, "review.json")
        if not path.is_file() or path.stat().st_size > _LIMIT:
            return fallback
        report = read_json(path)
        if not isinstance(report, dict) or "initial_partition_sha256" not in report:
            return fallback
        return weigh(report, sheet)
    except (OSError, KeyError, TypeError, ValueError, EditError):
        # A damaged sidecar must not turn unquoted object names into text edits.
        return fallback
