"""Local, source-bound checks in Studio. No model, network or implicit approvals."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Body, Query

from .history import index
from .library import Key, project
from .readers140_image import Route, image_rows, replace_route
from .readers140_packet import packet
from .readers140_paper import paper_rows, redraw
from .readers140_store import Decision, File, Reflow, Vote, open_file, publish
from .state import EditError


def rows(file: File) -> list[dict]:
    return paper_rows(file) if file.spec else image_rows(file)


def details(file: File) -> dict:
    entries = rows(file)
    journal = index(file.folder)
    history, n = [], file.revision
    while n:
        item = journal.items[n - 1]
        history.append(
            {
                "id": n,
                "action": item.title,
                "parent": item.parent,
                "objects": item.changed,
            }
        )
        n = item.parent
    complete = (
        bool(entries)
        and not file.stale
        and all(item["status"] == "confirmed" for item in entries)
    )
    return {
        "kind": "paper" if file.spec else "image",
        "digest": file.digest,
        "revision": file.revision,
        "stale": file.stale,
        "items": entries,
        "complete": complete,
        "layout": file.ledger.layout,
        "removed": file.ledger.removed,
        "source_kind": (file.source or {}).get("kind"),
        "history": history[::-1],
    }


def decide(file: File, body: Decision) -> dict:
    file.guard(body)
    ids = set(body.ids)
    if len(ids) != len(body.ids):
        raise EditError("Choose each review item only once.")
    if body.context and (not file.spec or len(ids) != 1):
        raise EditError("Add context to one cited relation at a time.")
    if body.action == "confirm" and not body.attested:
        raise EditError("Compare with the source and explicitly confirm the selection.")
    if body.action == "flag" and not body.note.strip():
        raise EditError("Describe the problem to leave it unresolved.")
    extra = {key: body.context for key in ids} if body.context else {}
    items = {
        r["id"]: r for r in (paper_rows(file, extra) if file.spec else image_rows(file))
    }
    if ids - items.keys():
        raise EditError("Choose an item shown in this source revision.")
    if body.action in {"delete", "reverse", "uncertain"}:
        if not file.spec:
            raise EditError("Choose a manuscript arrow first.")
        return redraw(file, body, file.ledger.layout)
    votes = dict(file.ledger.votes)
    status = {"flag": "flagged", "confirm": "confirmed", "defer": "deferred"}[
        body.action
    ]
    for key in body.ids:
        row = items[key]
        if body.action == "confirm":
            if row["risks"]:
                raise EditError(f"{key} · {row['risks'][0]}")
            if row["status"] == "flagged" and not body.note.strip():
                raise EditError("Describe how the flagged issue was resolved.")
            if row.get("basis") == "rejected" and not body.note.strip():
                raise EditError(
                    "Check unrecognized lettering separately and record the resolution."
                )
        votes[row["stable"]] = Vote(
            status=status,
            signature=row["signature"],
            note=body.note.strip(),
            context=row.get("context", ""),
        )
    ledger = file.ledger.model_copy(update={"votes": votes})
    review = file.sheet.review
    known = ids & file.sheet.objects.keys()
    review = review - known if body.action == "confirm" else review | known
    revised = file.sheet.revised
    if not file.spec and body.action == "confirm":
        revised = revised | {
            key
            for key in known
            if items[key]["basis"] in {"proximity", "repeat", "label"}
        }
    sheet = file.sheet.model_copy(
        update={"review": frozenset(review), "revised": frozenset(revised)}
    )
    title = f"{body.action.capitalize()} · {len(ids)} item(s)"
    return publish(file, ledger, title, sheet=sheet, changed=tuple(sorted(known)))


def register(router: APIRouter, root: Path) -> None:
    prefix = "/projects/{key}/readers"

    @router.get(prefix)
    def reading(key: Key):
        return details(open_file(project(root, key)))

    @router.post(prefix)
    def decision(key: Key, body: Decision):
        return decide(open_file(project(root, key)), body)

    @router.post(prefix + "/route")
    def repair(key: Key, body: Route):
        file = open_file(project(root, key))
        if file.spec:
            raise EditError("Open a reconstructed image first.")
        return replace_route(file, body)

    @router.post(prefix + "/layout")
    def layout(key: Key, body: Reflow):
        file = open_file(project(root, key))
        if not file.spec:
            raise EditError("Open a source-linked manuscript first.")
        return redraw(file, body, body.layout)

    @router.get(prefix + "/packet")
    def export(
        key: Key,
        expected: int = Query(ge=1),
        other: Key | None = None,
        include_quotes: bool = False,
    ):
        file = open_file(project(root, key))
        if file.revision != expected:
            raise EditError("Reload the latest decisions before exporting.")
        compare = open_file(project(root, other)) if other else None
        return packet(file, rows(file), compare, include_quotes)

    @router.post("/readers/inspect")
    def inspect(content: bytes = Body(media_type="application/octet-stream")):
        from .readers140_regions import inspect_picture

        return inspect_picture(content)
