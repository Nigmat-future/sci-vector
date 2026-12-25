"""Choose and label nonpolymer components. Keep foreground markers explicit."""

from __future__ import annotations

import numpy as np
from harness.scene import mix

from .cif import StructureError
from .selection import Group, slug
from .surface import SIDE

# A display heuristic only. A known buffer can still be central to a study.
_COMMON = {
    "ion": "NA CL CA MG CU ZN MN FE FE2 CO K NI CD CS SR BR I YB RB HG BA",
    "buffer": "SO4 PO4 NO3 ACE ACT ACY GOL EDO PEG PGE PG4 P6G 1PE MPD DMS DTT FMT TRS MES HEP BME IPA EOH CIT",
    "sugar": "MAN BMA NAG NDG BGC GLC FUC GAL GLA SIA XYS XYP FUL A2G FRU",
    "lipid": "CLR CHS Y01 3PE POP PO3 PEA LDA OLA LMT LMN BOG DDM LPP",
}
_CATEGORY = {code: kind for kind, codes in _COMMON.items() for code in codes.split()}
OVERLAY_NOTE = (
    "Ligands are foreground markers at their projected coordinates, not evidence "
    "of surface exposure. Bonds are estimated from interatomic distances."
)


def _category(code, name):
    if code in _CATEGORY:
        return _CATEGORY[code]
    name = name.lower()
    if name.endswith(" ion"):
        return "ion"
    if any(s in name for s in ("pyranose", "pyranoside", "furanose", "glucosamine")):
        return "sugar"
    if any(s in name for s in ("cholesterol", "phosphocholine", "phosphoethanolamine")):
        return "lipid"
    if "ethylene glycol" in name:
        return "buffer"
    return "ligand"


def components(whole, ligands=None):
    """None uses a conservative default. An explicit list is always authoritative."""
    sites = np.flatnonzero(~whole.polymer)
    ids, first, counts = np.unique(
        whole.comp[sites], return_index=True, return_counts=True
    )
    if ligands is not None:
        unknown = set(ligands) - set(ids)
        if unknown:
            raise StructureError("Unknown component IDs: " + ", ".join(sorted(unknown)))
    entries, groups, notes = [], [], []
    budget = 6000
    for code, site, count in zip(ids, sites[first], counts):
        code = str(code)
        name = whole.names.get(whole.entity[site], "").strip() or code
        kind = _category(code, name)
        if kind == "ligand" and count < 5:
            kind = "small component"
        show = kind == "ligand" if ligands is None else code in ligands
        entries.append(
            {
                "id": code,
                "name": name,
                "selected": show,
                "visible": False,
                "category": kind,
            }
        )
        if not show:
            continue
        if count > budget or len(groups) >= 32:
            notes.append(
                f"{code} exceeds the marker budget. Show fewer components or select fewer chains."
            )
            continue
        budget -= count
        groups.append(
            Group(
                f"ligand-{slug(code)}",
                code,
                "ochre",
                ligand=(code,),
                chains=tuple(
                    str(c)
                    for c in np.unique(whole.chain[sites[whole.comp[sites] == code]])
                ),
                joined=True,
                overlay=True,
                accent=True,
            )
        )
    return entries, groups, notes


def paint(scene, subject, markers, box, prefix, palette):
    """Draw in the same frame as the protein, including genuinely buried sites."""
    k = box.w / SIDE
    radius = float(np.clip(subject.scale * 0.45, 2.4, 5.5)) * k
    offset = np.array((box.x, box.y))
    for part in markers:
        layer = scene.layer(prefix + part.key, "node", part.label, box)
        color = palette[part.tone]
        shadow = mix(color, "172833", 0.58)
        for molecule in part.molecules:
            xy = molecule.points[:, :2] * k + offset
            for a, b in molecule.bonds:
                layer.line(
                    [tuple(xy[a]), tuple(xy[b])], shadow, radius, name="Projected bond"
                )
        for x, y in part.points[np.argsort(part.points[:, 2]), :2] * k + offset:
            layer.oval(
                x, y, radius, radius, color, shadow, 0.8 * k, name="Projected atom"
            )
