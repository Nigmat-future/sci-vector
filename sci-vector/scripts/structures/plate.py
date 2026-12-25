"""Compare orthogonal views and redraw a selected part from deposited coordinates."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
from harness.scene import Box, Scene, measure, mix
from scipy.spatial.transform import Rotation

from .cif import Model, StructureError
from .deliver import locate, provenance
from .library import Recipe, camera, choose, project, projected
from .looks import draw, page_of, tones_of
from .selection import Group, automatic, fold_groups, group_mask
from .surface import SIDE

WIDTH, MARGIN, GAP = 1600, 56, 36
SYNTAX = "Use chain:I, range:A:23-34 or ligand:A:HEM, optionally followed by @copy."


def select(whole: Model, selector: str):
    """Pick exactly one polymer strand, interval or nonpolymer site in the assembly."""
    match = re.fullmatch(
        r"(chain|range|ligand):([^:@\s]+)(?::([^@]+))?(?:@([1-9]\d{0,8}))?", selector
    )
    if not match:
        raise StructureError(SYNTAX)
    kind, chain, where, copy = match.groups()
    mask = whole.chain == chain
    if copy:
        mask &= whole.copy == int(copy) - 1
    label = f"Chain {chain}"
    if kind == "ligand":
        site = re.fullmatch(r"([A-Za-z0-9]+)(?::(-?\d{1,9}))?", where or "")
        if not site:
            raise StructureError(SYNTAX)
        comp, number = site.groups()
        mask &= ~whole.polymer & (whole.comp == comp)
        if number:
            mask &= whole.seq == int(number)
    else:
        mask &= whole.polymer
        if kind == "range":
            span = re.fullmatch(r"(-?\d{1,9})-(-?\d{1,9})", where or "")
            if not span or int(span[1]) > int(span[2]):
                raise StructureError(
                    "Give an inclusive author residue range. " + SYNTAX
                )
            start, end = map(int, span.groups())
            mask &= (whole.seq >= start) & (whole.seq <= end)
            label += f", {start}–{end}"
        elif where is not None:
            raise StructureError(SYNTAX)
    if not mask.any():
        raise StructureError(
            f"No retained coordinates match {selector!r} in this assembly."
        )
    selected = whole.take(mask)
    copies = np.unique(selected.copy) + 1
    if len(copies) > 1:
        raise StructureError(
            f"Several assembly copies match {selector!r}. Append @ followed by one of "
            + ", ".join(map(str, copies[:12]))
            + "."
        )
    positions = np.unique(selected.seq)
    if kind == "ligand":
        if len(positions) > 1:
            raise StructureError(
                f"Several sites match. Use ligand:{chain}:{comp}:NUMBER with an author "
                "residue number from " + ", ".join(map(str, positions[:12])) + "."
            )
        label = f"{comp} {positions[0]}, chain {chain}"
    if len(np.unique(selected.asym)) != 1:
        raise StructureError(
            "Ambiguous author selection across multiple label_asym_id values."
        )
    if copy:
        label += f", copy {copy}"
    info = {
        "selector": selector,
        "label": label,
        "chain": chain,
        "label_asym_id": str(selected.asym[0]),
        "copy": int(copies[0]),
        "sites": len(selected.xyz),
        "observed_author_numbers": positions.tolist(),
    }
    return selected, info


def _detail(whole, selector, view, trace, recipe):
    model, info = select(whole, selector)
    polymer = bool(model.polymer[0])
    groups = recipe.groups if recipe else automatic(whole)
    if trace and not recipe:
        groups = fold_groups(whole, groups)
    matches = [g for g in groups if group_mask(model, g).all()]
    # A segment within one overview group carries its tone and fold colours forward.
    # A selection crossing groups must not acquire a single group's identity.
    owner = matches[0] if len(matches) == 1 else None
    sticks = (
        not polymer
        or len(info["observed_author_numbers"]) < 3
        or bool(owner and owner.sticks)
    )
    if trace and sticks and len(model.xyz) > 500:
        raise StructureError("Too many atoms for sticks. Choose a surface look.")
    group = Group(
        "selection",
        info["label"],
        owner.tone if owner else "steel",
        ligand=() if polymer else (model.comp[0],),
        sticks=sticks,
        joined=True,
        accent=owner.accent if owner else True,
        fold=owner.fold if owner else (),
    )
    # Leave room for an envelope around short selections and for the end caps of sticks.
    subject = project(model, (group,), view, fill=560 if trace else 480, trace=trace)
    info["overview_group"] = owner.key if owner else None
    info["representation"] = (
        "sticks" if trace and sticks else "as drawn in the chosen look"
    )
    return subject, info


def _text(layer, text, width, x, y, size, color, *, family="sans", **kwargs):
    """Keep every label inside its column, including in the wider PPTX text box."""
    size = min(size, (width - 18) / max(measure(text, 1, family), 0.01))
    if size < 17:
        raise StructureError(
            "An annotation is too long for its panel. Shorten the source label."
        )
    layer.text(text, x, y, size, color, family=family, **kwargs)


def _page(scene, title, entry, assembly, doi, page, side):
    ink = "F8FAFC" if page in {"0B1220", "0D0B10", "1F3BFF"} else "19283B"
    quiet, rule = mix(ink, page, 0.18), mix(ink, page, 0.65)
    scene.layer("paper", "extra", "Paper").rect(Box(0, 0, scene.w, scene.h), page)
    left, right = MARGIN, scene.w - MARGIN
    head = scene.layer("heading", "extra", "Structure and source")
    _text(head, title, 1130, left, 69, 64, ink, family="serif", align="left")
    _text(head, entry, 330, right, 73, 38, quiet, align="right")
    head.line([(left, 124), (right, 124)], rule, 1.6)
    foot = scene.layer("credit", "extra", "Assembly and citation")
    y = side + 220
    foot.line([(left, y), (right, y)], rule, 1.6)
    credit = f"Assembly {assembly}" if assembly else "File coordinates"
    foot.text(
        f"{credit}   /   {scene.look.capitalize()}",
        left,
        y + 40,
        25,
        quiet,
        align="left",
    )
    if doi:
        _text(foot, f"doi.org/{doi}", 970, right, y + 40, 24, quiet, align="right")
    return ink


def build(
    model: Model,
    recipe: Recipe | None,
    look: str,
    *,
    source: str | None,
    turn_degrees=None,
    focus=None,
    page=None,
    detail=None,
    chains=None,
) -> tuple[Scene, dict]:
    """Build the plate without changing the input model, and record a portable replay."""
    automatic_look = look == "auto"
    look = choose(model, recipe, look)
    page = page or (recipe.page if recipe else "red")
    path = locate(recipe.pdb if recipe else source, offline=True) if source else None
    local = path is None or (recipe is None and Path(source).is_file())
    title = recipe.label if recipe else "Molecular structure"
    if not title or measure(title, 34, "serif") > 1100:
        title = "Molecular structure"
    if recipe and recipe.preferred == "ribbon" and look != "ribbon":
        recipe = None
    trace = look == "ribbon"
    whole, reference = camera(model, recipe, trace=trace)
    if turn_degrees:
        if not np.isfinite(turn_degrees).all():
            raise StructureError("Give finite angles for --turn.")
        reference = Rotation.from_euler("xyz", turn_degrees, degrees=True) * reference
    views = [reference, Rotation.from_euler("y", 90, degrees=True) * reference]
    ligand = selection = None
    if detail and detail.startswith("ligand:"):
        from .pocket import annotate, draw_pocket, locate_site

        ligand, selection = select(whole, detail)
        if chains is not None and str(ligand.chain[0]) not in chains:
            raise StructureError("Select a ligand in one of the displayed chains.")
        title = f"{ligand.comp[0]} {ligand.seq[0]} and nearby residues"
        if recipe is None:
            # Include the requested site in both overviews using the normal
            # Studio projection and palette, even for an otherwise hidden ion.
            from .editor import recipe_for

            recipe, _ = recipe_for(
                model,
                look=look,
                chains=chains,
                ligands=[str(ligand.comp[0])],
                angle="fixed",
            )
    subjects = [projected(whole, recipe, v, trace=trace) for v in views]
    shared = min(s.scale for s in subjects)
    captions = [("reference", "Reference view"), ("side", "Rotated 90° about Y")]
    if detail is not None:
        part = None
        if ligand is None:
            part, selection = _detail(whole, detail, reference, trace, recipe)
        views.append(reference)
        subjects.append(part)
        captions.append(("detail", selection["label"]))
    for subject in subjects:
        if subject is not None:
            subject.page = page
    side = (WIDTH - 2 * MARGIN + GAP) // len(views) - GAP
    assembly = (recipe.assembly if recipe else "1") if model.assemblies else None
    extra = 160 if ligand is not None else 0
    scene = Scene(WIDTH, side + 300 + extra, f"{title} ({model.id})")
    scene.look = look
    entry = model.id if local else f"PDB {model.id}"
    paper = page_of(look, subjects[0])
    ink = _page(scene, title, entry, assembly, model.doi, paper, side + extra)
    records = {}
    for i, (view, sub, (key, label)) in enumerate(
        zip(views, subjects, captions, strict=True)
    ):
        center = MARGIN + i * (side + GAP) + side / 2
        extent = side if key == "detail" else side * shared / sub.scale
        box = Box(center - extent / 2, 132 + (side - extent) / 2, extent, extent)
        if sub is None:
            layers, projection_scale = draw_pocket(
                scene,
                whole,
                ligand,
                selection,
                reference,
                recipe.groups,
                tones_of(look, subjects[0]),
                paper,
                ink,
                box,
                chains,
            )
        else:
            layers = draw(
                scene,
                sub,
                look,
                box,
                prefix=key + "-",
                ground=False,
                focus=None if key == "detail" else focus,
            )
            projection_scale = float(sub.scale * extent / SIDE)
            if ligand is not None:
                locate_site(scene, key, box, sub, whole, ligand, recipe.groups, ink, paper)
        visible = [item.label for item in layers if item.role == "node" and item.marks]
        if not visible:
            if automatic_look and trace:
                return build(
                    model,
                    recipe,
                    "cutout",
                    source=source,
                    turn_degrees=turn_degrees,
                    focus=focus,
                    page=page,
                    detail=detail,
                    chains=chains,
                )
            raise StructureError(
                f"No visible parts in the {key} view. Try another look."
            )
        caption = scene.layer(f"caption-{key}", "extra", f"{key.capitalize()} caption")
        _text(caption, label, side, center, side + 155, 32, ink, family="serif")
        if key == "detail" and ligand is None:
            caption.text("Isolated, independent scale", center, side + 192, 21, ink)
        records[key] = {
            "rotation_xyzw": view.as_quat().tolist(),
            "visible_layers": visible,
            "caption": label,
            "box": list(box.coords()),
            "projection_scale": projection_scale,
        }
    if ligand is not None:
        annotate(scene, records, selection["pocket"], side, MARGIN, GAP, paper, ink)
    record = provenance(model, recipe, look, scene)
    if local:
        record["source"] = path.name if path else None
        record["pdb"] = None
        record["entry_id"] = model.id
    if path:
        with path.open("rb") as stream:
            record["source_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    replay = [
        "structures",
        path.name if local and path else source,
        "--offline",
        "--plate",
        "--look",
        look,
    ]
    if detail is not None:
        replay += ["--detail", detail]
    if turn_degrees:
        replay += ["--turn", *map(str, turn_degrees)]
        record["turn"] = list(turn_degrees)
    if look == "poster":
        replay += ["--page", page]
    if focus is not None:
        replay += ["--focus", *focus]
        record["focus"] = focus or [
            p.label for p in subjects[0].parts if p.key in subjects[0].accent
        ]
    record.update(
        assembly=assembly,
        views=records,
        selection=selection,
        replay_args=replay if path else [],
        composition="Reference and side share a projection scale. The isolated view, when "
        "present, is redrawn independently from the assembly. Spotlight only affects the "
        "overviews. Selections can include sites hidden or omitted in the overviews.",
    )
    if ligand is not None:
        record["warnings"] = selection["pocket"]["warnings"].copy()
        record["composition"] = (
            "Reference and side share a projection scale. The close-up uses the reference rotation "
            "and its own calibrated scale bar. Distances are from 3D coordinates. "
            "Sticks are schematic. Dashed guides indicate measured pairs only."
        )
    return scene, record
