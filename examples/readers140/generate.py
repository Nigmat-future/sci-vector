"""Create independent, reproducible synthetic fixtures, without running the engine."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
PAINTS = ("#2C697D", "#B65239", "#88669F")


def save(name, image, truth, targets, labels, outlines=()):
    def store(im, suffix):
        path = HERE / f"{name}{suffix}.png"
        im.save(path)
        return sha256(path.read_bytes()).hexdigest()

    data = dict(
        png_sha256=store(image, ""),
        mask_sha256=store(truth, "-targets"),
        targets=targets,
        labels=labels,
        outlines=list(outlines),
    )
    (HERE / f"{name}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


def labels_fixture(number, names, gap):
    image = Image.new("RGB", (860, 300), "white")
    truth = Image.new("L", image.size)
    draw, mask = ImageDraw.Draw(image), ImageDraw.Draw(truth)
    font = ImageFont.truetype("arial.ttf", 28)
    targets, labels, outlines = [], [], []
    for index, (x, name) in enumerate(zip((130, 430, 730), names), 1):
        box = (x - 83, 55, x + 83, 160)
        draw.rounded_rectangle(box, 12, PAINTS[index - 1])
        mask.rounded_rectangle(box, 12, index)
        targets.append(dict(name=name, point=[x, 112]))
        top = 160 + gap
        draw.text((x, top), name, anchor="mt", fill="#111A2B", font=font)
        labels.append(
            dict(text=name, box=draw.textbbox((x, top), name, anchor="mt", font=font))
        )
        # A deliberately loose outline as a file-exchange check. No text patches.
        outline = [[x - 87, 51], [x + 87, 51], [x + 87, 164], [x - 87, 164]]
        outlines.append(dict(name=name, outline=outline))
    for x in (227, 527):
        arrow = [
            (x, 105),
            (x + 72, 105),
            (x + 72, 96),
            (x + 94, 109),
            (x + 72, 122),
            (x + 72, 113),
            (x, 113),
        ]
        draw.polygon(arrow, "#19283C")
        mask.polygon(arrow, len(targets) + 1)
        targets.append(
            dict(name="Arrow", point=[x + 50, 109], arrow=[x, 109, x + 94, 109])
        )
    save(f"nodes-{number}", image, truth, targets, labels, outlines)


def density_fixture(step, radius):
    image = Image.new("RGB", (840, 650), "white")
    draw = ImageDraw.Draw(image)
    for i, x in enumerate(range(12, 832, step)):
        for j, y in enumerate(range(12, 643, step)):
            draw.ellipse(
                (x - radius, y - radius, x + radius, y + radius), PAINTS[(i + j) % 3]
            )
    save(f"dense-{step}", image, Image.new("L", image.size), [], [])


if __name__ == "__main__":
    labels_fixture(1, ("Input", "Filter", "Output"), 15)
    labels_fixture(2, ("Source", "Mixer", "Sensor"), 47)
    labels_fixture(3, ("Emitter", "Lens", "Screen"), 58)
    labels_fixture(4, ("Reservoir", "Pump", "Valve"), 66)
    for pitch, radius in ((12, 4), (18, 6), (23, 8)):
        density_fixture(pitch, radius)
