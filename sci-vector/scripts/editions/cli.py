"""Build a coordinated set of editable alternatives in one local run."""

from pathlib import Path


def register(sub):
    p = sub.add_parser(
        "editions", help="Compare material and palette variants of a 2.5D scene"
    )
    p.add_argument(
        "source", help="Built-in name, spatial JSON or a folder containing scene.json"
    )
    p.add_argument("-o", "--out", type=Path, required=True, help="New output folder")
    p.add_argument(
        "--finishes", nargs="+", default=["gouache", "porcelain", "etching", "nacre"]
    )
    p.add_argument(
        "--palettes",
        nargs="+",
        default=["original"],
        help="original, marine, ember, fern, dusk, mono",
    )
    p.add_argument(
        "--keep",
        action="append",
        default=[],
        metavar="ID",
        help="Keep this object's original material and base colours",
    )
    p.add_argument(
        "--draft", action="store_true", help="Use the fast contour pass for each export"
    )
    p.add_argument("--workers", type=int, default=1, choices=range(1, 5))


def run(args):
    from .build import build

    build(
        args.source,
        args.out,
        args.finishes,
        args.palettes,
        keep=args.keep,
        draft=args.draft,
        workers=args.workers,
    )
    print(args.out / "index.html")
    return 0
