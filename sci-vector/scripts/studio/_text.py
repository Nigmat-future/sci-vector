"""Lines of one paragraph are often separate layers. Read them as one text."""

from __future__ import annotations

from collections.abc import Iterable

from harness.graph import ObjectLayer, Paint


def _line(obj: ObjectLayer) -> Paint | None:
    marks = [m for m in obj.marks if m.text]
    return marks[0] if len(marks) == len(obj.marks) == 1 else None


def _follows(a: Paint, b: Paint) -> bool:
    """Same size, one line apart, and aligned left, right or on a common centre."""
    big, small = max(a.size, b.size), min(a.size, b.size)
    p, q = a.box.box(), b.box.box()
    height = max(big, min(p.h, q.h))
    if big > 1.4 * small or not 0.6 * height < abs(p.cy - q.cy) < 1.75 * height:
        return False
    if min(p.right, q.right) <= max(p.x, q.x):
        return False
    slip = 0.45 * height
    return (
        abs(p.x - q.x) < slip
        or abs(p.cx - q.cx) < slip
        or abs(p.right - q.right) < slip
    )


def blocks(objects: Iterable[ObjectLayer]) -> list[tuple[str, ...]]:
    """Group text layers by geometry. Neighbouring columns stay apart."""
    rows = list(objects)
    groups: list[list[int]] = []
    lines = [_line(o) for o in rows]
    for i, line in enumerate(lines):
        met = [
            g
            for g in groups
            if line and any((other := lines[j]) and _follows(line, other) for j in g)
        ]
        groups = [g for g in groups if g not in met] + [
            [j for g in met for j in g] + [i]
        ]
    return [tuple(rows[i].id for i in sorted(g)) for g in sorted(groups, key=min)]
