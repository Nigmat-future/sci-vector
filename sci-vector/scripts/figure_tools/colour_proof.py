"""Local PNG proof sheets using Sci Vector's existing publication matrices."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
from harness.delivery import new_output
from PIL import Image, ImageCms, ImageDraw, ImageFont, ImageOps
from publication.colour import _CVD
from publication.raster import srgb
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

MODES = ("original", "grayscale", *_CVD)
LABELS = (
    "Original",
    "Grayscale",
    "Protanopia",
    "Deuteranopia",
    "Tritanopia",
    "Boundary loss",
)
LIMITS = [
    "Machado et al. (2009), severity 1.0. Simulations vary from individual perception.",
    "sRGB raster proof only. No press ICC profile, ink limits, dot gain or physical paper simulation.",
    "Local contrasts include shading and antialiasing. They cannot identify text, legends or meaningful objects.",
    "This heuristic is not an accessibility grade. Check labels, patterns and actual printed size separately.",
]
EDGE = 1080
GAP = 3
WEIGHTS = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
V = np.arange(256, dtype=np.float32) / 255
DECODE = np.where(V <= 0.04045, V / 12.92, ((V + 0.055) / 1.055) ** 2.4)


def encode(rgb):
    """Encode linear sRGB after clipping out-of-gamut channels."""
    rgb = np.clip(rgb, 0, 1)
    return np.rint(
        255 * np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055)
    ).astype(np.uint8)


def transform(rgb, mode):
    """Return display-referred uint8 RGB. Matrix rows act on linear RGB."""
    if mode == "original":
        return rgb
    linear = DECODE[rgb]
    if mode == "grayscale":
        gray = encode(linear @ WEIGHTS)
        return np.repeat(gray[..., None], 3, axis=-1)
    return encode(linear @ np.array(_CVD[mode], dtype=np.float32).T)


def lab(linear):
    """Vectorised D65 transform matching publication.colour._lab."""
    matrix = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ],
        dtype=np.float32,
    )
    xyz = (linear @ matrix.T) / np.array([0.95047, 1, 1.08883], dtype=np.float32)
    x, y, z = np.moveaxis(
        np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz * 841 / 108 + 4 / 29), -1, 0
    )
    return np.stack([116 * y - 16, 500 * (x - y), 200 * (y - z)], axis=-1)


def read_png(path, paper):
    """Load a bounded, single-frame PNG and composite it onto the chosen background."""
    with Image.open(path, formats=["PNG"]) as im:
        if im.width * im.height > 18_000_000 or max(im.size) > 32767:
            raise ValueError("Use a PNG up to 18 MP and 32767 px per side.")
        if getattr(im, "n_frames", 1) != 1:
            raise ValueError("Export one frame of the animation as a static PNG.")
        if im.mode.startswith("I"):
            raise ValueError(
                "Convert high-bit-depth grayscale data to an 8-bit display PNG first."
            )
        icc = im.info.get("icc_profile")
        oriented = ImageOps.exif_transpose(im)
        image = oriented.convert("RGBA")
        if icc:
            try:
                profile = ImageCms.ImageCmsProfile(BytesIO(icc))
                colour = oriented.convert(
                    "L" if profile.profile.xcolor_space.strip() == "GRAY" else "RGB"
                )
                converted = ImageCms.profileToProfile(
                    colour, profile, ImageCms.createProfile("sRGB"), outputMode="RGB"
                )
                converted.putalpha(image.getchannel("A"))
                image = converted
            except (ImageCms.PyCMSError, OSError, ValueError) as exc:
                raise ValueError(
                    "Could not convert the embedded ICC profile to sRGB."
                ) from exc
        rgb = Image.new("RGB", image.size, "#" + paper)
        rgb.paste(image, mask=image.getchannel("A"))
        meta = {
            "source_px": list(rgb.size),
            "colour_management": "ICC to sRGB" if icc else "assumed sRGB",
            "paper_rgb": "#" + paper,
            "transparent_pixels": image.getchannel("A").getextrema()[0] < 255,
        }
        rgb.thumbnail((EDGE, EDGE), Image.Resampling.LANCZOS)
        return np.asarray(rgb), meta


def samples(colours, threshold):
    """Find originally separated pairs once, so every condition has the same denominator."""
    width = colours.shape[1]
    starts, ends = [], []
    for axis, stride in ((0, width), (1, 1)):
        if colours.shape[axis] <= GAP:
            continue
        a, b = np.moveaxis(colours, axis, 0)[:-GAP], np.moveaxis(colours, axis, 0)[GAP:]
        i, j = np.nonzero(np.sum((a - b) ** 2, axis=-1) >= threshold**2)
        start = i * width + j if axis == 0 else j * width + i
        starts.append(start)
        ends.append(start + stride * GAP)
    if not starts:
        return np.empty(0, dtype=int), np.empty(0, dtype=int)
    return np.concatenate(starts), np.concatenate(ends)


def analyse(rgb, threshold=15.0):
    """Measure the pixels actually shown, including sRGB rounding."""
    h, w = rgb.shape[:2]
    views, stats = {}, {}
    risks = np.zeros(h * w, dtype=bool)
    for mode in MODES:
        pixels = transform(rgb, mode)
        linear = DECODE[pixels]
        luminance = linear @ WEIGHTS
        values = lab(linear)
        if mode == "original":
            start, end = samples(values, threshold)
        flat = values.reshape(-1, 3)
        distances = np.linalg.norm(flat[start] - flat[end], axis=1)
        if mode == "original":
            baseline = distances
        lost = (distances < threshold) & (distances <= baseline / 2)
        if mode in _CVD:
            risks[start[lost]] = True
            risks[end[lost]] = True
        p05, p50, p95 = np.percentile(luminance, [5, 50, 95])
        item = {
            "relative_luminance": {
                k: round(float(x), 5)
                for k, x in zip(("p05", "p50", "p95"), (p05, p50, p95))
            },
            "lost_pairs": int(lost.sum()),
            "lost_percent": round(100 * float(lost.mean()), 3) if len(start) else None,
        }
        if lost.any():
            index = np.where(lost, baseline - distances, -1).argmax()
            pair = [int(start[index]), int(end[index])]
            item["largest_loss"] = {
                "xy": [[p % w, p // w] for p in pair],
                "before_rgb": [
                    "#" + rgb.reshape(-1, 3)[p].tobytes().hex().upper() for p in pair
                ],
                "after_rgb": [
                    "#" + pixels.reshape(-1, 3)[p].tobytes().hex().upper() for p in pair
                ],
                "before_delta_e76": round(float(baseline[index]), 3),
                "after_delta_e76": round(float(distances[index]), 3),
            }
        views[mode] = Image.fromarray(pixels)
        stats[mode] = item
    # Plot endpoints, not entire regions. Gray-only losses are reported separately.
    base = np.asarray(views["grayscale"])[..., 0]
    ghost = np.rint(156 + base.astype(np.float32) * 0.38).astype(np.uint8)
    overlay = np.repeat(ghost[..., None], 3, axis=-1)
    overlay[risks.reshape(h, w)] = (211, 52, 26)
    views["map"] = Image.fromarray(overlay)
    return views, {
        "analysis_px": [w, h],
        "eligible_pairs": len(start),
        "marked_pixels": int(risks.sum()),
        "modes": stats,
    }


@lru_cache(maxsize=20)
def font(size, bold=False):
    for name in (
        ("arialbd.ttf", "DejaVuSans-Bold.ttf")
        if bold
        else ("arial.ttf", "DejaVuSans.ttf")
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow 10.0
        return ImageFont.load_default()


def heading(title, number):
    """Keep mixed-case scientific names intact and avoid boxes for CJK filenames."""
    face = font(80, True)
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", title):
        for name in ("msyhbd.ttc", "NotoSansCJK-Bold.ttc", "PingFang.ttc"):
            try:
                face = ImageFont.truetype(name, 80)
                break
            except OSError:
                continue
        else:
            title = f"Figure {number}"
    while face.getlength(title) > 2250:
        title = title[:-4] + "..."
    return title, face


def sheet(views, result, number, total):
    """Landscape A4, 300 dpi. All six panels share a scale and crop."""
    page = Image.new("RGB", (3508, 2480), "white")
    draw = ImageDraw.Draw(page)
    ink, muted, accent, rule = "#112F38", "#465E64", "#B33C22", "#BED0CC"

    def text(x, y, value, size=32, colour=ink, bold=False, anchor="la"):
        draw.text((x, y), value, font=font(size, bold), fill=colour, anchor=anchor)

    title, face = heading(result["title"], number)
    text(100, 66, "SCI VECTOR    /    COLOUR PROOF", 36, accent, True)
    text(3408, 66, f"{number:02d}   /   {total:02d}", 36, muted, True, "ra")
    draw.text((96, 120), title, font=face, fill=ink)
    text(3408, 137, "LOCAL COLOUR SEPARATION", 30, muted, True, "ra")
    text(
        3408, 180, f"{result['eligible_pairs']:,} reference pairs", 36, ink, False, "ra"
    )
    draw.line((100, 255, 3408, 255), fill=ink, width=4)
    for i, (name, image) in enumerate(views.items()):
        x, y = 100 + 1116 * (i % 3), 298 + 972 * (i // 3)
        text(x, y, f"{i + 1:02d}", 37, accent, True)
        text(x + 70, y - 5, LABELS[i], 44, ink, True)
        if name == "map":
            tag = "CVD UNION"
            detail = f"{result['marked_pixels']:,} pixels marked in red"
        else:
            data = result["modes"][name]
            lum = data["relative_luminance"]
            pct = data["lost_percent"]
            tag = (
                "REFERENCE"
                if name == "original"
                else ("NO PAIRS" if pct is None else f"{pct:.1f}% LOSS")
            )
            detail = f"Luminance P05 - P95     {lum['p05']:.3f} - {lum['p95']:.3f}"
        text(x + 1076, y + 7, tag, 30, muted, True, "ra")
        area = (1076, 796)
        art = ImageOps.contain(image, area, method=Image.Resampling.LANCZOS)
        page.paste(
            art, (x + (area[0] - art.width) // 2, y + 79 + (area[1] - art.height) // 2)
        )
        draw.rectangle((x - 1, y + 78, x + 1076, y + 875), outline=rule, width=2)
        text(x, y + 896, detail, 32, muted)
    draw.line((100, 2250, 3408, 2250), fill=ink, width=3)
    text(100, 2280, "READING THE MAP", 31, accent, True)
    text(
        550,
        2280,
        f"Pairs {GAP} px apart with initial DE76 >= {result['threshold']:g}. Loss means DE76 below {result['threshold']:g} and at most half the original. Map excludes grayscale.",
        31,
    )
    text(100, 2338, "LIMITS", 31, accent, True)
    text(
        550,
        2338,
        "Machado et al. (2009), severity 1.0. Approximate sRGB views only. Check labels and print separately. No press profile or accessibility grade.",
        31,
    )
    return page


def collect(sources):
    paths = []
    for source in sources:
        if source.is_dir():
            if (source / "figure.png").is_file():
                paths.append(source / "figure.png")
            else:
                paths.extend(
                    sorted(
                        p
                        for p in source.glob("*/figure.png")
                        if not p.parent.name.startswith(".") and p.is_file()
                    )
                )
        else:
            paths.append(source)
    if not paths or len(paths) > 64:
        raise ValueError(
            "Supply 1 to 64 PNGs, Sci Vector figure folders or an archive of figure folders."
        )
    return paths


def build(
    sources,
    folder,
    *,
    paper="FFFFFF",
    threshold=15.0,
    keep_views=False,
    figure_title=None,
):
    paper = paper.removeprefix("#").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", paper):
        raise ValueError("Paper must be a six-digit RGB colour.")
    if not math.isfinite(threshold) or not 1 <= threshold <= 100:
        raise ValueError("Choose a Delta E76 threshold from 1 to 100.")
    paths = collect(sources)
    report = {
        "format": "sci-vector.colour-proof/1",
        "sheets": [],
        "reference": "https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html",
        "limitations": LIMITS,
        "method": {
            "sampling": "Fit within 1080 px without upscaling. Composite alpha on paper in encoded sRGB before resizing.",
            "luminance": "Linear sRGB Y = 0.2126 R + 0.7152 G + 0.0722 B, including background.",
            "pair_rule": f"Horizontal or vertical sample pairs {GAP} pixels apart. Original D65 Delta E76 >= threshold. Loss if below threshold and <= half of original.",
            "map": "Unique endpoints of lost pairs across the three CVD views. Grayscale excluded.",
            "coordinates": "Zero-based analysis image pixels, origin at top left.",
        },
    }
    with new_output(folder) as stage:
        pdf = Canvas(
            str(stage / "proof.pdf"),
            pagesize=landscape(A4),
            invariant=1,
            pageCompression=1,
        )
        pdf.setTitle("Sci Vector | Colour proof")
        pdf.setAuthor("Sci Vector")
        for i, path in enumerate(paths, 1):
            rgb, meta = read_png(path, paper)
            views, measurements = analyse(rgb, threshold)
            title = (
                path.parent.name
                if path.stem.lower() == "figure" and path.parent.name
                else path.stem
            )
            title = re.sub(r"[-_\s]+", " ", title).strip() or f"Figure {i}"
            if title.islower() and title.isascii():
                title = title.title()
            if figure_title and len(paths) == 1:
                title = " ".join(figure_title.split())[:120] or title
            dest = stage if len(paths) == 1 else stage / f"{i:02d}"
            dest.mkdir(exist_ok=True)
            with path.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            result = {
                "title": title,
                "file": path.name,
                "sha256": digest,
                "page": i,
                "proof": (dest / "proof.png").relative_to(stage).as_posix(),
                "threshold": threshold,
                **meta,
                **measurements,
            }
            page = sheet(views, result, i, len(paths))
            page.save(
                dest / "proof.png", dpi=(300, 300), icc_profile=srgb(), compress_level=3
            )
            if keep_views:
                for key, image in views.items():
                    image.save(
                        dest / f"{key}.png", icc_profile=srgb(), compress_level=3
                    )
            pdf.bookmarkPage(f"proof-{i}")
            pdf.addOutlineEntry(title, f"proof-{i}")
            pdf.drawImage(ImageReader(page), 0, 0, *landscape(A4))
            pdf.showPage()
            report["sheets"].append(result)
        pdf.save()
        (stage / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
        )
    return report


def register(sub):
    configure(
        sub.add_parser(
            "colour-proof", help="Compare PNGs in greyscale and simulated colour vision"
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    return run(parser.parse_args(argv))


def configure(parser):
    parser.set_defaults(error=parser.error)
    parser.add_argument(
        "sources",
        type=Path,
        nargs="+",
        help="PNG files, figure folders or a parent with figure folders",
    )
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        required=True,
        help="New folder for A4 PDF, PNG sheets and JSON",
    )
    parser.add_argument(
        "--paper", default="FFFFFF", help="Background RGB for transparent pixels"
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=15,
        help="Screening threshold in Delta E76 (1-100)",
    )
    parser.add_argument(
        "--views",
        action="store_true",
        help="Keep individual analysis images and the loss map",
    )


def run(args):
    try:
        result = build(
            args.sources,
            args.out,
            paper=args.paper,
            threshold=args.threshold,
            keep_views=args.views,
        )
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        args.error(str(exc))
    print(f"{len(result['sheets'])} sheet(s) written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
