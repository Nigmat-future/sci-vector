"""Reduce only over-budget native fills. Keep strokes and text independent."""

from __future__ import annotations

from dataclasses import replace

import cv2
import numpy as np
from harness.scene import line_ops

# Names survive cached paint, merge, replay and export to the PowerPoint selection pane.
SMOOTH = "Simplified boundary"
OUTLINE = "Simplified contour"
FLAT = "Simplified fill"
WORK = "Simplified region"
INTERRUPTED = "Simplified after interruption"
REASONS = {
    SMOOTH: ("contour", "Dense boundary smoothed before tracing."),
    OUTLINE: ("contour", "Contour simplified to fit the path budget."),
    FLAT: ("flat", "Complex paint replaced by a flat native shape."),
    WORK: ("flat", "Overlapping regions reached the tracing work limit."),
    INTERRUPTED: (
        "flat",
        "Tracing ran out of memory or time here. Check this and subsequent fills.",
    ),
}


def reduction(marks):
    result = None
    for mark in marks:
        if mark.name in REASONS:
            result = REASONS[mark.name]
            if result[0] == "flat":
                break
    return result


def _simplify(paths, tolerance):
    """Retain short paths, holes, narrow strokes and contour winding."""
    for path in paths:
        if len(path) >= 24:
            area = cv2.contourArea(path, oriented=True)
            if abs(area) > cv2.arcLength(path, True) * tolerance:
                short = cv2.approxPolyDP(path, tolerance, True)[:, 0]
                if len(short) >= 3 and cv2.contourArea(short, oriented=True) * area > 0:
                    yield short
                    continue
        yield path


def reduce_paths(paths, target, unit):
    """Find the smallest useful tolerance in working pixels, never simplifying twice."""
    best = paths
    count = sum(len(p) + 1 for p in paths)
    for epsilon in (0.8, 1.5, 3):
        candidate = list(_simplify(paths, unit * epsilon))
        size = sum(len(p) + 1 for p in candidate)
        if size < count:
            best, count = candidate, size
        if count <= target:
            break
    return best, count


def _shrink(mark, target, scale):
    paths = []
    for command in mark.ops:
        if command[0] == "M":
            points = [command[1]]
        elif command[0] == "L":
            points.append(command[1])
        elif command[0] == "Z":
            paths.append(np.asarray(points, np.float32))
        else:
            return mark  # leave cubic primitives alone
    short, count = reduce_paths(paths, target, scale)
    if not paths or count >= len(mark.ops):
        return mark
    ops = [
        op for path in short for op in line_ops(list(map(tuple, path.tolist())), True)
    ]
    return replace(mark, ops=ops, name=OUTLINE)


def _flat(mark, target):
    # Preserve a large exterior silhouette when the excess came from many
    # interior holes. Do not cover neighbouring art with an unnecessary box.
    b = mark.box
    if target >= 8:
        longest = []
        for command in mark.ops:
            if command[0] == "M":
                run = [command[1]]
            elif command[0] == "L":
                run.append(command[1])
            elif command[0] == "Z" and len(run) > len(longest):
                longest = run
            elif command[0] == "C":
                break
        if len(longest) >= 3:
            path = np.asarray(longest, np.float32)
            if cv2.contourArea(path) >= 0.4 * b.w * b.h:
                hull = cv2.approxPolyDP(path, max(b.w, b.h) * 0.01, True)[:, 0]
                if 3 <= len(hull) < min(128, target):
                    return replace(
                        mark,
                        name=FLAT,
                        ops=line_ops(list(map(tuple, hull.tolist())), True),
                    )
    corners = [(b.x, b.y), (b.right, b.y), (b.right, b.bottom), (b.x, b.bottom)]
    return replace(mark, name=FLAT, ops=line_ops(corners, True))


def fit(layers, excess_ops, excess_marks, scale):
    """Return command and mark savings. Work from the largest painted regions down."""
    saved = removed = 0
    candidates = sorted(
        (
            (len(mark.ops), layer, i)
            for layer in layers
            if layer.role not in ("edge", "arrow")
            for i, mark in enumerate(layer.marks)
            if not mark.stroke
            and not mark.text
            and min(mark.box.w, mark.box.h) >= 4 * scale
            and mark.name not in ("Arrowhead", "Dot", "Ring")
        ),
        key=lambda entry: -entry[0],
    )
    if excess_ops > 0:
        for size, layer, i in candidates:
            if size < 24 or saved >= excess_ops:
                break
            mark = layer.marks[i]
            layer.marks[i] = _shrink(mark, size - excess_ops + saved, scale)
            saved += size - len(layer.marks[i].ops)
    if saved < excess_ops:
        # Keep every other fill in the object unchanged.
        for _, layer, i in sorted(candidates, key=lambda e: -len(e[1].marks[e[2]].ops)):
            mark = layer.marks[i]
            if saved >= excess_ops or len(mark.ops) <= 5:
                break
            target = len(mark.ops) - excess_ops + saved
            layer.marks[i] = _flat(mark, target if target >= 5 else len(mark.ops) - 1)
            saved += len(mark.ops) - len(layer.marks[i].ops)
    if removed < excess_marks:
        # A multi-tone object keeps its base silhouette. Never absorb a live leader.
        for layer in sorted(layers, key=lambda l: -len(l.marks)):
            if len(layer.marks) < 2 or removed >= excess_marks:
                break
            if layer.role != "node" or any(m.stroke or m.text for m in layer.marks):
                continue
            saved += sum(len(m.ops) for m in layer.marks[1:])
            removed += len(layer.marks) - 1
            layer.marks[:] = [replace(layer.marks[0], name=FLAT)]
    if saved < excess_ops or removed < excess_marks:
        raise ValueError("Native shape budget too small to preserve text and strokes.")
    return saved, removed
