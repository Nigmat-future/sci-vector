"""Repeatable local projection from a parsed mmCIF model and Studio's controls."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy.spatial.transform import Rotation

from .cif import Model, StructureError, assemble
from .deliver import compose, drawn
from .library import Recipe, camera
from .selection import automatic, choose, fold_groups


def _chains(whole):
    """Selectable author IDs in assembly order. A single ID selects every copy."""
    sites = np.flatnonzero(whole.polymer)
    _, first = np.unique(whole.chain[sites], return_index=True)
    result = []
    for site in sites[np.sort(first)]:
        entity = whole.entity[site]
        result.append(
            {
                "id": str(whole.chain[site]),
                "name": whole.names.get(entity, "").strip() or f"Entity {entity}",
                "kind": whole.kinds.get(entity, "") or "polymer",
            }
        )
    return result


def _joined(groups):
    """Resolve entity groups before projection so occlusion order stays correct."""
    joined = {}
    regions = []
    for group in groups:
        # Two copies of one entity may have different author numbering or
        # manual boundaries. Never apply the first chain's masks to the next.
        if group.spans is not None or group.positions is not None:
            regions.append(group)
            continue
        if group.key in joined:
            previous = joined[group.key]
            joined[group.key] = replace(previous, chains=previous.chains + group.chains)
        else:
            joined[group.key] = replace(group, joined=True)
    return (*joined.values(), *regions)


def _intervals(ranges):
    values = tuple(tuple(pair) for pair in ranges)
    if (
        not values
        or len(values) > 256
        or any(
            len(pair) != 2
            or not all(isinstance(n, int) for n in pair)
            or pair[0] > pair[1]
            for pair in values
        )
    ):
        raise StructureError("Use ordered, inclusive residue intervals.")
    return values


def _runs(values):
    unique = np.unique(values)
    return tuple(
        (int(row[0]), int(row[-1]))
        for row in np.split(unique, np.flatnonzero(np.diff(unique) > 1) + 1)
    )


def _regions(whole, groups, regions):
    """Partition observed sites once. Never guess missing residues or their domain."""
    from .selection import group_mask

    colors = ("steel", "clay", "sage", "ochre", "ink", "blush")
    parts = []
    for group in groups:
        chain = group.chains[0]
        own = [r for r in regions if r["chain"] == chain]
        if not own:
            parts.append(group)
            continue
        unused = group_mask(whole, group)
        for i, region in enumerate(own):
            spans = _intervals(region["spans"])
            positions = (
                _intervals(region["positions"]) if region.get("positions") else None
            )
            name = region.get("name") or f"Region {i + 1}"
            ranges = ", ".join(f"{a}–{b}" for a, b in spans)
            label = name if ranges in name else f"{name} · {ranges}"
            part = replace(
                group,
                key=f"{group.key}-region-{i + 1}",
                label=label,
                spans=spans,
                positions=positions,
                tone=colors[i % len(colors)],
                fold=(),
            )
            selected = group_mask(whole, part)
            if not selected.any():
                raise StructureError(
                    f"No observed coordinates in {label}, chain {chain}."
                )
            if (selected & ~unused).any():
                raise StructureError(f"Overlapping residue ranges on chain {chain}.")
            unused &= ~selected
            parts.append(part)
        if unused.any():
            relative = (
                whole.position is not None and (whole.position[unused] != 0).all()
            )
            parts.append(
                replace(
                    group,
                    key=group.key + "-other",
                    label="Other residues",
                    positions=_runs(whole.position[unused]) if relative else None,
                    spans=None if relative else _runs(whole.seq[unused]),
                    tone="stone",
                    fold=(),
                )
            )
    return tuple(parts)


def recipe_for(
    model: Model,
    *,
    look="auto",
    grouping="chain",
    chains=None,
    regions=None,
    ligands=None,
    angle="auto",
):
    """Build a self-contained view recipe for the original, unfiltered model.

    Manual intervals use inclusive author numbers. Archive records may also
    include label_seq_id intervals to disambiguate jumps in author numbering.
    """
    from .bound import components
    from .viewpoint import scan

    if grouping not in ("chain", "entity"):
        raise StructureError("Choose chain or entity grouping.")
    if angle not in ("fixed", "auto"):
        raise StructureError("Choose fixed or automatic camera orientation.")
    whole = assemble(model)
    options = _chains(whole)
    ids = {item["id"] for item in options}
    if not options:
        raise StructureError(
            "No polymer chains in assembly 1. Open a structure with polymer coordinates."
        )
    if chains is not None:
        if not chains or isinstance(chains, str):
            raise StructureError("Select at least one polymer chain.")
        unknown = set(chains) - ids
        if unknown:
            raise StructureError(
                "Unknown author chain IDs: " + ", ".join(sorted(unknown))
            )
        whole = whole.take(np.isin(whole.chain, list(chains)))
    look = choose(whole, None, look)
    trace = look == "ribbon"
    whole, view = camera(whole, None, trace=trace)
    groups = automatic(whole)
    if trace:
        groups = fold_groups(whole, groups, include_ligands=False)
    regions = regions or []
    if len(regions) > 128 or any(r["chain"] not in ids for r in regions):
        raise StructureError("Choose up to 128 regions on known author chains.")
    if regions:
        groups = _regions(whole, groups, regions)
    if grouping == "entity":
        groups = _joined(groups)
    entries, markers, notes = components(whole, ligands)
    groups = (*groups, *markers)
    if (
        not trace
        and len(groups) > 120
        and not regions
        and not markers
        and chains is None
        and grouping == "chain"
    ):
        # Keep the indexed projection path for assemblies with hundreds of copies.
        groups = ()
    samples = 0
    if angle == "auto":
        view, samples = scan(whole, groups, view)
    if whole.weight > 1:
        notes.append(
            "Large structure reduced to backbone sites. Nonpolymer sites are omitted."
        )
    if angle == "auto" and not samples and len(groups) > 1:
        notes.append(
            "Using the principal view for this large assembly. Adjust the angle manually."
        )
    recipe = Recipe(
        "projection",
        "Molecular structure",
        "",
        model.id,
        groups,
        tuple(view.as_quat()),
        preferred=look,
    )
    return recipe, {
        "chains": options,
        "ligands": entries,
        "warnings": notes,
        "regions": list(regions),
        "look": look,
        "rotation": view.as_quat().tolist(),
        "samples": samples,
    }


def _report(scene, info):
    from .bound import OVERLAY_NOTE

    notes = info["warnings"]
    visible = set(drawn(scene))
    if scene.look == "darkfield":
        names = {m.name.partition(", ")[2] for g in scene.layers for m in g.marks}
        visible |= {
            label for label in scene.parts if label.split(", chain")[0] in names
        }
        notes.append(
            "Darkfield sections can combine copies and strands of the same molecule."
        )
    missing = [label for label in scene.parts if label not in visible]
    if missing:
        notes.append(
            "Not visible in this view: "
            + "; ".join(missing)
            + ". Try another angle or style."
        )
    entries = info["ligands"]
    for item in entries:
        item["visible"] = item["selected"] and item["id"] in visible
    omitted = [item["id"] for item in entries if not item["visible"]]
    if omitted:
        notes.append("Nonpolymer components not shown: " + ", ".join(omitted) + ".")
    if any(item["visible"] for item in entries):
        notes.append(OVERLAY_NOTE)
    info["look"] = scene.look


def render(model: Model, *, look="auto", turn=(0, 0, 0), **settings):
    """Render assembly 1, with an optional XYZ rotation in degrees after the base view."""
    if np.shape(turn) != (3,) or not np.isfinite(turn).all():
        raise StructureError("Use three finite angles in degrees.")
    rotation = Rotation.from_euler("xyz", turn, degrees=True)
    recipe, info = recipe_for(model, look=look, **settings)
    scene = compose(model, recipe, look, turn=rotation)
    _report(scene, info)
    return scene, info
