"""Exchange only explicit annotations and object fingerprints, never source passages."""

from __future__ import annotations

import re
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

from fastapi import APIRouter
from harness.graph import Identifier, Record
from harness.pack import transaction
from pydantic import Field, TypeAdapter, field_validator

from .history import index, read
from .library import Key, inside, project
from .packages import _local
from .state import EditError

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_SECRET = re.compile(
    r"(?i)(?:\b(?:[a-z_]*(?:token|password|secret|key)|authorization)\s*[:=]|"
    r"\b(?:sk-|github_pat_|gh[pousr]_|AKIA)[\w-]{8,}|bearer\s+\S+|"
    r"\b(?:https?|file)://|[-]{3,}BEGIN [\w ]*PRIVATE)"
)


class Comment(Record):
    target: Identifier
    author: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,23}$")
    text: str = Field(min_length=1, max_length=800)

    @field_validator("text", "author", "target")
    @classmethod
    def safe(cls, value: str):
        if (
            not value.strip()
            or _local(value)
            or _SECRET.search(value)
            or any(not c.isprintable() and c != "\n" for c in value)
        ):
            raise ValueError("Remove credentials, URLs and local paths before sharing.")
        return value.strip()


class Write(Comment):
    expected: int = Field(ge=1)


class Note(Comment):
    revision: int = Field(ge=1)
    digest: Digest


class Change(Record):
    target: Identifier
    before: Digest | None
    after: Digest | None
    fields: tuple[
        Annotated[
            str,
            Field(
                pattern=r"^(geometry|colour|labels|visibility|lock|order|added|removed)$"
            ),
        ],
        ...,
    ]


class Packet(Record):
    format: str = Field(
        default="sci-vector.comments/1", pattern=r"^sci-vector\.comments/1$"
    )
    project: str = Field(pattern="^[a-f0-9]{32}$")
    base: int = Field(ge=1)
    digest: Digest
    revision: int = Field(ge=1)
    changes: tuple[Change, ...] = Field(max_length=40000)
    notes: tuple[Note, ...] = Field(max_length=2000)


class Compare(Record):
    expected: int
    packet: Packet


def _notes(folder: Path) -> list[Note]:
    path = inside(folder, "notes.json")
    return (
        TypeAdapter(list[Note]).validate_json(path.read_bytes())
        if path.is_file()
        else []
    )


def fingerprint(sheet, key: str):
    obj = sheet.objects.get(key)
    if not obj:
        return None
    parts = obj.model_dump_json() + str((key in sheet.locked, key in sheet.invisible))
    return sha256(parts.encode()).hexdigest()


def _changes(a, b):
    before, after = a.objects, b.objects
    shared = before.keys() & after.keys()
    order_a = [k for k in before if k in shared]
    order_b = [k for k in after if k in shared]
    reordered = {k for k, t in zip(order_a, order_b, strict=True) if k != t}
    for key in dict.fromkeys([*before, *after]):
        left, right = before.get(key), after.get(key)
        fields = []
        if _SECRET.search(key):
            raise EditError("A layer ID looks private. Do not exchange this revision.")
        if left is None or right is None:
            fields.append("added" if right else "removed")
        else:
            if (key in a.invisible) != (key in b.invisible):
                fields.append("visibility")
            if (key in a.locked) != (key in b.locked):
                fields.append("lock")
            if key in reordered:
                fields.append("order")
            if a.shown(left) != b.shown(right):
                if left.label != right.label or [m.text for m in left.marks] != [
                    m.text for m in right.marks
                ]:
                    fields.append("labels")
                if [(m.fill, m.stroke, m.opacity) for m in a.shown(left).marks] != [
                    (m.fill, m.stroke, m.opacity) for m in b.shown(right).marks
                ]:
                    fields.append("colour")
                if (
                    left.frame != right.frame
                    or [(m.box, m.ops, m.width, m.size) for m in left.marks]
                    != [(m.box, m.ops, m.width, m.size) for m in right.marks]
                    or not fields
                ):
                    fields.append("geometry")
        if fields:
            yield Change(
                target=key,
                before=fingerprint(a, key),
                after=fingerprint(b, key),
                fields=fields,
            )


def packet(folder: Path, base: int, expected: int) -> Packet:
    history = index(folder)
    if history.head != expected:
        raise EditError("The project changed. Reload before comparing.")
    a, b = read(folder, history, base), read(folder, history, expected)
    return Packet(
        project=history.project_id,
        base=base,
        digest=history.items[base - 1].graph_hash,
        revision=expected,
        changes=tuple(_changes(a, b)),
        notes=tuple(
            n
            for n in _notes(folder)
            if n.revision == expected and n.digest == history.current.graph_hash
        ),
    )


def register(router: APIRouter, root: Path) -> None:
    @router.post("/projects/{key}/notes")
    def write(key: Key, body: Write):
        folder = project(root, key)
        with transaction(folder):
            history = index(folder)
            if (
                body.expected != history.head
                or body.target not in read(folder, history, history.head).objects
            ):
                raise EditError("Select an object on the current version.")
            notes = _notes(folder)
            if len(notes) >= 2000:
                raise EditError("Archive these notes before adding more.")
            notes.append(
                Note(
                    **body.model_dump(exclude={"expected"}),
                    revision=history.head,
                    digest=history.current.graph_hash,
                )
            )
            with TemporaryDirectory(dir=folder) as tmp:
                path = Path(tmp) / "comments"
                path.write_bytes(TypeAdapter(list[Note]).dump_json(notes))
                path.replace(inside(folder, "notes.json"))
        return notes[-1]

    @router.get("/projects/{key}/changes")
    def inspect(key: Key, base: int, expected: int):
        return packet(project(root, key), base, expected)

    @router.post("/projects/{key}/compare-notes")
    def compare(key: Key, body: Compare):
        other = body.packet
        local = packet(project(root, key), other.base, body.expected)
        if local.project != other.project or local.digest != other.digest:
            raise EditError("Use notes from a copy with the same base revision.")
        ours = {c.target: c for c in local.changes}
        return dict(
            notes=other.notes,
            changes=other.changes,
            conflicts=sorted(
                {
                    c.target
                    for c in other.changes
                    if c.target in ours and ours[c.target] != c
                }
            ),
        )
