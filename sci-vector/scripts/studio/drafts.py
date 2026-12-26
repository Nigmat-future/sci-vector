"""Build and inspect alternate readings of one locally indexed brief."""

from __future__ import annotations

from pathlib import Path
from secrets import token_hex
from shutil import copyfile
from tempfile import TemporaryDirectory

from harness.exports import svg_text
from harness.glyphs import THEMES
from harness.graph import Identifier, Record, load_graph, save_scene
from harness.motifs import Style
from harness.sources import extract, read_json, save_json
from harness.spec import FigureSpec, Relation
from narratives import Plan, apply_plan, audit, outline, plan_task, variations
from narratives.mix import split_workflow
from narratives.plan import (
    MOST_RELATIONS,
    MOST_SUBJECTS,
    Arrow,
    Subject,
    passages,
)
from narratives.selection import complete_sentences
from pydantic import Field
from semantics import lexicon
from semantics.task import Task

from .advice import Suggestion
from .history import fresh_folder
from .library import Key, Layout, Paper, Payload, inside, install, snapshot
from .state import EditError, Sheet


class Settings(Record):
    theme: str = Field(default="estuary", max_length=40)
    style: Style | None = None
    workflow: bool = False


class Fix(Record):
    """A correction to one arrow of the draft. Anything left out stays as it is."""

    id: Identifier
    verb: str | None = Field(default=None, min_length=1, max_length=120)
    reverse: bool = Field(default=False, strict=True)
    optional: bool | None = Field(default=None, strict=True)


class Redraw(Settings):
    omit: tuple[Identifier, ...] = Field(default=(), max_length=100)
    fixes: tuple[Fix, ...] = Field(default=(), max_length=100)


class Replan(Settings):
    suggestion: Suggestion


class Citation(Settings):
    ref: str = Field(min_length=1, max_length=32)
    quote: str = Field(min_length=1, max_length=600)
    subject: str = Field(min_length=1, max_length=120)
    verb: str = Field(min_length=1, max_length=120)
    target: str = Field(min_length=1, max_length=120)
    optional: bool = Field(default=False, strict=True)


def draft(
    root: Path,
    kind: Paper,
    data: bytes,
    theme: str = "estuary",
    style: Style | None = None,
    workflow: bool = False,
) -> Payload:
    with TemporaryDirectory(dir=root, prefix=".draft-") as tmp:
        if kind == "json":
            spec = FigureSpec.model_validate_json(data)
            source = None
        elif kind == "idea":
            if len(data) > 20000:
                raise EditError("Shorten the brief or import a paper.")
            source = extract(None, data.decode("utf-8-sig"))
            spec = outline(source)
        else:
            path = Path(tmp) / ("paper." + kind)
            path.write_bytes(data)
            source = extract(path, None)
            spec = outline(source, workflow=True)
    return _render(
        root, spec, source, Settings(theme=theme, style=style, workflow=workflow)
    )


def _render(
    root: Path,
    spec: FigureSpec,
    source: dict | None,
    options: Settings,
    changes: list[str] | None = None,
) -> Payload:
    if options.theme not in THEMES:
        raise EditError("Unknown palette.")
    key = token_hex(8)
    target = inside(root, "drafts", key)
    main, methods = split_workflow(spec)
    workflow = bool(options.workflow and methods)
    review = audit(spec if workflow else main, source) | {"changes": changes or []}
    objects = review["objects"]
    if any(
        o["role"] == "point" and any(i["severity"] == "high" for i in o["issues"])
        for o in objects.values()
    ):
        raise EditError("The cited values need review before diagram export.")
    from publication import Profile, preflight

    from .jobs import checkpoint

    checkpoint("Checking evidence and drawing four layouts…")
    layouts = variations(
        spec, theme=options.theme, style=options.style, workflow=workflow
    )
    with fresh_folder(target) as stage:
        appearance = Settings(
            theme=options.theme, style=options.style, workflow=workflow
        )
        save_json(stage / "appearance.json", appearance.model_dump(mode="json"))
        save_json(stage / "review.json", review)
        save_json(stage / "spec.json", spec.model_dump(mode="json"))
        if source:
            save_json(stage / "sources.json", source)
        findings = {}
        for name, scene in layouts.items():
            checkpoint(f"Checking {name} at print size…")
            result = preflight(scene, Profile(id="single"))
            findings[name] = {
                "errors": len(result["errors"]),
                "warnings": len(result["warnings"]),
            }

            save_scene(scene, stage / (name + ".json"))
            (stage / (name + ".svg")).write_text(svg_text(scene), encoding="utf8")
    edges = []
    for key_id, edge in objects.items():
        if edge["role"] == "edge":
            edges.append(
                {
                    "id": key_id,
                    "from": objects[edge["source"]]["label"],
                    "to": objects[edge["target"]]["label"],
                    "verb": edge["label"],
                    "kind": edge["kind"],
                    "quote": edge.get("quote", ""),
                    "refs": edge["refs"],
                    "issues": [x["message"] for x in edge["issues"]],
                    "check": any(x["severity"] != "info" for x in edge["issues"]),
                }
            )
    return {
        "key": key,
        "layouts": list(layouts),
        "checks": findings,
        "suggested": None
        if any(o["check"] for o in edges)
        else min(
            (name for name in layouts if not findings[name]["errors"]),
            key=lambda name: findings[name]["warnings"],
            default=None,
        ),
        "summary": review["summary"],
        "changes": review["changes"],
        "title": spec.title,
        "source": source is not None,
        "sentences": [
            {"ref": ref, "quote": sentence}
            for ref, paragraph in (passages(source) if source else {}).items()
            for sentence in complete_sentences(paragraph)
            if len(sentence) <= 600
        ],
        "methods": len(methods),
        "workflow": workflow,
        "edges": edges,
    }


def _source(root: Path, key: Key) -> dict | None:
    path = inside(root, "drafts", key, "sources.json")
    return read_json(path) if path.is_file() else None


def question(root: Path, key: Key) -> Task[Plan]:
    source = _source(root, key)
    if source is None:
        raise EditError("Start with a manuscript or brief to request a reading.")
    return plan_task(source)


def replan(root: Path, key: Key, body: Replan) -> Payload:
    source = _source(root, key)
    if source is None:
        raise EditError("No manuscript is attached to this figure.")
    reply = body.suggestion.resolve(plan_task(source))
    spec, changes = apply_plan(source, reply)
    return _render(root, spec, source, body, changes)


def cite(root: Path, key: Key, body: Citation) -> Payload:
    """Add an arrow of the user's own. It is checked and marked like any other."""
    source = _source(root, key)
    if source is None:
        raise EditError("Start with a manuscript or brief to cite a sentence.")
    if body.subject.casefold() == body.target.casefold():
        raise EditError("Choose two distinct subjects.")
    path = inside(root, "drafts", key, "spec.json")
    old, methods = split_workflow(FigureSpec.model_validate_json(path.read_bytes()))
    nodes = old.components if old.relations else []
    known = {node.label: node.id for node in nodes}
    used = {node.id for node in nodes}
    subjects = []
    for label in (body.subject, body.target):
        if label not in known:
            n = len(known) + 1
            while f"node-{n}" in used:
                n += 1
            known[label] = f"node-{n}"
            used.add(known[label])
        subjects.append(
            Subject(
                id=known[label],
                label=label,
                ref=body.ref,
                glyph=lexicon.glyph(label) or "none",
            )
        )
    edge = Arrow(
        source=subjects[0].id,
        target=subjects[1].id,
        ref=body.ref,
        quote=body.quote,
        label=body.verb,
        kind="optional" if body.optional else "flow",
    )
    if any((e.source, e.target) == (edge.source, edge.target) for e in old.relations):
        raise EditError(
            "These subjects already have an arrow. Correct that one, or remove it first."
        )
    plan = Plan(
        title="Relationships in the source",
        title_ref=body.ref,
        subjects=subjects,
        relations=[edge],
    )
    added, _ = apply_plan(source, plan)
    if old.relations:
        if len(used) > MOST_SUBJECTS or len(old.relations) >= MOST_RELATIONS:
            raise EditError(
                f"Keep at most {MOST_SUBJECTS} subjects and {MOST_RELATIONS} arrows"
                " in a composition."
            )
        existing = {c.id for c in nodes}
        old.components.extend(c for c in added.components if c.id not in existing)
        old.relations.extend(added.relations)
        added = old
    added.components.extend(methods)
    return _render(root, FigureSpec.model_validate(added.model_dump()), source, body)


def _fixed(edge: Relation, fix: Fix | None) -> Relation:
    if fix is None:
        return edge
    ends = (edge.target, edge.source) if fix.reverse else (edge.source, edge.target)
    kind = edge.kind
    if fix.optional is not None and fix.optional != (kind == "optional"):
        kind = "optional" if fix.optional else "flow"
    record = edge.model_dump() | {
        "source": ends[0],
        "target": ends[1],
        "label": edge.label if fix.verb is None else fix.verb,
        "kind": kind,
    }
    return Relation.model_validate(record)


def redraw(root: Path, key: Key, body: Redraw) -> Payload:
    """Correct the plan, so the four layouts and their evidence agree."""
    path = inside(root, "drafts", key, "spec.json")
    spec = FigureSpec.model_validate_json(path.read_bytes())
    edges = {f"edge-{n}": edge for n, edge in enumerate(spec.relations, 1)}
    if set(body.omit) - edges.keys() or len(set(body.omit)) != len(body.omit):
        raise EditError("Choose each arrow once from this draft.")
    fixes = {fix.id: fix for fix in body.fixes}
    if fixes.keys() - edges.keys() or len(fixes) != len(body.fixes):
        raise EditError("Correct each arrow once from this draft.")
    kept = [
        _fixed(edge, fixes.get(name))
        for name, edge in edges.items()
        if name not in body.omit
    ]
    spec = FigureSpec.model_validate(spec.model_dump() | {"relations": kept})
    return _render(root, spec, _source(root, key), body)


def choose(root: Path, key: Key, layout: Layout) -> Payload:
    from .readers140_store import Ledger, checksum

    source = inside(root, "drafts", key)
    graph = load_graph(inside(source, layout + ".json"))
    review = read_json(inside(source, "review.json"))
    issues = frozenset(
        x
        for x, v in review["objects"].items()
        if any(item.get("severity") != "info" for item in v.get("issues", []))
        and x in {o.id for o in graph.layers}
    )
    sheet = Sheet(graph=graph, reference=key, review=issues)
    with install(root, sheet) as (stage, dest):
        (stage / key).mkdir()
        options = inside(source, "appearance.json")
        appearance = (
            Settings.model_validate_json(options.read_bytes())
            if options.is_file()
            else Settings()
        )
        ledger = Ledger(
            layout=layout,
            source=checksum(_source(root, key)),
            drawing=checksum(graph.model_dump(mode="json")),
            **appearance.model_dump(),
        )
        (stage / key / "readers.json").write_text(
            ledger.model_dump_json(), encoding="utf8"
        )
        for name in ("review.json", "sources.json", "spec.json"):
            file = inside(source, name)
            if file.is_file():
                copyfile(file, stage / key / name)
    return snapshot(dest)
