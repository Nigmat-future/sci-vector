"""Seeded visible-mask benchmark. Only the rendered PNG/JPEG goes to reconstruct()."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sci-vector" / "scripts"))

from harness.scene import typeface
from reconstruction import reconstruct
from reconstruction.cli import comparison


def colour(hue, saturation=0.59, light=0.74):
    return tuple(
        round(v * 255) for v in colorsys.hsv_to_rgb(hue % 1, saturation, light)
    )


class Plate:
    """Paint directly into independent RGB and integer ownership canvases."""

    def __init__(self, size, rng):
        self.size = size
        self.rng = rng
        self.hue = rng.random()
        self.factor = 3
        canvas = tuple(d * self.factor for d in size)
        self.rgb = Image.new("RGB", canvas, "#FBFCFA")
        self.index = Image.new("I", canvas)
        self.objects = {}
        self.labels = []

    def xy(self, coords):
        return tuple(round(x * self.factor) for x in coords)

    def shape(self, primitive, points, paint, *, radius=0, key=None, width=0):
        if key is None:
            key = len(self.objects) + 1
            self.objects[key] = {"geometry": primitive}
        options = {}
        if width:
            options["width"] = width * self.factor
        if radius:
            options["radius"] = radius * self.factor
        for dest, fill in ((self.rgb, paint), (self.index, key)):
            getattr(ImageDraw.Draw(dest), primitive)(
                self.xy(points), fill=fill, **options
            )
        return key

    def disk(self, x, y, radius, paint):
        return self.shape(
            "ellipse", (x - radius, y - radius, x + radius, y + radius), paint
        )

    def arrow(self, start, end, width=6, paint: str | tuple[int, ...] = "#243B4A"):
        a, b = np.array(start), np.array(end)
        v = (b - a) / np.linalg.norm(b - a)
        normal = np.array([-v[1], v[0]])
        base = b - width * 3.6 * v
        thin = normal * width / 2
        flare = normal * width * 1.9
        polygon = [
            a + thin,
            base + thin,
            base + flare,
            b,
            base - flare,
            base - thin,
            a - thin,
        ]
        key = self.shape("polygon", np.ravel(polygon), paint)
        self.objects[key].update(geometry="arrow", direction=v.tolist())

    def label(self, key, text, xy, size=24):
        face = ImageFont.truetype(typeface("sans", True)[0], size * self.factor)
        ImageDraw.Draw(self.rgb).text(
            self.xy(xy), text, fill="#182F43", font=face, anchor="mm"
        )
        self.labels.append((key, text))

    def write(self, folder, jpeg=False):
        path = folder / ("source.jpg" if jpeg else "source.png")
        self.rgb.resize(self.size, Image.Resampling.LANCZOS).save(path, quality=91)
        truth = self.index.resize(self.size, Image.Resampling.NEAREST)
        truth.convert("I;16").save(folder / "truth.png")
        return path, np.asarray(truth)


def mechanism(rng):
    p = Plate((980, 406), rng)
    h = p.hue
    k = p.shape(
        "rounded_rectangle", (40, 48, 258, 165), colour(h, 0.25, 0.97), radius=28
    )
    p.label(k, "Input pool", (149, 107), 26)
    p.arrow((277, 108), (382, 108))
    k = p.shape("ellipse", (400, 37, 602, 179), colour(h + 0.34, 0.31, 0.96))
    p.label(k, "Assembly", (501, 108), 26)
    p.arrow((620, 108), (726, 108))
    k = p.shape(
        "rounded_rectangle",
        (742, 49, 938, 166),
        colour(h + 0.62, 0.27, 0.98),
        radius=26,
    )
    p.label(k, "Output", (840, 107), 26)
    p.arrow((501, 198), (501, 251))
    k = p.shape(
        "rounded_rectangle",
        (399, 266, 604, 368),
        colour(h + 0.82, 0.26, 0.96),
        radius=24,
    )
    p.label(k, "Branch", (501, 318), 26)
    p.arrow((371, 314), (255, 232))
    k = p.shape("ellipse", (59, 218, 234, 338), colour(h + 0.12, 0.30, 0.98))
    p.label(k, "Reuse", (147, 279), 26)
    for i in range(4):
        p.disk(
            719 + 54 * i,
            rng.randint(293, 310),
            rng.randint(15, 21),
            colour(h + 0.68 + i * 0.006),
        )
    return p


def contacts(rng):
    p = Plate((920, 410), rng)
    radius = rng.randint(32, 39)
    step = round(rng.uniform(1.84, 1.97) * radius)
    paint = colour(p.hue)
    n = 11
    for j in range(n):
        p.disk(460 + (j - (n - 1) / 2) * step, 75, radius, paint)
    # Similar paints adjacent to a larger region. Outlines belong to the disks.
    p.shape(
        "rounded_rectangle",
        (46, 186, 874, 251),
        colour(p.hue + 0.34, 0.26, 0.91),
        radius=21,
    )
    for j in range(10):
        x, y, r = 95 + 81 * j, rng.randint(174, 194), rng.randint(19, 27)
        key = p.disk(x, y, r, colour(p.hue + 0.03, 0.78, 0.48))
        p.shape(
            "ellipse",
            (x - r + 3, y - r + 3, x + r - 3, y + r - 3),
            colour(p.hue + rng.uniform(-0.018, 0.018)),
            key=key,
        )
    for j in range(8):
        x, y = 97 + 104 * j, rng.randint(319, 333)
        shade = colour(p.hue + 0.56 + rng.uniform(-0.018, 0.018))
        key = p.shape("line", (x - 21, y - 23, x, y, x + 22, y - 23), shade, width=11)
        p.shape("line", (x, y - 2, x, y + 33), shade, key=key, width=12)
    return p


def occlusion(rng):
    p = Plate((860, 412), rng)
    h = p.hue
    # Drawn back to front. The reference excludes hidden pixels, even for a
    # partly covered disk and a bar cut into two disconnected fragments.
    p.disk(153, 141, 95, colour(h + 0.51, 0.48, 0.88))
    p.disk(249, 173, 83, colour(h + 0.14, 0.65, 0.83))
    p.arrow((356, 149), (515, 149), 7)
    p.shape("rounded_rectangle", (536, 60, 803, 228), colour(h, 0.34, 0.93), radius=38)
    for x in [591, 669, 747]:
        p.disk(x, 141, rng.randint(19, 28), colour(h + 0.49))
    p.shape(
        "rounded_rectangle",
        (44, 318, 812, 349),
        colour(h + 0.17, 0.47, 0.91),
        radius=15,
    )
    p.shape(
        "rounded_rectangle",
        (359, 256, 465, 393),
        colour(h + 0.72, 0.75, 0.66),
        radius=16,
    )
    return p


def directions(rng):
    p = Plate((870, 448), rng)
    for j in range(12):
        center = np.array([113 + 213 * (j % 4), 78 + 145 * (j // 4)])
        angle = math.radians(30 * j + rng.uniform(-6, 6))
        d = np.array([math.cos(angle), math.sin(angle)]) * 57
        p.arrow(center - d, center + d, rng.randint(4, 7))
    return p


def joined(rng):
    """A touching connector plus three tiles with no surviving internal seam."""
    p = Plate((810, 394), rng)
    p.shape(
        "rounded_rectangle", (65, 39, 244, 169), colour(p.hue, 0.40, 0.93), radius=22
    )
    p.arrow((244, 104), (558, 104), 8)
    p.shape("ellipse", (558, 31, 749, 177), colour(p.hue + 0.36, 0.44, 0.93))
    shade = colour(p.hue + 0.63, 0.52, 0.75)
    for left in (105, 305, 505):
        p.shape("rectangle", (left, 245, left + 200, 349), shade)
    return p


def monochrome(rng):
    """One paint across arrows, solid lobes of different sizes and hollow outlines."""
    p = Plate((932, 415), rng)
    paint = colour(p.hue, 0.68, 0.63)
    radii = [rng.randint(35, 40) for _ in range(5)]
    for j, radius in enumerate(radii):
        x = 102 + j * 182
        p.disk(x, 75, radius, paint)
        if j:
            p.arrow(
                (x - 182 + radii[j - 1] - 1, 75),
                (x - radius + 1, 75),
                rng.randint(5, 7),
                paint,
            )
    for i in range(11):
        p.disk(96 + i * 74, 206, rng.randint(37, 44), paint)
    for i in range(9):
        x = 98 + i * 92
        radius = rng.randint(46, 48)
        p.disk(x, 335, radius, paint)
        p.shape(
            "ellipse",
            (x - radius + 6, 341 - radius, x + radius - 6, 329 + radius),
            "#FBFCFA",
            key=0,
        )
    return p


def ownership_preview(truth, index, pairs, path):
    """Use equal colours only for one-to-one mask matches above threshold."""
    paper = (251, 252, 250)
    known = np.array(
        [paper]
        + [
            colour(0.09 + 0.78 * ((k * 0.618) % 1), 0.64, 0.72)
            for k in range(1, int(truth.max()) + 1)
        ],
        np.uint8,
    )
    found = np.full((int(index.max()) + 1, 3), [214, 49, 62], np.uint8)
    found[0] = paper
    for actual, predicted in pairs:
        found[predicted] = known[actual]
    h, w = truth.shape
    sheet = Image.new("RGB", (2 * w + 60, h + 106), "#EAF0F2")
    pen = ImageDraw.Draw(sheet)
    heading = ImageFont.truetype(typeface("sans", True)[0], 22)
    body = ImageFont.truetype(typeface()[0], 17)
    for x, title, arr in (
        (20, "Visible reference", known[truth]),
        (40 + w, "Automatic ownership", found[index]),
    ):
        pen.text((x, 14), title, font=heading, fill="#143445")
        sheet.paste(Image.fromarray(arr), (x, 52))
    pen.text(
        (20, h + 66),
        "Matching colours show paired masks. Red on the right marks an unmatched prediction.",
        fill="#344D5D",
        font=body,
    )
    sheet.save(path)


def score(plate, truth, result, *, preview=None):
    """One-to-one assignment. Missing or extra masks cannot inflate the score."""
    index = result.index
    inventory = {
        row["index_value"]: row["id"]
        for row in result.report["objects"]
        if "index_value" in row
    }
    stride = int(index.max()) + 1
    bins = np.bincount(
        (truth * stride + index).ravel(), minlength=(len(plate.objects) + 1) * stride
    )
    table = bins.reshape(-1, stride)
    union = table.sum(1)[:, None] + table.sum(0)[None, :] - table
    iou = (table / np.maximum(1, union))[1:, 1:]
    rows, cols = linear_sum_assignment(-((iou >= 0.5) * len(plate.objects) + iou))
    pairs = [(int(r + 1), int(c + 1)) for r, c in zip(rows, cols) if iou[r, c] >= 0.5]
    if preview:
        ownership_preview(truth, index, pairs, preview)
    matches = {k: inventory[i] for k, i in pairs}
    arrows = {item["id"]: item for item in result.report["arrows"]}
    labels = {item["text"]: item["layer_id"] for item in result.report["labels"]}
    directions_ok = 0
    for key, spec in plate.objects.items():
        arrow = arrows.get(matches.get(key))
        if "direction" in spec and arrow:
            vector = np.subtract(arrow["tip"], arrow["tail"])
            directions_ok += int(
                vector @ spec["direction"]
                > math.cos(math.radians(15)) * np.linalg.norm(vector)
            )
    return {
        "truth": len(plate.objects),
        "predicted": len(inventory),
        "matched_iou50": len(matches),
        "precision": round(len(matches) / max(1, len(inventory)), 4),
        "recall": round(len(matches) / len(plate.objects), 4),
        "mean_iou": round(
            float(np.where(iou[rows, cols] >= 0.5, iou[rows, cols], 0).sum())
            / len(plate.objects),
            4,
        ),
        "arrows": sum("direction" in obj for obj in plate.objects.values()),
        "arrow_candidates": len(arrows),
        "editable_routes": sum(item["editable_route"] for item in arrows.values()),
        "direction_correct": directions_ok,
        "labels": len(plate.labels),
        "live_text": len(result.report["labels"]),
        "text_exact": sum(text in labels for _, text in plate.labels),
        "correct_owner": sum(
            key in matches and labels.get(text) == matches[key]
            for key, text in plate.labels
        ),
        "unmatched_truth": sorted(set(plate.objects) - set(matches)),
        "unmatched_predictions": sorted(
            set(inventory.values()) - set(matches.values())
        ),
    }


def run(out, seed=73, ocr=True):
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=False)
    results = {}
    lines = [
        "# Visible objects in synthetic diagrams",
        "",
        f"Seed {seed}. OCR {'enabled' if ocr else 'disabled'}. All scores use uncorrected results.",
        "",
        "| Case | Matched / truth | Predicted | Precision | Recall | Mean IoU | Correct direction / arrows | Exact text / labels | Correct group | RGB MAE |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for make in (mechanism, contacts, occlusion, directions, joined, monochrome):
        name = make.__name__
        folder = out / name
        folder.mkdir()
        plate = make(rng)
        source, truth = plate.write(folder, jpeg=make is occlusion)
        result = reconstruct(source, ocr=ocr)
        data = score(plate, truth, result, preview=folder / "ownership.png")
        error = comparison(result, folder)["mean_absolute_RGB_error_on_white"]
        data["rgb_mae"] = error
        results[name] = data
        arrows = (
            f"{data['direction_correct']} / {data['arrows']}" if data["arrows"] else "—"
        )
        text = f"{data['text_exact']} / {data['labels']}" if data["labels"] else "—"
        owners = str(data["correct_owner"]) if data["labels"] else "—"
        lines.append(
            f"| [{name}]({name}/{source.name}) · [Render]({name}/comparison.png) · [Masks]({name}/ownership.png) | {data['matched_iou50']} / {data['truth']} | "
            f"{data['predicted']} | {data['precision']:.3f} | {data['recall']:.3f} | {data['mean_iou']:.3f} | "
            f"{arrows} | {text} | {owners} | {error:.3f} |"
        )
    counts = {
        k: sum(case[k] for case in results.values())
        for k in (
            "truth",
            "predicted",
            "matched_iou50",
            "arrows",
            "arrow_candidates",
            "direction_correct",
            "labels",
            "live_text",
            "text_exact",
            "correct_owner",
        )
    }
    lines += [
        "",
        (
            f"The {counts['predicted']} automatic objects matched {counts['matched_iou50']} of {counts['truth']} visible reference masks. "
            f"Direction was correct for {counts['direction_correct']} of {counts['arrows']} arrows "
            f"({counts['arrow_candidates']} candidates). "
            f"Text and group both matched for {counts['correct_owner']} of {counts['labels']} labels "
            f"({counts['live_text']} editable lines)."
        ),
        "",
        "One-to-one matches require mask IoU ≥ 0.50. Mean IoU includes unmatched truth as zero.",
        "An arrow also needs a direction within 15°. Exact text is case-sensitive. Grouping requires the matched object.",
        "RGB MAE uses white paper and 0–255 channels. No scientific data or identities are evaluated.",
        "The interrupted bar tests ambiguity. Its two visible pieces share one reference ID.",
        "The joined case has three adjacent identical tiles. No internal boundary survives rasterization.",
    ]
    (out / "scores.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = {"seed": seed, "ocr": ocr, "counts": counts, "cases": results}
    (out / "scores.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=73)
    parser.add_argument("--no-ocr", action="store_true")
    args = parser.parse_args()
    run(args.out, args.seed, not args.no_ocr)
    print((args.out / "scores.md").read_text(encoding="utf-8"))
