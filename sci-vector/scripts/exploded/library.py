"""Find an exploded view by recipe name, recipe file, PDB ID or coordinate file."""

from __future__ import annotations

from pathlib import Path

from structures.cif import StructureError, read
from structures.deliver import locate

from . import automatic, plan
from .coat import coat

WRITTEN = {"coat": coat}


def names():
    return sorted([*WRITTEN, *plan.names()])


def find(source, *, assembly="1", offline=False):
    """The layers of one subject. Only a PDB ID that is not cached needs a network."""

    def fetch(key):
        return read(locate(key, offline=offline))

    if source in WRITTEN:
        return WRITTEN[source](fetch)
    if source in plan.names():
        return plan.stack(plan.read(plan.FOLDER / f"{source}.json"), fetch)
    if Path(source).suffix.lower() == ".json":
        return plan.stack(plan.read(source), fetch)
    try:
        model = fetch(source)
    except StructureError as exc:
        if "neither a file" in str(exc):
            raise StructureError(
                f"{source} is not a recipe, a file or a PDB ID. "
                f"Recipes: {', '.join(names())}."
            ) from exc
        raise
    return automatic.stack(model, assembly)
