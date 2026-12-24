"""Build and inspect alternate readings of one locally indexed brief."""

from __future__ import annotations

from pathlib import Path
from secrets import token_hex
from shutil import copyfile
from tempfile import TemporaryDirectory

from harness.exports import svg_text
from harness.graph import load_graph, save_scene
from harness.sources import extract, read_json, save_json
from harness.spec import FigureSpec
from narratives import audit, outline, variations

from .history import fresh_folder
from .library import Key, Layout, Paper, Payload, inside, install, snapshot
from .state import EditError, Sheet


def draft(root: Path, kind: Paper, data: bytes, theme: str = "estuary") -> Payload:
    key = token_hex(8)
    target = inside(root, "drafts", key)
    with TemporaryDirectory(dir=root, prefix=".draft-") as tmp:
        if kind == "json":
            spec = FigureSpec.model_validate_json(data)
            source = None
        elif kind == "idea":
            if len(data) > 20000:
                raise EditError("Shorten the brief or import a paper.")
            source = extract(None, data.decode("utf-8-sig"))
            spec = outline(source)
        else:
            path = Path(tmp) / ("paper." + kind)
            path.write_bytes(data)
            source = extract(path, None)
            spec = outline(source)
        review = audit(spec, source)
        if any(
            o["role"] == "point" and any(i["severity"] == "high" for i in o["issues"])
            for o in review["objects"].values()
        ):
            raise EditError("The cited values need review before diagram export.")
        layouts = variations(spec, theme=theme)
        with fresh_folder(target) as stage:
            save_json(stage / "review.json", review)
            save_json(stage / "spec.json", spec.model_dump(mode="json"))
            if source:
                save_json(stage / "sources.json", source)
            for name, scene in layouts.items():
                save_scene(scene, stage / (name + ".json"))
                (stage / (name + ".svg")).write_text(svg_text(scene), encoding="utf8")
        return {
            "key": key,
            "layouts": list(layouts),
            "summary": review["summary"],
            "title": spec.title,
        }


def choose(root: Path, key: Key, layout: Layout) -> Payload:
    source = inside(root, "drafts", key)
    graph = load_graph(inside(source, layout + ".json"))
    review = read_json(inside(source, "review.json"))
    issues = frozenset(
        x
        for x, v in review["objects"].items()
        if any(item.get("severity") != "info" for item in v.get("issues", []))
        and x in {o.id for o in graph.layers}
    )
    sheet = Sheet(graph=graph, reference=key, review=issues)
    with install(root, sheet) as (stage, dest):
        (stage / key).mkdir()
        for name in ("review.json", "sources.json", "spec.json"):
            file = inside(source, name)
            if file.is_file():
                copyfile(file, stage / key / name)
    return snapshot(dest)
