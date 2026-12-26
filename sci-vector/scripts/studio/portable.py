"""Open one private Studio archive as a fresh, fully validated local project."""

from __future__ import annotations

import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_hex
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from fastapi import APIRouter, Body
from harness.graph import MAX_BYTES
from harness.scene import typeface
from harness.sources import read_json

from .history import fresh_folder, index, read
from .jobs import checkpoint
from .library import KEY, inside, snapshot
from .state import EditError

ROOT_FILES = (
    "title.json",
    "scene.json",
    "scene-source.json",
    "structure.cif",
    "structure.json",
    "original.png",
    "input.bin",
    "lineage.json",
    "study.json",
    "notes.json",
    "panels.json",
    "axial.json",
    "teaching.json",
    "deliveries.json",
)
REF_FILES = ("recipe.json", "review.json", "spec.json", "sources.json", "readers.json")
MEMBER = re.compile(
    r"(?:revisions/[0-9]{6}/(?:source\.pptx|graph\.json)|timelines/[0-9]{1,6}\.json|"
    r"[0-9a-f]{16}/(?:" + "|".join(map(re.escape, REF_FILES)) + r")|"
    r"exports/[0-9a-f]{16}/variations\.json|camera-[a-z][a-z0-9_-]{1,48}\.json)"
)


def _object(data: bytes) -> dict:
    item = json.loads(data)
    if not isinstance(item, dict):
        raise EditError("Invalid project metadata.")
    return item


def _unpack(archive: ZipFile, stage: Path):
    names = set()
    total = 0
    for info in archive.infolist():
        path = info.filename
        if (
            not path
            or len(path) > 220
            or path.casefold() in names
            or any(
                part in {"", ".", ".."} or part.strip(" .") != part
                for part in path.split("/")
            )
            or "\\" in path
            or ":" in path
            or (info.external_attr >> 16) & 0o170000 == 0o120000
            or info.flag_bits & 1
            or info.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
        ):
            raise EditError(
                "Use an unmodified private archive with unique regular files."
            )
        names.add(path.casefold())
        total += info.file_size
        if total > 1_500_000_000 or len(names) > 10000 or info.file_size > MAX_BYTES:
            raise EditError("This project is too large for the portable importer.")
    if "workspace.json" not in archive.namelist():
        raise EditError(
            "Choose a private project ZIP. A proof has no revision history."
        )
    meta = _object(archive.read("workspace.json"))
    key = meta.get("key", "")
    if (
        meta.get("format") != "sci-vector.workspace/1"
        or not isinstance(key, str)
        or not re.fullmatch(KEY, key)
    ):
        raise EditError("Unknown workspace format or project ID.")
    checks = None
    if "integrity.json" in archive.namelist():
        checks = _object(archive.read("integrity.json"))
    files = set()
    for path in archive.namelist():
        if "/" not in path:
            continue  # only the single project subtree can become a workspace
        prefix, _, name = path.partition("/")
        if prefix != key or (
            name not in (*ROOT_FILES, "project.json") and not MEMBER.fullmatch(name)
        ):
            raise EditError("The archive includes an unexpected project file.")
        checkpoint("Verifying portable project…")
        target = inside(stage, *name.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        data = archive.read(path)
        if checks is not None and checks.get(name) != sha256(data).hexdigest():
            raise EditError(f"Changed project file: {name}")
        if name.endswith(".json") and not isinstance(json.loads(data), (dict, list)):
            raise EditError(f"Invalid JSON record: {name}")
        target.write_bytes(data)
        files.add(name)
    if checks is not None and set(checks) != files:
        raise EditError("The archive is incomplete.")
    return meta, checks is not None


def _validate(stage: Path, meta: dict) -> list[str]:
    from .study import previous

    journal = index(stage)
    if (
        meta.get("revision") != journal.head
        or meta.get("project") != journal.project_id
        or meta.get("projection_sha256") != journal.current.graph_hash
        or any(n < 1 or n > len(journal.items) for n in journal.redo)
    ):
        raise EditError("The workspace and its history do not match.")
    title = read_json(stage / "title.json")
    if not isinstance(title, dict) or not isinstance(title.get("title"), str):
        raise EditError("Project title missing.")
    previous(stage)
    warnings = []
    fonts = set()
    for n, info in enumerate(journal.items, 1):
        checkpoint(f"Checking revision {n} of {len(journal.items)}…")
        sheet = read(stage, journal, n)
        for obj in sheet.graph.layers:
            fonts.update((m.family, m.bold) for m in obj.marks if m.text)
        if (
            info.options.reference
            and not (stage / info.options.reference / "review.json").exists()
        ):
            warnings.append(f"Review source missing for version {n}.")
    for family, bold in sorted(fonts):
        try:
            typeface(family, bold)
        except (OSError, ValueError):
            warnings.append(f"Install a local {family} font before exporting text.")
    if (stage / "structure.json").is_file() and not (stage / "structure.cif").is_file():
        warnings.append(
            "Structure coordinates are missing. Supply the matching local mmCIF."
        )
    if (stage / "scene.json").is_file():
        from spatial.model import Recipe

        Recipe.model_validate_json((stage / "scene.json").read_bytes())
    if (stage / "lineage.json").is_file():
        parent = read_json(stage / "lineage.json")
        if not isinstance(parent, dict) or not re.fullmatch(
            KEY, str(parent.get("parent", ""))
        ):
            raise EditError("Invalid link to the source project.")
        if not (stage.parent.parent / parent["parent"] / "project.json").is_file():
            warnings.append("The linked parent project travels separately.")
    return warnings


def restore_copy(root: Path, data: bytes) -> dict:
    destination = inside(root, token_hex(8))
    with fresh_folder(destination) as stage:
        with ZipFile(BytesIO(data)) as archive:
            meta, checked = _unpack(archive, stage)
        warnings = _validate(stage, meta)
        if not checked:
            warnings.append(
                "Legacy archive. Only revision graphs and native slides carry checksums."
            )
        snapshot(stage)
    return dict(project=snapshot(destination), warnings=warnings)


def register(router: APIRouter, root: Path) -> None:
    @router.post("/restore")
    def restore(content: bytes = Body(media_type="application/octet-stream")):
        return restore_copy(root, content)
