"""Local narrative review, with optional source-bound model planning."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import LAYOUTS


def register(subparsers):
    from harness.motifs import STYLES
    from semantics.task import add_arguments

    cmd = subparsers.add_parser(
        "narratives",
        help="Preview a cited plan in four compositions and inspect evidence",
    )
    cmd.add_argument(
        "--spec",
        type=Path,
        help="Authored FigureSpec JSON. Otherwise draft from the source.",
    )
    src = cmd.add_mutually_exclusive_group()
    src.add_argument("--source", type=Path, help="Local sources.json from harness read")
    src.add_argument(
        "--paper", type=Path, help="Local manuscript accepted by harness read"
    )
    cmd.add_argument(
        "--idea", help="Author brief, separately indexed from any manuscript"
    )
    add_arguments(cmd)
    cmd.add_argument("--layout", choices=("all", *LAYOUTS))
    cmd.add_argument("--style", choices=STYLES, help="Drawing style for library motifs")
    cmd.add_argument(
        "--workflow", action="store_true", help="Show cited methods below the figure"
    )
    cmd.add_argument(
        "--mix", help="Choose composition, style and methods in English or Chinese"
    )
    cmd.add_argument("--theme", default="estuary", help="Any installed harness palette")
    cmd.add_argument(
        "--audit-only", action="store_true", help="Check the plan without rendering"
    )
    cmd.add_argument(
        "-o", "--out", type=Path, help="Fresh output folder (required except for --ask)"
    )
    return cmd


def run(args) -> int:
    from harness.exports import write_set
    from harness.gate import inspect
    from harness.sources import extract, read_json, save_json
    from harness.spec import load_spec
    from semantics import task
    from studio.document import save_scene

    from . import apply_plan, audit, compose, outline, parse_mix, plan_task
    from .mix import split_workflow
    from .proof import board
    from .report import review_html
    from .review import to_check

    if args.source and args.idea is not None:
        raise ValueError("Use either an existing source index or --paper/--idea.")
    if args.spec and task.requested(args):
        raise ValueError("Use --spec or a model planning option, not both.")
    if not args.ask and not args.out:
        raise ValueError("Supply a fresh output folder with -o.")
    dest = args.out.absolute() if args.out else None
    if not args.ask and dest.exists():
        raise FileExistsError(f"Choose a new output directory. Already exists: {dest}")
    source = (
        read_json(args.source)
        if args.source
        else (
            extract(args.paper, args.idea)
            if args.paper or args.idea is not None
            else None
        )
    )
    if source is None and args.source:
        raise ValueError("Invalid source index. Use harness read.")
    changes: list[str] = []
    mix = parse_mix(args.mix) if args.mix else {}
    layout = args.layout or mix.get("layout_name", "all")
    style = args.style or mix.get("style")
    workflow = args.workflow or mix.get("workflow", False)
    if task.requested(args):
        if source is None:
            raise ValueError("Supply --paper, --source or --idea for model planning.")
        reply = task.resolve(plan_task(source), args)
        if reply is None:
            return 0
        spec, changes = apply_plan(source, reply)
    elif args.spec:
        spec = load_spec(args.spec)
    elif source is not None:
        spec = outline(source, workflow=workflow)
    else:
        raise ValueError("Supply --paper, --source, --idea or --spec.")
    main, steps = split_workflow(spec)
    if workflow and not steps:
        raise ValueError("No cited workflow is available. Supply methods in the plan.")
    visible = spec if workflow else main
    report = audit(spec, source) | {"changes": changes}
    scenes, checks = {}, {}
    keys = LAYOUTS if layout == "all" else (layout,)
    # No empirical plot leaves this command without its quoted observations.
    disputed = any(
        item["role"] == "point" and any(i["severity"] == "high" for i in item["issues"])
        for item in report["objects"].values()
    )
    if not args.audit_only and not disputed:
        scenes = {
            k: compose(spec, k, theme=args.theme, style=style, workflow=workflow)
            for k in keys
        }
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".narratives-", dir=dest.parent) as tmp:
        stage = Path(tmp) / "draft"
        stage.mkdir()
        if source is not None:
            save_json(stage / "sources.json", source)
        save_json(
            stage / "figure_spec.json",
            spec.model_dump(mode="json", exclude_defaults=True),
        )
        save_json(stage / "audit.json", report)
        for key, scene in scenes.items():
            folder = stage / "versions" / key
            write_set(scene, folder)
            save_scene(scene, folder / "graph.json")
            check = inspect(scene, visible, folder)
            save_json(folder / "geometry.json", check)
            checks[key] = {
                "status": check["status"],
                "errors": check["errors"],
                "warnings": check["warnings"],
            }
        if scenes:
            # The board is also shared independently of the linked report.
            # Keep its review warning separate from the actual geometry results.
            previews = checks
            if source is None or report["summary"]["high"]:
                previews = {
                    k: {**item, "status": "review"} for k, item in checks.items()
                }
            board(stage, spec, previews)
        (stage / "review.html").write_text(
            review_html(spec, report, scenes, checks), encoding="utf8"
        )
        if dest.exists():
            raise FileExistsError(str(dest))
        stage.rename(dest)
    result = {
        "review": str(dest / "review.html"),
        "audit": str(dest / "audit.json"),
        "review_required": True,
        "relations": len(spec.relations),
        "workflow": workflow,
        "issues": report["summary"],
        "changes": changes,
        "arrows_to_check": to_check(report),
        "plots_withheld": disputed and not args.audit_only,
        "geometry": {k: v["status"] for k, v in checks.items()},
        "graphs": {k: str(dest / "versions" / k / "graph.json") for k in scenes},
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    # A new draft with marked arrows, or with one crowded composition out of four, is a
    # result to correct. An explicit check of a plan asks for everything to be right.
    crowded = [c["status"] != "pass" for c in checks.values()]
    if args.spec or args.audit_only:
        return 3 if report["summary"]["high"] or any(crowded) else 0
    return 3 if crowded and all(crowded) else 0
