"""Curated views of public structures.

A recipe records what is drawn, how it is grouped and where the camera stands.
Omitted residues and ligands are written down in `note`. Coordinates come from
the PDB archive when a drawing is made. They are not stored in the repository.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from .cif import Model, StructureError, assemble
from .surface import SIDE, VOXEL, Part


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


@dataclass(frozen=True)
class Recipe:
    id: str
    label: str
    zh: str
    pdb: str
    groups: tuple[Group, ...]
    view: tuple[float, float, float, float]  # quaternion x, y, z, w from file axes
    note: str = ""
    folds: bool = True
    fill: float = 560
    detail: float = 1.0
    gap: int = 5
    least: int = 230
    assembly: str = "1"


@dataclass
class Subject:
    """Parts projected on the style canvas, ready for any look."""

    parts: list[Part]
    scale: float  # style units per Angstrom
    accent: tuple[str, ...]
    folds: bool = True
    gap: int = 5  # paper between parts, in style units
    least: int = 230  # smallest visible piece worth drawing, in square units


def principal_view(model: Model) -> Rotation:
    """Longest axis upright, with signs fixed so a file always gives one view."""
    centred = model.xyz - model.xyz.mean(0)
    _, axes = np.linalg.eigh(np.cov(centred.T))
    axes = axes[:, ::-1]
    axes = axes * np.sign(axes[np.abs(axes).argmax(0), range(3)])
    x, y = axes[:, 1], axes[:, 0]
    return Rotation.from_matrix(np.stack([x, y, np.cross(x, y)]))


def automatic(model: Model) -> tuple[Group, ...]:
    """One group per polymer entity. Nucleic acids take the ink tones."""
    protein, nucleic, result = ["clay", "ochre", "sage", "blush"], ["ink", "steel"], []
    present = [e for e in model.names if (model.polymer & (model.entity == e)).any()]
    if not present:
        present = list(dict.fromkeys(model.entity[model.polymer]))
    has_protein = any("nucleotide" not in model.kinds.get(e, "") for e in present)
    for n, entity in enumerate(present):
        atoms = model.polymer & (model.entity == entity)
        chains = list(dict.fromkeys(model.chain[atoms]))
        nucleotide = "nucleotide" in model.kinds.get(entity, "")
        label = model.names.get(entity, "").strip().capitalize() or f"Entity {entity}"
        tones = nucleic if nucleotide else protein
        alone = len(present) == 1
        for j, chain in enumerate(chains):
            tone = tones[(j if alone else n) % len(tones)]
            accent = (nucleotide and has_protein) or (
                not nucleotide and len(chains) > 1 and alone and j == 0
            )
            result.append(
                Group(f"entity-{entity}", label, tone, (chain,), accent=accent)
            )
    return tuple(result)


def _slug(text):
    return "".join(c if c.isalnum() else "-" for c in str(text).lower()).strip("-")


def project(
    model: Model,
    groups=None,
    view: Rotation | None = None,
    *,
    fill=560.0,
    detail=1.0,
    folds=True,
    centre=None,
    scale=None,
) -> Subject:
    """Orient, scale and split a model into parts.

    The style canvas has x to the right, y down and z toward the viewer, so the
    vertical axis is negated here. Without that every drawing would show the
    mirror image and DNA would wind to the left.
    """
    groups = groups or automatic(model)
    view = view or principal_view(model)
    picked = []
    for group in groups:
        if group.ligand:
            mask = np.isin(model.comp, group.ligand)
        else:
            mask = model.polymer.copy()
        if group.chains is not None:
            mask &= np.isin(model.chain, group.chains)
        if group.copies is not None:
            mask &= np.isin(model.copy + 1, group.copies)
        if group.spans is not None:
            mask &= np.any(
                [(model.seq >= a) & (model.seq <= b) for a, b in group.spans], axis=0
            )
        if not mask.any():
            raise StructureError(
                f"{model.id} has no atoms for the group {group.label!r}."
            )
        nucleic = bool(model.nucleic()[mask].mean() > 0.5)
        if group.joined:
            picked.append((group, group.key, group.label, mask, nucleic))
            continue
        copies = len(np.unique(model.copy[mask]))
        for copy in np.unique(model.copy[mask]):
            for chain in dict.fromkeys(model.chain[mask]):
                name = (
                    group.label
                    or model.names[model.entity[mask & (model.chain == chain)][0]]
                )
                one = mask & (model.chain == chain) & (model.copy == copy)
                if one.any():
                    key = f"{group.key}-{_slug(chain)}" + (
                        f"-{copy + 1}" if copies > 1 else ""
                    )
                    label = f"{name}, chain {chain}" + (
                        f", copy {copy + 1}" if copies > 1 else ""
                    )
                    picked.append((group, key, label, one, nucleic))
    used = np.any([p[3] for p in picked], axis=0)
    turned = view.apply(model.xyz) * [1, -1, 1]
    if centre is None:
        centre = (turned[used].min(0) + turned[used].max(0)) / 2
    if scale is None:
        span = np.ptp(turned[used], axis=0)[:2].max()
        scale = (fill - 4 * VOXEL) / span
    flat = (turned - centre) * scale + [SIDE / 2, SIDE / 2, 0]
    parts, accent = [], []
    for group, key, label, mask, nucleic in picked:
        # Smoothing is constant on the page, but never finer than 2 Angstrom.
        # Below that the relief of single side chains reads as camouflage.
        sigma = max(10.6, 1.6 * scale) if nucleic else max(13.25, 2.0 * scale)
        sigma /= detail
        parts.append(Part(key, label, group.tone, flat[mask], sigma, nucleic))
        if group.accent:
            accent.append(key)
    return Subject(parts, scale, tuple(accent), folds)


def prepare(
    model: Model, recipe: Recipe | None = None, *, turn: Rotation | None = None
) -> Subject:
    """Apply a recipe, or the automatic grouping and view when there is none."""
    if recipe is None:
        whole = assemble(model)
        return project(whole, None, turn * principal_view(whole) if turn else None)
    whole = assemble(model, recipe.assembly)
    view = Rotation.from_quat(recipe.view)
    subject = project(
        whole,
        recipe.groups,
        turn * view if turn else view,
        fill=recipe.fill,
        detail=recipe.detail,
        folds=recipe.folds,
    )
    subject.gap, subject.least = recipe.gap, recipe.least
    return subject


def _split(text):
    return tuple(text.split())


def _group(key, label, tone, chains=None, spans=None, **options):
    chains = _split(chains) if chains else None
    return Group(key, label, tone, chains, spans, **options)


RECIPES = (
    Recipe(
        "nucleosome",
        "Nucleosome",
        "核小体",
        "1AOI",
        (
            _group("dna-1", "DNA strand", "ink", "I", accent=True),
            _group("dna-2", "DNA strand", "steel", "J", accent=True),
            _group("h3", "Histone H3", "clay", "A E", ((39, 135),)),
            _group("h4", "Histone H4", "ochre", "B F", ((22, 102),)),
            _group("h2a", "Histone H2A", "sage", "C G", ((14, 118),)),
            _group("h2b", "Histone H2B", "blush", "D H", ((31, 122),)),
        ),
        (-0.12843, 0.97181, -0.13941, -0.14018),
        "Histone tails are cropped to H3 39-135, H4 22-102, H2A 14-118 and H2B 31-122.",
        folds=False,
    ),
    Recipe(
        "antibody",
        "Antibody, IgG2a",
        "抗体 IgG2a",
        "1IGT",
        (
            _group("heavy-1", "Heavy chain", "ink", "B"),
            _group("heavy-2", "Heavy chain", "steel", "D"),
            _group("light-1", "Light chain", "clay", "A", accent=True),
            _group("light-2", "Light chain", "ochre", "C", accent=True),
            _group(
                "glycan",
                "N-linked glycan",
                "sage",
                "E F",
                ligand=("NAG", "BMA", "MAN", "GAL", "FUC", "FUL"),
            ),
        ),
        (-0.74898, 0.60117, -0.11915, 0.25183),
        fill=600,
        detail=1.35,
        gap=3,
        least=60,
    ),
    Recipe(
        "spike",
        "SARS-CoV-2 spike",
        "新冠病毒刺突蛋白",
        "6VXX",
        (
            _group("protomer-1", "Spike protomer", "clay", "A", accent=True),
            _group("protomer-2", "Spike protomer", "ink", "B"),
            _group("protomer-3", "Spike protomer", "ochre", "C"),
        ),
        (0.29933, -0.64062, -0.64062, -0.29933),
        "Closed ectodomain trimer. Glycans, the stalk and the membrane anchor are not drawn.",
        fill=600,
    ),
    Recipe(
        "potassium-channel",
        "Potassium channel, KcsA",
        "钾离子通道 KcsA",
        "1BL8",
        (
            _group("subunit-1", "Channel subunit", "clay", "A", accent=True),
            _group("subunit-2", "Channel subunit", "ink", "B"),
            _group("subunit-3", "Channel subunit", "ochre", "C", accent=True),
            _group("subunit-4", "Channel subunit", "steel", "D"),
        ),
        (-0.53031, 0.53055, -0.46464, -0.47054),
        "Extracellular side up. Potassium ions sit inside the pore and are hidden.",
    ),
    Recipe(
        "hemoglobin",
        "Hemoglobin",
        "血红蛋白",
        "1A3N",
        (
            _group("alpha", "Alpha globin", "clay", "A C"),
            _group("beta", "Beta globin", "ochre", "B D"),
            _group("heme", "Heme", "ink", ligand=("HEM",), accent=True),
        ),
        (0.52795, 0.51204, 0.54083, 0.40815),
        "Deoxy form.",
    ),
    Recipe(
        "atp-synthase",
        "ATP synthase",
        "ATP 合酶",
        "6N2Y",
        (
            _group("alpha", "Subunit alpha", "ochre", "A B C"),
            _group("beta", "Subunit beta", "clay", "D E F"),
            _group("gamma", "Subunit gamma", "ink", "G", accent=True),
            _group("epsilon", "Subunit epsilon", "steel", "H", accent=True),
            _group("delta", "Subunit delta", "sage", "I"),
            _group("stalk-1", "Subunit b", "steel", "b1"),
            _group("stalk-2", "Subunit b", "ink", "b2"),
            _group("a", "Subunit a", "sage", "a"),
            _group(
                "ring",
                "Subunit c",
                "blush",
                "c0 c1 c2 c3 c4 c5 c6 c7 c8 c9",
                accent=True,
            ),
        ),
        (0.64893, 0.40145, 0.38085, -0.52219),
        "Bacillus PS3 enzyme, rotational class 1. Nucleotides are not drawn.",
        fill=600,
    ),
    Recipe(
        "chaperonin",
        "GroEL and GroES",
        "伴侣蛋白 GroEL/GroES",
        "1AON",
        (
            _group("groes", "GroES", "ink", "O P Q R S T U", accent=True),
            _group("cis", "GroEL, cis ring", "clay", "A B C D E F G"),
            _group("trans", "GroEL, trans ring", "ochre", "H I J K L M N"),
        ),
        (0.44848, -0.65996, 0.49797, 0.33961),
        "ADP is not drawn.",
        fill=590,
    ),
    Recipe(
        "trna",
        "Transfer RNA",
        "转运 RNA",
        "1EHZ",
        (
            _group("acceptor", "Acceptor stem", "ink", None, ((1, 7), (66, 76))),
            _group("d-arm", "D arm", "sage", None, ((8, 26),)),
            _group(
                "anticodon", "Anticodon arm", "clay", None, ((27, 43),), accent=True
            ),
            _group("variable", "Variable loop", "blush", None, ((44, 48),)),
            _group("t-arm", "T arm", "ochre", None, ((49, 65),)),
        ),
        (-0.36108, 0.7349, 0.50025, 0.2816),
        "Yeast phenylalanine tRNA. Linker residues 8, 9 and 26 are drawn with the D arm.",
    ),
    Recipe(
        "ribosome",
        "Bacterial ribosome",
        "细菌核糖体",
        "4V4Q",
        (
            _group("rrna-16s", "", "ochre", "AA"),
            _group(
                "small",
                "",
                "clay",
                "AB AC AD AE AF AG AH AI AJ AK AL AM AN AO AP AQ AR AS AT AU",
            ),
            _group("rrna-23s", "", "steel", "BB", accent=True),
            _group("rrna-5s", "", "ink", "BA", accent=True),
            _group(
                "large",
                "",
                "sage",
                "BC BD BE BF BG BH BI BJ BK BL BM BN BO BP BQ BR BS BT BU BV BW BX BY "
                "BZ B0 B1 B2 B3 B4",
                accent=True,
            ),
        ),
        (-0.09498, 0.78818, 0.49527, 0.35278),
        "Escherichia coli 70S, the first of two ribosomes in the crystal. No tRNA or mRNA.",
        fill=600,
    ),
    Recipe(
        "cas9",
        "CRISPR-Cas9 with target DNA",
        "CRISPR-Cas9 与靶 DNA",
        "5F9R",
        (
            _group("rec", "Cas9 REC lobe", "ochre", "B", ((60, 717),)),
            _group(
                "ruvc",
                "Cas9 RuvC domain",
                "sage",
                "B",
                ((1, 59), (718, 774), (909, 1098)),
            ),
            _group("hnh", "Cas9 HNH domain", "clay", "B", ((775, 908),)),
            _group("pi", "Cas9 PAM-interacting domain", "blush", "B", ((1099, 1368),)),
            _group("guide", "Guide RNA", "ink", "A", accent=True),
            _group("target", "Target DNA strand", "steel", "C", accent=True),
            _group("non-target", "Non-target DNA strand", "steel", "D", accent=True),
        ),
        (-0.4508, 0.7718, -0.05837, 0.44463),
        "Domain boundaries follow Nishimasu et al. 2014, 10.1016/j.cell.2014.02.001.",
        fill=600,
    ),
    Recipe(
        "proteasome",
        "20S proteasome",
        "20S 蛋白酶体",
        "1RYP",
        (
            _group(
                "alpha", "Alpha ring subunit", "steel", "A B C D E F G O P Q R S T U"
            ),
            _group(
                "beta",
                "Beta ring subunit",
                "clay",
                "H I J K L M N V W X Y Z 1 2",
                accent=True,
            ),
        ),
        (0.11151, 0.11332, 0.0083, 0.98725),
        "Yeast core particle.",
        fill=590,
    ),
    Recipe(
        "aav2",
        "AAV2 capsid",
        "AAV2 衣壳",
        "1LP3",
        (
            _group(
                "trimer", "Capsid protein", "clay", copies=(15, 16, 28), accent=True
            ),
            _group(
                "shell",
                "Capsid protein",
                "sage",
                copies=tuple(k for k in range(1, 61) if k not in (15, 16, 28)),
            ),
        ),
        (-0.32444, 0.76996, 0.0, 0.54946),
        "All 60 copies of the icosahedral capsid, seen along a threefold axis. "
        "The trimer nearest the viewer is highlighted.",
        folds=False,
        fill=640,
    ),
)


def recipe(key: str) -> Recipe:
    for item in RECIPES:
        if key.lower() in (item.id, item.pdb.lower()):
            return item
    raise StructureError(
        f"No curated structure {key!r}. Choose from {', '.join(r.id for r in RECIPES)}."
    )
