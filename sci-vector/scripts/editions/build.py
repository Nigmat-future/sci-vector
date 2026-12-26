"""Each variant starts from the original. No interpolation of sampled pixels."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from typing import get_args

from harness.delivery import new_output
from harness.exports import write_set
from harness.graph import save_scene
from spatial.examples import EXAMPLES
from spatial.model import Finish, Recipe

from .gallery import compile_deck, contact_sheet, gallery

# The first colour is the paper. Order of first occurrence controls role assignment.
PALETTES = {
    "marine": "EAF3EF 17667B EB8B42 3BA7A3 AE5164 587AC4 F2BA60 604F70 7AA791",
    "ember": "FFF1DC 953831 F6B044 DD6848 884B66 2C7780 E7956B 655080 9BB378",
    "fern": "F4F4DD 2A664D F0A83A 809B41 5D8192 E57049 98CA92 373451 D2A289",
    "dusk": "171D38 5AB9D4 FFBC6A 8966A6 E77570 84CABB DB97C5 DBDEEF 617BC4",
    "mono": "F4F4F4 343434 BDBDBD 808080 A1A1A1 545454 CECECE 696969 999999",
}


def recipe_for(source):
    if isinstance(source, Recipe):
        return source
    path = Path(source)
    if str(source) in EXAMPLES and not path.exists():
        return EXAMPLES[str(source)]()
    if path.is_dir():
        path /= "scene.json"
    if path.stat().st_size > 1048576:
        raise ValueError("Use a spatial recipe up to 1 MiB.")
    return Recipe.model_validate_json(path.read_bytes())


def variant(base, finish, palette, keep=()):
    if finish not in get_args(Finish):
        raise ValueError(
            f"Unknown finish {finish}. Choose from {', '.join(get_args(Finish))}."
        )
    if palette != "original" and palette not in PALETTES:
        raise ValueError(
            f"Unknown palette {palette}. Choose original or {', '.join(PALETTES)}."
        )
    unknown = set(keep) - {item.id for item in base.items}
    if unknown:
        raise ValueError("Unknown protected object: " + ", ".join(sorted(unknown)))
    values = base.model_dump(mode="json")
    values["finish"] = finish
    mapping = {}
    if palette != "original":
        paper, *colors = PALETTES[palette].split()
        if base.paper is not None:
            values["paper"] = paper
    for item in values["items"]:
        if item["id"] in keep:
            item["finish"] = item["finish"] or base.finish
            continue
        item["finish"] = None
        if palette != "original":
            for k in ("color", "section"):
                if item[k]:
                    original = item[k].upper()
                    item[k] = mapping.setdefault(
                        original, colors[len(mapping) % len(colors)]
                    )
    return Recipe.model_validate(values), mapping


def audit(base: Recipe, chosen: Recipe, mapping: dict) -> dict:
    """Audit semantic base and section colours, before view-dependent shading."""
    from collections import defaultdict

    roles = defaultdict(lambda: defaultdict(set))
    for old, new in zip(base.items, chosen.items, strict=True):
        for attr in ("color", "section"):
            original = getattr(old, attr)
            if original:
                target = getattr(new, attr)
                roles[target.upper()][original.upper()].add(old.id)
    collisions = {
        color: sorted(set().union(*owners.values()))
        for color, owners in roles.items()
        if len(owners) > 1
    }
    return {
        "mapped": len(mapping),
        "cycled": len(mapping) > 8,
        "merged": collisions,
        "affected": sorted(set().union(*collisions.values())),
    }


def build(
    source, out, finishes, palettes, *, keep=(), draft=False, workers=1, checkpoint=None
):
    from spatial.render import Projection, paint_view

    if not 1 <= len(finishes) * len(palettes) <= 24:
        raise ValueError("Choose 1 to 24 combinations.")
    if len(set(finishes)) != len(finishes) or len(set(palettes)) != len(palettes):
        raise ValueError("Choose distinct finishes and palettes.")
    if not 1 <= workers <= 4:
        raise ValueError("Choose 1 to 4 workers.")
    base = recipe_for(source)
    jobs = [
        (finish, palette, *variant(base, finish, palette, keep))
        for palette in palettes
        for finish in finishes
    ]
    with new_output(Path(out)) as stage:
        if checkpoint:
            checkpoint("Projecting the scene and shadows…")
        projection = Projection(base, draft=draft, reuse=len(jobs) > 1)

        def render(job):
            finish, palette, recipe, mapping = job
            if checkpoint:
                checkpoint(f"Drawing {palette} / {finish}…")
            folder = stage / (palette + "-" + finish)
            folder.mkdir()
            scene, record = paint_view(projection, recipe)
            record.update(
                draft=draft,
                palette=palette,
                color_map=mapping,
                protected=sorted(set(keep)),
            )
            if checkpoint:
                checkpoint(f"Writing {palette} / {finish}…")
            save_scene(scene, folder / "graph.json")
            write_set(scene, folder)
            (folder / "scene.json").write_text(
                recipe.model_dump_json(), encoding="utf8"
            )
            (folder / "source.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf8"
            )
            return {
                "path": folder.name,
                "label": palette.title() + " / " + finish.title(),
                "finish": finish,
                "palette": palette,
                "layers": len(scene.layers),
                "colour_review": audit(base, recipe, mapping),
                "issues": [item["id"] for item in record["visibility"]["issues"]],
            }

        if workers == 1:
            rows = list(map(render, jobs))
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                # Each worker needs its own Context pointing to the request's Job.
                futures = [pool.submit(copy_context().run, render, job) for job in jobs]
                rows = [future.result() for future in futures]
        projection = None  # Release depth buffers before loading native slides.
        if checkpoint:
            checkpoint("Assembling the comparison deck and PDF…")
        (stage / "original.json").write_text(base.model_dump_json(), encoding="utf8")
        report = {
            "format": "sci-vector.editions/1",
            "title": base.title,
            "draft": draft,
            "protected": sorted(set(keep)),
            "variants": rows,
        }
        (stage / "editions.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )
        compile_deck(stage, rows, base.title)
        contact_sheet(
            stage,
            rows,
            base.title,
            columns=min(4, len(finishes)) if len(finishes) > 1 else min(4, len(rows)),
        )
        gallery(stage, rows, base.title, draft=draft)
        if checkpoint:
            checkpoint()
    return report
