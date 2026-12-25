"""Automatic chain grouping, look choice and indexing of assembly copies."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from . import backbone
from .cif import Model


@dataclass(frozen=True)
class Group:
    """Atoms drawn as one object per chain and copy.

    label    shown in the Selection Pane, or "" to use the entity name in the file
    chains   auth_asym_id values, or None for every polymer chain
    spans    inclusive author residue ranges, or None for the whole chain
    ligand   residue names to draw instead of the polymer
    copies   assembly operator numbers, counted from 1, or None for all
    joined   draw all listed chains as a single object
    """

    key: str
    label: str
    tone: str
    chains: tuple[str, ...] | None = None
    spans: tuple[tuple[int, int], ...] | None = None
    ligand: tuple[str, ...] = ()
    copies: tuple[int, ...] | None = None
    joined: bool = False
    accent: bool = False
    fold: tuple[str, ...] = ()  # ribbon tones of helices, strands and loops
    sticks: bool = False  # ribbon look: draw a short peptide atom by atom
    positions: tuple[tuple[int, int], ...] | None = (
        None  # label_seq_id, for archive ranges
    )
    overlay: bool = False  # explicitly projected nonpolymer sites, independent of depth


def group_mask(model: Model, group: Group) -> np.ndarray:
    """Coordinate sites belonging to one authored part, before projection."""
    mask = np.isin(model.comp, group.ligand) if group.ligand else model.polymer.copy()
    if group.overlay:
        mask &= ~model.polymer
    if group.chains is not None:
        mask &= np.isin(model.chain, group.chains)
    if group.copies is not None:
        mask &= np.isin(model.copy + 1, group.copies)
    spans = group.positions if group.positions is not None else group.spans
    if spans is not None:
        seq = model.position if group.positions is not None else model.seq
        inside = np.zeros(len(seq), dtype=bool)
        for a, b in spans:
            inside |= (seq >= a) & (seq <= b)
        mask &= inside
    return mask


def automatic(model: Model) -> tuple[Group, ...]:
    """One group per polymer entity. Nucleic acids take the ink tones."""
    protein, nucleic, result = ["clay", "ochre", "sage", "blush"], ["ink", "steel"], []
    # Partial _entity tables are common in local exports. Keep unnamed chains.
    observed = dict.fromkeys(model.entity[model.polymer])
    present = [e for e in model.names if e in observed]
    present.extend(e for e in observed if e not in model.names)
    has_protein = any("nucleotide" not in model.kinds.get(e, "") for e in present)
    for n, entity in enumerate(present):
        atoms = model.polymer & (model.entity == entity)
        chains = list(dict.fromkeys(model.chain[atoms]))
        nucleotide = "nucleotide" in model.kinds.get(entity, "")
        label = model.names.get(entity, "").strip() or f"Entity {entity}"
        tones = nucleic if nucleotide else protein
        alone = len(present) == 1
        for j, chain in enumerate(chains):
            tone = tones[(j if alone else n) % len(tones)]
            if alone and len(chains) > 120:
                tone = "steel"
            accent = (nucleotide and has_protein) or (
                not nucleotide and len(chains) > 1 and alone and j == 0
            )
            result.append(
                Group(f"entity-{slug(entity)}", label, tone, (chain,), accent=accent)
            )
    return tuple(result)


def slug(text):
    return "".join(
        c if c.isascii() and c.isalnum() else "-" for c in str(text).lower()
    ).strip("-")[:55]


def indexed(model, groups):
    """Partition once. A full atom mask per capsid subunit would cost gigabytes."""
    order = np.flatnonzero(model.polymer)
    order = order[np.lexsort((model.copy[order], model.chain[order]))]
    chain, copy = model.chain[order], model.copy[order]
    cuts = np.flatnonzero((chain[1:] != chain[:-1]) | (copy[1:] != copy[:-1]))
    index = {}
    for ids in np.split(order, cuts + 1):
        if len(ids):
            index.setdefault(model.chain[ids[0]], []).append(ids)
    for group in groups:
        chain = group.chains[0]
        copies = index[chain]
        for ids in copies:
            copy = model.copy[ids[0]] + 1
            key = f"{group.key}-{slug(chain)}"
            name = f"{group.label}, chain {chain}"
            if len(copies) > 1:
                key += f"-{copy}"
                name += f", copy {copy}"
            nucleic = "nucleotide" in model.kinds.get(model.entity[ids[0]], "")
            yield group, key, name, ids, nucleic


def choose(model, recipe=None, look="auto"):
    """Base the default on the assembled molecule, not just the asymmetric unit."""
    if look != "auto":
        return look
    if recipe:
        return recipe.preferred
    sites = model.polymer & np.isin(model.atom, ["CA", "P", "C4'"])
    chains, counts = np.unique(model.asym[sites], return_counts=True)
    groups = model.assemblies.get("1")
    if groups:
        sizes = dict(zip(chains, counts))
        count = sum(sizes.get(c, 0) for ids, _, _ in groups for c in ids)
    else:
        count = counts.sum()
    return "ribbon" if 2 <= count <= 720 else "cutout"


def fold_groups(model, groups, *, include_ligands=True):
    """Colour the elements of a single fold. Mark small bound molecules separately."""
    result = []
    for group in groups:
        own = model.polymer & (model.chain == group.chains[0])
        nucleic = "nucleotide" in model.kinds.get(model.entity[own][0], "")
        if nucleic:
            base = "ochre" if group.tone == "ink" else "sage"
            group = replace(group, fold=(group.tone, base))
        elif len(groups) == 1:
            group = replace(group, fold=("clay", "steel", "stone"))
        elif np.unique(model.position[own]).size <= 8 and own.sum() <= 500:
            group = replace(group, tone="ink", sticks=True)
        result.append(group)
    if not include_ligands:
        return tuple(result)
    for comp in np.unique(model.comp):
        if comp in backbone.STANDARD:
            continue
        atoms = model.comp == comp
        if model.polymer[atoms].all():
            if (model.atom[atoms] != "CA1").all():
                continue
        elif atoms.sum() < 5 and comp not in ("ZN", "FE", "CU", "MN", "MG"):
            continue
        if atoms.sum() <= 500:
            result.append(
                Group(f"ligand-{slug(comp)}", str(comp), "ochre", ligand=(comp,))
            )
    return tuple(result)
