"""Measured faults that make a sculpted scene look cheap. It cannot see beauty, only its absence."""

from __future__ import annotations

from io import BytesIO

import cv2
import numpy as np

from .march import EMPTY


def _opaque(png):
    """The picture on white. A drawing without paper would otherwise turn black."""
    from PIL import Image

    image = Image.open(BytesIO(png)).convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", image.size, "white"), image).convert(
        "RGB"
    )


def _pixels(png):
    rgb = np.asarray(_opaque(png), np.float32) / 255
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)


def _plain(sheet, eye):
    """How well one ellipse explains the outline of a part."""
    solid = (sheet.z > EMPTY / 2).astype(np.uint8)
    found, _ = cv2.findContours(
        np.pad(solid, 2), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    c = max(found, key=cv2.contourArea)
    if len(c) < 12:
        return 0.0
    fit = np.zeros_like(np.pad(solid, 2))
    cv2.ellipse(fit, cv2.fitEllipse(c), 1, -1)
    ours = np.pad(solid, 2)
    # On a ball the surface turns steadily from one side to the other. On a flat pool it does not.
    ys, xs = np.nonzero(solid)
    turn = np.corrcoef(xs, sheet.n[ys, xs] @ eye.basis[0])[0, 1]
    return float((fit & ours).sum() / max(1, (fit | ours).sum())) if turn > 0.9 else 0.0


def _touches(sheet, others, eye, floor, reach):
    ys, xs = np.nonzero(sheet.z > EMPTY / 2)
    pick = np.linspace(0, len(xs) - 1, min(400, len(xs))).astype(int)
    x, y = xs[pick] + sheet.box[0], ys[pick] + sheet.box[1]
    p = (
        eye.rays(x.astype(float), y.astype(float))
        + sheet.z[ys[pick], xs[pick], None] * eye.basis[2]
    )
    lo, hi = sheet.part.corners.min(0) - reach, sheet.part.corners.max(0) + reach
    if floor is not None and lo[2] < floor + reach:
        return True
    for o in others:
        c = o.part.corners
        if np.any(c.max(0) < lo) or np.any(c.min(0) > hi):
            continue
        # The two solids meet when some point of either lies on or inside the other.
        if (o.part(p) < reach).any():
            return True
        ys, xs = np.nonzero(o.z > EMPTY / 2)
        n = np.linspace(0, len(xs) - 1, min(3000, len(xs))).astype(int)
        q = (
            eye.rays((xs[n] + o.box[0]).astype(float), (ys[n] + o.box[1]).astype(float))
            + o.z[ys[n], xs[n], None] * eye.basis[2]
        )
        if (sheet.part(q) < reach).any():
            return True
    return False


def review(scene, sheets, eye, floor, png, bleed=()):
    """What was measured, whether it passes and what to change. `bleed` names open page edges."""
    span = eye.step * eye.h
    k2 = (eye.w / scene.w) ** 2
    page = eye.w * eye.h
    subject = np.zeros((eye.h, eye.w), bool)
    for s in sheets:
        subject[s.at] |= s.z > EMPTY / 2
    area = max(1, subject.sum())
    out = []

    def note(check, ok, value, hint):
        out.append(dict(check=check, ok=bool(ok), value=value, hint="" if ok else hint))

    # Form
    plain = []
    for s in sheets:
        size = (s.z > EMPTY / 2).sum()
        if size / k2 > 900 and s.part.tint is None and _plain(s, eye) > 0.972:
            plain.append((s.part.id, round(100 * size / page, 2)))
    big = [i for i, a in plain if a > 0.9]
    note(
        "bare ellipsoids",
        len(plain) <= 3 and not big,
        [i for i, _ in plain],
        "Open them, give them lobes or surface relief, or merge small ones into one cloud.",
    )

    bare = []
    for s in sheets:
        m = s.seen
        if m.sum() < 0.012 * page:
            continue
        keys, count = np.unique(
            np.round(s.n[m] * 40).astype(int), axis=0, return_counts=True
        )
        n = keys[count.argmax()] / 40
        flat = m & (np.abs(s.n - n).max(-1) < 0.03)
        for i in np.unique(s.ink[flat]):
            # The widest disc on the face that holds one ink and nothing else.
            room = cv2.distanceTransform(
                np.pad(flat & (s.ink == i), 1).astype(np.uint8), cv2.DIST_L2, 5
            ).max()
            if room > 0.062 * eye.h:
                bare.append(s.part.id)
                break
    note(
        "empty cut faces",
        not bare,
        bare,
        "Give the face structure: a membrane band, a sunken interior, fibres, seams or nuclei.",
    )

    sizes = np.sort([s.seen.sum() / area for s in sheets])[::-1]
    small = sum(
        (s.seen.sum() / area < 0.008) or s.part.f.__class__.__name__ == "Cloud"
        for s in sheets
    )
    note(
        "three sizes of form",
        len(sheets) >= 8
        and sizes[0] > 0.12
        and ((sizes > 0.008) & (sizes < 0.15)).sum() >= 3
        and small >= 1,
        dict(parts=len(sheets), largest=round(float(sizes[0]), 2), small=int(small)),
        "Use one large form, three or more middle ones and a layer of fine detail.",
    )

    # Space
    loose = [
        s.part.id
        for s in sheets
        if not s.part.floats
        and not _touches(s, [o for o in sheets if o is not s], eye, floor, 0.012 * span)
    ]
    note(
        "floating parts",
        not loose,
        loose,
        "Let them rest on, sink into or join something, or set floats=True if that is the point.",
    )
    lost = [s.part.id for s in sheets if s.seen.sum() < 0.06 * (s.z > EMPTY / 2).sum()]
    note(
        "hidden parts",
        len(lost) <= 0.1 * len(sheets),
        lost,
        "Move them, turn the opening toward the viewer or leave them out.",
    )
    ys, xs = np.nonzero(subject)
    room = dict(
        left=xs.min() / eye.w,
        right=1 - (xs.max() + 1) / eye.w,
        top=ys.min() / eye.h,
        bottom=1 - (ys.max() + 1) / eye.h,
    )
    edge = min([v for k, v in room.items() if k not in bleed], default=1)
    fill = max((xs.max() - xs.min()) / eye.w, (ys.max() - ys.min()) / eye.h)
    note(
        "framing",
        edge > 0.03 and fill > 0.62,
        dict(margin=round(float(edge), 3), fill=round(float(fill), 2)),
        "Leave span and target out to have it framed. If it should run off the page, name those sides in bleed.",
    )

    # Light and colour
    value = np.concatenate([s.value[s.seen] for s in sheets])
    lo, hi = np.percentile(value, [5, 95])
    note(
        "range of light",
        hi - lo > 0.40,
        round(float(hi - lo), 2),
        "The cut may face away from the light, or base has too much floor and sky. The light comes from upper left.",
    )
    lab = _pixels(png)
    lab = cv2.resize(lab, (eye.w, eye.h), interpolation=cv2.INTER_AREA)[subject]
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    loud = float((chroma > 48).mean())
    note(
        "quiet colour",
        chroma.mean() < 34 and loud < 0.16,
        dict(mean=round(float(chroma.mean()), 1), loud=round(loud, 3)),
        "Give the large surfaces a pale ink. Keep coral, blood and honey for small or important parts.",
    )
    hue = np.degrees(np.arctan2(lab[:, 2], lab[:, 1])) % 360
    warm = float(((chroma > 14) & ((hue < 100) | (hue > 330))).mean())
    cool = float(((chroma > 5) & (hue > 130) & (hue < 330)).mean())
    note(
        "warm and cool",
        min(warm, cool) > 0.06,
        dict(warm=round(warm, 2), cool=round(cool, 2)),
        "Set a warm accent against a cool field, or the reverse.",
    )
    paths = sum(len(x.marks) for x in scene.layers)
    points = sum(len(m.ops) for x in scene.layers for m in x.marks)
    note(
        "weight",
        points < 300_000,
        dict(paths=paths, points=points),
        "Raise detail and least on the busiest parts, or use fewer beads.",
    )
    return out


def closeups(png, sheets, eye, path, look=()):
    """Four windows, enlarged: the parts named in `look`, then the busiest places."""
    from PIL import Image

    image = _opaque(png)
    k = image.width / eye.w
    busy = np.zeros((eye.h, eye.w), np.float32)
    for s in sheets:
        busy[s.at] += (
            cv2.Canny((np.clip(s.value, 0, 1) * 255).astype(np.uint8), 40, 90)
            * s.seen
            / 255
        )
    w, h = eye.w // 4, eye.h // 4
    heat = cv2.boxFilter(
        busy, -1, (w, h), normalize=False, borderType=cv2.BORDER_CONSTANT
    )
    board = Image.new("RGB", (1452, 1092), "white")
    named = {s.part.id: s for s in sheets if s.seen.any()}
    for i in range(4):
        across = w
        if i < len(look) and look[i] in named:
            s = named[look[i]]
            ys, xs = np.nonzero(s.seen)
            x, y = xs.min() + xs.max(), ys.min() + ys.max()
            x, y = s.box[0] + x // 2, s.box[1] + y // 2
            across = 1.3 * max(np.ptp(xs), np.ptp(ys) * 4 / 3, w / 4)
        else:
            y, x = np.unravel_index(heat.argmax(), heat.shape)
        across = min(across, eye.w, eye.h * 4 / 3)
        a, b = across / 2, across * 3 / 8
        x, y = np.clip(x, a, eye.w - a), np.clip(y, b, eye.h - b)
        crop = image.crop([round(v * k) for v in (x - a, y - b, x + a, y + b)])
        x, y = int(x), int(y)
        board.paste(
            crop.resize((720, 540), Image.LANCZOS), ((i % 2) * 732, (i // 2) * 552)
        )
        heat[max(0, y - h) : y + h, max(0, x - w) : x + w] *= 0.0
    board.save(path)
