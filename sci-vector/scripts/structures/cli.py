"""Register the molecular illustration command with the existing argument parser."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

LOOKS = (
    "ribbon",
    "cutout",
    "poster",
    "layered",
    "porcelain",
    "facets",
    "pattern",
    "embroidery",
    "atoms",
    "mesh",
    "bricks",
    "engraving",
    "darkfield",
)
PAGES = ("red", "pink", "cobalt", "mint", "lilac", "butter", "bone", "ink")
SCENES = ("chromatin", "membrane", "translation")


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "structures", help="Draw solved molecular structures as editable artwork"
    )
    parser.add_argument(
        "source", nargs="?", help="Name from --list, PDB ID or local mmCIF file"
    )
    parser.add_argument("-o", "--out", type=Path, help="New output folder")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--look", choices=("auto", *LOOKS, "all"), default="auto")
    mode.add_argument("--scene", choices=SCENES, help="Draw a layered depth scene")
    mode.add_argument(
        "--list", action="store_true", help="Show curated structures, looks and scenes"
    )
    parser.add_argument(
        "--focus",
        nargs="*",
        metavar="PART",
        help="Colour these parts and set the rest in grey. Without names, the featured parts",
    )
    parser.add_argument("--page", choices=PAGES, help="Page colour of the poster look")
    parser.add_argument(
        "--plate",
        action="store_true",
        help="Place the reference and side views on one slide",
    )
    parser.add_argument(
        "--detail",
        metavar="SELECTION",
        help="Add an isolated detail to --plate, e.g. chain:I, range:A:23-34 or ligand:A:HEM",
    )
    parser.add_argument(
        "--turn",
        type=float,
        nargs=3,
        metavar=("X", "Y", "Z"),
        help="Turn the view about the page axes, in degrees",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Use local and cached files only"
    )


def run(args: argparse.Namespace) -> int:
    from .cif import StructureError

    if args.detail is not None and not args.plate:
        raise StructureError("--detail requires --plate.")
    if args.plate and (args.list or args.scene):
        raise StructureError("--plate applies to a single structure.")
    if args.list:
        from .library import RECIPES

        rows = [{"name": r.id, "label": r.label, "pdb": r.pdb} for r in RECIPES]
        listing = {"structures": rows, "looks": LOOKS, "scenes": SCENES}
        print(json.dumps(listing, ensure_ascii=False, indent=2))
        return 0
    if bool(args.source) == bool(args.scene):
        raise StructureError("Supply one structure, or one scene with --scene.")
    if not args.out:
        raise StructureError("Supply a new output folder with --out.")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        raise StructureError(f"{args.out} is not empty. Supply a new folder.")
    if args.scene:
        if args.turn or args.focus is not None or args.page:
            raise StructureError(
                "--turn, --focus and --page apply to one structure, not to a scene."
            )
        from . import scenes
        from .deliver import resolve

        scenes.write(
            args.scene, args.out, lambda key: resolve(key, offline=args.offline)
        )
        written = [args.out]
    else:
        from scipy.spatial.transform import Rotation

        from .deliver import compose, provenance, resolve, write

        if args.page and args.look not in ("poster", "all"):
            raise StructureError("--page applies to --look poster.")
        # Page axes: x right, y up, z toward the viewer.
        turn = None
        if args.turn and not args.plate:
            turn = Rotation.from_euler("xyz", args.turn, degrees=True)
        model, chosen = resolve(args.source, offline=args.offline)
        written = []
        for look in LOOKS if args.look == "all" else (args.look,):
            folder = args.out / look if args.look == "all" else args.out
            if args.plate:
                from .plate import build

                scene, record = build(
                    model,
                    chosen,
                    look,
                    source=args.source,
                    turn_degrees=args.turn,
                    focus=args.focus,
                    page=args.page,
                    detail=args.detail,
                )
            else:
                scene = compose(
                    model, chosen, look, turn=turn, focus=args.focus, page=args.page
                )
                record = provenance(model, chosen, look, scene)
                if args.turn:
                    record["turn"] = args.turn
                if args.focus is not None:
                    record["focus"] = args.focus or scene.accent
            write(scene, folder, record, preview=scene.look)
            written.append(folder)
    print(json.dumps({"written": [str(p) for p in written]}, ensure_ascii=False))
    return 0
