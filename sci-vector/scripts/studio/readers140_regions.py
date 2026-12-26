"""Cheap, bounded density hints before allocating any new project or invoking OCR."""

from __future__ import annotations

from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from reconstruction.model import MAX_BYTES, MAX_PIXELS, MAX_SIDE
from reconstruction.partition import check_surface

from .state import EditError


def inspect_picture(content: bytes) -> dict:
    if len(content) > MAX_BYTES:
        raise EditError("Choose one schematic smaller than 32 MiB.")
    try:
        with Image.open(BytesIO(content), formats=("PNG", "JPEG")) as original:
            if (
                original.width * original.height > MAX_PIXELS
                or max(original.size) > MAX_SIDE
                or min(original.size) < 8
                or getattr(original, "n_frames", 1) != 1
            ):
                raise EditError(
                    "Choose one complete panel up to 18 MP and 8192 pixels per side."
                )
            image = ImageOps.exif_transpose(original)
            width, height = image.size
            image.thumbnail((1536, 1536))
            rgba = image.convert("RGBA")
            page = Image.new("RGB", image.size, "white")
            page.paste(rgba, mask=rgba.getchannel("A"))
            rgb = np.array(page)
    except (OSError, Image.DecompressionBombError, UnidentifiedImageError) as exc:
        raise EditError("Choose a readable single PNG or JPEG.") from exc
    try:
        check_surface(rgb)
    except ValueError as issue:
        return {
            "reference_only": True,
            "message": str(issue) + " Keep measurements as a source reference. "
            "Recreate plots only from supplied data.",
            "regions": [],
        }
    h, w = rgb.shape[:2]
    edges = cv2.Canny(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), 50, 140)
    regions = []
    for r in range(3):
        for c in range(3):
            a, b, cx, d = c * w // 3, r * h // 3, (c + 1) * w // 3, (r + 1) * h // 3
            tile = edges[b:d, a:cx]
            contours = cv2.connectedComponents(tile)[0] - 1
            busy = np.count_nonzero(tile) > tile.size * 0.12 or contours > 90
            regions.append(
                {
                    "id": f"{'ABC'[r]}{c + 1}",
                    "bounds": [
                        round(a * width / w),
                        round(b * height / h),
                        round(cx * width / w),
                        round(d * height / h),
                    ],
                    "high": bool(busy),
                    "edge_fragments": contours,
                }
            )
    return {
        "reference_only": False,
        "regions": regions,
        "message": "Start with a coarse import. Check busy regions first. "
        "If a drawing is refused, crop one cluster with its labels and retry separately.",
    }
