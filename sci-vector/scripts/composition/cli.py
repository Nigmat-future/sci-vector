"""Register the scene builder without importing rendering dependencies at startup."""

from pathlib import Path


def register(subparsers):
    parser = subparsers.add_parser(
        "scene", help="Arrange motifs, membranes and existing vector layers on a page"
    )
    parser.add_argument(
        "recipe", type=Path, nargs="?", help="Local scene JSON or 2.5D example name"
    )
    parser.add_argument(
        "--list", action="store_true", help="Show the built-in 2.5D scenes"
    )
    parser.add_argument("--draft", action="store_true", help="Faster spatial proof")
    parser.add_argument("--azimuth", type=float, help="Camera azimuth in degrees")
    parser.add_argument("--elevation", type=float, help="Camera elevation in degrees")
    parser.add_argument("--finish", help="Surface finish for the scene")
    parser.add_argument("-o", "--out", type=Path, help="New output folder")


def run(args):
    from .scene import build

    if args.list:
        from spatial.examples import EXAMPLES

        for name, factory in EXAMPLES.items():
            print(f"{name:<10} {factory().title}")
        return 0
    if not args.recipe or not args.out:
        raise ValueError(
            "Provide a scene and a new output folder with -o, or use --list."
        )
    build(
        args.recipe,
        args.out,
        draft=args.draft,
        azimuth=args.azimuth,
        elevation=args.elevation,
        finish=args.finish,
    )
    print(args.out / "figure.pptx")
    return 0
