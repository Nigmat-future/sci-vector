"""Register the exploded view command with the existing argument parser."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "explode", help="Pull a solved assembly apart along one axis, layer by layer"
    )
    parser.add_argument(
        "source",
        nargs="?",
        help="Recipe name from --list, recipe file, PDB ID or local mmCIF file",
    )
    parser.add_argument("-o", "--out", type=Path, help="New output folder")
    parser.add_argument("--list", action="store_true", help="Show the curated recipes")
    parser.add_argument(
        "--layers", action="store_true", help="Print the layers and draw nothing"
    )
    parser.add_argument(
        "--names-json",
        type=Path,
        help="JSON array of layer names in top-to-bottom order. Leave an item blank to keep its label.",
    )
    parser.add_argument(
        "--assembly", default="1", help="Biological assembly of a PDB ID or file"
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Work at half the resolution, for a quick look",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Move and save a copy in desktop PowerPoint",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Use local and cached files only"
    )


def run(args: argparse.Namespace) -> int:
    from structures.cif import StructureError

    from . import library

    if args.list:
        print(json.dumps({"recipes": library.names()}, indent=2))
        return 0
    if not args.source:
        raise StructureError("Supply a recipe name, a PDB ID or a file.")
    if not args.layers:
        if not args.out:
            raise StructureError("Supply a new output folder with --out.")
        if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
            raise StructureError(f"{args.out} is not empty. Supply a new folder.")
    names = None
    if args.names_json:
        if args.names_json.stat().st_size > 65536:
            raise StructureError("Use a layer-name file up to 64 KiB.")
        names = json.loads(args.names_json.read_text(encoding="utf-8-sig"))
        if not isinstance(names, list):
            raise StructureError("Use a JSON array of layer names.")
    stack = library.find(
        args.source, assembly=args.assembly, offline=args.offline, layer_names=names
    )
    layers = library.describe(stack)
    if args.layers:
        print(
            json.dumps(
                dict(title=stack.title, layers=layers), ensure_ascii=False, indent=2
            )
        )
        return 0
    from .deliver import write

    report = write(
        stack,
        args.out,
        scale=1.0 if args.draft else 2.0,
        verify=args.verify,
        say=lambda text: print(text, file=sys.stderr, flush=True),
    )
    result = dict(written=str(args.out), layers=layers, checks=report["metrics"])
    if "office" in report:
        result["office"] = report["office"]
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
