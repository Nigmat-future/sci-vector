"""Spatial evidence for drawn paint, evaluated before OCR or contour tracing."""

from __future__ import annotations

import cv2
import numpy as np

CROSS = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
PHOTO = "Photographic or dense texture. Use only a schematic panel."


def paper_delta(rgb, paper):
    """Largest per-channel distance from an observed page colour."""
    return np.max(abs(rgb.astype(np.int16) - paper), axis=2).astype(np.uint8)


def drawn_surface(rgb, delta, *, screen=False):
    """Require recurring pigments and sharp edges *within* busy neighbourhoods.

    Striding across thin strokes can erase their interiors. Measure at native
    resolution, then pool masks, never RGB, so a white margin cannot count as
    evidence for the illustration inside it.
    """
    h, w = delta.shape
    grid = (max(1, round(w / 48)), max(1, round(h / 48)))

    def coverage(mask):
        return cv2.resize(mask.astype(np.float32), grid, interpolation=cv2.INTER_AREA)

    grad = cv2.morphologyEx(rgb, cv2.MORPH_GRADIENT, CROSS).max(2)
    active = coverage(grad > 10)
    busy = active > 0.30
    if not busy.any():
        return False
    flat = grad <= 4
    paint = flat & (delta > 25)
    edges = coverage(grad > 60)
    solid = coverage(paint)
    if screen:
        # A framed photograph can occupy only part of the page. Require a
        # contiguous patch, not an isolated noisy label or shaded stroke.
        noisy = (coverage(flat) < 0.012) & (active > 0.60)
        if noisy.any():
            # JPEG ringing can remove the last flat pixels in a drawn tile.
            # Strong outlines survive local averaging, grain usually does not.
            coarse = cv2.blur(rgb, (5, 5))
            span = cv2.morphologyEx(coarse, cv2.MORPH_GRADIENT, CROSS).max(2)
            noisy &= coverage(span > 48) < 0.04
        if (
            min(grid) >= 2
            and cv2.erode(
                noisy.astype(np.uint8), np.ones((2, 2), np.uint8), borderValue=0
            ).any()
        ):
            raise ValueError(PHOTO)
        # Diffuse signal on a dark field may have very flat black gaps. Only
        # foreground interiors count, including on single-channel images.
        if (
            busy.mean() > 0.55
            and (solid[busy] < 0.01).mean() > 0.9
            and (edges[busy] < 0.50 * active[busy]).mean() > 0.8
            and (delta > 25).mean() > 0.15
        ):
            raise ValueError(PHOTO)

    supported = busy & (solid >= 0.02) & (edges >= 0.30 * active)
    if supported.sum() < 0.65 * busy.sum():
        return False
    # A binary dither or a quantised micrograph can have a tiny palette too.
    # Look for coherent interiors at a second scale and repeated ink colours
    # apart from the page, exclusively in the active tiles.
    region = cv2.resize(busy.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    ink = (region > 0) & (delta > 25)
    broad = cv2.erode(paint.astype(np.uint8), CROSS)
    if np.count_nonzero(ink & (broad > 0)) < max(8, ink.sum() * 0.005):
        return False
    samples = rgb[ink]
    r, g, b = (samples[:: max(1, len(samples) // 65536)].astype(np.int32) >> 3).T
    counts = np.bincount((r << 10) | (g << 5) | b, minlength=32768)
    common = np.partition(counts, -8)[-8:]
    return bool(common.sum() >= 0.22 * len(r) and (common >= len(r) * 0.02).sum() >= 2)
