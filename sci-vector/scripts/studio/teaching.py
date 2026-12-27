"""Teaching candidates, kept separate from the gallery until independent review."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Response
from harness.exports import render_png, svg_text
from harness.graph import Graph
from harness.scene import Box, Scene
from harness.sources import save_json

from .content import Topic
from .library import install, snapshot
from .state import Sheet
from .teaching_art import DARK, PAPER, TEAL, muscle, nephron, oval, retina

STUDIES = {
    "muscle": (
        "Skeletal muscle fibre",
        "骨骼肌纤维",
        muscle,
        "NBK537139",
        "One fibre with exposed myofibrils. Banding is simplified.",
    ),
    "nephron": (
        "Nephron and collecting duct",
        "肾单位与集合管",
        nephron,
        "NBK554411",
        "The connecting segment is simplified. The collecting duct is shown for continuity. Vascular detail is omitted.",
    ),
    "retina": (
        "Retinal cell types",
        "视网膜细胞类型",
        retina,
        "NBK546692",
        "Selected cells only. Lateral circuits and additional retinal layers are omitted.",
    ),
}


def build(topic: Topic):
    name, zh, draw, source, limit = STUDIES[topic.subject]
    cn = topic.language == "zh"
    title = zh if cn else name
    scene = Scene(1440, 960, title)
    page = scene.layer("paper", "ground", "Paper", plane=-2)
    page.rect(Box(0, 0, 1440, 960), PAPER)
    work = scene.layer("heading", "node", "Heading")
    work.text(title, 78, 73, 43, DARK, True, "serif", "left")
    work.text(
        "教学示意图" if cn else "TEACHING STUDY",
        1360,
        75,
        17,
        TEAL,
        True,
        "sans",
        "right",
    )
    work.line([(78, 117), (1362, 117)], DARK, 2)
    work.line([(78, 878), (1362, 878)], DARK, 1.2)
    work.text(
        "仅作示意，比例及数量不代表实测值。待独立内容复核。"
        if cn
        else "Schematic, not to scale. Counts are illustrative. Independent content review pending.",
        78,
        915,
        18,
        DARK,
        False,
        "sans",
        "left",
    )
    work.text(source, 1360, 915, 17, TEAL, True, "sans", "right")
    names = []
    for i, (key, en, label, x, y, dest) in enumerate(draw(scene), 1):
        item = scene.layer("label-" + key, "node", en + " · " + label)
        item.line([(x, y), (969, y), (1004, dest), (1032, dest)], DARK, 1.8)
        oval(item, x, y, 5.5, 5.5, DARK, PAPER, 1.6)
        item.text(f"{i:02d}", 1049, dest, 17, TEAL, True, "sans", "left")
        if topic.language == "blank":
            item.line([(1094, dest + 11), (1358, dest + 11)], TEAL, 1.2)
        else:
            item.text(label if cn else en, 1094, dest, 24, DARK, False, "sans", "left")
        names.append(dict(id=key, en=en, zh=label))
    for layer in scene.layers:
        layer.frame = layer.bounds
    meta = dict(
        recipe=topic.model_dump(),
        objects=names,
        layers={o.id: o.label for o in scene.layers},
        source="https://www.ncbi.nlm.nih.gov/books/" + source + "/",
        attribution="Original vector drawings. Reference for terminology only.",
        limitation=limit,
        independent_review="pending",
    )
    return scene, meta


def register(router: APIRouter, root: Path) -> None:
    from . import moire

    moire.register(router)

    @router.get("/teaching/{subject}/{language}.png")
    def preview(
        subject: Literal["retina", "nephron", "muscle"],
        language: Literal["en", "zh", "blank"],
    ):
        scene, _ = build(Topic(subject=subject, language=language))
        return Response(render_png(svg_text(scene), 720), media_type="image/png")

    @router.post("/teaching")
    def create(body: Topic):
        scene, meta = build(body)
        sheet = Sheet(
            graph=Graph.model_validate(scene),
            locked={"paper"},
            warnings=(
                "Schematic only. Independent review pending. " + meta["limitation"],
                meta["source"],
            ),
        )
        with install(root, sheet) as (stage, dest):
            save_json(stage / "teaching.json", meta)
        return snapshot(dest)
