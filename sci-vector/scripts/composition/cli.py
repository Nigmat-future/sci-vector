"""Register the scene builder without importing rendering dependencies at startup."""

from pathlib import Path


def register(subparsers):
    parser = subparsers.add_parser(
        "scene", help="Arrange motifs, membranes and existing vector layers on a page"
    )
    parser.add_argument("recipe", type=Path, help="Local scene JSON")
    parser.add_argument(
        "-o", "--out", type=Path, required=True, help="New output folder"
    )


def run(args):
    from .scene import build

    build(args.recipe, args.out)
    print(args.out / "figure.pptx")
    return 0
