"""Find an exploded view by recipe name, recipe file, PDB ID or coordinate file."""

from __future__ import annotations

from pathlib import Path

from structures.cif import Model, StructureError, read
from structures.deliver import locate

from . import automatic, plan
from .coat import coat

WRITTEN = {"coat": coat}


def names():
    return sorted([*WRITTEN, *plan.names()])


def _labels(stack, names):
    """Change only printed headings. Don't rename coordinate sources or chain IDs."""
    if names is None:
        return stack
    if not isinstance(names, (tuple, list)) or len(names) != len(stack.tiers):
        raise StructureError("Supply one name per layer, in order from top to bottom.")
    for i, (tier, label) in enumerate(zip(stack.tiers, names)):
        if (
            not isinstance(label, str)
            or len(label) > 100
            or (label and not label.isprintable())
        ):
            raise StructureError("Use plain layer names up to 100 characters.")
        if not label.strip():
            continue
        tier.label = label.strip()
        for note in stack.notes:
            if note.at == tier.key:
                note.head = tier.label
        if stack.checks.get("layers"):
            stack.checks["layers"][i]["name"] = tier.label
    return stack


def from_model(model: Model, *, assembly="1", names=None):
    """Use the local model even when its ID also exists in the public archive."""
    return _labels(automatic.stack(model, assembly), names)


def describe(stack):
    layers = []
    for i, tier in enumerate(stack.tiers):
        info = {"name": tier.label, "detail": tier.detail, "groups": len(tier.forms)}
        if stack.checks.get("layers"):
            info["chains"] = stack.checks["layers"][i]["chains"]
            info["members"] = [form.label for form in tier.forms]
        layers.append(info)
    return layers


def analyze(model: Model, *, assembly="1"):
    """Check separability without spawning painting workers or saving any files."""
    try:
        stack = from_model(model, assembly=assembly)
    except StructureError as exc:
        return {
            "available": False,
            "reason": str(exc).partition(" Write a recipe")[0],
            "layers": [],
        }
    return {"available": True, "reason": "", "layers": describe(stack)}


def find(source, *, assembly="1", offline=False, layer_names=None):
    """The layers of one subject. Only a PDB ID that is not cached needs a network."""

    def fetch(key):
        return read(locate(key, offline=offline))

    if source in WRITTEN:
        return _labels(WRITTEN[source](fetch), layer_names)
    if source in plan.names():
        return _labels(
            plan.stack(plan.read(plan.FOLDER / f"{source}.json"), fetch), layer_names
        )
    if Path(source).suffix.lower() == ".json":
        return _labels(plan.stack(plan.read(source), fetch), layer_names)
    try:
        model = fetch(source)
    except StructureError as exc:
        if "neither a file" in str(exc):
            raise StructureError(
                f"{source} is not a recipe, a file or a PDB ID. "
                f"Recipes: {', '.join(names())}."
            ) from exc
        raise
    return from_model(model, assembly=assembly, names=layer_names)
