"""`sculpt`: draw a subject file, then say what still looks cheap."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import sys
from pathlib import Path

from .subjects import SUBJECTS

READY = tuple(SUBJECTS)
SIDES = {"left", "right", "top", "bottom"}


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "sculpt",
        help="Draw a finished 2.5D illustration from solid forms, as native paths",
    )
    parser.add_argument(
        "source",
        nargs="?",
        help="A ready subject from --list, your own .py file with build(), or with --verify a finished folder",
    )
    parser.add_argument(
        "--recipe", type=Path, help="Replay an inert cell or vesicle study JSON"
    )
    parser.add_argument("-o", "--out", type=Path, help="New output folder")
    parser.add_argument(
        "--list",
        action="store_true",
        help="Show the ready subjects and where their sources are",
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="A quick look: picture, close-ups and review only",
    )
    parser.add_argument(
        "--graph",
        action="store_true",
        help="Write graph.json alone, which opens in Studio",
    )
    parser.add_argument(
        "--only",
        nargs="+",
        metavar="ID",
        help="Draw these parts alone, to work on one of them",
    )
    parser.add_argument(
        "--look",
        nargs="+",
        default=[],
        metavar="ID",
        help="Show these parts in the close-ups, up to four",
    )
    parser.add_argument(
        "--azimuth", type=float, help="Degrees the viewer walks to the right"
    )
    parser.add_argument("--elevation", type=float, help="Degrees the viewer looks down")
    parser.add_argument("--span", type=float, help="Scene units from top to bottom")
    parser.add_argument(
        "--clear",
        action="store_true",
        help="Transparent: no paper and no ground shadow",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Move and save a copy in desktop PowerPoint",
    )


def load(source):
    if source in READY:
        return importlib.import_module(f"sculpt.subjects.{source}").build()
    path = Path(source)
    if path.suffix != ".py" or not path.is_file():
        raise ValueError(
            f"{source}: use one of {', '.join(READY)}, or a .py file with build()."
        )
    # Named like a ready subject, so that a copy of one keeps its relative imports.
    spec = importlib.util.spec_from_file_location("sculpt.subjects._own", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build()


def verify(scene, folder):
    """Test a finished folder in desktop PowerPoint. A failure never costs the drawing."""
    from harness import gate

    try:
        return dict(ok=True, **gate.verify_office(scene, folder))
    except Exception as error:
        return dict(
            ok=False,
            error=f"{type(error).__name__}: {error}",
            next=f"The drawing is saved. PowerPoint may be busy: run sculpt {folder} --verify again.",
        )


def record(folder, **more):
    file = folder / "report.json"
    report = json.loads(file.read_text("utf-8")) if file.is_file() else {}
    file.write_text(
        json.dumps(report | more, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def run(args: argparse.Namespace) -> int:
    from harness.delivery import new_output
    from harness.exports import render_png, svg_text, write_set
    from harness.graph import load_graph, save_scene

    from .critic import review_image, review_sheets, save_closeups, windows
    from .wash import draw

    here = Path(__file__).parent / "subjects"
    if args.list:
        print(json.dumps({n: str(here / f"{n}.py") for n in READY}, indent=2))
        return 0
    if args.verify and args.source and (Path(args.source) / "graph.json").is_file():
        folder = Path(args.source)
        office = verify(load_graph(folder / "graph.json").scene(), folder)
        record(folder, office=office)
        print(json.dumps(office, ensure_ascii=False, indent=2, default=str))
        return 0 if office["ok"] else 1
    if not (args.source or args.recipe) or not args.out:
        raise ValueError("Supply a subject and a new output folder with --out.")
    if args.recipe:
        from .adjust import Recipe
        from .adjust import plan as prepare

        if args.source or args.recipe.stat().st_size > 32768:
            raise ValueError(
                "Use a study JSON up to 32 KiB without an additional source."
            )
        plan = prepare(Recipe.model_validate_json(args.recipe.read_bytes()))
    else:
        plan = load(args.source)
    bleed = plan.pop("bleed", ())
    if isinstance(bleed, str) or not SIDES.issuperset(bleed):
        raise ValueError('bleed is a tuple of page sides, such as ("left", "top").')
    for key in ("azimuth", "elevation", "span"):
        if getattr(args, key) is not None:
            plan[key] = getattr(args, key)
    ids = [p.id for p in plan["parts"]]
    if lost := [i for i in (args.only or []) + args.look if i not in ids]:
        raise ValueError(f"No part is called {', '.join(lost)}. Use: {', '.join(ids)}.")
    if args.only:
        plan["parts"] = [p for p in plan["parts"] if p.id in args.only]
        if args.span is None:  # Let it fill the page, in the light it will have later.
            if plan.get("span"):
                plan.setdefault("reach", plan["span"] * 0.085)
            plan["span"] = plan["target"] = None
    if args.clear:
        plan["paper"] = plan["floor"] = None

    def say(text):
        print(text, file=sys.stderr, flush=True)

    with new_output(args.out) as stage:
        scene, sheets, eye = draw(**plan, scale=0.6 if args.draft else 1.6, log=say)
        if not args.graph:
            boxes = windows(sheets, eye, args.look)
            notes, subject = review_sheets(scene, sheets, eye, plan.get("floor"), bleed)
        del sheets
        if args.graph or not args.draft:
            save_scene(scene, stage / "graph.json")
        if not args.graph:
            svg = svg_text(scene)
            large = render_png(svg, 2 * scene.w)
            notes += review_image(scene, subject, large)
            save_closeups(large, boxes, eye, stage / "closeups.png")
            if args.draft:
                (stage / "figure.png").write_bytes(render_png(svg, scene.w))
            else:
                say("Writing the files")
                write_set(scene, stage, svg=svg)
                (stage / "figure@2x.png").write_bytes(large)
            record(
                stage,
                title=scene.title,
                origin="schematic",
                draft=args.draft,
                parts=[
                    dict(id=x.id, label=x.label, paths=len(x.marks))
                    for x in scene.layers
                ],
                review=notes,
            )
    if args.graph:
        print(json.dumps(dict(written=str(args.out / "graph.json"))))
        return 0
    office = None
    if args.verify and not args.draft:
        office = verify(scene, args.out)
        record(args.out, office=office)
    faults = [n for n in notes if not n["ok"]]
    print(
        json.dumps(
            dict(
                written=str(args.out),
                look_at=["figure.png", "closeups.png"],
                to_fix=faults,
                **(dict(office=office) if office else {}),
                next="Open both pictures beside references/sculpt-board.jpg. Name the three weakest things and fix them. No measured fault does not mean it looks good.",
            ),
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
    return 1 if office and not office["ok"] else 0
