"""Curated views of public structures.

A recipe records what is drawn, how it is grouped and where the camera stands.
Omitted residues and ligands are written down in `note`. Coordinates come from
the PDB archive when a drawing is made. They are not stored in the repository.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from scipy.spatial.transform import Rotation

from . import backbone
from .cif import Model, StructureError, assemble
from .selection import Group, automatic, choose, fold_groups, group_mask, indexed, slug
from .surface import SIDE, VOXEL, Part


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
    preferred: str = "cutout"
    page: str = "red"  # page colour of the poster look


@dataclass
class Subject:
    """Parts projected on the style canvas, ready for any look."""

    parts: list[Part]
    scale: float  # style units per Angstrom
    accent: tuple[str, ...]
    folds: bool = True
    gap: int = 5  # paper between parts, in style units
    least: int = 230  # smallest visible piece worth drawing, in square units
    page: str = "red"  # page colour of the poster look


def principal_view(model: Model) -> Rotation:
    """Longest axis upright, with signs fixed so a file always gives one view."""
    if len(model.xyz) < 2:
        raise StructureError(f"{model.id} needs at least two sites for a drawing.")
    centred = model.xyz - model.xyz.mean(0)
    _, axes = np.linalg.eigh(np.cov(centred.T))
    axes = axes[:, ::-1]
    axes = axes * np.sign(axes[np.abs(axes).argmax(0), range(3)])
    x, y = axes[:, 1], axes[:, 0]
    return Rotation.from_matrix(np.stack([x, y, np.cross(x, y)]))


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
    trace=False,
) -> Subject:
    """Orient, scale and split a model into parts.

    The style canvas has x to the right, y down and z toward the viewer, so the
    vertical axis is negated here. Without that every drawing would show the
    mirror image and DNA would wind to the left. `trace` adds the backbones and
    ligands that the ribbon look needs, in the same coordinates.
    """
    view = view or principal_view(model)
    picked, used = [], np.zeros(len(model.xyz), bool)
    if not groups:
        groups = automatic(model)
        if not trace:
            picked = list(indexed(model, groups))
            groups = ()
        else:
            groups = fold_groups(model, groups)
    nucleotides = model.nucleic()
    for group in groups:
        mask = group_mask(model, group)
        if not mask.any():
            raise StructureError(
                f"{model.id} has no atoms for the group {group.label!r}."
            )
        nucleic = bool(nucleotides[mask].mean() > 0.5)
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
                    key = f"{group.key}-{slug(chain)}" + (
                        f"-{copy + 1}" if copies > 1 else ""
                    )
                    label = f"{name}, chain {chain}" + (
                        f", copy {copy + 1}" if copies > 1 else ""
                    )
                    picked.append((group, key, label, one, nucleic))
    for _, _, _, mask, _ in picked:
        used[mask] = True
    if not used.any():
        raise StructureError(f"{model.id} has no drawable polymer chains.")
    turned = view.apply(model.xyz) * [1, -1, 1]
    if centre is None:
        centre = (turned[used].min(0) + turned[used].max(0)) / 2
    if scale is None:
        span = np.ptp(turned[used], axis=0)[:2].max()
        scale = (fill - 4 * VOXEL) / max(span, 10)
    flat = (turned - centre) * scale + [SIDE / 2, SIDE / 2, 0]
    parts, accent = [], []
    spans = backbone.ranges(model) if trace else {}
    keys = set()
    for group, key, label, mask, nucleic in picked:
        # Author chain names are case-sensitive, even when their slugs match.
        base, suffix = key, 1
        while key in keys:
            suffix += 1
            key = f"{base}-{suffix}"
        keys.add(key)
        # Smoothing is constant on the page, but never finer than 2 Angstrom.
        # Below that the relief of single side chains reads as camouflage.
        sigma = max(10.6, 1.6 * scale) if nucleic else max(13.25, 2.0 * scale)
        sigma /= detail
        part = Part(key, label, group.tone, flat[mask], sigma, nucleic, group.fold)
        part.overlay = group.overlay
        part.weight = model.weight
        if model.element is not None:
            part.element = model.element[mask]
        if group.overlay:
            # Split by residue, copy and chain before inferring any bonds.
            sites = {}
            for i in np.flatnonzero(mask):
                site = (model.asym[i], model.seq[i], model.copy[i])
                sites.setdefault(site, []).append(i)
            for indices in sites.values():
                if len(indices) <= 500 and model.element is not None:
                    part.molecules.append(
                        backbone.molecule(flat[indices], model.element[indices], scale)
                    )
        elif trace:
            _trace(part, model, group, flat, mask, scale, spans)
        else:
            atom = model.atom[mask]
            part.guide = part.points[atom == ("P" if nucleic else "CA")]
        parts.append(part)
        if group.accent:
            accent.append(part.key)
    return Subject(parts, scale, tuple(accent), folds)


def _trace(part, model, group, flat, mask, scale, spans):
    """Add what the ribbon look draws: backbones, or atoms and bonds."""
    if not group.ligand and not group.sticks:
        part.chains = backbone.follow(model, flat, mask, spans, scale)
        return
    atoms = np.flatnonzero(mask)
    sites = np.char.add(model.asym[atoms], np.char.mod("/%d", model.copy[atoms]))
    for site in dict.fromkeys(sites):
        one = atoms[sites == site]
        part.molecules.append(backbone.molecule(flat[one], model.element[one], scale))


def prepare(
    model: Model,
    recipe: Recipe | None = None,
    *,
    turn: Rotation | None = None,
    trace=False,
) -> Subject:
    """Apply a recipe, or the automatic grouping and view when there is none."""
    whole, view = camera(model, recipe, trace=trace)
    return projected(whole, recipe, turn * view if turn else view, trace=trace)


def camera(
    model: Model, recipe: Recipe | None, *, trace=False
) -> tuple[Model, Rotation]:
    """Resolve the assembly and orientation once for all views of a structure."""
    whole = assemble(model, recipe.assembly if recipe else "1")
    if trace:
        sites = np.isin(whole.atom, ["CA", "P"]) & whole.polymer
        if sites.sum() > 12_000 or len(whole.xyz) > 250_000:
            raise StructureError(
                "Too many residues for a ribbon drawing. Choose cutout or a smaller assembly."
            )
        if whole.position is None:
            whole = replace(whole, position=whole.seq)
    if recipe is None:
        view = principal_view(whole)
        if trace:
            view = backbone.open_view(whole, view)
        return whole, view
    return whole, Rotation.from_quat(recipe.view)


def projected(
    whole: Model, recipe: Recipe | None, view: Rotation, *, trace=False
) -> Subject:
    """Draw the same parts in a different orientation of an assembled model."""
    if recipe is None:
        return project(whole, None, view, trace=trace)
    subject = project(
        whole,
        recipe.groups,
        view,
        fill=recipe.fill,
        detail=recipe.detail,
        folds=recipe.folds,
        trace=trace,
    )
    subject.gap, subject.least = recipe.gap, recipe.least
    subject.page = recipe.page
    return subject


def trace(model, recipe=None, *, turn=None, look="auto", side=1200, tones=None):
    """Backbone strokes for the browser, in the drawing's page coordinates."""
    from .common import TONES

    tones = tones or TONES
    look = choose(model, recipe, look)
    if recipe and recipe.preferred == "ribbon" and look != "ribbon":
        recipe = None
    subject = prepare(model, recipe, turn=turn, trace=look == "ribbon")
    strokes = []
    for part in subject.parts:
        lines = [chain.points for chain in part.chains]
        if part.guide is not None and len(part.guide):
            reach = np.linalg.norm(np.diff(part.guide, axis=0), axis=1) / subject.scale
            lines = np.split(part.guide, np.flatnonzero(reach > 9.5) + 1)
        for line in lines:
            if len(line) > 1:
                strokes.append(
                    {
                        "label": part.label,
                        "color": tones[part.tone],
                        "points": line * (side / SIDE),
                    }
                )
    return strokes


def _split(text):
    return tuple(text.split())


def _group(key, label, tone, chains=None, spans=None, **options):
    chains = _split(chains) if chains else None
    return Group(key, label, tone, chains, spans, **options)


RECIPES = (
    Recipe(
        "ubiquitin",
        "Ubiquitin",
        "泛素",
        "1UBQ",
        (
            _group(
                "ubiquitin", "Ubiquitin", "clay", "A", fold=("clay", "steel", "stone")
            ),
        ),
        (0.631877, 0.703231, 0.234926, -0.225849),
        preferred="ribbon",
        fill=620,
        page="pink",
    ),
    Recipe(
        "gfp",
        "Green fluorescent protein",
        "绿色荧光蛋白",
        "1EMA",
        (
            _group("gfp", "GFP", "sage", "A", fold=("clay", "sage", "stone")),
            _group("cro", "Chromophore", "ochre", "A", ligand=("CRO",), accent=True),
        ),
        (-0.223291, 0.836552, -0.445672, -0.227371),
        "The chromophore is part of chain A. The barrel hides part of it.",
        preferred="ribbon",
        fill=610,
        page="mint",
    ),
    Recipe(
        "insulin",
        "Porcine insulin",
        "猪胰岛素",
        "4INS",
        (_group("a", "Insulin A", "clay", "A"), _group("b", "Insulin B", "steel", "B")),
        (0.751506, 0.300311, 0.259523, -0.526973),
        "One insulin molecule from assembly 1. Zinc and disulfide links are omitted.",
        preferred="ribbon",
        fill=610,
        page="lilac",
    ),
    Recipe(
        "lysozyme",
        "Hen egg-white lysozyme",
        "鸡蛋清溶菌酶",
        "1LYZ",
        (_group("lysozyme", "Lysozyme", "clay", "A", fold=("clay", "steel", "stone")),),
        (0.673446, 0.564665, 0.454883, -0.143892),
        preferred="ribbon",
        fill=610,
        page="cobalt",
    ),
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
        page="cobalt",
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
        page="pink",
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
        page="butter",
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
        page="lilac",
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
        page="cobalt",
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
        page="lilac",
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
        page="bone",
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
        page="mint",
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
        page="lilac",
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
        page="mint",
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
        page="butter",
    ),
)


def recipe(key: str) -> Recipe:
    for item in RECIPES:
        if key.lower() in (item.id, item.pdb.lower()):
            return item
    raise StructureError(
        f"No curated structure {key!r}. Choose from {', '.join(r.id for r in RECIPES)}."
    )
