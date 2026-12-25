"""Editable ligand close-ups, with distances measured in the original 3D model."""

from __future__ import annotations

import re

import numpy as np
from harness.scene import measure, mix

from .cif import Model, StructureError, assemble


def sites(whole: Model) -> list[dict]:
    """Offer only non-polymer sites unambiguously addressable by plate.select."""
    choices = {}
    for i in np.flatnonzero(~whole.polymer):
        chain = str(whole.chain[i])
        comp = str(whole.comp[i])
        number = int(whole.seq[i])
        copy = int(whole.copy[i]) + 1
        if not re.fullmatch(r"[^:@\s]+", chain) or not re.fullmatch(
            r"[A-Za-z0-9]+", comp
        ):
            continue
        key = (chain, comp, number, copy)
        choices.setdefault(key, set()).add(str(whole.asym[i]))
    return [
        {
            "selector": f"ligand:{chain}:{comp}:{number}@{copy}",
            "label": f"{comp} {number} · {chain} · copy {copy}",
        }
        for (chain, comp, number, copy), ids in sorted(choices.items())
        if len(ids) == 1
    ]


def options(model: Model, chains=None) -> list[dict]:
    whole = assemble(model)
    if chains is not None:
        whole = whole.take(np.isin(whole.chain, list(chains)))
    return sites(whole)


def view(
    model: Model,
    *,
    selector,
    look="auto",
    turn=(0, 0, 0),
    chains=None,
    grouping="chain",
    regions=None,
    ligands=None,
    angle="auto",
):
    """Render a Studio plate without resolving a file, cache key or external ID."""
    from .bound import OVERLAY_NOTE
    from .editor import recipe_for
    from .plate import build

    if not isinstance(selector, str) or not selector.startswith("ligand:"):
        raise StructureError("Select one ligand site for its close-up.")
    if np.shape(turn) != (3,) or not np.isfinite(turn).all():
        raise StructureError("Use three finite angles in degrees.")
    recipe, info = recipe_for(
        model,
        look=look,
        grouping=grouping,
        chains=chains,
        regions=regions,
        ligands=ligands,
        angle=angle,
    )
    scene, record = build(
        model,
        recipe,
        look,
        source=None,
        detail=selector,
        turn_degrees=list(turn),
        chains=chains,
    )
    visible = set(record["views"]["reference"]["visible_layers"])
    notes = [*info["warnings"], *record["warnings"]]
    for item in info["ligands"]:
        item["visible"] = item["selected"] and item["id"] in visible
    omitted = [item["id"] for item in info["ligands"] if not item["visible"]]
    if omitted:
        notes.append("Nonpolymer components not shown in the reference view: " + ", ".join(omitted) + ".")
    if any(item["visible"] for item in info["ligands"]):
        notes.append(OVERLAY_NOTE)
    record["warnings"] = list(dict.fromkeys(notes))
    record["info"] = dict(info, look=record["look"], warnings=record["warnings"])
    return scene, record


CUTOFF = 4.0
SHOWN = 6


def _key(whole, i):
    # Keep separate label positions even when the deposited author number repeats.
    return (
        str(whole.asym[i]),
        int(whole.copy[i]),
        int(whole.seq[i]),
        int(whole.position[i]) if whole.position is not None else int(whole.seq[i]),
        str(whole.comp[i]),
    )


def neighbours(whole, ligand, chains=None):
    """Closest retained heavy-atom pair per residue, in assembly Cartesian coordinates."""
    from scipy.spatial import cKDTree

    if len(ligand.xyz) > 500 or whole.weight != 1:
        raise StructureError(
            "Choose a ligand with at most 500 sites in a full-atom structure."
        )
    keep = whole.polymer.copy()
    if chains is not None:
        keep &= np.isin(whole.chain, list(chains))
    ids = np.flatnonzero(keep)
    distances, indices = cKDTree(ligand.xyz).query(
        whole.xyz[ids], distance_upper_bound=np.nextafter(CUTOFF, np.inf)
    )
    closest = {}
    for j in np.flatnonzero(distances <= CUTOFF):
        atom = int(ids[j])
        key = _key(whole, atom)
        item = (float(distances[j]), atom, int(indices[j]))
        if key not in closest or item < closest[key]:
            closest[key] = item

    ranked = sorted(closest, key=lambda k: (closest[k][0], k))
    chosen = ranked[:SHOWN]
    contacts = []
    residues = []
    for key in chosen:
        asym, copy, number, position, comp = key
        distance, atom, other = closest[key]
        member = (
            keep
            & (whole.asym == asym)
            & (whole.copy == copy)
            & (whole.seq == number)
            & (whole.comp == comp)
        )
        if whole.position is not None:
            member &= whole.position == position
        members = np.flatnonzero(member)
        if len(members) > 500:
            raise StructureError("A residue has too many sites for an atom close-up.")
        contacts.append(
            {
                "chain": str(whole.chain[atom]),
                "copy": copy + 1,
                "label_asym_id": asym,
                "auth_seq_id": number,
                "label_seq_id": position if whole.position is not None else None,
                "residue": comp,
                "residue_atom": str(whole.atom[atom]),
                "ligand_atom": str(ligand.atom[other]),
                "distance_angstrom": round(distance, 6),
            }
        )
        residues.append(
            (whole.take(member), int(np.searchsorted(members, atom)), other)
        )
    notes = []
    for contact in contacts:
        number = contact["auth_seq_id"]
        positions = {p for a, c, n, p, _ in ranked if (a,c,n) == (contact["label_asym_id"],contact["copy"]-1,number)}
        if len(positions) > 1:
            contact["ambiguous_author_number"] = True
    if any(c.get("ambiguous_author_number") for c in contacts):
        notes.append("Repeated author number. Brackets show the mmCIF label_seq_id to distinguish residues.")
    if not contacts:
        notes.append(f"No polymer residues within {CUTOFF:g} Å of this ligand.")
    elif len(ranked) > SHOWN:
        notes.append(
            f"Showing the nearest {SHOWN} of {len(ranked)} residues within {CUTOFF:g} Å."
        )
    return residues, {
        "contacts": contacts,
        "nearby_residues": len(ranked),
        "cutoff_angstrom": CUTOFF,
        "measurement": "Minimum 3D distance between retained heavy atoms per polymer residue, measured before projection.",
        "warnings": notes,
    }


def _sticks(layer, part, points, scale, color, ink, page, highlighted):
    from .backbone import molecule

    radius = float(np.clip(scale * 0.20, 3.6, 8.5)) * (1.32 if highlighted else 1)
    elements = part.element if part.element is not None else np.full(len(points), "C")
    links = molecule(part.xyz, elements, 1).bonds
    # Intramolecular sticks only. No bond is inferred across the measured gap.
    edge = mix(color, ink, 0.56 if highlighted else 0.24)
    for i, j in links:
        if np.linalg.norm(points[i, :2] - points[j, :2]) < 0.1:
            continue
        pair = [tuple(points[i, :2]), tuple(points[j, :2])]
        layer.line(pair, edge, radius * 1.2, name="Stick")
        layer.line(pair, color, radius * 0.75, name="Stick fill")
    for i in np.argsort(points[:, 2], kind="stable"):
        x, y = points[i, :2]
        layer.oval(x, y, radius, radius, color, edge, 1.45, name=str(part.atom[i]))
        if highlighted:
            layer.oval(
                x - radius * 0.22,
                y - radius * 0.24,
                radius * 0.38,
                radius * 0.38,
                mix(color, page, 0.55),
                name="Highlight",
            )


def _badge(layer, i, x, y, ink, page):
    layer.oval(x, y, 15, 15, ink, page, 1.6, name="Reference")
    layer.text(str(i), x, y, 18, page, bold=True)


def _guide(layer, a, b, ink):
    span = np.linalg.norm(b - a)
    if span < 2:
        return
    dashes = max(1, round(span / 8))
    step = (b - a) / dashes
    ops = []
    for j in range(dashes):
        ops.extend([("M", tuple(a + j * step)), ("L", tuple(a + (j + 0.56) * step))])
    layer.path("3D distance guide", ops, stroke=ink, width=2.4)


def _tag_position(point, box, occupied, atoms):
    # Prefer short leaders outside the residue with enough clearance from atom centres.
    angle = np.arange(24) * np.pi / 12
    directions = np.stack((np.cos(angle), np.sin(angle)), axis=1)
    candidates = np.vstack([point + r * directions for r in (38, 62, 90, 122)])
    inside = (
        (candidates >= [box.x + 20, box.y + 20])
        & (candidates <= [box.right - 20, box.bottom - 20])
    ).all(axis=1)
    candidates = candidates[inside]
    spacing = np.linalg.norm(candidates[:, None] - atoms[None, :], axis=-1).min(axis=1)
    penalty = np.maximum(0, 32 - spacing) * 7
    if occupied:
        clearance = np.linalg.norm(
            candidates[:, None] - np.array(occupied)[None, :], axis=-1
        ).min(axis=1)
        penalty += np.maximum(0, 42 - clearance) * 100
    return candidates[np.argmin(np.linalg.norm(candidates - point, axis=1) + penalty)]


def draw_pocket(
    scene, whole, ligand, info, view, groups, palette, page, ink, box, chains
):
    """Project ligand and nearby residues with the overview rotation and one metric scale."""
    from .selection import group_mask

    residues, data = neighbours(whole, ligand, chains)
    parts = [ligand, *(residue for residue, _, _ in residues)]
    oriented = [view.apply(part.xyz) * [1, -1, 1] for part in parts]
    points = np.vstack(oriented)
    center = (points.min(axis=0) + points.max(axis=0)) / 2
    scale = float((box.w - 122) / max(8, np.ptp(points[:, :2], axis=0).max()))
    projected = [(p - center) * scale + [box.cx, box.cy, 0] for p in oriented]
    atoms = np.vstack(projected)[:, :2]
    owners = [
        next((g for g in groups if group_mask(part, g).all()), None) for part in parts
    ]
    colors = [
        palette[g.tone if g else ("ochre" if i == 0 else "steel")]
        for i, g in enumerate(owners)
    ]
    info.update(
        representation="sticks",
        overview_group=owners[0].key if owners[0] else None,
        pocket=data,
    )
    data["ligand_color"] = colors[0]
    if owners[0] is None:
        data["warnings"].append("The selected ligand is drawn in the detail only.")

    first = len(scene.layers)
    for i, (part, _, _) in enumerate(residues, 1):
        contact = data["contacts"][i - 1]
        contact["color"] = colors[i]
        ident = f"{contact['chain']} {contact['residue']} {contact['auth_seq_id']}"
        label = f"{ident}, copy {contact['copy']}"
        layer = scene.layer(f"detail-residue-{i}", "node", label)
        _sticks(layer, part, projected[i], scale, colors[i], ink, page, False)
        layer.frame = layer.bounds

    selected = scene.layer("detail-selection", "node", info["label"])
    _sticks(selected, ligand, projected[0], scale, colors[0], ink, page, True)
    selected.frame = selected.bounds
    used = []
    for i, (_, atom, other) in enumerate(residues, 1):
        point = projected[i][atom, :2]
        label = scene.layer(f"detail-contact-{i}", "extra", f"Distance {i}")
        _guide(label, point, projected[0][other, :2], ink)
        target = _tag_position(point, box, used, atoms)
        used.append(target)
        label.line([tuple(point), tuple(target)], ink, 1, name="Residue leader")
        _badge(label, i, *target, ink, page)
        label.frame = label.bounds
    return scene.layers[first:], scale


def locate_site(scene, key, box, subject, whole, ligand, groups, ink, paper):
    """Ring this particular site among repeated copies in both overviews."""
    from .selection import group_mask
    from .surface import SIDE

    for group in groups:
        if not group.overlay or not group_mask(ligand, group).all():
            continue
        part = next((p for p in subject.parts if p.key == group.key), None)
        ids = np.flatnonzero(group_mask(whole, group))
        if part is None or len(ids) != len(part.points):
            continue
        match = ((whole.asym[ids] == ligand.asym[0]) & (whole.copy[ids] == ligand.copy[0])
                 & (whole.seq[ids] == ligand.seq[0]) & (whole.comp[ids] == ligand.comp[0]))
        if not match.any():
            continue
        xy = part.points[match,:2] * (box.w / SIDE) + [box.x,box.y]
        center = (xy.max(axis=0) + xy.min(axis=0)) / 2
        radius = np.linalg.norm(xy - center, axis=1).max() + 10
        ring = scene.layer(f"locator-{key}", "extra", "Selected ligand site")
        for pigment, width in ((paper, 5), (ink, 2.1)):
            ring.oval(*center, radius, radius, None, pigment, width, name="Site locator")
        ring.frame = ring.bounds
        return


def annotate(scene, records, data, side, margin, gap, page, ink):
    """Use one bar length in Å for all three views, calibrated to their projection."""
    maximum = max(view["projection_scale"] for view in records.values())
    units = max(n for n in (1, 2, 5, 10, 20, 50, 100) if n * maximum <= 132)
    for i, (key, rec) in enumerate(records.items()):
        bar = scene.layer(f"scale-{key}", "extra", f"{key.capitalize()} scale")
        length = units * rec["projection_scale"]
        rec["scale_bar"] = {"angstrom": units, "width": length}
        cx = margin + i * (side + gap) + side / 2
        x, y = cx - length / 2 - 25, side + 193
        bar.line([(x, y), (x + length, y)], ink, 2.4, name="Scale bar")
        for end in (x, x + length):
            bar.line([(end, y - 5), (end, y + 5)], ink, 2, name="Scale tick")
        bar.text(f"{units} Å", x + length + 13, y, 20, ink, align="left")
    layer = scene.layer("pocket-key", "extra", "Residue and distance key")
    y = side + 235
    layer.line(
        [(margin, y - 16), (scene.w - margin, y - 16)], mix(ink, page, 0.72), 1.5
    )
    contacts = data["contacts"]
    if not contacts:
        layer.text(data["warnings"][0], scene.w / 2, y + 64, 25, ink)
        return
    total = data["nearby_residues"]
    title = f"Nearest residues within {CUTOFF:g} Å"
    if total > len(contacts):
        title += f"   ·   {len(contacts)} of {total} shown"
    layer.text(title, margin, y + 12, 24, ink, bold=True, align="left")
    layer.text(
        "Author numbering   /   3D atom–atom distances",
        scene.w - margin,
        y + 12,
        21,
        ink,
        align="right",
    )
    for i, contact in enumerate(contacts):
        x = margin + (i % 3) * (side + gap)
        cy = y + 60 + i // 3 * 51
        cell = scene.layer(f"distance-{i + 1}", "extra", f"Pair {i + 1}")
        _badge(cell, i + 1, x + 15, cy, ink, page)
        label = f"{contact['chain']} / {contact['residue']} {contact['auth_seq_id']}"
        if contact.get("ambiguous_author_number"):
            label += f" [{contact['label_seq_id']}]"
        if any(c["copy"] != 1 for c in contacts):
            label += f" @{contact['copy']}"
        label += f"   {contact['residue_atom']}–{contact['ligand_atom']}"
        size = min(21, (side - 164) / max(0.1, measure(label, 1, "sans")))
        if size < 13:
            raise StructureError(
                "A pocket label is too long. Shorten chain and atom labels in a local copy."
            )
        cell.text(label, x + 46, cy, size, ink, align="left")
        cell.text(
            f"{contact['distance_angstrom']:.1f} Å",
            x + side - 10,
            cy,
            23,
            ink,
            bold=True,
            align="right",
        )
        cell.frame = cell.bounds
