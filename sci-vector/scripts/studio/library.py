"""One local library of journals. Browsers can only address generated opaque keys."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from harness.exports import svg_text
from harness.graph import Graph, Record
from harness.pack import transaction
from harness.sources import read_json, save_json
from pydantic import Field, JsonValue, ValidationError

from .author import blank, describe
from .edit import difference
from .history import index, read, start
from .state import EditError, Sheet

KEY = r"^[0-9a-f]{16}$"
Key = Annotated[str, Field(pattern=KEY)]
Paper = Literal["idea", "docx", "pdf", "md", "txt", "json"]
Source = Literal["pptx", "png", "jpg", "jpeg", "json", "cif", "mmcif"]
Layout = Literal["flow", "focus", "panels", "landscape"]
Payload = dict[str, JsonValue]


class Create(Record):
    kind: Literal["sample", "morpho", "blank"] = "sample"
    title: str = Field(default="Untitled", max_length=200)
    width: int = 1600
    height: int = 1050


def inside(root: Path, *parts: str) -> Path:
    """Refuse symlinks, traversal, alternate file streams and Windows junction escapes."""
    current = root.resolve()
    for name in parts:
        if (
            not name
            or name in {".", ".."}
            or any(c in name for c in ":/\\")
            or name.strip(". ") != name
        ):
            raise EditError("Invalid file name.")
        current = current / name
        if current.is_symlink() or not current.resolve().is_relative_to(root.resolve()):
            raise EditError("Invalid workspace link.")
    return current


def project(root: Path, key: str) -> Path:
    if not re.fullmatch(KEY, key):
        raise EditError("Invalid project key.")
    folder = inside(root, key)
    if not inside(folder, "project.json").is_file():
        raise FileNotFoundError(key)
    return folder


def library(root: Path) -> list[Payload]:
    rows = []
    for item in sorted(
        root.iterdir(), key=lambda p: p.stat().st_mtime_ns, reverse=True
    ):
        if not re.fullmatch(KEY, item.name) or not item.is_dir() or item.is_symlink():
            continue
        try:
            folder = project(root, item.name)
            doc = index(folder)
            details = read_json(inside(folder, "title.json"))
            rows.append(
                {"key": folder.name, "title": details["title"], "revision": doc.head}
            )
        except (FileNotFoundError, KeyError, ValidationError, EditError):
            continue
    return rows


def snapshot(folder: Path, *, transition: tuple[int, Sheet] | None = None) -> Payload:
    journal = index(folder)
    sheet = read(folder, journal, journal.head)
    g = sheet.graph
    reference = sheet.reference
    state: Payload = {
        "key": folder.name,
        "title": g.title,
        "name": read_json(inside(folder, "title.json"))["title"],
        "lineage": read_json(p)
        if (p := inside(folder, "lineage.json")).is_file()
        else None,
        "width": g.w,
        "height": g.h,
        "revision": journal.head,
        "undo": bool(journal.current.parent),
        "redo": bool(journal.redo),
        "native_slide": sheet.native.slide if sheet.native else None,
        "versions": [
            {"id": i, "parent": it.parent, "title": it.title}
            for i, it in enumerate(journal.items, 1)
        ],
        "changed": list(journal.current.changed),
        "dependent": list(journal.current.dependent),
        "warnings": list(sheet.warnings),
        "native": bool(sheet.native),
        "spotlight": sorted(sheet.drawing.lit) if sheet.drawing else None,
        "objects": describe(sheet),
        "reference": bool(reference),
        "image": (folder / "original.png").is_file(),
        "scene": (folder / "scene.json").is_file(),
        "study": inside(folder, "study.json").is_file(),
        "structure": read_json(metadata)
        if (metadata := inside(folder, "structure.json")).is_file()
        and inside(folder, "structure.cif").is_file()
        else None,
    }
    # Only patch the version just committed. A concurrent writer, a native
    # conversion or a different projection needs a complete drawing.
    if transition is not None:
        target, before = transition
        old, new = before.drawing, sheet.drawing
        if (
            journal.head == target
            and not (sheet.native or before.native)
            and not (old and new and (old.look, old.page) != (new.look, new.page))
        ):
            # difference includes visibility and spotlight changes, even
            # when the underlying geometry and stored colours are identical.
            keys = set(difference(before, sheet))
            state["delta"] = svg_text(sheet.visible(only=keys))
    return state


@contextmanager
def install(
    root: Path,
    sheet: Sheet,
    source: Path | None = None,
    *,
    name: str = "",
    destination: Path | None = None,
) -> Iterator[tuple[Path, Path]]:
    """Atomically expose the new project and its matching source references."""
    dest = inside(root, token_hex(8)) if destination is None else destination
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Choose a new output directory. Already exists: {dest}")
    with TemporaryDirectory(dir=root, prefix=".ingest-") as tmp:
        stage = Path(tmp) / "project"
        start(stage, sheet, source)
        save_json(
            stage / "title.json",
            {"title": name.strip() or sheet.graph.title or "Untitled figure"},
        )
        yield stage, dest
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(str(dest))
        stage.rename(dest)


def rename(folder: Path, name: str, expected: int) -> Payload:
    if not name.strip() or not name.isprintable() or len(name) > 200:
        raise EditError("Use a project name of 1 to 200 printable characters.")
    with transaction(folder):
        if index(folder).head != expected:
            raise EditError("Reload the current project before renaming it.")
        with TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp) / "title.json"
            save_json(path, {"title": name.strip()})
            path.replace(inside(folder, "title.json"))
    return snapshot(folder)


def create(root: Path, request: Create) -> Payload:
    if request.kind in {"sample", "morpho"}:
        if request.kind == "morpho":
            from .morpho import specimen
        else:
            from .plate import specimen
        sheet = Sheet(
            graph=Graph.model_validate(specimen()), locked=frozenset({"paper"})
        )
    else:
        if not (64 <= request.width <= 8192 and 64 <= request.height <= 8192):
            raise EditError("Canvas width and height must be between 64 and 8192.")
        sheet = blank(request.title, request.width, request.height)
    with install(root, sheet) as (_, dest):
        pass
    return snapshot(dest)


def review(folder: Path) -> Payload:
    current = index(folder).current.options
    if not current.reference:
        return {}
    return read_json(inside(folder, current.reference, "review.json"))
