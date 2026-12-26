"""Project one assembly into an aligned, editable comparison matrix."""

from __future__ import annotations

import hashlib
import math
from dataclasses import replace
from pathlib import Path

from harness.scene import Box, Scene, measure
from scipy.spatial.transform import Rotation
from structures.cif import StructureError, read
from structures.deliver import locate, provenance, resolve
from structures.library import camera, project
from structures.looks import LOOKS, draw, page_of
from structures.selection import automatic, fold_groups
from structures.surface import SIDE

MARGIN, LEFT, TOP, SIZE, GAP = 42, 166, 166, 474, 12
INK, DIM, RULE, RED = "182A39", "465868", "BFCAD1", "BA4325"


def _check(looks, angles, axis, page):
    if (
        not 2 <= len(looks) <= 4
        or len(set(looks)) != len(looks)
        or set(looks) - LOOKS.keys()
    ):
        raise StructureError("Choose two to four distinct looks.")
    if not 1 <= len(angles) <= 4 or not all(
        math.isfinite(a) and abs(a) <= 360 for a in angles
    ):
        raise StructureError("Give one to four finite angles from -360 to 360.")
    if any(round(a, 2) != a for a in angles):
        raise StructureError("Use at most two decimal places for each angle.")
    if len({round(a * 100) % 36000 for a in angles}) != len(angles):
        raise StructureError("Choose distinct orientations within a turn.")
    if axis not in ("x", "y", "z"):
        raise StructureError("Choose axis x, y or z.")
    if len(looks) * len(angles) > 12:
        raise StructureError("Split the atlas into at most 12 panels per page.")
    if page and "poster" not in looks:
        raise StructureError("--page requires the poster look.")


def _label(layer, text, x, y, width, size, *, align="center", serif=False, color=INK):
    family = "serif" if serif else "sans"
    size = min(size, width / max(0.01, measure(text, 1, family)))
    if size < 16:
        raise StructureError(
            "Annotation too long for this atlas. Use a shorter entry label."
        )
    layer.text(text, x, y, size, color, align=align, family=family)


def _layout(title, entry, assembly, doi, looks, angles, axis):
    width = LEFT + len(looks) * (SIZE + GAP) - GAP + MARGIN
    bottom = TOP + len(angles) * (SIZE + GAP) - GAP
    scene = Scene(width, bottom + 94, f"{title} ({entry})")
    scene.layer("paper", "extra", "Paper").rect(Box(0, 0, width, scene.h), "FFFFFF")
    right = width - MARGIN
    head = scene.layer("heading", "extra", "Structure and coordinate source")
    _label(head, title, MARGIN, 57, right - MARGIN - 300, 60, align="left", serif=True)
    _label(head, entry, right, 63, 274, 33, align="right", color=RED)
    head.line([(MARGIN, 103), (right, 103)], INK, 2)
    columns = scene.layer("columns", "extra", "Drawing styles")
    columns.text(f"{axis.upper()} axis", MARGIN + 48, 135, 23, DIM)
    for i, look in enumerate(looks):
        x = LEFT + i * (SIZE + GAP) + SIZE / 2
        columns.text(look.capitalize(), x, 135, 28, INK, bold=True)
    for j, angle in enumerate(angles):
        row = scene.layer(f"angle-{j + 1}", "extra", f"Rotation about {axis.upper()}")
        x, y = MARGIN + 48, TOP + j * (SIZE + GAP) + SIZE / 2
        row.oval(x, y - 22, 28, 28, None, RULE, 2)
        a = math.radians(angle)
        tip = x + 28 * math.sin(a), y - 22 - 28 * math.cos(a)
        row.line([(x, y - 22), tip], RED, 3)
        row.oval(*tip, 5, 5, RED)
        _label(row, f"{angle:g}°", x, y + 37, 106, 30)
    foot = scene.layer("credit", "extra", "Assembly and publication")
    foot.line([(MARGIN, bottom + 22), (right, bottom + 22)], RULE, 1.5)
    label = f"Assembly {assembly}" if assembly else "File coordinates"
    _label(
        foot,
        f"{label}    /    Shared scale    /    Schematic",
        MARGIN,
        bottom + 55,
        width * 0.43,
        22,
        align="left",
        color=DIM,
    )
    if doi:
        _label(
            foot,
            f"doi.org/{doi}",
            right,
            bottom + 55,
            width * 0.46,
            22,
            align="right",
            color=DIM,
        )
    return scene


def choose_assembly(model, assembly):
    """Use the selected biological assembly as the local camera's input."""
    if assembly is None:
        return model
    if assembly not in model.assemblies:
        raise StructureError("Choose an assembly listed in the local mmCIF.")
    return replace(model, assemblies={"1": model.assemblies[assembly]})


def build(
    source,
    *,
    looks,
    angles,
    axis="y",
    page=None,
    focus=None,
    selector=None,
    assembly=None,
):
    """Keep drawing scale, selected groups and orientation invariant across each row."""
    _check(looks, angles, axis, page)
    source = str(source)
    local = Path(source).is_file()
    if local:
        path = Path(source)
        model, recipe = read(path), None
    else:
        model, recipe = resolve(source, offline=True)
        path = locate(recipe.pdb if recipe else source, offline=True)
    requested = assembly
    if assembly is not None and recipe is not None:
        raise StructureError(
            "Open the local mmCIF or cached PDB ID to select another assembly."
        )
    model = choose_assembly(model, assembly)
    trace = "ribbon" in looks
    whole, base = camera(model, recipe, trace=trace)
    selection = None
    if selector is not None:
        from structures.plate import select

        if not selector.startswith(("chain:", "range:")):
            raise StructureError("Select a polymer with chain:A or range:A:5-30.")
        whole, selection = select(whole, selector)
        if len(selection["observed_author_numbers"]) < 3:
            raise StructureError("Select at least three observed polymer positions.")
    if recipe and selection is None:
        groups = recipe.groups
    else:
        groups = automatic(whole)
        if trace:
            groups = fold_groups(whole, groups, include_ligands=False)
    if not groups:
        raise StructureError("This atlas needs a drawable polymer.")
    if len(groups) > 120:
        raise StructureError("Choose a smaller assembly for the atlas.")
    views = [Rotation.from_euler(axis, a, degrees=True) * base for a in angles]
    subjects = []
    for view in views:
        row = {}
        for ribbon in dict.fromkeys(look == "ribbon" for look in looks):
            sub = project(
                whole,
                groups,
                view,
                trace=ribbon,
                fill=min(590, recipe.fill) if recipe else 560,
                detail=recipe.detail if recipe else 1,
                folds=recipe.folds if recipe else True,
            )
            if recipe:
                sub.gap, sub.least = recipe.gap, recipe.least
            sub.page = page or (recipe.page if recipe else "red")
            row[ribbon] = sub
        subjects.append(row)
    shared = min(sub.scale for row in subjects for sub in row.values())
    assembly = (
        (recipe.assembly if recipe else requested or "1") if model.assemblies else None
    )
    entry = model.id if local else f"PDB {model.id}"
    title = recipe.label if recipe else "Molecular structure"
    note = recipe.note if recipe else "Polymer chains only. Nonpolymer sites omitted."
    if selection:
        title = selection["label"]
        note = "Isolated polymer from the assembly. Residue numbers are author numbers. Nonpolymer sites omitted."
    scene = _layout(title, entry, assembly, model.doi, looks, angles, axis)
    panels = []
    for j, (view, row, angle) in enumerate(zip(views, subjects, angles, strict=True)):
        for i, look in enumerate(looks):
            subject = row[look == "ribbon"]
            key = f"r{j + 1}-{look}"
            cell = Box(LEFT + i * (SIZE + GAP), TOP + j * (SIZE + GAP), SIZE, SIZE)
            sheet = scene.layer(key + "-paper", "extra", f"{look} at {angle:g}°", cell)
            sheet.rect(cell, page_of(look, subject))
            extent = (SIZE - 12) * shared / subject.scale
            box = Box(cell.cx - extent / 2, cell.cy - extent / 2, extent, extent)
            layers = draw(
                scene, subject, look, box, prefix=key + "-", ground=False, focus=focus
            )
            visible = [v for v in layers if v.role == "node" and v.marks]
            if not visible:
                raise StructureError(
                    f"No visible parts in {key}. Change the look or angle."
                )
            if any(m.box.outside(cell, 1) for v in layers for m in v.marks):
                raise StructureError(
                    f"Artwork spills outside {key}. Change its angle or look."
                )
            panels.append(
                {
                    "id": key,
                    "look": look,
                    "angle": angle,
                    "box": list(cell.coords()),
                    "projection_scale": float(subject.scale * extent / SIDE),
                    "rotation_xyzw": view.as_quat().tolist(),
                    "visible_layers": {v.id: v.label for v in visible},
                }
            )
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    replay = [
        "atlas",
        path.name if local else source,
        "--looks",
        *looks,
        "--angles",
        *map(str, angles),
        "--axis",
        axis,
    ]
    if page:
        replay.extend(["--page", page])
    if selection:
        replay.extend(["--select", selector])
    if requested is not None:
        replay.extend(["--assembly", requested])
    if focus is not None:
        replay.extend(["--focus", *focus])
    record = {
        "format": "sci-vector.atlas/1",
        "pdb": None if local else model.id,
        "entry_id": model.id,
        "title": title,
        "deposited_title": model.title,
        "doi": model.doi,
        "assembly": assembly,
        "source": path.name
        if local
        else provenance(model, recipe, looks[0], scene)["source"],
        "source_sha256": digest,
        "replay_args": replay,
        "looks": list(looks),
        "angles": list(angles),
        "axis": axis,
        "focus": focus,
        "panels": panels,
        "note": note,
        "selection": selection,
        "representations": {
            look: provenance(model, recipe, look, scene)["surface"] for look in looks
        },
    }
    return scene, record
