"""Maintain a stable relation identity through removals and four editable layouts."""

from __future__ import annotations

from harness.exports import svg_text
from harness.graph import Graph
from harness.sources import normalize
from harness.spec import FigureSpec, Relation
from narratives import audit, compose
from narratives.mix import split_workflow
from narratives.trace import inspect_claim

from .history import index
from .readers140_store import (
    Decision,
    File,
    Reflow,
    Removed,
    Vote,
    checksum,
    publish,
    status,
)
from .state import EditError, Sheet


def paper_rows(file: File, context: dict[str, str] | None = None) -> list[dict]:
    source = (file.source or {}).get("entries", {})
    result = []
    objects = file.review["objects"]
    layers = file.sheet.objects
    assert file.spec is not None
    for i, (stable, edge) in enumerate(zip(file.ledger.stable, file.spec.relations), 1):
        key = f"edge-{i}"
        review = objects[key]
        vote = file.ledger.votes.get(stable)
        extra = (context or {}).get(key, vote.context if vote else "")
        left, right = objects[edge.source]["label"], objects[edge.target]["label"]
        refs = review["refs"]
        passages = [dict(id=ref, **source[ref]) for ref in refs if ref in source]
        trace = inspect_claim(edge.quote, left, edge.label, right, extra)
        risks = trace["risks"]
        if not any(normalize(edge.quote) in normalize(p["text"]) for p in passages):
            risks.append("Exact quotation unavailable in the cited source.")
        risks.extend(
            issue["message"]
            for issue in review["issues"]
            if issue["severity"] == "high"
        )
        ids = (edge.source, key, edge.target)
        if any(k not in layers or k in file.sheet.invisible for k in ids):
            risks.append("This relation or one of its endpoints was removed or hidden.")
        if file.sheet.revised.intersection(ids):
            risks.append(
                "Wording or endpoints changed outside this plan. Recheck the source draft."
            )
        live = layers.get(key)
        if live and (live.source, live.target) != (edge.source, edge.target):
            risks.append("The visible arrow no longer follows the cited direction.")
        signature = checksum([edge.model_dump(), left, right, extra])
        state, vote = status(file, stable, signature)
        if risks and state == "confirmed":
            state = "changed"
        result.append(
            dict(
                id=key,
                stable=stable,
                source=edge.source,
                target=edge.target,
                kind=edge.kind,
                left=left,
                right=right,
                label=f"{left} → {right}",
                verb=edge.label,
                quote=edge.quote,
                refs=refs,
                locations=[p["location"] for p in passages],
                passages=passages,
                context=extra,
                status=state,
                signature=signature,
                note=vote.note if vote else "",
                checks=[
                    issue["message"]
                    for issue in review["issues"]
                    if issue["severity"] != "high"
                ],
                **trace,
            )
        )
    return result


def redraw(file: File, request: Decision | Reflow, layout: str) -> dict:
    """Change the canonical plan only on an explicit authoring action."""
    file.guard(request)
    assert file.spec is not None
    ledger = file.ledger
    # Do not silently reintroduce nodes or remove edits from the graph editor.
    journal = index(file.folder)
    original = journal.items[file.original - 1]
    if (
        file.sheet.locked
        or file.sheet.hidden
        or file.sheet.revised
        or (
            checksum(file.sheet.graph.model_dump(mode="json")) != ledger.drawing
            if ledger.drawing
            else journal.current.graph_hash != original.graph_hash
        )
    ):
        raise EditError(
            "This layout has manual edits. Restore the pre-edit version before redrawing."
        )
    live: list[Relation] = []
    kept, removed = [], list(ledger.removed)
    votes = dict(ledger.votes)
    changes = []
    for i, (stable, edge) in enumerate(zip(ledger.stable, file.spec.relations), 1):
        if isinstance(request, Decision) and f"edge-{i}" in request.ids:
            action = request.action
            changes.append(stable)
            if action == "delete":
                votes.pop(stable, None)
                removed.append(
                    Removed(stable=stable, label=edge.label, reason=request.note)
                )
                continue
            if action == "reverse":
                edge = edge.model_copy(
                    update={"source": edge.target, "target": edge.source}
                )
            elif action == "uncertain":
                edge = edge.model_copy(update={"kind": "optional"})
            else:
                raise EditError("Use a supported decision.")
            labels = file.review["objects"]
            signature = checksum(
                [
                    edge.model_dump(),
                    labels[edge.source]["label"],
                    labels[edge.target]["label"],
                    request.context,
                ]
            )
            votes[stable] = Vote(
                status="reversed" if action == "reverse" else "uncertain",
                note=request.note,
                context=request.context,
                signature=signature,
            )
        kept.append(stable)
        live.append(edge)
    spec = FigureSpec.model_validate(file.spec.model_dump() | {"relations": live})
    scene = compose(
        spec, layout, theme=ledger.theme, style=ledger.style, workflow=ledger.workflow
    )
    if isinstance(request, Reflow) and request.preview:
        return {"layout": layout, "svg": svg_text(scene), "revision": file.revision}
    sheet = Sheet(graph=Graph.model_validate(scene))
    review = audit(spec if ledger.workflow else split_workflow(spec)[0], file.source)
    review["changes"] = file.review.get("changes", [])
    updated = ledger.model_copy(
        update={
            "stable": tuple(kept),
            "removed": tuple(removed),
            "votes": votes,
            "layout": layout,
            "drawing": checksum(sheet.graph.model_dump(mode="json")),
        }
    )
    flagged = {
        k
        for k, row in review["objects"].items()
        if any(issue["severity"] != "info" for issue in row["issues"])
    }
    pending = {
        f"edge-{i + 1}"
        for i, k in enumerate(kept)
        if k not in votes or votes[k].status != "confirmed"
    }
    sheet = sheet.model_copy(
        update={"review": frozenset((flagged | pending) & sheet.objects.keys())}
    )
    title = (
        f"Layout · {layout}"
        if isinstance(request, Reflow)
        else f"{request.action} · {', '.join(changes)}"
    )
    return publish(file, updated, title, sheet=sheet, spec=spec, report=review)
