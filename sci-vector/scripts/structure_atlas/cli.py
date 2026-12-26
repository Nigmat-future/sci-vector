"""Offline matrix of molecular styles and orientations."""

from __future__ import annotations

import json
from pathlib import Path

from structures.cli import LOOKS, PAGES


def register(subparsers):
    parser = subparsers.add_parser(
        "atlas", help="Compare molecular looks and rotations at one scale, offline"
    )
    parser.add_argument("source", help="Local mmCIF or cached PDB ID / library name")
    parser.add_argument("-o", "--out", type=Path, required=True, help="New folder")
    parser.add_argument(
        "--looks",
        nargs="+",
        choices=LOOKS,
        default=["ribbon", "layered", "darkfield"],
        help="Two to four distinct columns",
    )
    parser.add_argument(
        "--angles",
        type=float,
        nargs="+",
        default=[0, 90],
        metavar="DEGREES",
        help="One to four independent rotations from the reference view",
    )
    parser.add_argument("--axis", choices=["x", "y", "z"], default="y")
    parser.add_argument(
        "--assembly", help="Biological assembly ID from the local mmCIF"
    )
    parser.add_argument(
        "--select",
        metavar="SELECTION",
        help="Isolate a polymer chain or author range, e.g. chain:A or range:A:5-30@1",
    )
    parser.add_argument(
        "--page", choices=PAGES, help="Background for the poster column"
    )
    parser.add_argument(
        "--focus", nargs="*", help="Emphasise part names or recipe accents"
    )
    parser.set_defaults(handler=run)


def run(args):
    from harness.delivery import new_output
    from harness.exports import render_png
    from structures.cif import StructureError
    from structures.deliver import write

    from .board import build
    from .viewer import viewer

    out = args.out
    if out.exists():
        raise StructureError(f"{out} already exists. Choose a new folder.")
    scene, record = build(
        args.source,
        looks=args.looks,
        angles=args.angles,
        axis=args.axis,
        assembly=args.assembly,
        selector=args.select,
        page=args.page,
        focus=args.focus,
    )
    with new_output(out) as stage:
        write(scene, stage, record)
        svg = (stage / "figure.svg").read_text("utf-8")
        (stage / "preview.png").write_bytes(render_png(svg, min(1200, scene.w)))
        (stage / "compare.html").write_text(viewer(svg, record), encoding="utf-8")
    print(
        json.dumps(
            {"written": [str(out)], "panels": len(record["panels"])}, ensure_ascii=False
        )
    )
    return 0
