"""Report what survives projection and propose reversible section-plane edits."""

from __future__ import annotations

import numpy as np
from scipy.ndimage import distance_transform_edt

from .depth import EMPTY, surfaces
from .geometry import View, frame, rim_heads, world_objects
from .model import Recipe

DRAFT_SIZE = 540
MIN_PIXELS = 24


def _middle(body):
    # A tube or an imported mesh can have an origin far from its geometry.
    return (body.vertices.min(axis=0) + body.vertices.max(axis=0)) / 2


def inspect_view(recipe, view, primary, coverage, links):
    """Scale the final sampling area to draft pixels. Ignore hidden subtrees."""
    draft = View.camera(recipe, DRAFT_SIZE)
    ratio = (view.step / draft.step) ** 2
    issues = []
    for key, body in primary.items():
        area = coverage[key] * ratio if links[key] else 0
        if area >= MIN_PIXELS:
            continue
        x, y, _ = view.project(_middle(body))
        issues.append(
            {
                "id": key,
                "label": body.item.label,
                "reason": "tiny" if area else "hidden",
                "draft_pixels": round(float(area), 2),
                "position": [
                    float((x + 0.5) / view.w * recipe.w),
                    float((y + 0.5) / view.h * recipe.h),
                ],
            }
        )
    names = ", ".join(f"{i['label']} ({i['id']})" for i in issues)
    return {
        "minimum_draft_pixels": MIN_PIXELS,
        "issues": issues,
        "message": f"Hidden or too small in this view: {names}." if issues else "",
    }


def _landing(recipe, body, fixed):
    """Find a nearby open patch on a front-facing section in the current view."""
    view = View.camera(recipe, DRAFT_SIZE)
    depth = np.full((view.h, view.w), EMPTY)
    section = np.zeros(depth.shape, dtype=bool)
    for s in surfaces(view, fixed, recipe.cuts, depth_only=True):
        if s.body.item.opacity < 1:
            continue
        win = s.z > depth[s.region]
        section[s.region][win] = s.section[win]
        depth[s.region][win] = s.z[win]

    center = _middle(body)
    x, y, z = view.project(center)
    xx, yy, zz = view.project(body.vertices)
    radius = max(np.ptp(xx), np.ptp(yy)) / 2
    lift = np.ptp(zz) * 0.25
    right, up, eye = view.basis
    u, v = view.grid((0, 0, view.w, view.h))
    offset = u[..., None] * right + v[..., None] * up + view.origin
    row, col = np.ogrid[: view.h, : view.w]
    candidates = []
    for i, cut in enumerate(recipe.cuts):
        normal = frame(cut)[2]
        slope = normal @ eye
        if slope < 0.02:
            continue
        plane = (cut.offset - offset @ normal) / slope
        allowed = depth <= plane + 1e-6 * view.step
        for other in recipe.cuts:
            if other is not cut:
                n = frame(other)[2]
                allowed &= offset @ n + plane * (n @ eye) >= other.offset
        # Prefer exposed caps. In a hollow shell the useful opening may be
        # entirely empty, so also consider points just inside the cut rim.
        cap = section & (abs(depth - plane) < 1e-6 * view.step)
        clearance = distance_transform_edt(np.pad(allowed, 1))[1:-1, 1:-1]
        distance = (col - x) ** 2 + (row - y) ** 2 + ((plane - z) / view.step) ** 2
        for priority, area in enumerate((cap, allowed & np.isfinite(depth), allowed)):
            viable = area & (clearance > radius + 1)
            if viable.any():
                j, k = np.unravel_index(
                    np.argmin(np.where(viable, distance, np.inf)), depth.shape
                )
                point = offset[j, k] + plane[j, k] * eye + lift * normal
                candidates.append((priority, distance[j, k], i, point - center))
                break
    if not candidates:
        raise ValueError(
            "No clear patch on a facing cut plane. Turn the view or adjust the section."
        )
    _, _, i, delta = min(candidates)
    return i + 1, delta


def move_to_surface(recipe, key):
    """Propose a new recipe, leaving all stored project and draft data alone."""
    from .render import draw

    if not recipe.cuts:
        raise ValueError("Add a section plane before moving a part to its surface.")
    bodies = {b.item.id: b for b, _ in world_objects(recipe)}
    if key not in bodies:
        raise ValueError("Select a visible, enabled object in this scene.")
    moving = {key}
    fixed = []
    for obj in recipe.items:
        if obj.parent in moving:
            moving.add(obj.id)
        if obj.id in bodies and obj.id not in moving:
            body = bodies[obj.id]
            fixed.append(body)
            fixed.extend(rim_heads(body, recipe.cuts))
    body = bodies[key]
    plane, delta = _landing(recipe, body, fixed)
    if body.item.parent:
        parent = bodies[body.item.parent]
        delta = delta @ parent.rotation / parent.item.scale
    data = recipe.model_dump(mode="json")
    target = next(o for o in data["items"] if o["id"] == key)
    target["center"] = (target["center"] + delta).tolist()
    # A cut object would share the host's cap depth and could be clipped away.
    # Let the user review this exemption, as well as the move, before saving.
    target["cut"] = False
    proposed = Recipe.model_validate(data)
    scene, record = draw(proposed, draft=True)
    if any(item["id"] == key for item in record["visibility"]["issues"]):
        raise ValueError(
            f"{body.item.label} ({key}) is still too small or obscured on the cut. "
            "Adjust the camera, size or section manually."
        )
    return scene, {
        "recipe": proposed.model_dump(mode="json"),
        "plane": plane,
        "exempted": body.item.cut,
        "children": len(moving) - 1,
        "visibility": record["visibility"],
    }
