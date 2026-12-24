"""Evaluate local raster reconstruction on six public-domain schematics, offline."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
CASES = ("binary", "capacitor", "carnot", "earth", "eclipse", "pn")


def load_case(name):
    spec = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
    source = HERE / f"{name}.png"
    mask = HERE / f"{name}-targets.png"
    for path, field in [(source, "png_sha256"), (mask, "mask_sha256")]:
        if sha256(path.read_bytes()).hexdigest() != spec[field]:
            raise ValueError(f"Unexpected bytes in {path.name}")
    with Image.open(mask) as im:
        return source, spec, np.array(im)


def click_scores(targets, truth, result):
    """Only the layer returned by a real point selection can count."""
    from reconstruction import select

    index = result.index
    if index.shape != truth.shape:
        raise ValueError("The fixed inputs require a full-resolution ownership map.")
    keys = {
        obj["id"]: obj["index_value"]
        for obj in result.report["objects"]
        if "index_value" in obj
    }
    clicks = [select(result, point=t["point"]) for t in targets]
    owners = [ids[0] if len(ids) == 1 else None for ids in clicks]
    counts = Counter(owners)

    # The row and column totals include unannotated pixels and background.
    stride = int(index.max()) + 1
    pairs = truth.astype(np.int32) * stride + index
    table = np.bincount(pairs.ravel(), minlength=(len(targets) + 1) * stride)
    table = table.reshape(-1, stride)
    rows, cols = table.sum(axis=1), table.sum(axis=0)
    scores = []
    for i, (target, owner) in enumerate(zip(targets, owners), 1):
        key = keys.get(owner)
        iou = 0.0
        if key:
            overlap = int(table[i, key])
            iou = overlap / int(rows[i] + cols[key] - overlap)
        shared = owner is not None and counts[owner] > 1
        scores.append(
            {
                **target,
                "layer": owner,
                "shared": shared,
                "iou": round(iou, 4),
                "hit": not shared and iou >= 0.5,
            }
        )
    return scores


def label_match(expected, actual):
    if expected["text"] != actual["text"]:
        return False
    left, top, right, bottom = expected["box"]
    x, y, u, v = actual["box"]
    overlap = max(0, min(right, u) - max(left, x)) * max(
        0, min(bottom, v) - max(top, y)
    )
    union = (right - left) * (bottom - top) + (u - x) * (v - y) - overlap
    return overlap >= 0.3 * union


def arrow_match(expected, actual):
    tail, tip = expected["arrow"][:2], expected["arrow"][2:]
    radius = max(5, 0.1 * math.dist(tail, tip))
    return (
        actual["editable_route"]
        and math.dist(tail, actual["tail"]) <= radius
        and math.dist(tip, actual["tip"]) <= radius
    )


def match(expected, actual, accepts):
    """Maximise valid one-to-one pairs, including repeated labels."""
    matched = {}
    if expected and actual:
        valid = np.array([[accepts(e, a) for a in actual] for e in expected])
        rows, cols = linear_sum_assignment(~valid)
        matched = {i: actual[j]["id"] for i, j in zip(rows, cols) if valid[i, j]}
    return [{**e, "match": matched.get(i)} for i, e in enumerate(expected)]


def score(spec, truth, result):
    report = result.report
    clicks = click_scores(spec["targets"], truth, result)
    pointers = [t for t in spec["targets"] if "arrow" in t]
    arrows = match(pointers, report["arrows"], arrow_match)
    labels = match(spec["labels"], report["labels"], label_match)
    return {
        "ocr": report["ocr"],
        "source_sha256": spec["png_sha256"],
        "mask_sha256": spec["mask_sha256"],
        "counts": {
            "clicks": sum(c["hit"] for c in clicks),
            "targets": len(clicks),
            "routes": sum(a["match"] is not None for a in arrows),
            "arrows": len(arrows),
            "candidates": len(report["arrows"]),
            "exact": sum(row["match"] is not None for row in labels),
            "labels": len(labels),
            "live": len(report["labels"]),
        },
        "clicks": clicks,
        "arrows": arrows,
        "labels": labels,
        "predicted_arrows": report["arrows"],
        "predicted_labels": report["labels"],
    }


def review(source, data, dest):
    """Mark decisions on source pixels. Layer and native route tests are independent."""
    with Image.open(source) as im:
        page = Image.blend(im.convert("RGB"), Image.new("RGB", im.size, "white"), 0.5)
    pen = ImageDraw.Draw(page)

    def ink(ok):
        return "#00635B" if ok else "#BB2639"

    for row in data["labels"]:
        pen.rectangle(row["box"], outline=ink(row["match"]), width=2)
    for row in data["arrows"]:
        x, y, u, v = row["arrow"]
        colour = ink(row["match"])
        pen.line((x, y, u, v), fill=colour, width=3)
        pen.rectangle((u - 4, v - 4, u + 4, v + 4), fill=colour)
    for row in data["clicks"]:
        x, y = row["point"]
        pen.ellipse(
            (x - 8, y - 8, x + 8, y + 8), fill=ink(row["hit"]), outline="white", width=2
        )
        if not row["hit"]:
            pen.line((x - 3, y - 3, x + 3, y + 3), fill="white", width=2)
            pen.line((x - 3, y + 3, x + 3, y - 3), fill="white", width=2)
    page.save(dest)


def summary(cases, total):
    def routes(counts):
        return f"{counts['routes']}/{counts['arrows']}" if counts["arrows"] else "-"

    lines = [
        "# External schematic review",
        "",
        "Dots mark clicks, lines end in squares at arrow tips and boxes mark expected labels.",
        "Teal means pass and red means miss. Scores use uncorrected results. A dash indicates no reference arrows.",
        "",
        "A click needs an unshared layer with mask IoU >= 0.50. An editable route needs both ordered",
        "endpoints within the greater of 5 pixels or 10% of the reference length. Text needs an exact",
        "string and box IoU >= 0.30. RGB MAE uses white paper and a 0-255 scale.",
        "",
        "| Case | Clicks | Routes | Candidates | Exact text | Live lines | RGB MAE | OCR |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for name, data in cases.items():
        title = f"[{name}]({name}/review.png) / [render]({name}/comparison.png)"
        c = data["counts"]
        lines.append(
            f"| {title} | {c['clicks']}/{c['targets']} | {routes(c)} | "
            f"{c['candidates']} | {c['exact']}/{c['labels']} | {c['live']} | "
            f"{data['rgb_mae']:.4f} | {data['ocr']} |"
        )
    lines.append(
        f"| Total | {total['clicks']}/{total['targets']} | {routes(total)} | "
        f"{total['candidates']} | {total['exact']}/{total['labels']} | {total['live']} | - | - |"
    )
    return "\n".join(lines) + "\n"


def run(out, names=CASES):
    from reconstruction import reconstruct
    from reconstruction.cli import comparison

    out.mkdir(parents=True, exist_ok=False)
    cases = {}
    total = Counter()
    for name in names:
        source, spec, truth = load_case(name)
        folder = out / name
        folder.mkdir()
        result = reconstruct(source, ocr=True, detail=False)
        data = score(spec, truth, result)
        data["rgb_mae"] = comparison(result, folder)["mean_absolute_RGB_error_on_white"]
        review(source, data, folder / "review.png")
        cases[name] = data
        total.update(data["counts"])
    payload = {"counts": total, "cases": cases}
    (out / "scores.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    report = summary(cases, total)
    (out / "scores.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o", "--out", type=Path, required=True, help="New output folder"
    )
    parser.add_argument("--case", choices=CASES, help="Run just one case")
    parser.add_argument(
        "--scripts",
        type=Path,
        default=HERE.parents[2] / "sci-vector" / "scripts",
        help="Sci Vector scripts directory, e.g. from a local release archive",
    )
    args = parser.parse_args()
    if not (args.scripts / "reconstruction" / "__init__.py").is_file():
        parser.error("Choose a Sci Vector scripts directory containing reconstruction.")
    sys.path.insert(0, str(args.scripts.resolve()))
    run(args.out, (args.case,) if args.case else CASES)
