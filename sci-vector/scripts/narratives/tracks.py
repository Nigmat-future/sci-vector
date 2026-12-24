"""Column and lane assignments for ungrouped manuscript figures."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations, permutations, product
from math import ceil

from harness import layout
from harness.scene import Box


def _layers(spec):
    """Place short tributaries beside their actual junction, then sort lanes."""
    tiers = layout.ranks(spec, {})
    rank = {key: i for i, column in enumerate(tiers) for key in column}
    parents, children = defaultdict(list), defaultdict(list)
    for edge in spec.relations:
        if edge.kind == "feedback":
            continue
        parents[edge.target].append(edge.source)
        children[edge.source].append(edge.target)
    # Work backwards from the outcomes. A short branch feeding a later step
    # need not traverse unrelated earlier columns. Leave back edges alone.
    for key in reversed(rank):
        if children[key]:
            rank[key] = max(rank[key], min(rank[k] for k in children[key]) - 1)
    tiers = [[k for k in rank if rank[k] == i] for i in range(len(tiers))]
    if len(tiers) == 2 and min(map(len, tiers)) >= 2:
        # Even 2 x 6 subjects have only 1,440 possible paired orders. Remove
        # inversions before laying out disconnected pairs and shared outcomes.
        def cost(order):
            index = {k: i for tier in order for i, k in enumerate(tier)}
            spans = [(index[a], index[b]) for a in children for b in children[a]]
            return sum(
                (a - c) * (b - d) < 0 for (a, b), (c, d) in combinations(spans, 2)
            )

        return min(product(*(permutations(t) for t in tiers)), key=cost)
    # Two sweeps put siblings in the same order as their neighbours.
    for adjacent, columns in ((children, reversed(tiers)), (parents, tiers)):
        pos = {}

        def center(k, pos=pos, adjacent=adjacent):
            points = [pos[j] for j in adjacent[k] if j in pos]
            return sum(points) / len(points) if points else 0.5

        for column in columns:
            column.sort(key=center)
            pos.update({k: (i + 0.5) / len(column) for i, k in enumerate(column)})
    return tiers


def columns(spec, key, hub, body, reverse, u):
    """Keep independent branches apart and give a high-degree junction room."""
    tiers = _layers(spec)
    rows = max(map(len, tiers))
    chain = rows == 1
    if chain:
        if len(tiers) < 6 or key == "focus":
            return None
        # Fold a long chain at the nearest edge, keeping adjacent steps nearby.
        count = ceil(len(tiers) / 2)
        if key == "panels":
            tiers = [
                [col[0] for col in tiers[i : i + 2]][:: (-1 if i % 4 else 1)]
                for i in range(0, len(tiers), 2)
            ]
        else:
            tiers = [
                [*tiers[i], *tiers[-i - 1]] if i < len(tiers) - count else tiers[i]
                for i in range(count)
            ]
    if len(tiers) < 2 or (
        key == "focus" and len(tiers) == 2 and rows <= 4 and min(map(len, tiers)) == 1
    ):
        return None
    # Panels use a separate horizontal band per stage when the graph is short.
    across = key == "panels" and len(tiers) <= 3 and rows <= 4 and not chain
    weights = [1.0] * len(tiers)
    if key == "focus":
        weights = [1.42 if hub in t else 1.0 for t in tiers]
    if key == "landscape":
        weights = [1.15 if hub in t else 1.0 for t in tiers]
    result = {}
    unit = (body.h if across else body.w) / sum(weights)
    offset = 0
    for i, (tier, weight) in enumerate(zip(tiers, weights)):
        width = unit * weight
        height = (body.w if across else body.h) / len(tier)
        for j, subject in enumerate(tier):
            along = offset + width / 2
            cross = height * (j + 0.5)
            if key == "landscape":
                cross += height * (0.085 if hub in tier or i % 2 else -0.085)
            if across:
                x, y = cross, along
                w, h = height * 0.86, width * 0.72
                w = min(w, 560 * u)
            else:
                x, y = along, cross
                w = width * (0.78 if len(tiers) <= 3 else 0.84)
                h = height * (0.78 if key == "landscape" else 0.90)
                if key == "panels":
                    h *= 0.90
                if len(tiers) == 2:
                    # Leave a central fan of routes even if one side has seven inputs.
                    w = min(w, width * 0.68)
                    x += (-1 if i == 0 else 1) * width * 0.08
            cx = body.right - x if reverse else body.x + x
            cy = body.y + y
            result[subject] = Box(cx - w / 2, cy - h / 2, w, h)
        offset += width
    return result
