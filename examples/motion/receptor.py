"""Open the vesicle's second receptor into a type case of its own vector shapes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sci-vector/scripts"))

from harness.graph import Graph, load_graph
from motion import animate
from studio.detail import DetailSettings
from studio.edit import apply
from studio.language import parse
from studio.plate import specimen
from studio.state import Sheet
from studio.unfold import compose_parts


def example(source: Path | None = None):
    if source:
        sheet = Sheet(graph=load_graph(source))
    else:
        original = Sheet(graph=Graph.model_validate(specimen()))
        steps = parse(original, "Make the second receptor blue.")
        sheet = apply(original, steps).sheet
    return compose_parts(
        sheet,
        ("receptor-2",),
        DetailSettings(title="A membrane receptor", folio="Plate II"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--out", required=True, type=Path)
    parser.add_argument(
        "--source",
        type=Path,
        help="Optional extracted graph.json from the vesicle demo.",
    )
    parser.add_argument("--formats", nargs="+", default=["html", "pptx"])
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()
    drawing, sequence = example(args.source)
    result = animate(
        drawing,
        args.out,
        sequence,
        formats=args.formats,
        width=args.width,
        fps=args.fps,
    )
    print(json.dumps(result, indent=2))
