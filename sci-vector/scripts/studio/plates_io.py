"""Snapshot selection and staged, revision-specific downloads."""

from __future__ import annotations

from pathlib import Path
from secrets import token_hex
from zipfile import ZIP_DEFLATED, ZipFile

from .crystal import linked_width
from .history import index, read
from .jobs import checkpoint
from .library import inside
from .state import EditError, Sheet


def layout_width(folder: Path) -> float | None:
    """Use this project's saved layout, never the last workspace preference."""
    path = inside(folder, "panels.json")
    if not path.is_file():
        return linked_width(folder)
    from .plates_panels import saved_recipe

    recipe, inventory = saved_recipe(path)
    if inventory and inventory.digest != inventory.checksum(
        recipe, index(folder).items[0].graph_hash
    ):
        raise EditError(
            "The panel layout does not match this figure. Check panels.json."
        )
    return recipe.style.width_mm


def require(folder: Path, revision: int) -> None:
    if index(folder).head != revision:
        raise EditError(
            "The source changed. Reload the latest revision before continuing."
        )


def load(folder: Path, revision: int) -> Sheet:
    journal = index(folder)
    if journal.head != revision:
        raise EditError("A selected figure changed. Reload the figure list.")
    result = read(folder, journal, revision)
    if not result.objects.keys() - result.invisible:
        raise EditError("Select a non-empty figure with visible layers.")
    return result


def pack(stage: Path, owner: Path, key: str) -> dict:
    """Keep subfolders in the ZIP but expose only top-level filenames over HTTP."""
    checkpoint("Packing editable files and inspection records…")
    bundle = stage / "output"
    url = f"/api/projects/{owner.name}/download/{key}/"
    files = {}
    with ZipFile(
        stage / "Sci-Vector.zip", "x", compression=ZIP_DEFLATED, compresslevel=4
    ) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_file() and not path.is_symlink():
                archive.write(path, path.relative_to(bundle).as_posix())
                if path.parent == bundle:
                    files[path.name] = url + path.name
    return {"zip": url + "Sci-Vector.zip", "files": files}


def new_export(folder: Path) -> Path:
    return inside(folder, "exports", token_hex(8))
