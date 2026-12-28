"""Typed local workbench routes. Full scientific inputs stay under the library root."""

from __future__ import annotations

import asyncio
import sys
from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from fastapi import APIRouter, Body, Query, Request, Response
from fastapi.responses import FileResponse
from harness.exports import svg_text
from harness.glyphs import THEMES
from harness.graph import Identifier, Record
from harness.motifs import Style, catalog
from harness.pack import transaction
from motion import Timeline, reveal
from motion.timeline import bind
from publication import preflight, profiles
from pydantic import Field
from reconstruction import Correction
from reconstruction.model import MAX_EDITS

from . import drafts, live_session, swarm
from ._evidence import name_evidence
from .advice import Suggestion, question
from .author import Insert, icon, insert
from .delivery import sync
from .detail import DetailSettings, compose
from .edit import Result, apply
from .history import active, directory, index, read, replace_sheet, restore, update
from .language import Clarification, parse
from .library import (
    Create,
    Key,
    Layout,
    Paper,
    Source,
    create,
    inside,
    library,
    project,
    rename,
    review,
    snapshot,
)
from .outbox import Delivery, PaperSettings, export
from .panels import (
    StructureLook,
    correct_batch,
    correct_picture,
    load_file,
    picture_question,
    preview_picture,
)
from .state import AliasList, EditError, Step
from .targets import with_aliases

BUILTIN_ART = Path(__file__).resolve().parent if getattr(sys, "frozen", False) else None


class Choose(Record):
    draft: Key
    layout: Layout


class Guarded(Record):
    expected: int = Field(ge=1)


class Proof(Guarded):
    only: tuple[Identifier, ...] = Field(min_length=1)
    detail: DetailSettings


class Edit(Guarded):
    prompt: str | None = Field(default=None, max_length=1600)
    selection: tuple[Identifier, ...] = ()
    steps: tuple[Step, ...] = Field(default=(), max_length=64)
    preview: bool = False
    partial: bool = False
    clarifications: dict[str, Identifier] = Field(default_factory=dict, max_length=64)
    assist: bool = False


class NameSuggestions(Guarded):
    selection: tuple[Identifier, ...] = Field(min_length=1, max_length=6)


class Aliases(Guarded):
    id: Identifier
    aliases: AliasList


class Jump(Guarded):
    target: Literal["undo", "redo"] | int
    partial: bool = False


class Name(Guarded):
    name: str = Field(min_length=1, max_length=200)


class Add(Guarded):
    item: Insert


class Correct(Guarded):
    change: Correction


class Reviewed(Guarded):
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    changes: tuple[Correction, ...] = Field(min_length=1, max_length=MAX_EDITS)


class Sequence(Guarded):
    timeline: Timeline


class MotionBrief(Guarded):
    prompt: str = Field(min_length=1, max_length=1600)


def api(root: Path, tools: APIRouter) -> APIRouter:
    from bootstrap import VERSION

    from . import (
        content,
        illustration,
        molecule,
        notes,
        outbox,
        plates,
        portable,
        readers140,
        recovery,
        study,
        teaching,
        variations,
    )
    from .recovery import _replace

    router = APIRouter(prefix="/api")
    for group in (
        recovery,
        outbox,
        molecule,
        illustration,
        content,
        notes,
        portable,
        plates,
        readers140,
        study,
        teaching,
        variations,
    ):
        group.register(router, root)
    from . import updates
    active_swarm = live_session.register(router, tools, root)
    updates.register(router, root, active_swarm)

    @router.post("/projects/{key}/remember")
    def remember(key: Key):
        project(root, key)
        _replace(inside(root, "last-project.txt"), key)
        return {"key": key}

    @router.post("/spatial/recommend")
    def suggestions(
        content: bytes = Body(media_type="application/octet-stream"),
        purpose: Literal["paper", "talk", "cover"] = "talk",
    ):
        from quick import recommend
        from spatial.model import Recipe

        from .jobs import checkpoint

        if len(content) > 1048576:
            raise ValueError("Use a spatial recipe up to 1 MiB.")
        return recommend(
            Recipe.model_validate_json(content),
            purpose,
            checkpoint=checkpoint,
        )

    @router.post("/guide")
    def guide(brief: str = Body(embed=True, max_length=4000)):
        from quick import route

        return route(brief)

    @router.get("/projects")
    def projects():
        return library(root)

    @router.get("/catalog")
    def inventory():
        from .assist import model_status

        return {
            "items": catalog(),
            "version": VERSION,
            "last": last.read_text(encoding="utf8")
            if (last := inside(root, "last-project.txt")).is_file()
            else None,
            "themes": list(THEMES),
            "profiles": profiles(),
            "assistance": model_status(),
            "swarm": swarm.connections(),
        }

    @router.get("/icons/{name}")
    def artwork(
        name: str,
        style: Style = "atlas",
        detail: int = Query(2, ge=1, le=3),
        angle: float = Query(0, ge=-180, le=180),
        count: int = Query(1, ge=1, le=12),
    ):
        return Response(
            icon(name, style, detail, angle, count), media_type="image/svg+xml"
        )

    @router.post("/new")
    def new(body: Create):
        return create(root, body)

    @router.get("/spatial/examples")
    def spatial_examples():
        from spatial.examples import EXAMPLES

        return {
            name: factory().model_dump(mode="json")
            for name, factory in EXAMPLES.items()
        }

    @router.post("/spatial/preview")
    def spatial_preview(
        draft: bool = True, content: bytes = Body(media_type="application/octet-stream")
    ):
        from spatial.geometry import frame
        from spatial.model import Recipe
        from spatial.render import draw

        if len(content) > 1_048_576:
            raise ValueError("Use a spatial recipe up to 1 MiB.")
        recipe = Recipe.model_validate_json(content)
        scene, record = draw(recipe, draft=draft)
        return {
            "svg": svg_text(scene),
            "axes": frame(recipe.camera)[:2].tolist(),
            "objects": record["items"],
            "visibility": record["visibility"],
        }

    @router.post("/spatial/surface")
    def spatial_surface(
        item: Identifier, content: bytes = Body(media_type="application/octet-stream")
    ):
        from spatial.model import Recipe
        from spatial.visibility import move_to_surface

        if len(content) > 1_048_576:
            raise ValueError("Use a spatial recipe up to 1 MiB.")
        scene, result = move_to_surface(Recipe.model_validate_json(content), item)
        return {"svg": svg_text(scene), **result}

    @router.post("/import")
    def upload(
        kind: Source,
        content: bytes = Body(media_type="application/octet-stream"),
        slide: int = 1,
        ocr: bool = True,
        detail: bool = False,
        name: str = "",
        look: StructureLook = "auto",
        parent: Key | None = None,
        revision: int | None = None,
    ):
        if parent and (kind != "json" or index(project(root, parent)).head != revision):
            raise EditError(
                "The parent figure changed. Reopen its latest revision first."
            )
        return load_file(
            root,
            kind,
            content,
            slide,
            ocr,
            detail,
            name,
            look,
            lineage={"parent": parent, "revision": revision} if parent else None,
        )

    @router.post("/drafts")
    def plan(
        kind: Paper,
        content: bytes = Body(media_type="application/octet-stream"),
        theme: str = "estuary",
        style: Style | None = None,
        workflow: bool = False,
    ):
        if theme not in THEMES:
            raise EditError("Unknown palette.")
        return drafts.draft(root, kind, content, theme, style, workflow)

    @router.get("/drafts/{key}/plan/question")
    def paper_question(key: Key):
        return Response(
            question(drafts.question(root, key)), media_type="application/zip"
        )

    @router.post("/drafts/{key}/plan/preview")
    def paper_preview(key: Key, body: drafts.Replan):
        return drafts.replan(root, key, body)

    @router.post("/drafts/{key}/redraw")
    def redraw(key: Key, body: drafts.Redraw):
        return drafts.redraw(root, key, body)

    @router.post("/drafts/{key}/cite")
    def cite(key: Key, body: drafts.Citation):
        return drafts.cite(root, key, body)

    @router.get("/drafts/{key}/{layout}")
    def thumbnail(key: Key, layout: Layout):
        return FileResponse(
            inside(root, "drafts", key, layout + ".svg"), media_type="image/svg+xml"
        )

    @router.post("/choose")
    def choose(body: Choose):
        return drafts.choose(root, body.draft, body.layout)

    @router.get("/projects/{key}")
    def state(key: Key):
        return snapshot(project(root, key))

    @router.post("/projects/{key}/name")
    def name(key: Key, body: Name):
        return rename(project(root, key), body.name, body.expected)

    @router.get("/projects/{key}/review")
    def evidence(key: Key):
        return review(project(root, key))

    @router.get("/projects/{key}/timeline")
    def timeline(key: Key, reset: bool = False):
        folder = project(root, key)
        journal = index(folder)
        saved = inside(folder, "timelines", f"{journal.head}.json")
        if not reset and saved.is_file():
            return Timeline.model_validate_json(saved.read_bytes())
        return reveal(read(folder, journal, journal.head).visible())

    @router.post("/projects/{key}/timeline/preview")
    def preview_sequence(key: Key, body: MotionBrief):
        from motion.language import describe

        folder = project(root, key)
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The figure changed. Reload before editing.")
        scene = read(folder, journal, journal.head).visible()
        sequence = describe(scene, body.prompt)
        bind(scene, sequence)
        return sequence

    @router.post("/projects/{key}/timeline")
    def save_sequence(key: Key, body: Sequence):
        folder = project(root, key)
        with transaction(folder):
            if index(folder).head != body.expected:
                raise EditError("The figure changed. Reload before editing.")
            bind(active(folder).visible(), body.timeline)
            path = inside(folder, "timelines", f"{body.expected}.json")
            path.parent.mkdir(exist_ok=True)
            with TemporaryDirectory(dir=folder, prefix=".sequence-") as tmp:
                chosen = Path(tmp) / "timeline.json"
                chosen.write_text(
                    body.timeline.model_dump_json(exclude_none=True), encoding="utf8"
                )
                chosen.replace(path)
        return body.timeline

    @router.get("/projects/{key}/source")
    def source(key: Key):
        path = inside(project(root, key), "original.png")
        if not path.is_file():
            raise FileNotFoundError("No source image.")
        return FileResponse(path, media_type="image/png")

    @router.get("/projects/{key}/scene")
    def original_recipe(key: Key, spatial: bool = False):
        path = inside(project(root, key), "scene.json")
        if not path.is_file():
            raise FileNotFoundError("No original scene recipe.")
        if spatial:
            from spatial.model import Recipe

            from .panels import _JSONHeader

            raw = path.read_bytes()
            if _JSONHeader.model_validate_json(raw).format == "sci-vector.spatial/1":
                return Recipe.model_validate_json(raw).model_dump(mode="json")
            return None
        return FileResponse(path, filename="scene.json")

    @router.get("/projects/{key}/art")
    def art(key: Key, revision: int | None = None):
        folder = project(root, key)
        journal = index(folder)
        number = revision if revision is not None else journal.head
        sheet = read(folder, journal, number)
        # The desktop build includes one exact SVG beside the application code.
        # Never read SVG from a project. Check the graph and view settings first.
        if BUILTIN_ART and not sheet.hidden and not sheet.drawing:
            digest = journal.items[number - 1].graph_hash
            cached = BUILTIN_ART / f"plate-{digest}.svg"
            if cached.is_file():
                return Response(cached.read_bytes(), media_type="image/svg+xml")
        return Response(svg_text(sheet.visible()), media_type="image/svg+xml")

    @router.post("/projects/{key}/suggest-names")
    def identify(key: Key, body: NameSuggestions):
        from .assist import suggest_names

        folder = project(root, key)
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The figure changed. Reload before identifying layers.")
        sheet = read(folder, journal, journal.head)
        suggestions = suggest_names(folder, sheet, body.selection)
        return {"revision": journal.head, "suggestions": suggestions}

    @router.post("/projects/{key}/aliases")
    def assign_aliases(key: Key, body: Aliases):
        folder = project(root, key)
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The figure changed. Reload before editing aliases.")
        sheet = read(folder, journal, journal.head)
        result = Result(with_aliases(sheet, body.id, body.aliases), (body.id,))
        replace_sheet(
            folder,
            result,
            title=f"Project aliases · {body.id}",
            expected=body.expected,
            source=directory(folder, body.expected) / "source.pptx"
            if sheet.native
            else None,
        )
        return snapshot(folder)

    @router.post("/projects/{key}/edit")
    def change(key: Key, body: Edit):
        folder = project(root, key)
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The figure changed. Reload before editing.")
        sheet = read(folder, journal, journal.head)
        facts = name_evidence(folder, sheet)
        if bool(body.prompt) == bool(body.steps):
            raise EditError("Use a command or an explicit step list.")
        if body.assist:
            from .assist import propose_steps

            if not body.preview or not body.prompt or body.clarifications:
                raise EditError(
                    "Model assistance is available only for an explicit preview."
                )
            steps = propose_steps(sheet, body.prompt, body.selection)
        elif body.prompt:
            try:
                steps = parse(
                    sheet,
                    body.prompt,
                    body.selection,
                    clarifications=body.clarifications,
                    evidence=facts,
                    scope=f"{journal.project_id}:{journal.head}",
                )
            except Clarification as exc:
                if not body.preview:
                    raise
                return {
                    "revision": journal.head,
                    "question": {
                        "key": exc.key,
                        "target": exc.target,
                        "candidates": exc.candidates,
                        "guessed": exc.guessed,
                        "direction": exc.direction,
                        "pick_key": exc.pick_key,
                    },
                }
        else:
            if body.clarifications:
                raise EditError("Clarification requires the original instruction.")
            steps = body.steps
        if body.preview:
            result = apply(sheet, steps)
            graph = result.sheet.graph
            hidden = result.sheet.invisible
            changes = set(result.changed)
            return {
                "revision": journal.head,
                "steps": [s.model_dump(exclude_defaults=True) for s in steps],
                "changed": result.changed,
                "dependent": result.dependent,
                "untouched": len(sheet.objects.keys() - changes),
                "order": [o.id for o in graph.layers if o.id not in hidden],
                "delta": svg_text(result.sheet.visible(only=changes)),
            }
        saved = update(
            folder,
            steps,
            expected=body.expected,
            title=body.prompt or "",
            confirmed=facts.guessed.intersection(
                value
                for key, value in body.clarifications.items()
                if key.startswith("ref-")
            ),
        )
        return snapshot(
            folder, transition=(saved.head, sheet) if body.partial else None
        )

    @router.post("/projects/{key}/jump")
    def jump(key: Key, body: Jump):
        folder = project(root, key)
        before = None
        if body.partial:
            try:
                before = read(folder, index(folder), body.expected)
            except (EditError, OSError):
                # A damaged current file must not prevent recovery of a valid
                # revision. Restore still verifies the target under the lock.
                pass
        saved = restore(folder, body.target, expected=body.expected)
        return snapshot(folder, transition=(saved.head, before) if before else None)

    @router.post("/swarm/turn")
    async def drawing_turn(request: Request, body: swarm.Turn):
        from .jobs import Job, current

        job = Job()
        token = current.set(job)
        cancelled = Future()
        try:
            task = asyncio.create_task(asyncio.to_thread(swarm.generate, body, cancelled))
            while not task.done():
                await asyncio.wait([task], timeout=0.2)
                if not task.done() and await request.is_disconnected():
                    job.cancelled = True
                    cancelled.cancel()
                    break
            return await task
        finally:
            job.cancelled = True
            cancelled.cancel()
            current.reset(token)

    @router.post("/projects/{key}/swarm")
    def swarm_layers(key: Key, body: swarm.Batch):
        folder = project(root, key)
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The figure changed. Reload before drawing.")
        sheet = read(folder, journal, body.expected)
        batch = swarm.compose(sheet, body.items)
        if body.preview:
            return Response(
                svg_text(batch.sheet.visible(only=set(batch.changed))),
                media_type="image/svg+xml",
            )
        replace_sheet(folder, batch, title="Cursor swarm", expected=body.expected)
        return snapshot(folder)

    @router.post("/projects/{key}/add")
    def add(key: Key, body: Add):
        folder = project(root, key)
        item = insert(active(folder), body.item)
        replace_sheet(
            folder, item, title=f"Insert {body.item.key}", expected=body.expected
        )
        return snapshot(folder)

    @router.post("/projects/{key}/correct")
    def correction(key: Key, body: Correct):
        return correct_picture(project(root, key), body.expected, body.change)

    @router.get("/projects/{key}/reading/question")
    def image_question(key: Key, expected: int):
        task = picture_question(project(root, key), expected)
        return Response(question(task), media_type="application/zip")

    @router.post("/projects/{key}/reading/preview")
    def image_preview(key: Key, expected: int, body: Suggestion):
        return preview_picture(project(root, key), expected, body)

    @router.post("/projects/{key}/reading/apply")
    def image_changes(key: Key, body: Reviewed):
        return correct_batch(
            project(root, key), body.expected, body.changes, body.digest
        )

    @router.post("/projects/{key}/sync")
    def reimport(
        key: Key,
        expected: int,
        base: int | None = None,
        content: bytes = Body(media_type="application/octet-stream"),
    ):
        folder = project(root, key)
        with TemporaryDirectory(dir=root, prefix=".office-") as tmp:
            deck = Path(tmp) / "edited.pptx"
            deck.write_bytes(content)
            sync(folder, deck, expected=expected, base_revision=base)
        return snapshot(folder)

    @router.post("/projects/{key}/preflight")
    def check(key: Key, body: PaperSettings):
        folder = project(root, key)
        return preflight(active(folder).visible(), body.profile(folder))

    @router.post("/projects/{key}/detail")
    def detail(key: Key, body: Proof):
        folder = project(root, key)
        journal = index(folder)
        if body.expected != journal.head:
            raise EditError("Reload the figure before previewing it.")
        scene, _ = compose(read(folder, journal, body.expected), body.only, body.detail)
        return Response(svg_text(scene), media_type="image/svg+xml")

    @router.post("/projects/{key}/unfold")
    def unfold(key: Key, body: Proof):
        from .unfold import compose_parts

        folder = project(root, key)
        journal = index(folder)
        if body.expected != journal.head:
            raise EditError("Reload the figure before previewing it.")
        scene, sequence = compose_parts(
            read(folder, journal, body.expected), body.only, body.detail
        )
        return {
            "svg": svg_text(scene),
            "timeline": sequence.model_dump(exclude_none=True),
        }

    @router.post("/projects/{key}/deliver")
    def prepare(key: Key, body: Delivery):
        return export(project(root, key), body)

    @router.get("/projects/{key}/download/{export_key}/{name}")
    def download(key: Key, export_key: Key, name: str):
        base = inside(project(root, key), "exports", export_key)
        path = (
            inside(base, name)
            if name == "Sci-Vector.zip"
            else inside(base, "output", name)
        )
        if not path.is_file():
            raise FileNotFoundError("No such export.")
        return FileResponse(path, filename=name)

    return router
