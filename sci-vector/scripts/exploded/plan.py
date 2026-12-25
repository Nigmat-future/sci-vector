"""Read an exploded view that names its own layers, from a JSON recipe."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from structures.cif import StructureError

from .automatic import Chain, face, groups, reduce, short, turns
from .forms import THICK, Membrane
from .paint import INKS, Sheet
from .stack import Note, Stack, Tier, source

FOLDER = Path(__file__).parent / "recipes"
# Kyte and Doolittle, J. Mol. Biol. 157, 105 (1982).
OILY = dict(
    zip(
        "ALA ARG ASN ASP CYS GLN GLU GLY HIS ILE LEU LYS MET PHE PRO SER THR TRP TYR VAL".split(),
        (1.8, -4.5, -3.5, -3.5, 2.5, -3.5, -3.5, -0.4, -3.2, 4.5)
        + (3.8, -3.9, 1.9, 2.8, -1.6, -0.8, -0.7, -0.9, -1.3, 4.2),
    )
)
RECIPE = {"title", "pdb", "assembly", "axis", "up", "turn", "elevation", "layers"}
RECIPE |= {"drawn", "accent", "omit"}
LAYER = {"name", "detail", "parts", "group", "nested", "membrane", "note"}
PART = {"chains", "match", "residues", "half", "keep", "name", "ink", "set"}
AXIS = {"along", "of"}
SHEET = {"kind", "radius", "middle", "pore", "bend", "gap", "half", "through", "margin"}


def names():
    return sorted(p.stem for p in FOLDER.glob("*.json"))


def check(item, allowed, where):
    if not isinstance(item, dict):
        raise StructureError(f"{where} must be an object.")
    extra = set(item) - allowed
    if extra:
        raise StructureError(
            f"{where} has unknown fields {', '.join(sorted(extra))}. "
            f"Known: {', '.join(sorted(allowed))}."
        )
    return item


def words(value):
    return value.split() if isinstance(value, str) else [str(v) for v in value]


def pick(chains, part, model, where):
    """Chains that a part names, by chain or by a piece of the entity description."""
    check(part, PART, where)
    if not {"chains", "match"} & set(part):
        raise StructureError(f"{where} needs chains or match.")
    known = set(words(part.get("chains", "")))
    match = [w.lower() for w in np.atleast_1d(part.get("match", []))]
    found = []
    for c in chains:
        name = model.names.get(c.entity, "").lower()
        if {c.base, c.name} & known or any(w in name for w in match):
            found.append(c)
    lost = known - {n for c in found for n in (c.name, c.base)}
    if lost or not found:
        wanted = ", ".join(sorted(lost) or match) or "at all"
        raise StructureError(f"{where} finds no chain {wanted} in {model.id}.")
    ink = part.get("ink", "slate")
    if ink not in INKS:
        raise StructureError(f"{where} has no ink {ink}. Known: {', '.join(INKS)}.")
    if part.get("half", "upper") not in ("upper", "lower"):
        raise StructureError(f"{where} has a half that is not upper or lower.")
    if part.get("keep", "copy") != "copy":
        raise StructureError(f"{where} can only keep a copy together.")
    height = {id(c): c.centre[2] for c in found}
    if part.get("keep"):
        # Chains of one copy, such as a trimeric spike, stay in the same half.
        for c in found:
            same = [d.centre[2] for d in found if d.copy == c.copy]
            height[id(c)] = float(np.mean(same))
    out = []
    for c in found:
        if part.get("half") and (height[id(c)] > 0) != (part["half"] == "upper"):
            continue
        take = np.ones(len(c.xyz), bool)
        if part.get("residues"):
            take[:] = False
            for span in words(part["residues"].replace(",", " ")):
                first, _, last = span.partition("-")
                take |= (c.seq >= int(first)) & (c.seq <= int(last or first))
        if take.any():
            new = Chain(
                c.name, c.entity, c.copy, c.xyz[take], c.seq[take], c.comp[take]
            )
            new.part = part.get("name") or short(model.names.get(c.entity, c.name))
            new.ink, new.whole, new.lot = ink, c, part.get("set", "")
            out.append(new)
    if not out:
        raise StructureError(f"{where} selects no residues.")
    return out


def upright(chains, model, plan):
    """Turn the named axis onto the page, with the chains of `up` at the top."""
    rule = plan.get("axis", {"along": "fold"})
    every = np.vstack([c.xyz for c in chains])
    if isinstance(rule, (list, tuple)):
        axis, middle = np.array(rule, float), every.mean(0)
    else:
        check(rule, AXIS, "axis")
        some = chains
        if "of" in rule:
            some = pick(chains, {"chains": rule["of"]}, model, "axis")
        x = np.vstack([c.xyz for c in some])
        middle, way = x.mean(0), rule.get("along", "fold")
        if way == "fold":
            found = turns(some, 8.0)
            if not found:
                raise StructureError("These chains share no rotation axis.")
            axis = found[0][0]
        elif way in ("long", "flat"):
            axis = np.linalg.svd(x - middle, full_matrices=False)[2][
                0 if way == "long" else 2
            ]
        else:
            raise StructureError("axis along must be fold, long or flat.")
    axis = axis / np.linalg.norm(axis)
    if plan.get("up"):
        top = pick(chains, {"chains": plan["up"]}, model, "up")
        if (np.vstack([c.xyz for c in top]).mean(0) - middle) @ axis < 0:
            axis = -axis
    side = np.cross(axis, [0.31, 0.95, 0.05])
    side /= np.linalg.norm(side)
    a = math.radians(plan.get("turn", 0))
    side = math.cos(a) * side + math.sin(a) * np.cross(axis, side)
    frame = np.stack([side, np.cross(axis, side), axis])
    for c in chains:
        c.xyz = (c.xyz - middle) @ frame.T
    return frame


def belt(chains):
    """Middle of the oiliest 28 angstroms along the axis, from Kyte-Doolittle values."""
    z, oil = [], []
    for c in chains:
        # One value for every residue, whatever its number of atoms.
        _, first, count = np.unique(c.seq, return_index=True, return_counts=True)
        where = np.searchsorted(np.sort(np.unique(c.seq)), c.seq)
        z.append(np.bincount(where, c.xyz[:, 2]) / count)
        oil.append([OILY.get(n, 0) for n in c.comp[first]])
    z, oil = np.concatenate(z), np.concatenate(oil)
    level = np.arange(z.min(), z.max(), 1.0)
    score = np.array([oil[np.abs(z - v) < 14].sum() for v in level])
    best = level[score >= 0.97 * score.max()]
    return float(best.mean())


def sheet(rule, key, name, chains, model, where):
    """A membrane from a recipe. What the recipe leaves out comes from the chains."""
    check(rule, SHEET, where)
    kind = rule.get("kind", "patch")
    through = (
        pick(chains, {"chains": rule["through"]}, model, where)
        if "through" in rule
        else []
    )
    if kind == "patch":
        if not through:
            raise StructureError(f"{where} needs the chains that it holds, in through.")
        middle = rule.get("middle")
        middle = belt(through) if middle is None else float(middle)
        x = np.vstack([c.xyz for c in through])
        x = x[np.abs(x[:, 2] - middle) < THICK / 2]
        lo, hi = x[:, :2].min(0), x[:, :2].max(0)
        centre = (lo + hi) / 2
        far = np.linalg.norm(x[:, :2] - centre, axis=1).max()
        clear = np.vstack([c.xyz for c in chains])
        near = np.abs(clear[:, 2] - middle) < THICK
        return Membrane(
            key,
            name,
            radius=float(rule.get("radius", far + rule.get("margin", 26))),
            middle=middle,
            centre=tuple(map(float, centre)),
            clear=clear[near],
        )
    if kind != "pore":
        raise StructureError(f"{where} kind must be patch or pore.")
    return Membrane(
        key,
        name,
        **{k: rule[k] for k in ("radius", "middle", "pore", "bend", "gap")},
        half=rule.get("half", ""),
    )


def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StructureError(f"Cannot read the recipe {path}. {exc}") from exc


def stack(plan, fetch):
    """Turn a recipe into layers. Chains that no layer names are reported."""
    check(plan, RECIPE, "The recipe")
    if not plan.get("pdb") or not isinstance(plan.get("layers"), list):
        raise StructureError("The recipe needs pdb and layers.")
    model = fetch(plan["pdb"])
    _, chains, beads = reduce(model, str(plan.get("assembly", "1")))
    frame = upright(chains, model, plan)
    view = Sheet(1, 1, 0, 1.0, plan.get("elevation", 31.0))
    accent = check(plan.get("accent", {}), {"chain", "head", "text"}, "accent")
    tiers, notes, used, record, sheets = [], [], {}, [], []
    for i, layer in enumerate(plan["layers"]):
        where = f"Layer {i + 1}"
        check(layer, LAYER, where)
        if not layer.get("name"):
            raise StructureError(f"{where} needs a name.")
        key, forms, held = f"layer-{i + 1}", [], []
        for j, part in enumerate(layer.get("parts", [])):
            held += pick(chains, part, model, f"{where} part {j + 1}")
        for c in held:
            drawn = used.setdefault(id(c.whole), set())
            if drawn & set(c.seq.tolist()):
                raise StructureError(f"{where} repeats chain {c.name}.")
            drawn |= set(c.seq.tolist())
        if layer.get("nested"):
            names_ = list(dict.fromkeys(c.part for c in held))
            for j, part in enumerate(names_):
                lot = [c for c in held if c.part == part]
                forms += groups(
                    f"{key}-{j + 1}", lot, beads, view.front, how="layer", split=True
                )
        elif held:
            if any(part.get("half") for part in layer["parts"]):
                face(held, view)
            hot = next((c for c in held if c.name == accent.get("chain")), None)
            forms += groups(
                key, held, beads, view.front, hot=hot, how=layer.get("group", "")
            )
            if hot:
                one = next(f for f in forms if f.accent)
                text = accent.get("text", f"chain {hot.name}")
                notes.append(
                    Note(accent.get("head", hot.part), text, one.key, hot=True)
                )
        if "membrane" in layer:
            form = sheet(
                layer["membrane"],
                f"membrane-{i + 1}",
                layer["name"],
                chains,
                model,
                where,
            )
            sheets.append((form, held))
            forms.append(form)
        if not forms:
            raise StructureError(f"{where} is empty.")
        tiers.append(Tier(key, layer["name"], forms, layer.get("detail", "")))
        if layer.get("note", True):
            notes.append(Note(layer["name"], layer.get("detail", ""), key))
        record.append(dict(name=layer["name"], chains=len(held)))
    rest = [c for c in chains if id(c) not in used]
    left = sorted({c.name for c in rest})
    omit = set(words(plan.get("omit", "")))
    lost = sorted({c.name for c in rest if not {c.name, c.base} & omit})
    if lost:
        raise StructureError(
            f"No layer holds chain {', '.join(lost[:12])}. Add them, or list them in omit."
        )
    checks = dict(axis=[round(float(v), 5) for v in frame[2]], layers=record)
    short_of = {
        c.name: len(set(c.seq.tolist()) - used[id(c)]) for c in chains if id(c) in used
    }
    if left:
        checks["left out"] = left
    if any(short_of.values()):
        checks["residues left out"] = {n: v for n, v in short_of.items() if v}
    if sheets:
        checks["membranes"] = [cross(form, chains) for form, _ in sheets]
    return Stack(
        plan.get("title") or f"{model.title[:110]} | Exploded axonometric",
        tiers,
        notes=notes,
        sources=[source(model, "all layers")],
        drawn=(
            "Every chain is drawn from the deposited assembly at one scale"
            + (", with one point per residue" if beads else "")
            + ". Closed, the layers take their deposited places. The distance between "
            "them and all colours are chosen for the picture. Ligands and waters are "
            "left out. " + plan.get("drawn", "")
        ).strip(),
        checks=checks,
        elevation=plan.get("elevation", 31.0),
    )


def cross(form, chains):
    """What the atoms say about a membrane that the file does not contain."""
    through, inside, total = [], 0, 0
    for c in chains:
        parts, d = form.solid(c.xyz.astype(np.float32))
        within = np.max(parts[:-1] if form.clear is not None else parts, 0) < 0
        inside, total = inside + within.sum(), total + len(within)
        if (d[within] > 8).any() and (d[within] < -8).any():
            through.append(c.base)
    names = sorted(set(through))
    return dict(
        name=form.label,
        middle=round(form.middle, 1),
        radius=round(form.radius, 1),
        crossed_by=names,
        share_of_atoms_inside=round(float(inside / total), 4),
    )
