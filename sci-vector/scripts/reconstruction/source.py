"""Bounded local input, optional offline OCR and geometric label associations."""

from __future__ import annotations

import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import labels
import numpy as np
from harness.scene import font_for
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy.ndimage import find_objects

from .lettering import fit_latin
from .model import (
    MAX_BYTES,
    MAX_LABELS,
    MAX_PIXELS,
    MAX_SIDE,
    State,
    clean_line,
    part_id,
)
from .partition import check_surface, partition


def _load(path, detail):
    path = Path(path)
    if str(path).startswith(("\\\\", "//")) or not path.is_file():
        raise ValueError("Choose a local PNG or JPEG file.")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a single diagram under 32 MiB.")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Image exceeds 32 MiB.")
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > MAX_PIXELS or max(image.size) > MAX_SIDE:
                raise ValueError("Image exceeds 18 MP or 8192 pixels on one side.")
            if min(image.size) < 8 or max(image.size) > 13.3 * min(image.size):
                raise ValueError(
                    "Tiny image or extreme aspect ratio. Choose a single panel."
                )
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Choose a single frame.")
            jpeg = image.format == "JPEG"
            view = ImageOps.exif_transpose(image)
            size = view.size
            limit = 2048 if detail else 1536
            if view.mode in ("P", "1"):
                view = view.convert("RGBA")
            view.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            original = np.array(view.convert("RGBA"))
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
    ) as exc:
        raise ValueError("Invalid, damaged or oversized PNG/JPEG image.") from exc
    return original, size, jpeg, sha256(data).hexdigest()


def read_label(rgba, entry):
    """Fit in a small tile and validate the native font before replacing any ink."""
    x, y, r, b = labels.box(entry["box"], rgba.shape[1], rgba.shape[0])
    text = clean_line(entry["text"])
    if len(text) > 180 or (r - x) * (b - y) > 640_000:
        raise ValueError("Label too large.")
    tile = rgba[y:b, x:r]
    spec = dict(entry, text=text, box=[0, 0, r - x, b - y])
    cleaned, fitted, rejected = labels.recover(tile, [spec], False)
    if not fitted:
        raise ValueError(rejected[0]["reason"])
    word = fitted[0]
    fit_latin(tile, word, auto=not entry.get("manual"))
    font_for(text, "sans", word["bold"])
    word.update(box=[x, y, r, b], x=x + word["x"], y=y + word["y"])
    return cleaned, word


def lettering(original, enabled, warnings):
    if not enabled:
        return original, [], [], "off"
    try:
        detected, rejected = labels.detect(original, 0.85)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        warnings.append(
            f"Local OCR unavailable ({type(exc).__name__}). Lettering stays as outlines."
        )
        return original, [], [], "unavailable"
    if len(detected) + len(rejected) > 2 * MAX_LABELS:
        raise ValueError("Too many text candidates. Crop a single schematic panel.")
    clean = original.copy()
    accepted = []
    for item in detected:
        try:
            value = "".join(item["text"].split())
            if value in ("O", "0", "o", "l", "I", "1"):
                raise ValueError("Ambiguous isolated shape or letter.")
            if len(value) >= 3 and len(set(value)) == 1:
                raise ValueError(
                    "Repeated symbol or row of similar objects. Check before replacing ink."
                )
            tile, word = read_label(original, item)
        except (ValueError, OSError) as exc:
            rejected.append(dict(item, reason=str(exc)))
            continue
        x, y, r, b = word["box"]
        clean[y:b, x:r] = tile
        word.update(id=f"label_{len(accepted) + 1:03d}", method="ocr")
        accepted.append(word)
        if len(accepted) > MAX_LABELS:
            raise ValueError("Too many editable labels. Crop a single panel.")
    if rejected:
        warnings.append(
            "Rejected text candidates remain geometry. Inspect the rejected list."
        )
    return clean, accepted, rejected, "rapidocr"


def attach_labels(state):
    """Group a label only with a clear enclosing or uniquely aligned nearby shape."""
    if not state.labels:
        return
    regions = find_objects(state.index)
    valid_layers = {part_id(k) for k in state.parts} | {w["id"] for w in state.labels}
    for word in state.labels:
        if word.get("association") == "manual" and word["layer_id"] in valid_layers:
            continue
        x, y, r, b = word["box"]
        word.update(layer_id=word["id"], association="standalone")
        tile = state.index[y:b, x:r]
        key = int(np.bincount(tile.ravel()).argmax())
        if key and (tile == key).mean() > 0.65:
            word.update(layer_id=part_id(key), association="inside")
            continue
        choices = []
        for key, roi in enumerate(regions, 1):
            if roi is None:
                continue
            rows, cols = roi
            width = cols.stop - cols.start
            height = rows.stop - rows.start
            if min(width, height) < 0.70 * (b - y):
                continue
            gap = max(rows.start - b, y - rows.stop)
            dx = abs(x + r - cols.start - cols.stop) / 2
            if (
                0 <= gap <= (b - y) * 1.25
                and dx < max(width, r - x) * 0.24
                and 0.22 * (r - x) <= width <= 4.5 * (r - x)
            ):
                choices.append((gap + 0.4 * dx, key))
        choices.sort()
        if choices and (
            len(choices) == 1 or choices[1][0] - choices[0][0] > (b - y) * 0.5
        ):
            word.update(layer_id=part_id(choices[0][1]), association="aligned")


def read_source(path, ocr, detail):
    original, size, jpeg, digest = _load(path, detail)
    warnings = [
        "Schematic geometry only. No measurements, biological identities or hidden contours inferred.",
        "Check occlusions, small marks, inferred groups, text, indices and arrow direction against the original.",
    ]
    if size != original.shape[1::-1]:
        warnings.append(
            "Working raster reduced. All public coordinates remain oriented source pixels."
        )
    visible_input = original[:, :, 3] >= 16
    if not visible_input.any():
        raise ValueError("No visible content.")
    # Hidden RGB noise in fully transparent PNG pixels has no visual evidence.
    original[~visible_input, :3] = 255
    if check_surface(original[:, :, :3]) and visible_input.all() and not jpeg:
        jpeg = True
        warnings.append(
            "Compression-like fringes detected. Check small or pale objects."
        )
    clean, words, rejected, engine = lettering(original, ocr, warnings)
    alpha = clean[:, :, 3]
    visible = alpha >= 16
    rgb = np.ascontiguousarray(clean[:, :, :3])
    if not np.all(alpha == 255):
        warnings.append(
            "Transparent pixels omitted. Partial alpha and page edges are approximated."
        )
        if visible.mean() >= 0.95:
            rgb = 255 - (
                (255 - rgb.astype(np.uint16)) * alpha[:, :, None] // 255
            ).astype(np.uint8)
    index, parts, paper, dropped = partition(rgb, visible, jpeg, detail, warnings)
    if not parts and not words:
        raise ValueError("No independent visible foreground on the page.")
    partition_digest = sha256(index.astype("<u2", copy=False).tobytes())
    partition_digest.update(
        json.dumps([(w["id"], w["box"], w["text"]) for w in words]).encode()
    )
    state = State(
        size,
        Path(path).name,
        digest,
        partition_digest.hexdigest(),
        original,
        rgb,
        index,
        paper,
        parts,
        words,
        rejected,
        warnings,
        engine,
        detail,
        len(parts) + 1,
        dropped,
    )
    attach_labels(state)
    return state
