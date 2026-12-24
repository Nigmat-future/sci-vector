"""sci-vector animate command."""

from __future__ import annotations

import json
from pathlib import Path


def register(subparsers):
    parser = subparsers.add_parser(
        "animate",
        help="Animate named vector layers and export an offline player or media",
    )
    parser.add_argument("input", type=Path, help="Layered Sci Vector figure")
    parser.add_argument(
        "-o", "--out", type=Path, required=True, help="Fresh output folder"
    )
    parser.add_argument(
        "--timeline", type=Path, help="Timeline JSON (default: reveal layers)"
    )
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
    from studio.document import load_scene

    from . import Timeline, animate, reveal

    scene = load_scene(args.input)
    timeline = (
        Timeline.model_validate_json(args.timeline.read_text(encoding="utf-8-sig"))
        if args.timeline
        else reveal(scene)
    )
    formats = [
        fmt.strip() for item in args.formats or ["html"] for fmt in item.split(",")
    ]
    result = animate(
        scene, args.out, timeline, formats=formats, width=args.width, fps=args.fps
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0
