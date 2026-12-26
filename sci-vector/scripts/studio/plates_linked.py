"""Companion plate derived from the atlas selection and the same reference frame."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from harness.scene import Box, Scene, measure
from scipy.spatial.transform import Rotation
from structures.cif import Model
from structures.common import TONES
from structures.library import project
from structures.looks import draw
from structures.plate import select
from structures.selection import Group, automatic
from structures.surface import SIDE

from .jobs import checkpoint
from .state import EditError


def _distance(model: Model) -> dict | None:
    """Use only observed, uniquely identifiable backbone atoms before projection."""
    for atom in ("CA", "P"):
        where = model.atom == atom
        if not where.any():
            continue
        residues = np.unique(model.seq[where])
        if len(residues) < 2:
            continue
        start, end = int(residues[0]), int(residues[-1])
        first = model.xyz[where & (model.seq == start)]
        last = model.xyz[where & (model.seq == end)]
        if len(first) == len(last) == 1:
            return {
                "atom": atom,
                "author_numbers": [start, end],
                "angstrom": float(np.linalg.norm(first[0] - last[0])),
                "basis": "Unprojected assembly coordinates",
            }
    return None


def _context(
    model: Model,
    mask: np.ndarray,
    label: str,
    tone: str,
    rotation: Rotation,
    split: bool,
):
    """A displacement is applied to a drawing copy only, never the measurement array."""
    part = mask.copy()
    note = ""
    rest_label = "Other polymer sites"
    rest_tone = "stone"
    if split and mask.all():
        numbers = np.unique(model.seq)
        boundary = int(numbers[len(numbers) // 2])
        part &= model.seq >= boundary
        rest_label, rest_tone = f"{label} · earlier sites", tone
        label += " · later sites"
        note = f"Illustrative split before author number {boundary}. No domain boundary is implied."
    sites = model.xyz.copy()
    groups = [Group("selected", label, tone, ("selected",), joined=True)]
    if not part.all():
        groups.append(
            Group("context", rest_label, rest_tone, ("context",), joined=True)
        )
        if split:
            horizontal = rotation.apply(sites)[:, 0]
            dx = horizontal[~part].max() - horizontal[part].min()
            shift = max(0, dx) + max(10, 0.12 * np.ptp(horizontal))
            sites[part] += rotation.inv().apply([shift, 0, 0])
    data = replace(model, xyz=sites, chain=np.where(part, "selected", "context"))
    return project(data, tuple(groups), rotation, fill=510), note


def compose(whole: Model, record: dict) -> tuple[Scene, dict]:
    selection = record["selection"]
    if not selection:
        raise EditError("Choose a polymer chain or author range for linked views.")
    selected, _ = select(whole, selection["selector"])
    view = Rotation.from_quat(record["panels"][0]["rotation_xyzw"])
    model = whole.take(whole.polymer)
    mask = (
        (model.asym == selection["label_asym_id"])
        & (model.copy + 1 == selection["copy"])
        & (model.chain == selection["chain"])
        & np.isin(model.seq, selection["observed_author_numbers"])
    )
    if int(mask.sum()) != len(selected.xyz):
        raise EditError("The coordinates no longer agree with this atlas selection.")
    name = selection["label"]
    tone = automatic(selected)[0].tone
    measurement = _distance(selected)
    all_sites, _ = _context(model, mask, name, tone, view, False)
    detail, _ = _context(
        selected, np.ones(len(selected.xyz), bool), name, tone, view, False
    )
    separated, split_note = _context(model, mask, name, tone, view, True)
    scene = Scene(1740, 820, f"Linked views · {name}")
    ink, accent = "162F42", TONES[tone]
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, scene.w, scene.h), "FCFBF8")
    head = scene.layer("linked-title", "extra", "Selection and reference")
    title = f"{record['entry_id']}    /    {name}"
    head.text(
        title,
        50,
        62,
        min(49, 1500 / max(0.01, measure(title, 1, "serif"))),
        ink,
        family="serif",
        align="left",
    )
    head.line([(50, 107), (1690, 107)], ink, 2)
    head.frame = head.bounds
    views = {}
    labels = [
        ("overview", "Assembly", all_sites),
        ("detail", "Isolated selection", detail),
        ("separated", "Exploded schematic", separated),
    ]
    for i, (key, caption, subject) in enumerate(labels):
        checkpoint(f"Drawing linked view {i + 1} of 3…")
        box = Box(46 + i * 560, 126, 526, 526)
        layers = draw(scene, subject, "cutout", box, prefix=key + "-", ground=False)
        visible = {
            item.id: item.label for item in layers if item.role == "node" and item.marks
        }
        if not visible:
            raise EditError(
                f"No visible parts in the {key} view. Choose another angle."
            )
        hidden = [
            part.label for part in subject.parts if key + "-" + part.key not in visible
        ]
        group = scene.layer(f"title-{key}", "extra", caption)
        group.text(caption, box.cx, 671, 28, ink, True)
        group.frame = group.bounds
        views[key] = {
            "visible_layers": visible,
            "check_occlusion": hidden,
            "rotation_xyzw": view.as_quat().tolist(),
            "projection_scale": float(subject.scale * box.w / SIDE),
            "exploded": key == "separated",
        }
    foot = scene.layer("linked-key", "extra", "Colour key and measurement limits")
    foot.rect(Box(50, 720, 22, 22), accent)
    foot.text(
        "Selected sites    /    Other polymer sites in grey    /    Independent scales and illustrative separation",
        88,
        731,
        23,
        ink,
        align="left",
    )
    if measurement:
        a, b = measurement["author_numbers"]
        text = f"Coordinate distance   {measurement['atom']} {a} to {b}   ·   {measurement['angstrom']:.2f} Å"
    else:
        text = "No unambiguous backbone endpoints for distance."
    foot.text(text, 50, 778, 22, ink, align="left")
    foot.frame = foot.bounds
    return scene, {
        "selector": selection["selector"],
        "tone": tone,
        "color": accent,
        "label": name,
        "views": views,
        "distance": measurement,
        "source_sha256": record["source_sha256"],
        "limits": "Independent scales. Illustrative spacing is never measured. "
        + split_note,
    }
