"""Lightweight command registration. The drawing stack is loaded only on use."""

from __future__ import annotations

import json
from pathlib import Path


def register(sub=None, *, root_parser=None):
    h = (
        root_parser
        if root_parser is not None
        else sub.add_parser(
            "harness",
            help="Create, compare, edit and verify native figures from a frozen plan",
        )
    )
    actions = h.add_subparsers(dest="action", required=True)

    def sources(cmd):
        cmd.add_argument(
            "--paper",
            type=Path,
            help="Local DOCX, searchable PDF, TXT, Markdown or LaTeX",
        )
        cmd.add_argument("--idea", help="Brief from the author")
        cmd.add_argument("--brief", type=Path, help="UTF-8 brief instead of --idea")

    def office(cmd):
        cmd.add_argument(
            "--verify",
            action="store_true",
            help="Check a new handoff in desktop PowerPoint for Windows",
        )

    def dest(cmd):
        cmd.add_argument(
            "-o", "--out", type=Path, required=True, help="Fresh output folder"
        )

    def root(cmd):
        cmd.add_argument("pack", type=Path, help="Existing pack containing pack.json")

    p = actions.add_parser(
        "read", help="Create a citable paper or brief index for Codex"
    )
    sources(p)
    dest(p)
    p = actions.add_parser(
        "schema", help="Print the figure or editable design JSON schema"
    )
    p.add_argument(
        "kind", choices=["spec", "design", "glyphs"], nargs="?", default="spec"
    )
    p = actions.add_parser(
        "build",
        help="Compile a frozen spec, rank drafts and deliver a selected version",
    )
    p.add_argument(
        "--spec", type=Path, required=True, help="Codex-authored figure_spec.json"
    )
    p.add_argument("--source", type=Path, help="sources.json from harness read")
    sources(p)
    dest(p)
    office(p)
    p.add_argument(
        "--design",
        type=Path,
        help="One design override or a JSON array of 1 to 6 override objects",
    )
    p.add_argument(
        "--blueprint", type=Path, help="Local PNG or JPEG for regional comparison"
    )
    p.add_argument("--count", type=int, default=4, choices=range(1, 7))
    p.add_argument("--pick", default="auto", choices=["auto", "none", *list("ABCDEF")])
    p = actions.add_parser(
        "pick",
        help="Deliver a candidate or restore a previous version without overwriting a file",
    )
    root(p)
    p.add_argument("id", type=str.upper)
    office(p)
    p = actions.add_parser(
        "edit", help="Apply a local visual merge patch by selection id"
    )
    root(p)
    office(p)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--patch", type=Path, help="Design merge patch file")
    g.add_argument("--json", help="Inline JSON design merge patch")
    p.add_argument(
        "--base", type=str.upper, help="Parent version, default is the selection"
    )
    p.add_argument(
        "--draft",
        action="store_true",
        help="Keep as a draft, without changing the current choice",
    )
    p = actions.add_parser(
        "check", help="Verify hashes, evidence, native objects and visible labels again"
    )
    root(p)
    office(p)
    p.add_argument("--all", action="store_true", help="Check every version")


def run(args):
    from .design import Design
    from .glyphs import GLYPHS, THEMES
    from .pack import build, check, edit, fresh, pick_version
    from .sources import extract, read_json, save_json, source_guide
    from .spec import FigureSpec, load_spec

    def brief():
        if args.brief and args.idea is not None:
            raise ValueError("Use either --brief or --idea.")
        return args.brief.read_text(encoding="utf-8-sig") if args.brief else args.idea

    def emit(data):
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))

    action = args.action
    if getattr(args, "verify", False):
        import sys

        if sys.platform != "win32":
            raise ValueError(
                "--verify needs desktop PowerPoint for Windows. Omit it to run file checks."
            )
    if action == "schema":
        emit(
            {"glyphs": GLYPHS, "themes": list(THEMES)}
            if args.kind == "glyphs"
            else (FigureSpec if args.kind == "spec" else Design).model_json_schema()
        )
        return 0
    if action == "read":
        source = extract(args.paper, brief())
        fresh(args.out)
        save_json(args.out / "sources.json", source)
        (args.out / "brief.md").write_text(source_guide(source), encoding="utf8")
        emit(
            {
                "entries": len(source["entries"]),
                "index": str((args.out / "sources.json").resolve()),
                "read": str((args.out / "brief.md").resolve()),
            }
        )
        return 0
    if action == "build":
        idea = brief()
        if args.source and (args.paper or idea):
            raise ValueError("Use an index or the original paper/brief, never both.")
        if args.verify and args.pick == "none":
            raise ValueError("For a pick later, supply --verify to pick.")
        source = (
            read_json(args.source)
            if args.source
            else (extract(args.paper, idea) if args.paper or idea else None)
        )
        designs = read_json(args.design) if args.design else None
        if designs is not None and not isinstance(designs, (list, dict)):
            raise ValueError("Invalid design file.")
        if args.blueprint and args.blueprint.stat().st_size > 72_000_000:
            raise ValueError("Use a blueprint under 72 MB.")
        proof = args.blueprint.read_bytes() if args.blueprint else None
        result = build(
            args.out,
            load_spec(args.spec),
            source,
            args.count,
            designs,
            proof,
            args.pick,
            args.verify,
        )
    elif action == "pick":
        result = pick_version(args.pack, args.id, args.verify)
    elif action == "edit":
        if args.verify and args.draft:
            raise ValueError("For a draft, verify it with pick.")
        diff = read_json(args.patch) if args.patch else json.loads(args.json)
        result = edit(args.pack, diff, args.base, args.verify, not args.draft)
    elif action == "check":
        result = check(args.pack, args.all, args.verify)
    else:
        raise ValueError("Unknown harness action.")
    emit(result)
    if action == "edit" and result["edit"]["status"] != "pass":
        return 3
    if action == "check" and result.get("manually_changed"):
        return 3
    if not any(v == "pass" for v in result["status"].values()):
        return 3
    return 0
