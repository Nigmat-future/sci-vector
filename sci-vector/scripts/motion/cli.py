"""sci-vector animate command."""

from __future__ import annotations

import json
from pathlib import Path


def register(subparsers):
    from semantics.task import add_arguments

    parser = subparsers.add_parser(
        "animate",
        help="Animate named vector layers and export an offline player or media",
    )
    parser.add_argument("input", type=Path, help="Layered Sci Vector figure")
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        help="Fresh output folder (required unless using --ask)",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--timeline", type=Path, help="Timeline JSON (default: reveal layers)"
    )
    source.add_argument("--say", help="Describe the motion in English or Chinese")
    add_arguments(parser)
    parser.add_argument(
        "--formats",
        "--format",
        nargs="+",
        action="extend",
        help="Space- or comma-separated html, gif, mp4, pptx (default: html)",
    )
    parser.add_argument("--width", type=int, default=960, help="Raster width in pixels")
    parser.add_argument("--fps", type=int, default=24, help="GIF and MP4 frame rate")
    return parser


def run(args) -> int:
    from semantics.task import requested, resolve
    from studio.document import load_scene

    from . import Timeline, animate, reveal

    if not args.out and not args.ask:
        raise ValueError("Choose a fresh output directory with -o.")
    if requested(args) and not args.say:
        raise ValueError("Use --ask, --reply or --model with --say.")
    scene = load_scene(args.input)
    if args.say is not None:
        from .language import storyboard, storyboard_task
        from .storyboard import direct

        if requested(args):
            board = resolve(storyboard_task(scene, args.say), args)
            if board is None:
                return 0
        else:
            board = storyboard(scene, args.say)
        timeline = direct(scene, board)
    elif args.timeline:
        timeline = Timeline.model_validate_json(
            args.timeline.read_text(encoding="utf-8-sig")
        )
    else:
        timeline = reveal(scene)
    formats = [
        fmt.strip() for item in args.formats or ["html"] for fmt in item.split(",")
    ]
    result = animate(
        scene, args.out, timeline, formats=formats, width=args.width, fps=args.fps
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0
