"""A journal of immutable revisions with explicit branching and a single writer."""

from __future__ import annotations

import shutil
from collections import OrderedDict
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal
from uuid import uuid4

from harness.graph import MAX_BYTES, Content, Graph, Identifier, Record, save_graph
from harness.pack import transaction
from harness.sources import fingerprint
from pydantic import Field

from .edit import Result, apply
from .state import EditError, Options, Sheet, Step


class Revision(Record):
    parent: int = Field(ge=0)
    title: Content
    graph_hash: str = Field(pattern="^[0-9a-f]{64}$")
    native_hash: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    options: Options
    changed: tuple[Identifier, ...] = ()
    dependent: tuple[Identifier, ...] = ()
    steps: tuple[Step, ...] = ()


class Journal(Record):
    format: Literal["sci-vector.journal/1"] = "sci-vector.journal/1"
    project_id: str = Field(pattern="^[0-9a-f]{32}$")
    head: int = Field(ge=1, le=999999)
    items: tuple[Revision, ...] = Field(min_length=1, max_length=999999)
    redo: tuple[int, ...] = ()

    @property
    def current(self) -> Revision:
        return self.items[self.head - 1]


def index(folder: Path) -> Journal:
    data = Journal.model_validate_json((folder / "project.json").read_bytes())
    if data.head > len(data.items) or any(
        item.parent >= i for i, item in enumerate(data.items, 1)
    ):
        raise EditError("Invalid revision history.")
    return data


def directory(folder: Path, number: int) -> Path:
    path = folder / "revisions" / f"{number:06d}"
    if (
        path.resolve() != folder.resolve() / "revisions" / path.name
        or path.parent.is_symlink()
        or path.is_symlink()
    ):
        raise EditError("Unexpected project link.")
    return path


def _validate(path: Path, checksum: str) -> None:
    if path.is_symlink() or not path.is_file() or fingerprint(path) != checksum:
        raise EditError(f"Revision file modified outside the editor: {path.name}.")


_graphs: OrderedDict[str, Graph] = OrderedDict()
_cache_lock = Lock()


def _remember(digest: str, graph: Graph) -> Graph:
    """Share unchanged, immutable geometry across the two most recent revisions."""
    with _cache_lock:
        _graphs[digest] = graph
        _graphs.move_to_end(digest)
        if len(_graphs) > 2:
            _graphs.popitem(last=False)
    return graph


def _read(path: Path, digest: str) -> Graph:
    """Validate each revision, and only cache the exact bytes we verified."""
    with _cache_lock:
        cached = _graphs.get(digest)
        if cached is not None:
            _graphs.move_to_end(digest)
    if cached is not None:
        _validate(path, digest)
        return cached
    error = f"Revision file modified outside the editor: {path.name}."
    if path.is_symlink() or not path.is_file():
        raise EditError(error)
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise EditError(error)
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise EditError(error)
    return _remember(digest, Graph.model_validate_json(data))


def read(folder: Path, journal: Journal, number: int) -> Sheet:
    if not 1 <= number <= len(journal.items):
        raise EditError(f"Unknown revision: {number}")
    info = journal.items[number - 1]
    root = directory(folder, number)
    path = root / "graph.json"
    if info.native_hash:
        _validate(root / "source.pptx", info.native_hash)
    return Sheet(graph=_read(path, info.graph_hash), **info.options.model_dump())


def active(folder: Path) -> Sheet:
    journal = index(folder)
    return read(folder, journal, journal.head)


@contextmanager
def fresh_folder(path: Path) -> Iterator[Path]:
    """Build beside the destination, publishing only a complete output."""
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"Choose a new output directory. Already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent, prefix=".sv-") as work:
        stage = Path(work) / "stage"
        stage.mkdir()
        yield stage
        from .jobs import checkpoint

        checkpoint("Checking output…")
        if path.exists() or path.is_symlink():
            raise FileExistsError(str(path))
        stage.rename(path)


def _point(folder: Path, journal: Journal) -> Journal:
    temp = folder / (".journal-" + uuid4().hex)
    try:
        temp.write_text(journal.model_dump_json(), encoding="utf8")
        temp.replace(folder / "project.json")
    finally:
        temp.unlink(missing_ok=True)
    return journal


def _append(
    folder: Path,
    previous: Journal | None,
    change: Result,
    title: str,
    steps: Sequence[Step] = (),
    source: Path | None = None,
) -> Journal:
    items = previous.items if previous else ()
    number = len(items) + 1
    head = previous.head if previous else 0
    sheet = change.sheet
    slot = directory(folder, number)
    # A power loss can leave a complete directory behind just before the
    # atomic journal replacement. Only the next unindexed number is eligible.
    # Keep its contents intact for inspection. All writers hold the project lock.
    if previous and slot.is_dir():
        slot.rename(slot.with_name(f".orphan-{slot.name}-{uuid4().hex}"))
    with fresh_folder(slot) as stage:
        native_hash = None
        if sheet.native:
            target = stage / "source.pptx"
            if source is not None:
                shutil.copyfile(source, target)
            elif previous:
                from .native import patch_deck

                old = read(folder, previous, head)
                origin = directory(folder, head) / "source.pptx"
                sheet = patch_deck(origin, target, old, change, steps)
            else:
                raise EditError("Original deck missing.")
            native_hash = fingerprint(target)
        graph = stage / "graph.json"
        save_graph(sheet.graph, graph)
        revision = Revision(
            parent=head,
            title=title,
            graph_hash=fingerprint(graph),
            native_hash=native_hash,
            options=Options.model_validate(sheet.model_dump(exclude={"graph"})),
            changed=change.changed,
            dependent=change.dependent,
            steps=tuple(steps),
        )
        journal = Journal(
            project_id=previous.project_id if previous else uuid4().hex,
            head=number,
            items=(*items, revision),
        )
    _point(folder, journal)
    _remember(revision.graph_hash, sheet.graph)
    return journal


def start(
    folder: Path, sheet: Sheet, source: Path | None = None, *, title: str = "Created"
) -> Journal:
    with fresh_folder(folder) as stage:
        journal = _append(stage, None, Result(sheet, ()), title, source=source)
    return journal


def _head(folder: Path, expected: int | None) -> Journal:
    data = index(folder)
    if expected is not None and data.head != expected:
        raise EditError("The figure changed. Reload before editing.")
    return data


def replace_sheet(
    folder: Path,
    result: Result,
    *,
    title: str,
    expected: int,
    source: Path | None = None,
) -> Journal:
    """Adopt a newly imported sheet or an already validated structural edit."""
    with transaction(folder):
        journal = _head(folder, expected)
        read(folder, journal, journal.head)
        return _append(folder, journal, result, title, source=source)


def update(
    folder: Path,
    steps: Sequence[Step],
    *,
    expected: int | None = None,
    title: str = "",
    confirmed: Iterable[str] = (),
) -> Journal:
    """Save an edit. The names the reader confirmed for it are not asked about again."""
    with transaction(folder):
        journal = _head(folder, expected)
        change = apply(read(folder, journal, journal.head), steps)
        if known := change.sheet.objects.keys() & set(confirmed):
            sheet = change.sheet.model_copy(
                update={"revised": change.sheet.revised | known}
            )
            change = replace(change, sheet=sheet)
        label = title or ", ".join(step.op for step in steps)
        return _append(folder, journal, change, label, steps)


def restore(
    folder: Path, target: Literal["undo", "redo"] | int, *, expected: int | None = None
) -> Journal:
    with transaction(folder):
        journal = _head(folder, expected)
        stack = journal.redo
        match target:
            case "undo":
                number = journal.current.parent
                if not number:
                    raise EditError("Already at the first revision.")
                stack = (*stack, journal.head)
            case "redo":
                if not stack:
                    raise EditError("Nothing to redo.")
                number = stack[-1]
                stack = stack[:-1]
            case int(number):
                stack = ()
        read(folder, journal, number)
        return _point(
            folder, journal.model_copy(update={"head": number, "redo": stack})
        )
