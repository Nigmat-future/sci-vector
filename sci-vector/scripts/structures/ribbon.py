"""The fold as cut paper: coiled strips, arrows, slim loops and base planks.

Three flat tones and paper-coloured gaps, as in the cutout look. The tone of a
facet follows its direction, and the inside of a coil always lies in shade.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
from harness.scene import mix

from . import overlap, sweep
from .common import PAPER, TONES, add
from .common import layer as new_layer
from .cutout import SHADOW

SPECK = 3.0  # square units. Anything smaller prints as a crumb
_ROLE = {"Helix": 0, "Strand": 1, "Loop": 2, "Backbone": 0, "Base": 1}


def ribbon(
    scene,
    subject,
    box,
    *,
    prefix="",
    tones=None,
    paper=None,
    gap=None,
    haze=0.0,
    compact=False,
):
    """One layer per chain or ligand, with a mark for every tone of every element."""
    palette = {**TONES, **(tones or {})}
    paper = paper or PAPER["ribbon"]
    gap = gap or min(2.7, max(1.7, 0.24 * subject.scale))
    if compact:
        gap = max(3.8, gap)
    size = sweep.Size.at(subject.scale, finest=1.4 if compact else 1.0)
    # Samples per residue. Small drawings need fewer to look just as round.
    fine = int(np.clip(round(2.6 * subject.scale**0.5), 4, 9))
    if compact:
        fine = min(fine, 5)
    facets, items = sweep.Facets(), []
    strands = {}
    for number, part in enumerate(subject.parts):
        for chain in part.chains:
            key = strands.setdefault(chain.strand, len(strands))
            found = (
                sweep.nucleic(chain, size, subject.scale, fine)
                if chain.nucleic
                else sweep.protein(chain, size, fine)
            )
            # Loops first: the elements they join lie on top of their ends.
            for piece in sorted(found, key=lambda v: v.kind != "Loop"):
                sweep.cut(piece, facets, len(items), key, chain.offset)
                items.append((number, piece.kind, piece.first, piece.last))
        for molecule in part.molecules:
            key = strands.setdefault(("ligand", len(items)), len(strands))
            sweep.sticks(molecule, size, facets, len(items), key)
            items.append((number, "Ligand", 0, 0))
    seen = overlap.visible(facets, gap)
    owned = defaultdict(list)
    for k, item in enumerate(facets.item):
        if k in seen:
            owned[item].append(k)
    middle = {i: np.mean([facets.high[k] for k in ks]) for i, ks in owned.items()}
    near, far = max(middle.values(), default=0), min(middle.values(), default=0)
    for number, part in enumerate(subject.parts):
        group = new_layer(scene, part.key, part.label, box, prefix)
        for item, (owner, kind, first, last) in enumerate(items):
            if owner != number or item not in owned:
                continue
            fold = part.fold or (part.tone,)
            pigment = palette[fold[min(_ROLE.get(kind, 0), len(fold) - 1)]]
            deep = (near - middle[item]) / max(near - far, 1)
            back = haze + (1 - haze) * 0.34 * deep
            shades = (mix(pigment, SHADOW, 0.36), pigment, mix(pigment, "FFF6E6", 0.30))
            name = (
                kind
                if kind == "Ligand"
                else f"{kind} {first}" + (f"-{last}" if last != first else "")
            )
            for level, shade in enumerate(shades):
                if compact and level == 2:
                    continue
                paths = [
                    p for k in owned[item] if facets.tone[k] >= level for p in seen[k]
                ]
                sharp = 5.0 if kind == "Base" else 38.0
                art = overlap.curves(
                    overlap.join(paths, 10 if compact else SPECK),
                    tolerance=0.4 if compact else 0.12,
                    sharp=sharp,
                )
                add(group, name, art, box, fill=mix(shade, paper, back))
        if not group.marks:
            scene.layers.remove(group)
