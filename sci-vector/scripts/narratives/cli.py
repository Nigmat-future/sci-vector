"""Offline narrative preview and review, with no desktop or network dependency."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import LAYOUTS


def register(subparsers):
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
    cmd.add_argument("--layout", choices=("all", *LAYOUTS), default="all")
    cmd.add_argument("--theme", default="estuary", help="Any installed harness palette")
    cmd.add_argument(
        "--audit-only", action="store_true", help="Check the plan without rendering"
    )
    cmd.add_argument(
        "-o", "--out", type=Path, required=True, help="Fresh output folder"
    )
    return cmd


def run(args) -> int:
    from harness.exports import write_set
    from harness.gate import inspect
    from harness.sources import extract, read_json, save_json
    from harness.spec import load_spec
    from studio.document import save_scene

    from . import audit, compose, outline
    from .proof import board
    from .report import review_html

    if args.source and args.idea is not None:
        raise ValueError("Use either an existing source index or --paper/--idea.")
    dest = args.out.absolute()
    if dest.exists():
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
    if args.spec:
        spec = load_spec(args.spec)
    elif source is not None:
        spec = outline(source)
    else:
        raise ValueError("Supply --paper, --source, --idea or --spec.")
    report = audit(spec, source)
    scenes, checks = {}, {}
    keys = LAYOUTS if args.layout == "all" else (args.layout,)
    # No empirical plot leaves this command without its quoted observations.
    disputed = any(
        item["role"] == "point" and any(i["severity"] == "high" for i in item["issues"])
        for item in report["objects"].values()
    )
    if not args.audit_only and not disputed:
        scenes = {k: compose(spec, k, theme=args.theme) for k in keys}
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
            check = inspect(scene, spec, folder)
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
        "issues": report["summary"],
        "plots_withheld": disputed and not args.audit_only,
        "geometry": {k: v["status"] for k, v in checks.items()},
        "graphs": {k: str(dest / "versions" / k / "graph.json") for k in scenes},
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if report["summary"]["high"] or any(c["status"] != "pass" for c in checks.values()):
        return 3
    return 0
