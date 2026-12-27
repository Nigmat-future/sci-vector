"""Batch journal proofs and undoable, explicitly targeted preflight repairs."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from harness.exports import svg_text
from harness.graph import Graph, save_scene
from harness.scene import Box, Layer, Scene, measure
from harness.sources import save_json
from publication import Profile, preflight

from .edit import Result
from .history import fresh_folder, replace_sheet
from .jobs import checkpoint
from .library import project, snapshot
from .plates import Fix, Matrix, Repair
from .plates_io import load, new_export, pack, require
from .state import EditError, Sheet


def matrix(root: Path, folder: Path, body: Matrix) -> dict:
    from figure_tools.journal_sheet import build

    require(folder, body.expected)
    if len({src.key for src in body.sources}) != len(body.sources):
        raise EditError("Select each figure once.")
    if (len(body.profiles) + len(body.widths)) * len(body.sources) > 36:
        raise EditError("Choose up to 36 proof pages per sheet.")
    dest = new_export(folder)
    with fresh_folder(dest) as stage:
        graphs, entries = [], []
        for i, source in enumerate(body.sources, 1):
            checkpoint(f"Reading figure {i} of {len(body.sources)}…")
            part = stage / f"figure-{i:02}-v{source.revision}"
            part.mkdir()
            sheet = load(project(root, source.key), source.revision)
            graph = part / "graph.json"
            save_scene(sheet.visible(), graph)
            graphs.append(graph)
            entries.append(
                {"figure": i, "revision": source.revision, "title": sheet.graph.title}
            )
        checkpoint("Composing the actual-size proof pages…")
        output = stage / "output"
        sheet = build(
            graphs, output, profiles=body.profiles, widths=body.widths, proof_pdf=True
        )
        save_json(output / "figures.json", entries)
        rows = [
            {
                **entries[i],
                "profile": check["report"]["profile"]["label"],
                "width_mm": check["report"]["dimensions"]["width_mm"],
                "status": check["report"]["status"],
                "page": check["page"],
                "findings": len(check["report"]["issues"]),
                "sha256": figure["sha256"],
            }
            for i, figure in enumerate(sheet["figures"])
            for check in figure["checks"]
        ]
        result = pack(stage, folder, dest.name)
        for source in body.sources:
            require(project(root, source.key), source.revision)
        require(folder, body.expected)
    return {**result, "rows": rows, "summary": sheet["summary"]}


def inspect(scene: Scene, profile: Profile) -> dict:
    report = preflight(scene, profile)
    colors = {
        color
        for pair in report["color_vision"].values()
        if pair["simulated_delta_e"] < profile.min_cvd_delta_e
        for color in (pair["first"], pair["second"])
    }
    matches: dict[str, list[str]] = defaultdict(list)
    if colors:
        for layer in scene.layers:
            present = {
                c.upper()
                for mark in layer.marks
                for c in (mark.fill, mark.stroke)
                if c and mark.opacity
            }
            for color in present & colors:
                matches[color].append(layer.id)
    result = dict(report)
    result["swatches"] = dict(matches)
    limit = profile.max_height_mm
    if limit and report["dimensions"]["height_mm"] > limit:
        result["fit_width_mm"] = int(limit * scene.w / scene.h * 100) / 100
    return result


def _revise(layer: Layer, fixes: list[Fix], profile: Profile, scale: float) -> None:
    codes = {f.code for f in fixes}
    colors = {}
    for fix in fixes:
        if fix.code != "cvd_pair":
            continue
        if not fix.original or not fix.replacement or fix.original.upper() in colors:
            raise EditError("Choose one replacement for each category colour.")
        colors[fix.original.upper()] = fix.replacement.upper()
    for m in layer.marks:
        if m.stroke and "line_too_thin" in codes:
            m.width = max(m.width, profile.min_line_pt / scale)
        if (
            m.text
            and "font_too_small" in codes
            and m.size * scale < profile.min_font_pt
        ):
            m.size = profile.min_font_pt / scale
            w = measure(m.text, m.size, m.family, m.bold)
            m.box = Box(m.box.cx - w / 2, m.box.cy - m.size * 0.54, w, m.size * 1.08)
        if m.fill and m.fill.upper() in colors:
            m.fill = colors[m.fill.upper()]
        if m.stroke and m.stroke.upper() in colors:
            m.stroke = colors[m.stroke.upper()]
    if "font_too_small" in codes:
        from harness.scene import union

        layer.frame = union([layer.frame, layer.bounds])


def _patched(sheet: Sheet, before: dict, body: Repair, profile: Profile) -> Result:
    if sheet.native:
        raise EditError(
            "Keep the original PowerPoint deck. Edit its slide in PowerPoint or open a separate graph copy."
        )
    grouped: dict[str, list[Fix]] = defaultdict(list)
    affected = {(issue["code"], issue["layer"]) for issue in before["issues"]}
    objects, protected = sheet.objects, sheet.locked | sheet.invisible
    for fix in body.fixes:
        if fix.layer not in objects or fix.layer in protected:
            raise EditError(f"Show and unlock {fix.layer} before adjusting it.")
        if fix.code == "cvd_pair":
            if sheet.in_focus(objects[fix.layer]) is not None:
                raise EditError(
                    "Turn off the structure spotlight before editing a source colour."
                )
            if fix.layer not in before["swatches"].get(
                (fix.original or "").upper(), []
            ):
                raise EditError(
                    "Check the source colour and layer before replacing a category."
                )
        elif (fix.code, fix.layer) not in affected:
            raise EditError("No matching finding. Run preflight again.")
        grouped[fix.layer].append(fix)
    scene = sheet.graph.scene()
    for layer in scene.layers:
        if layer.id in grouped:
            _revise(
                layer, grouped[layer.id], profile, before["dimensions"]["pt_per_unit"]
            )
    graph = Graph.model_validate(scene)
    changed = tuple(
        o.id for o in graph.layers if o.id in grouped and objects[o.id] != o
    )
    if not changed:
        raise EditError("No changes to apply.")
    return Result(sheet.model_copy(update={"graph": graph}), changed)


def repair(folder: Path, body: Repair) -> dict:
    sheet = load(folder, body.expected)
    profile = body.paper.profile(folder)
    before = inspect(sheet.visible(), profile)
    if not body.fixes:
        if body.apply:
            raise EditError("Select a finding to adjust first.")
        return {"before": before}
    change = _patched(sheet, before, body, profile)
    scene = change.sheet.visible()
    after = inspect(scene, profile)
    if body.apply:
        if len(after["errors"]) > len(before["errors"]):
            raise EditError(
                "Resolve the new representation errors before applying these changes."
            )
        replace_sheet(
            folder, change, title="Adjust publication artwork", expected=body.expected
        )
        return snapshot(folder)
    return {
        "before": before,
        "after": after,
        "svg": svg_text(scene),
        "changed": change.changed,
    }
