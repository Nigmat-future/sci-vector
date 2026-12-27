"""The command-line adapter intentionally imports optional drawing stacks lazily."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    from semantics.task import add_arguments

    parser = sub.add_parser(
        "studio", help="Edit a named figure or launch the local workbench"
    )
    actions = parser.add_subparsers(dest="action", required=True)

    def destination(p: argparse.ArgumentParser) -> None:
        p.add_argument("-o", "--out", type=Path, required=True, help="New folder")

    def project(
        name: str, help_text: str, *, writer: bool = True
    ) -> argparse.ArgumentParser:
        p = actions.add_parser(name, help=help_text)
        p.add_argument("project", type=Path)
        if writer:
            p.add_argument(
                "--expected",
                type=int,
                help="Refuse if another edit changed the revision",
            )
        return p

    p = actions.add_parser(
        "new", help="Start with a vesicle, a blue morpho or blank paper"
    )
    new = p.add_mutually_exclusive_group()
    new.add_argument("--blank", action="store_true")
    new.add_argument("--morpho", action="store_true", help="Open the blue morpho study")
    p.add_argument("--title", default="Untitled")
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--height", type=int, default=1050)
    destination(p)
    p = actions.add_parser(
        "open", help="Import a slide, graph.json, schematic or harness pack"
    )
    p.add_argument("input", type=Path)
    p.add_argument("--slide", type=int, default=1)
    p.add_argument("--no-ocr", action="store_true")
    p.add_argument(
        "--detail", action="store_true", help="Use finer tracing for a schematic"
    )
    destination(p)
    actions.add_parser("catalog", help="List bilingual library entries")
    project("inspect", "Read stable layer IDs and properties", writer=False)
    p = project(
        "suggest-names", "Ask a configured local model about original image crops"
    )
    p.add_argument(
        "--select", nargs="+", required=True, help="One to six reconstructed shapes"
    )
    project("history", "List revisions without touching any document", writer=False)
    for action in ("undo", "redo"):
        project(action, "Step through the current revision branch")
    project("restore", "Switch to a numbered snapshot").add_argument(
        "revision", type=int
    )
    p = project("add", "Insert a library object or editable text")
    p.add_argument("key", help="A catalog id or text")
    p.add_argument("--text", default="")
    p.add_argument("--style", default="atlas")
    p.add_argument("--color")
    p.add_argument("--detail", type=int, default=2)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--angle", type=float, default=0)
    p.add_argument("--count", type=int, default=1)
    for k in ("x", "y", "size"):
        p.add_argument("--" + k, type=float)
    p = project(
        "edit", "Resolve a Chinese or English request, or apply structured steps"
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--say")
    add_arguments(p)
    group.add_argument(
        "--steps", type=Path, help="UTF-8 JSON array of resolved actions"
    )
    p.add_argument("--select", nargs="+", default=[])
    p.add_argument(
        "--choose",
        action="append",
        default=[],
        metavar="REF=ID",
        help="Answer a preview question. Repeat for additional references.",
    )
    p.add_argument(
        "--assist",
        action="store_true",
        help="Request a read-only preview from the configured local model",
    )
    p.add_argument(
        "--preview",
        action="store_true",
        help="Validate the entire request without writing",
    )
    p = project("export", "Deliver a complete package or just selected objects")
    p.add_argument("--only", nargs="+", default=[])
    destination(p)
    p = project("detail", "Set a figure beside one enlarged detail on a new plate")
    p.add_argument("--only", nargs="+", required=True)
    p.add_argument("--title", default="")
    p.add_argument("--label", default="")
    p.add_argument("--folio", default="")
    p.add_argument(
        "--motion", nargs="+", choices=["html", "pptx", "mp4", "gif"], default=[]
    )
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--fps", type=int, default=30)
    destination(p)
    p = project(
        "unfold", "Open the shapes of one group into an editable animated plate"
    )
    p.add_argument("--only", required=True, help="One visible vector group ID")
    p.add_argument("--title", default="")
    p.add_argument("--folio", default="")
    p.add_argument(
        "--formats",
        nargs="+",
        choices=["html", "pptx", "mp4", "gif"],
        default=["html", "pptx"],
    )
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--fps", type=int, default=30)
    destination(p)
    p = project("sync", "Re-import edits from a checked-out PowerPoint file")
    p.add_argument("deck", type=Path)
    p.add_argument(
        "--base",
        type=int,
        help="Require this revision in the embedded or adjacent checkout record",
    )
    p = actions.add_parser("serve", help="Launch the local workbench")
    p.add_argument("--workspace", type=Path, default=Path.home() / "Sci Vector")
    p.add_argument(
        "--port", type=int, default=0, help="Loopback port (0 chooses a free port)"
    )
    p.add_argument("--no-browser", action="store_true")


def run(args: argparse.Namespace) -> int:
    from harness.graph import Graph
    from harness.motifs import catalog
    from pydantic import TypeAdapter

    from ._evidence import name_evidence
    from .author import Insert, blank, describe, insert
    from .delivery import deliver, sync
    from .document import load_scene
    from .edit import apply
    from .history import active, index, replace_sheet, restore, start, update
    from .language import Clarification, parse
    from .state import Sheet, Step

    def emit(data) -> int:
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
        return 0

    action = args.action
    if action == "catalog":
        return emit(catalog())
    if action == "serve":
        from .service import serve

        return serve(args.workspace, args.port, not args.no_browser)
    if action in {"new", "open"}:
        path = args.out
        source = None
        spatial = None
        if (
            action == "open"
            and args.input.suffix.lower() == ".json"
            and args.input.is_file()
            and args.input.stat().st_size <= 1048576
        ):
            from .panels import _JSONHeader

            raw = args.input.read_bytes()
            if _JSONHeader.model_validate_json(raw).format == "sci-vector.spatial/1":
                spatial = raw
        if action == "new":
            if args.morpho:
                from .morpho import specimen
            else:
                from .plate import specimen

            sheet = (
                blank(args.title, args.width, args.height)
                if args.blank
                else Sheet(
                    graph=Graph.model_validate(specimen()), locked=frozenset({"paper"})
                )
            )
        elif args.input.suffix.lower() == ".pptx":
            from .native import import_slide

            source = args.input
            sheet = import_slide(source, args.slide)
        elif args.input.suffix.lower() in {".png", ".jpg", ".jpeg"} or spatial:
            from .panels import load_file, open_picture

            path.parent.mkdir(parents=True, exist_ok=True)
            if spatial:
                load_file(
                    path.parent, "json", spatial, 1, False, False, destination=path
                )
            else:
                open_picture(
                    path.parent,
                    args.input,
                    not args.no_ocr,
                    args.detail,
                    destination=path,
                )
            return emit(
                {
                    "project": str(path.resolve()),
                    "revision": 1,
                    "changed": [],
                    "dependent": [],
                    "warnings": index(path).current.options.warnings,
                }
            )
        else:
            sheet = Sheet(graph=Graph.model_validate(load_scene(args.input)))
        journal = start(path, sheet, source)
    else:
        path = args.project
        current = index(path)
        expected = getattr(args, "expected", None)
        if expected is None:
            expected = current.head
        if expected != current.head:
            raise ValueError("The figure changed. Inspect the current revision.")
        if action == "suggest-names":
            from .assist import suggest_names
            from .history import read

            sheet = read(path, current, expected)
            return emit(
                {
                    "revision": expected,
                    "suggestions": suggest_names(path, sheet, args.select),
                }
            )
        if action == "history":
            return emit(
                {
                    "revision": current.head,
                    "items": [
                        {
                            "id": i,
                            "parent": o.parent,
                            "title": o.title,
                            "changed": o.changed,
                        }
                        for i, o in enumerate(current.items, 1)
                    ],
                }
            )
        if action == "inspect":
            sheet = active(path)
            return emit(
                {
                    "title": sheet.graph.title,
                    "revision": current.head,
                    "warnings": sheet.warnings,
                    "objects": describe(sheet),
                }
            )
        if action == "unfold":
            from .detail import DetailSettings
            from .history import read
            from .unfold import export_parts

            export_parts(
                read(path, current, expected),
                args.out,
                (args.only,),
                DetailSettings(title=args.title, folio=args.folio),
                tuple(args.formats),
                args.width,
                args.fps,
            )
            return emit(
                {
                    "revision": expected,
                    "output": str(args.out.resolve()),
                    "files": sorted(file.name for file in args.out.iterdir()),
                }
            )
        if action == "detail":
            from .detail import DetailSettings, export_detail
            from .history import read

            settings = DetailSettings(
                title=args.title, label=args.label, folio=args.folio
            )
            export_detail(
                read(path, current, current.head),
                args.out,
                tuple(args.only),
                settings,
                tuple(args.motion),
                args.width,
                args.fps,
            )
            return emit(
                {
                    "revision": expected,
                    "plate": str((args.out / "plate.pptx").resolve()),
                    "output": str(args.out.resolve()),
                }
            )
        if action == "export":
            deliver(path, args.out, only=tuple(args.only), expected=expected)
            return emit(
                {
                    "revision": expected,
                    "output": str(args.out.resolve()),
                    "pptx": str((args.out / "figure.pptx").resolve()),
                }
            )
        if action == "add":
            settings = {k: getattr(args, k) for k in Insert.model_fields}
            item = insert(active(path), Insert.model_validate(settings))
            journal = replace_sheet(
                path, item, title=f"Insert {args.key}", expected=expected
            )
        elif action == "edit":
            from semantics.task import requested, resolve

            from .history import read

            sheet = read(path, current, expected)
            confirmed = frozenset()
            if requested(args):
                from .language import edit_steps, edit_task

                if not args.say or args.assist or args.choose:
                    raise ValueError("Use --ask, --reply or --model with --say alone.")
                reply = resolve(edit_task(sheet, args.say, args.select), args)
                if reply is None:
                    return 0
                steps = edit_steps(sheet, reply, args.select)
            elif args.assist:
                from .assist import propose_steps

                if not args.preview or not args.say or args.choose:
                    raise ValueError("Use --assist only with --say and --preview.")
                steps = propose_steps(sheet, args.say, args.select)
            elif args.say is not None:
                answers = {}
                facts = name_evidence(path, sheet)
                for item in args.choose:
                    key, sep, answer = item.partition("=")
                    if not sep or not key or not answer or key in answers:
                        raise ValueError("Use one --choose REF=ID per question.")
                    answers[key] = answer
                confirmed = facts.guessed.intersection(
                    value for key, value in answers.items() if key.startswith("ref-")
                )
                try:
                    steps = parse(
                        sheet,
                        args.say,
                        args.select,
                        clarifications=answers,
                        evidence=facts,
                        scope=f"{current.project_id}:{expected}",
                    )
                except Clarification as exc:
                    if not args.preview:
                        raise
                    return emit(
                        {
                            "revision": expected,
                            "question": {
                                "key": exc.key,
                                "target": exc.target,
                                "candidates": exc.candidates,
                                "guessed": exc.guessed,
                                "direction": exc.direction,
                                "pick_key": exc.pick_key,
                            },
                        }
                    )
            else:
                if args.choose:
                    raise ValueError(
                        "Use --choose with the original --say instruction."
                    )
                steps = TypeAdapter(tuple[Step, ...]).validate_json(
                    args.steps.read_bytes()
                )
            if args.preview or requested(args):
                result = apply(sheet, steps)
                return emit(
                    {
                        "revision": expected,
                        "steps": [s.model_dump(exclude_defaults=True) for s in steps],
                        "changed": result.changed,
                        "dependent": result.dependent,
                        "untouched": len(sheet.objects.keys() - set(result.changed)),
                        **({"preview": True} if requested(args) else {}),
                    }
                )
            journal = update(
                path,
                steps,
                expected=expected,
                title=args.say or "",
                confirmed=confirmed,
            )
        elif action == "sync":
            journal = sync(path, args.deck, base_revision=args.base, expected=expected)
        else:
            journal = restore(
                path,
                args.revision if action == "restore" else action,
                expected=expected,
            )
    return emit(
        {
            "project": str(path.resolve()),
            "revision": journal.head,
            "changed": journal.current.changed,
            "dependent": journal.current.dependent,
            "warnings": journal.current.options.warnings,
        }
    )
