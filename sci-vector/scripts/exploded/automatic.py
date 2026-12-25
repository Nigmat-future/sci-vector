"""Find an axis and the layers along it for a structure that has no recipe."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from structures.cif import StructureError, assemble

from .forms import Lump, Piece
from .paint import EMPTY, Sheet, stamp
from .stack import Note, Stack, Tier, source

DENSE = 90_000  # Above this many atoms one point stands for a residue.
MOST_GROUPS = 60
BINS = 72
# How far neighbours may reach into each other, and the smallest layer, as shares.
# Interlocked parts count once nothing cleaner is found, but no small part alone.
CLEAN, LOOSE = (0.24, 0.02), (0.5, 0.15)
# Neighbouring layers never share an ink.
INKS = (
    ("slate", "teal", "indigo"),
    ("ochre", "sand", "clay"),
    ("sage", "skin", "teal"),
    ("mauve", "clay", "indigo"),
    ("teal", "sage", "slate"),
    ("clay", "ochre", "sand"),
)


@dataclass
class Chain:
    name: str
    entity: str
    copy: int
    xyz: np.ndarray
    seq: np.ndarray
    comp: np.ndarray
    part: str = ""
    ink: str = ""
    lot: str = ""  # Chains with another lot never share a group.
    base: str = ""  # The name in the file, which every copy shares.

    @property
    def centre(self):
        return self.xyz.mean(0)


def reduce(model, assembly="1"):
    """The assembly as chains, with one point per residue when it is large."""
    known = model.assemblies.get(assembly)
    sizes = dict(zip(*np.unique(model.asym, return_counts=True)))
    total = sum(sizes.get(c, 0) for ids, _, _ in known or [] for c in ids)
    beads = model.weight > 1 or max(total, len(model.xyz)) > DENSE
    if beads:
        model = model.take(np.isin(model.atom, ["CA", "P"]) & model.polymer)
    model = assemble(model, assembly)
    model = model.take(model.polymer)
    if not len(model.xyz):
        raise StructureError(f"{model.id} has no protein or nucleic acid chains.")
    _, number = np.unique(model.asym, return_inverse=True)
    key = model.copy.astype(np.int64) * (number.max() + 1) + number
    order = np.argsort(key, kind="stable")
    cuts = np.flatnonzero(np.diff(key[order])) + 1
    chains, count = [], {}
    for at in np.split(order, cuts):
        name, one = str(model.chain[at[0]]), number[at[0]]
        count[one] = count.get(one, 0) + 1
        chains.append(
            Chain(
                name if count[one] == 1 else f"{name}-{count[one]}",
                str(model.entity[at[0]]),
                int(model.copy[at[0]]),
                model.xyz[at],
                model.seq[at],
                model.comp[at],
                base=name,
            )
        )
    return model, chains, beads


# ---------------------------------------------------------------- axis


def turns(chains, near=None):
    """Rotation axes between copies of one chain: direction, order, weight.

    With `near`, an axis must also pass within that distance of the common centre.
    A large shell holds many local axes that do not.
    """
    found, by = [], {}
    middle = np.average(
        [c.centre for c in chains], axis=0, weights=[len(c.xyz) for c in chains]
    )
    for c in chains:
        by.setdefault(c.entity, []).append(c)
    for group in by.values():
        group.sort(key=lambda c: -len(c.xyz))
        a = group[0]
        for b in group[1:90]:
            _, i, j = np.intersect1d(a.seq, b.seq, return_indices=True)
            if len(i) < 20:
                continue
            p, q = a.xyz[i], b.xyz[j]
            u, s, vt = np.linalg.svd((p - p.mean(0)).T @ (q - q.mean(0)))
            sign = np.sign(np.linalg.det(vt.T @ u.T))
            r = vt.T @ np.diag([1, 1, sign]) @ u.T
            off = np.sqrt((((p - p.mean(0)) @ r.T - q + q.mean(0)) ** 2).sum(1).mean())
            angle = math.acos(np.clip((np.trace(r) - 1) / 2, -1, 1))
            if off > 4 or angle < math.radians(6):
                continue
            axis = np.linalg.svd(r - np.eye(3))[2][-1]
            shift = q.mean(0) - p.mean(0)
            slide = abs(shift @ axis)
            # The point of the axis that lies closest to the centre.
            move = q.mean(0) - middle - r @ (p.mean(0) - middle)
            point = np.linalg.lstsq(
                np.eye(3) - r, move - (move @ axis) * axis, rcond=1e-6
            )[0]
            if slide < 3 and (near is None or np.linalg.norm(point) < near):
                found.append((a.entity, axis, angle, len(p), middle + point))
    axes = []
    for entity, axis, angle, weight, point in found:
        for item in axes:
            if item[0] == entity and abs(item[1] @ axis) > 0.995:
                item[2].append(angle)
                item[3] += weight
                break
        else:
            axes.append([entity, axis, [angle], weight, point])
    out = []
    for entity, axis, angles, weight, point in axes:
        order = round(math.tau / min(angles))
        # A ring of n copies shows n - 1 turns about one axis. Real rings are uneven.
        whole = np.abs(np.array(angles) * order / math.tau % 1 - 0.5) > 0.26
        if len(angles) < order - 1 or not whole.all():
            continue
        # Six neighbours in a shell can sit around a local axis. A real one brings
        # every copy of the chain onto another copy.
        at = np.array([c.centre for c in by[entity]]) - point
        moved = at @ Rotation.from_rotvec(axis * math.tau / order).as_matrix().T
        if (cKDTree(at).query(moved)[0] < 8).mean() > 0.8:
            out.append((axis, order, weight))
    return sorted(out, key=lambda a: (-a[1], -a[2]))[:12]


class Sample:
    """A few points from every chain, projected quickly onto many directions."""

    def __init__(self, chains, most=24000):
        total = sum(len(c.xyz) for c in chains)
        step = max(1, total // most)
        self.xyz = np.vstack([c.xyz[::step] for c in chains])
        self.owner = np.repeat(
            np.arange(len(chains)), [len(c.xyz[::step]) for c in chains]
        )
        self.mass = np.array([len(c.xyz) for c in chains], float)
        self.centres = np.array([c.centre for c in chains])
        self.middle = np.average(self.centres, axis=0, weights=self.mass)
        _, self.entity = np.unique([c.entity for c in chains], return_inverse=True)

    def torn(self, groups):
        """Share of the mass in rings of one chain that a layering takes apart."""
        layer = np.empty(len(self.entity), int)
        for i, ids in enumerate(groups):
            layer[ids] = i
        lost = 0.0
        for e in range(self.entity.max() + 1):
            own = self.entity == e
            if own.sum() > 2 and len(set(layer[own])) > 1:
                lost += self.mass[own].sum()
        return lost / self.mass.sum()

    def value(self, axis, rule, order=1):
        """How well this direction explodes. A symmetry axis wins a close call."""
        value, groups = self.layers(axis, rule)
        if order > 2:
            return 1.35 * value
        return value * (1.1 if order == 2 else 1) * (1 - 0.6 * self.torn(groups))

    def layers(self, axis, rule=CLEAN, most=5):
        """The best cuts across this direction: (score, chains of each layer)."""
        limit, least = rule
        z = (self.xyz - self.middle) @ axis
        heights = (self.centres - self.middle) @ axis
        order = np.argsort(heights, kind="stable")
        lo, hi = np.percentile(z, [0.2, 99.8])
        n = len(order)
        if n < 2 or hi - lo < 8:
            return 0.0, [list(range(n))]
        level = np.clip(((z - lo) / (hi - lo) * BINS).astype(int), 0, BINS - 1)
        table = np.bincount(self.owner * BINS + level, minlength=n * BINS)
        table = table.reshape(n, BINS).astype(float)
        table *= (self.mass / np.maximum(1, table.sum(1)))[:, None]
        table = table[order]
        below = np.cumsum(np.cumsum(table, 0), 1)  # Mass of the first i chains up to z.
        total, height = below[-1], heights[order]
        whole = total[-1]
        # Few cuts are worth a closer look: a real step, little material across it.
        step = np.diff(height)
        low = below[:-1]
        across = (low[:, -1:] - low + total - low).min(1)
        mix = across / np.sqrt(low[:, -1] * (whole - low[:, -1]))
        good = np.flatnonzero((step > max(4.0, 0.02 * (hi - lo))) & (mix < limit))
        good = np.sort(good[np.argsort(mix[good])[:14]])
        ends = np.r_[-1, good, n - 1]
        mass = np.vstack([np.zeros(BINS), below])[ends + 1]
        m = len(ends)
        # Material of two neighbours that crosses the best level between them.
        part = mass[None] - mass[:, None]  # part[a, b] lies between two cuts.
        full = part[..., -1]
        share = full / whole
        state = {(0, b): (0.0, (b,)) for b in range(1, m) if share[0, b] >= least}
        done = [(0.0, (m - 1,))]
        for _ in range(most - 1):
            after = {}
            for (a, b), (value, path) in state.items():
                for c in range(b + 1, m):
                    small = min(share[a, b], share[b, c])
                    if small < least:
                        continue
                    wrong = (full[a, b] - part[a, b] + part[b, c]).min()
                    wrong /= math.sqrt(full[a, b] * full[b, c])
                    if wrong >= limit:
                        continue
                    gain = (
                        (1 - wrong / limit) * min(1, 10 * small) * (0.6 + 1.5 * small)
                    )
                    if gain < 0.2:
                        continue  # Not worth a layer of its own.
                    new = value + gain
                    if new > after.get((b, c), (0,))[0]:
                        after[b, c] = new, (*path, c)
            done += [v for (_, c), v in after.items() if c == m - 1]
            state = after
        value, path = max(done, key=lambda t: t[0])
        groups = np.split(order, [ends[c] + 1 for c in path[:-1]])
        return value, [list(map(int, g)) for g in groups]


def directions(count=420):
    i = np.arange(count) + 0.5
    z, a = i / count, i * math.pi * (1 + math.sqrt(5))
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(a), r * np.sin(a), z], 1)


def find_axis(chains, rule):
    """The direction with the cleanest layers."""
    sample = Sample(chains)
    ranked = [(sample.value(a, rule, n), n, a) for a, n, _ in turns(chains)]
    around = directions()
    values = np.array([sample.value(d, rule) for d in around])
    top = around[values.argmax()]
    # Look closer around the best direction.
    rng = np.random.default_rng(2)
    near = top + rng.normal(0, 0.06, (90, 3))
    near = np.vstack([top[None], near / np.linalg.norm(near, axis=1, keepdims=True)])
    close = np.array([sample.value(d, rule) for d in near])
    good = near[close >= close.max() - 1e-6]
    ranked.append((close.max(), 1, good.mean(0) / np.linalg.norm(good.mean(0))))
    value, order, axis = max(ranked, key=lambda r: r[0])
    return sample, axis, order, value


def shells(chains):
    """Groups of chains that close around the centre, from the outside in."""
    middle = np.average(
        [c.centre for c in chains], axis=0, weights=[len(c.xyz) for c in chains]
    )
    by = {}
    for i, c in enumerate(chains):
        by.setdefault(c.entity, []).append(i)
    total = sum(len(c.xyz) for c in chains)
    found, held = [], 0
    for entity, ids in by.items():
        d = np.array([chains[i].centre for i in ids]) - middle
        r = np.linalg.norm(d, axis=1)
        if len(ids) < 12 or r.min() < 10:
            continue
        u = d / r[:, None]
        spread = np.linalg.eigvalsh(
            np.cov(u.T, bias=True) + np.outer(u.mean(0), u.mean(0))
        )
        if np.linalg.norm(u.mean(0)) < 0.12 and spread[0] > 0.16:
            found.append((float(np.median(r)), entity, ids))
            held += sum(len(chains[i].xyz) for i in ids)
    if held < 0.6 * total:
        return middle, []
    layers = []
    for r, entity, ids in sorted(found, reverse=True):
        if layers and layers[-1][0] - r < 14:
            layers[-1][1].extend(ids)
        else:
            layers.append([r, list(ids)])
    return middle, [ids for _, ids in layers]


# ---------------------------------------------------------------- names


def short(name):
    """A label from an entity description, without organelles, tags or codes."""
    name = re.sub(r"\s+", " ", name.strip().strip("'\""))
    name = re.sub(r",? (mitochondrial|chloroplastic|cytoplasmic|partial)$", "", name)
    name = re.sub(r",(?=\w)", ", ", name)
    if name.isupper() and len(name) > 6:
        name = re.sub(r"\b[dr]na\b", lambda m: m[0].upper(), name.lower())
    else:
        bare = re.sub(r"\((?:[A-Z0-9\-/ ]{6,})\)", "", name).strip()
        name = bare if len(bare) > 9 else name
    return name[:1].upper() + name[1:] if name else "Unnamed part"


def common(names):
    """What the names of a layer share, such as 'Histone' or '60S ribosomal protein'."""
    words = [n.split() for n in names]
    out = []
    for column in zip(*words):
        if len(set(w.strip(",").lower() for w in column)) != 1:
            break
        out.append(column[0].strip(","))
    text = " ".join(out)
    text = re.sub(
        r"\b(subunit|chain|protein|of|and|the|type|component)$", "", text
    ).strip()
    return text if len(text) > 3 else ""


def title_of(model, chains):
    """Name a layer after its parts, and say how many chains it holds."""
    by = {}
    for c in chains:
        by.setdefault(c.entity, []).append(c)
    ranked = sorted(by, key=lambda e: -sum(len(c.xyz) for c in by[e]))
    names = list(dict.fromkeys(short(model.names.get(e, "")) for e in ranked))
    head = names[0]
    if len(names) > 1:
        shared = common(names)
        rest = f"{names[0]} and {names[1]}"
        if shared:
            head = f"{shared}, {len(names)} parts"
        elif len(names) == 2 and len(rest) < 70:
            head = rest
        else:
            head = f"{names[0]} and {len(names) - 1} more"
    count = f"{len(chains)} chains" if len(chains) > 1 else f"chain {chains[0].name}"
    return head, count


# ---------------------------------------------------------------- stack


def turned(axis, chains, middle):
    """Put the axis upright and the widest view across the page."""
    pts = np.vstack([c.xyz[:: max(1, len(c.xyz) // 60)] for c in chains]) - middle
    axis = axis / np.linalg.norm(axis)
    z = pts @ axis
    flat = pts - z[:, None] * axis
    wide = np.linalg.eigh(flat.T @ flat)[1][:, -1]
    wide = wide - (wide @ axis) * axis
    wide /= np.linalg.norm(wide)
    # The broader end stands at the bottom.
    reach = np.linalg.norm(flat, axis=1)
    if (reach * z).mean() > reach.mean() * z.mean() + 1e-6:
        axis = -axis
    return np.stack([wide, np.cross(axis, wide), axis])


def dress(model, chains, inks):
    """Name every chain after its entity and give each entity an ink."""
    by = {}
    for c in chains:
        by.setdefault(c.entity, []).append(c)
    for i, e in enumerate(sorted(by, key=lambda e: -sum(len(c.xyz) for c in by[e]))):
        for c in by[e]:
            c.part, c.ink = short(model.names.get(e, e)), inks[i % len(inks)]


def face(chains, sheet):
    """Part the near wall of a shell from its far wall, chain by chain."""
    for c in chains:
        c.lot = "near" if c.centre @ sheet.near > 0 else "far"


def groups(tier, chains, beads, front, *, hot=None, how="", split=False):
    """One group per chain, or per copy or whole layer when there are too many."""
    if not how:
        copies = len({c.copy for c in chains})
        how = "layer"
        if len(chains) <= MOST_GROUPS:
            how = "chain"
        elif 1 < copies <= MOST_GROUPS:
            how = "copy"
    lots, same = {}, {}
    for c in chains:
        same.setdefault(c.part, []).append(c)
        key = dict(chain=f"chain {c.name}", copy=f"copy {c.copy + 1}", part=c.part)
        key = f"chain {c.name}" if c is hot else f"{key.get(how, '')} {c.lot}".strip()
        lots.setdefault(key, []).append(c)
    place = {id(c): i for lot in same.values() for i, c in enumerate(lot)}
    middle = np.vstack([c.xyz for c in chains]).mean(0)
    width = max(np.abs((np.vstack([c.xyz for c in chains]) - middle) @ front).max(), 1)
    out, used = [], set()
    for key, lot in lots.items():
        parts = {}
        for c in lot:
            ink = c.ink
            if c is hot:
                ink = "vermilion"
            elif len(lot) > 12:
                # Neighbouring copies differ a little, so each one can be made out.
                ink = (ink, "far", (0.0, 0.16, 0.32)[place[id(c)] % 3])
            parts.setdefault((c.part, ink), []).append(c.xyz)
        pieces = [
            Piece(name, np.vstack(x), ink, 5.2 if beads else 3.6)
            for (name, ink), x in parts.items()
        ]
        back = -((np.vstack([c.xyz for c in lot]).mean(0) - middle) @ front) / width
        name = pieces[0].name if len({n for n, _ in parts}) == 1 else "Chains"
        name += f", {key}" if key and key != name else ""
        stem = re.sub(r"[^a-z0-9]+", "-", f"{tier} {key}".lower()).strip("-")
        slug, n = stem, 2
        while slug in used:  # Chains A and a are different.
            slug, n = f"{stem}-{n}", n + 1
        used.add(slug)
        out.append(
            Lump(
                slug,
                name,
                pieces,
                soften=5.5 if beads else 4.4,
                seed=len(out) + 1,
                haze=0.0 if hot in lot else float(np.clip(0.42 * back, 0, 0.3)),
                split=split and hot not in lot,
                accent=hot in lot,
            )
        )
    return out


def emphasis(tiers, sheet):
    """One copy of the most repeated chain, where the viewer sees most of it."""
    best = None
    for t, chains in enumerate(tiers):
        by = {}
        for c in chains:
            by.setdefault(c.entity, []).append(c)
        for lot in by.values():
            if len(lot) >= 3 and (best is None or len(lot) > len(best[1])):
                best = t, lot
    if not best:
        return None
    t, lot = best
    page, z = sheet.see(np.vstack([c.xyz for c in tiers[t]]), 0)
    owner = np.repeat(np.arange(len(tiers[t])), [len(c.xyz) for c in tiers[t]])
    k = 260 / max(np.ptp(page, 0))
    x, y = ((page - page.min(0)) * k + 6).T
    top, seen = np.full((280, 280), EMPTY, np.float32), np.full((280, 280), -1)
    stamp(top, x, y, z * k, np.full(len(x), max(1.0, 5 * k)), owner, seen)
    area = np.bincount(seen[seen >= 0], minlength=len(tiers[t])).astype(float)
    # The leader runs to the right, so parts on that side are easier to reach.
    centre = np.array([sheet.see(c.centre[None], 0)[0][0, 0] for c in tiers[t]])
    area *= 1 + 0.5 * (centre - centre.min()) / max(1, np.ptp(centre))
    own = {id(c) for c in lot}
    area[[i for i, c in enumerate(tiers[t]) if id(c) not in own]] = -1
    return len(lot), t, tiers[t][int(area.argmax())]


def stack(model, assembly="1", *, axis=None, elevation=31.0):
    """Layers of any assembly, found from its chains alone."""
    full, chains, beads = reduce(model, assembly)
    if len(chains) < 2:
        raise StructureError(
            f"{model.id} is a single chain. It has no layers to separate."
        )
    middle, nested = shells(chains)
    if nested:
        order = 1
        ranked = turns(chains, 8.0)
        if ranked:
            axis, order = ranked[0][0], ranked[0][1]
        axis = np.array([0, 0, 1.0]) if axis is None else np.asarray(axis, float)
        frame = turned(axis, chains, middle)
        kind = f"{len(nested)} closed shell" + "s" * (len(nested) > 1)
    else:
        for rule in (CLEAN, LOOSE):
            sample, found, order, value = find_axis(chains, rule)
            if value:
                break
        if axis is not None:
            found, order = np.asarray(axis, float) / np.linalg.norm(axis), 1
        frame = turned(found, chains, sample.middle)
        middle = sample.middle
        _, layers = sample.layers(frame[2], rule)
        if len(layers) < 2:
            raise StructureError(
                f"{model.id} has no clear layers along any axis. Write a recipe that "
                "names the parts to separate."
            )
        kind = "layers"
    if np.linalg.det(frame) < 0:
        frame[0] = -frame[0]  # A mirror image would change the molecule.
    for c in chains:
        c.xyz = (c.xyz - middle) @ frame.T
    if nested:
        inside = {i for ids in nested for i in ids}
        rest = [c for i, c in enumerate(chains) if i not in inside]
        caps, cradle = [], []
        for ids in nested:
            whole = [chains[i] for i in ids]
            caps.append([c for c in whole if c.centre[2] > 0])
            cradle.append([c for c in whole if c.centre[2] <= 0])
        if len(nested) > 1:
            core = caps.pop() + cradle.pop() + rest
        else:
            core = rest
        plan = [(f"shell-{i + 1}", c, False) for i, c in enumerate(caps)]
        plan += [("core", core, False)] if core else []
    else:
        plan = [
            (f"layer-{i + 1}", [chains[j] for j in ids], False)
            for i, ids in enumerate(reversed(layers))
        ]
        cradle = []
    view = Sheet(1, 1, 0, 1.0, elevation)
    star = emphasis([c for _, c, _ in plan], view)
    hot = star[2] if star else None
    tiers, notes = [], []
    for i, (key, lot, _) in enumerate(plan):
        head, count = title_of(model, lot)
        dress(model, lot, INKS[i % len(INKS)])
        if nested and key != "core":
            face(lot, view)
        parts = groups(key, lot, beads, view.front, hot=hot)
        tiers.append(Tier(key, head, parts, count))
        notes.append(Note(head, count, key))
        if star and star[1] == i:
            one = next(f for f in parts if f.accent)
            text = f"chain {hot.name}, one of {star[0]} in this layer"
            notes.append(Note("One copy", text, one.key, hot=True))
    if cradle:
        parts = []
        for i, lot in enumerate(cradle):
            dress(model, lot, INKS[i % len(INKS)])
            parts += groups(
                f"cradle-{i + 1}", lot, beads, view.front, how="layer", split=True
            )
        head = "Lower half" + (", still nested" if len(cradle) > 1 else "")
        count = f"{sum(map(len, cradle))} chains"
        tiers.append(Tier("cradle", head, parts, count))
        notes.append(Note(head, count, "cradle"))
    record = dict(
        axis=[round(float(v), 5) for v in frame[2]],
        fold=order,
        arrangement=kind,
        layers=[
            dict(
                name=t.label,
                chains=sorted({c.name for c in lot}) if len(lot) <= 200 else len(lot),
            )
            for t, lot in zip(tiers, [c for _, c, _ in plan] + [sum(cradle, [])])
        ],
    )
    return Stack(
        f"{model.title[:110]} ({model.id}) | Exploded axonometric",
        tiers,
        notes=notes,
        sources=[source(model, "all layers")],
        drawn="Every chain is drawn from the deposited assembly at one scale"
        + (", with one point per residue" if beads else "")
        + ". Closed, the layers take their deposited places. The axis, the grouping "
        "into layers, the distance between them and all colours are chosen for the "
        "picture. Ligands and waters are left out.",
        checks=record,
        elevation=elevation,
    )
