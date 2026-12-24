"""Register the offline publication command with the existing argument parser."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def register(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    parser = subparsers.add_parser(
        "publish", help="Preflight and export a figure at its final print dimensions"
    )
    parser.add_argument(
        "input", nargs="?", type=Path, help="Scene graph or Studio project"
    )
    parser.add_argument("-o", "--out", type=Path, help="New output folder")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--list-profiles", action="store_true", help="Show rules and source links"
    )
    mode.add_argument(
        "--preflight-only", action="store_true", help="Print checks without writing"
    )
    mode.add_argument(
        "--compare", action="store_true", help="Check this figure against every preset"
    )
    parser.add_argument(
        "--profile", default="single", help="Preset id from --list-profiles"
    )
    parser.add_argument("--width-mm", type=float, help="Printed canvas width in mm")
    parser.add_argument("--dpi", type=int, help="PNG and TIFF resolution, 72–2400")
    parser.add_argument(
        "--color-mode", type=str.upper, choices=["RGB", "CMYK"], help="TIFF mode"
    )
    parser.add_argument(
        "--icc", dest="icc_path", type=Path, help="Local CMYK output ICC profile"
    )
    parser.add_argument("--max-height-mm", type=float)
    parser.add_argument("--min-font-pt", type=float)
    parser.add_argument("--max-font-pt", type=float)
    parser.add_argument("--min-line-pt", type=float)
    parser.add_argument(
        "--min-contrast", type=float, help="Minimum text contrast ratio"
    )
    parser.add_argument(
        "--min-cvd-delta-e", type=float, help="Simulated ΔE76 review threshold"
    )


def run(args: argparse.Namespace) -> int:
    from . import preflight, profiles, publish
    from .profile import Profile, PublicationError

    if args.list_profiles:
        print(json.dumps(profiles(), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    if not args.input:
        raise PublicationError("Supply a scene graph or Studio project.")
    if (args.preflight_only or args.compare) and args.out:
        raise PublicationError("This check writes to stdout. Omit --out.")
    if args.compare:
        from studio.document import load_scene

        from .checks import compare

        rows = compare(load_scene(args.input))
        print(json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    if not args.preflight_only and not args.out:
        raise PublicationError("Supply a new output folder with --out.")
    from studio.document import load_scene

    overrides = {
        k: v
        for k, v in vars(args).items()
        if k in Profile.model_fields and v is not None
    }
    profile = Profile.model_validate({"id": args.profile, **overrides})
    scene = load_scene(args.input)
    report = (
        preflight(scene, profile)
        if args.preflight_only
        else publish(scene, args.out, profile)
    )
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 3 if report["status"] == "blocked" else 0
