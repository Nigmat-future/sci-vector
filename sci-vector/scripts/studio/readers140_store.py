"""Revision-bound review files. One journal switch publishes the drawing and votes."""

from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
from shutil import copyfile
from typing import Literal

from harness.graph import Identifier, Record
from harness.motifs import Style
from harness.sources import fingerprint, read_json, save_json
from harness.spec import FigureSpec
from pydantic import Field

from .edit import Result, difference
from .history import fresh_folder, index, read, replace_sheet
from .library import Layout, Payload, inside, snapshot
from .state import EditError, Sheet

Status = Literal[
    "confirmed", "changed", "flagged", "deferred", "uncertain", "reversed", "pending"
]


def checksum(data: object) -> str:
    content = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return sha256(content.encode("utf8")).hexdigest()


class Vote(Record):
    status: Status
    signature: str
    note: str = Field(default="", max_length=300)
    context: str = Field(default="", max_length=180)


class Removed(Record):
    stable: Identifier
    label: str
    reason: str


class Ledger(Record):
    format: Literal["sci-vector.readers/1"] = "sci-vector.readers/1"
    source: str = ""
    drawing: str = ""
    layout: Layout = "flow"
    theme: str = Field(default="estuary", max_length=40)
    style: Style | None = None
    workflow: bool = False
    stable: tuple[Identifier, ...] = ()
    removed: tuple[Removed, ...] = ()
    votes: dict[Identifier, Vote] = Field(default_factory=dict, max_length=3000)


class Bound(Record):
    expected: int = Field(ge=1)
    digest: str = Field(pattern="^[0-9a-f]{64}$")


class Decision(Bound):
    ids: tuple[Identifier, ...] = Field(min_length=1, max_length=800)
    action: Literal["confirm", "flag", "defer", "reverse", "uncertain", "delete"]
    note: str = Field(default="", max_length=300)
    context: str = Field(default="", max_length=180)
    attested: bool = Field(default=False, strict=True)


class Reflow(Bound):
    layout: Layout
    preview: bool = Field(default=False, strict=True)


@dataclass(frozen=True, slots=True)
class File:
    folder: Path
    reference: Path
    revision: int
    sheet: Sheet
    review: dict
    spec: FigureSpec | None
    source: dict | None
    ledger: Ledger
    digest: str
    stale: bool
    original: int

    def guard(self, request: Bound) -> None:
        if self.stale or self.digest != request.digest:
            raise EditError(
                "Source changed. Import it as a new project and review it again."
            )
        if request.expected != self.revision:
            raise EditError("The figure changed. Reload it before checking the source.")


def open_file(folder: Path) -> File:
    journal = index(folder)
    head = journal.head
    sheet = read(folder, journal, head)
    if sheet.native or not sheet.reference:
        raise EditError("Import a schematic or choose a manuscript drawing first.")
    ref = inside(folder, sheet.reference)
    report = read_json(inside(ref, "review.json"))
    if not isinstance(report, dict) or not isinstance(
        report.get("objects"), (dict, list)
    ):
        raise EditError(
            "The source review is missing or unreadable. Reopen the original file."
        )
    record = inside(ref, "readers.json")
    ledger = (
        Ledger.model_validate_json(record.read_bytes()) if record.exists() else Ledger()
    )
    spec = source = None
    if "initial_partition_sha256" in report:
        path = inside(folder, "input.bin")
        original = inside(folder, "original.png")
        if not path.is_file() or not original.is_file():
            raise EditError("The original image is missing from this copy.")
        origin = fingerprint(path)
        digest = checksum([origin, fingerprint(original)])
        stale = report.get("source_sha256") != origin
    else:
        spec = FigureSpec.model_validate_json(inside(ref, "spec.json").read_bytes())
        path = inside(ref, "sources.json")
        source = read_json(path) if path.is_file() else None
        if source is not None and (
            not isinstance(source, dict)
            or not isinstance(source.get("entries"), dict)
            or any(
                not isinstance(entry, dict)
                or not isinstance(entry.get("text"), str)
                or not isinstance(entry.get("location"), str)
                for entry in source["entries"].values()
            )
        ):
            raise EditError(
                "The source index is unreadable. Import the original manuscript again."
            )
        digest = checksum(source)
        stale = False
        if not ledger.stable and spec.relations:
            ids = tuple(f"edge-{i + 1}" for i in range(len(spec.relations)))
            ledger = ledger.model_copy(update={"stable": ids})
        if len(set(ledger.stable)) != len(spec.relations) or len(ledger.stable) != len(
            spec.relations
        ):
            raise EditError("The saved decisions no longer match this plan.")
    stale = stale or bool(ledger.source and ledger.source != digest)
    first = head
    while parent := journal.items[first - 1].parent:
        first = parent
    return File(
        folder, ref, head, sheet, report, spec, source, ledger, digest, stale, first
    )


def publish(
    file: File,
    ledger: Ledger,
    title: str,
    *,
    sheet: Sheet | None = None,
    spec: FigureSpec | None = None,
    report: dict | None = None,
    changed: tuple[str, ...] = (),
) -> Payload:
    """Keep previous sources readable, even after undo followed by a new branch."""
    key = token_hex(8)
    snapshot_sheet = (sheet or file.sheet).model_copy(update={"reference": key})
    state = ledger.model_copy(update={"source": file.digest})
    with fresh_folder(inside(file.folder, key)) as stage:
        (stage / "readers.json").write_text(state.model_dump_json(), encoding="utf8")
        save_json(stage / "review.json", file.review if report is None else report)
        if file.spec:
            save_json(stage / "spec.json", (spec or file.spec).model_dump(mode="json"))
            if file.source is not None:
                save_json(stage / "sources.json", file.source)
        else:
            copyfile(inside(file.reference, "recipe.json"), stage / "recipe.json")
    delta = changed or difference(file.sheet, snapshot_sheet)
    replace_sheet(
        file.folder, Result(snapshot_sheet, delta), title=title, expected=file.revision
    )
    return snapshot(file.folder)


def status(file: File, key: str, signature: str) -> tuple[str, Vote | None]:
    vote = file.ledger.votes.get(key)
    if file.stale or (vote and vote.signature != signature):
        return "changed", vote
    return (vote.status if vote else "pending"), vote
