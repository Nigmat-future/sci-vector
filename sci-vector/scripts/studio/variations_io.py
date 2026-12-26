"""Atomic publication and source metadata for local, replayable Studio views."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex
from typing import get_args
from zipfile import ZIP_DEFLATED, ZipFile

from editions.build import PALETTES
from harness.exports import render_png, svg_text
from harness.graph import Record
from harness.scene import Scene
from harness.sources import read_json, save_json
from pydantic import Field, model_validator
from spatial.model import Finish, Recipe

from .history import fresh_folder, index, read
from .jobs import checkpoint
from .library import inside
from .state import EditError, Sheet


class Revision(Record):
    expected: int = Field(ge=1)


class Spatial(Revision):
    recipe: Recipe

    @model_validator(mode="after")
    def limit(self):
        if len(self.recipe.model_dump_json().encode("utf8")) > 1_048_576:
            raise EditError("Choose a spatial scene.json up to 1 MiB.")
        return self


def checked(folder: Path, expected: int) -> None:
    if index(folder).head != expected:
        raise EditError("The project changed. Reload it before trying again.")


def scope(sheet: Sheet) -> dict:
    hidden = sheet.invisible
    return {
        "visible": [o.id for o in sheet.graph.layers if o.id not in hidden],
        "hidden": sorted(hidden),
        "original": False,
    }


def records(folder: Path) -> list[dict]:
    exports = inside(folder, "exports")
    if not exports.is_dir():
        return []
    result = []
    for entry in exports.iterdir():
        if len(entry.name) != 16 or not all(
            c in "0123456789abcdef" for c in entry.name
        ):
            continue
        path = inside(exports, entry.name, "variations.json")
        if path.is_file():
            result.append(
                {
                    **read_json(path),
                    "key": entry.name,
                    "available": inside(
                        exports, entry.name, "Sci-Vector.zip"
                    ).is_file(),
                }
            )
    return sorted(result, key=lambda item: item["created"], reverse=True)


def catalog(folder: Path) -> dict:
    journal = index(folder)
    sheet = read(folder, journal, journal.head)
    path = inside(folder, "scene-source.json")
    original = None
    if path.is_file():
        source = read_json(path)
        if isinstance(source, dict) and isinstance(source.get("edition"), dict):
            original = source["edition"].get("original")
    return {
        "revision": journal.head,
        "finishes": list(get_args(Finish)),
        "palettes": ["original", *PALETTES],
        "scope": scope(sheet),
        "original": original,
        "exports": records(folder),
    }


def preview(scene: Scene, size: int = 520) -> str:
    from base64 import b64encode

    width = max(1, round(size * scene.w / max(scene.w, scene.h)))
    png = render_png(svg_text(scene), width)
    return "data:image/png;base64," + b64encode(png).decode("ascii")


def publish(
    folder: Path,
    revision: int,
    kind: str,
    render: Callable[[Path], dict],
) -> dict:
    """A cancellation or stale revision discards the entire unpublished tree."""
    checked(folder, revision)
    token = token_hex(8)
    destination = inside(folder, "exports", token)
    with fresh_folder(destination) as stage:
        bundle = stage / "output"
        result = render(bundle)
        paths = sorted(
            p for p in bundle.rglob("*") if p.is_file() and not p.is_symlink()
        )
        items = [p.name for p in paths if p.parent == bundle]
        details = {
            "format": "sci-vector.studio-export/1",
            "kind": kind,
            "revision": revision,
            "created": datetime.now(UTC).isoformat(),
            "files": items,
            "file_count": len(paths),
        }
        save_json(stage / "variations.json", details)
        checkpoint("Packaging the offline files…")
        with ZipFile(
            stage / "Sci-Vector.zip", "x", compression=ZIP_DEFLATED, compresslevel=4
        ) as archive:
            for path in paths:
                checkpoint()
                archive.write(path, path.relative_to(bundle).as_posix())
        checked(folder, revision)
    url = f"/api/projects/{folder.name}/download/{token}/"
    return {
        "files": {name: url + name for name in items},
        "zip": url + "Sci-Vector.zip",
        "revision": revision,
        "report": result,
    }
