"""Draw hundreds of subunits with one depth buffer and cropped density fields."""

from __future__ import annotations

import numpy as np
from harness.scene import mix
from scipy.ndimage import find_objects

from .common import add, layer, occlusion
from .cutout import LIGHT, SHADOW
from .surface import EMPTY, SIDE, Density, blur, merge, normals, outline


def _front(parts, scale):
    """Project each subunit into the same depth buffer, then discard its grid."""
    front = np.full((SIDE, SIDE), EMPTY, np.float32)
    owner = np.zeros_like(front, np.int32)
    for i, part in enumerate(parts, 1):
        # Retain separate subunits even when many of them fit across one page.
        sigma = min(part.sigma, max(4.4, scale * 6))
        relief = Density(part.points, sigma, scale, 0.021, weight=part.weight).relief()
        x, y = relief.x, relief.y
        h, w = relief.z.shape
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(SIDE, x + w), min(SIDE, y + h)
        if x0 >= x1 or y0 >= y1:
            continue
        page = np.s_[y0:y1, x0:x1]
        crop = np.s_[y0 - y : y1 - y, x0 - x : x1 - x]
        wins = relief.hit[crop] & (relief.z[crop] > front[page])
        front[page][wins] = relief.z[crop][wins]
        owner[page][wins] = i
    return front, owner


def shell(scene, subject, box, palette, paper, prefix, haze, inks=None):
    """Draw only the patches large enough to distinguish at the final size."""
    front, owner = _front(subject.parts, subject.scale)
    seen = owner > 0
    if not seen.any():
        return
    shade = occlusion(front, seen, 9, 40)
    tone = normals(front, seen, 3.5) @ LIGHT - 0.5 * shade
    low, high = np.percentile(front[seen], [3, 97])
    for i, window in enumerate(find_objects(owner), 1):
        if window is None:
            continue
        y, x = window
        mask = owner[window] == i
        if mask.sum() < 20:
            continue
        part = subject.parts[i - 1]
        # A high contour of the blurred mask leaves a narrow paper gutter.
        smooth = blur(np.pad(mask, 4), 1.25)
        inside = smooth > 0.71
        if inside.sum() < 10:
            continue
        color = palette[part.tone]
        far = np.clip((high - front[window][mask].mean()) / max(high - low, 1), 0, 1)
        color = mix(color, paper, haze + (1 - haze) * 0.34 * float(far))
        dark, bright = mix(color, SHADOW, 0.35), mix(color, "FFF6E6", 0.33)
        if inks:
            dark, color, bright = inks[part.tone]
        depth = np.pad(tone[window], 4)
        shapes = (
            ("Shade", inside, dark),
            ("Body", inside & (depth > 0.18), color),
            ("Light", inside & (depth > 0.76), bright),
        )
        group = None
        for name, patch, ink in shapes:
            ops = merge(
                outline(
                    patch,
                    0.85,
                    area=9,
                    tolerance=0.34,
                    offset=(x.start - 4, y.start - 4),
                )
            )
            if ops:
                if group is None:
                    group = layer(scene, part.key, part.label, box, prefix)
                add(group, name, ops, box, fill=ink)
