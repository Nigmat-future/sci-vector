"""Register without loading the geometry renderer at CLI startup."""

from pathlib import Path


def register(sub):
    p = sub.add_parser(
        "orbit",
        help="Sweep a spatial camera, light or section plane and export editable keyframes",
    )
    p.add_argument(
        "recipe", type=Path, help="Example name, local spatial JSON or scene folder"
    )
    p.add_argument("-o", "--out", type=Path, required=True, help="New output directory")
    p.add_argument(
        "--turn",
        type=float,
        help="Signed camera travel in degrees (90 if no other motion)",
    )
    p.add_argument(
        "--elevation-to", type=float, help="Final camera elevation in degrees"
    )
    p.add_argument(
        "--light-turn", type=float, default=0, help="Signed light travel in degrees"
    )
    p.add_argument(
        "--cut-plane", type=int, default=1, help="Plane to sweep, numbered from 1"
    )
    p.add_argument(
        "--cut-from", type=float, help="Initial offset of the selected plane"
    )
    p.add_argument("--cut-to", type=float, help="Final offset of the selected plane")
    p.add_argument(
        "--finish", help="Override the scene finish, preserving individual finishes"
    )
    p.add_argument("--frames", type=int, default=24, help="Distinct samples, 3 to 96")
    p.add_argument(
        "--keys",
        type=int,
        default=3,
        help="Editable views, 2 to 12 and at most --frames",
    )
    p.add_argument("--fps", type=int, default=12, help="Frames per second, 1 to 30")
    p.add_argument(
        "--size", type=int, default=720, help="Preview long edge, 240 to 1200 pixels"
    )
    p.add_argument(
        "--linear", action="store_true", help="Use constant speed for a partial sweep"
    )
    p.add_argument(
        "--mp4",
        action="store_true",
        help="Also encode a silent H.264 preview using ffmpeg",
    )
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--draft", action="store_true", help="Use draft sampling for keyframes too"
    )
    group.add_argument(
        "--full", action="store_true", help="Use final sampling for every frame"
    )


def run(args):
    from .flight import Plan, load
    from .output import build

    options = Plan(**{k: getattr(args, k) for k in Plan.model_fields})
    report = build(load(args.recipe), options, args.out)
    print(args.out / "index.html")
    print(args.out / "keyframes.pptx")
    if report["never_clear"]:
        print(
            "Hidden or too small in all preview frames: "
            + ", ".join(report["never_clear"])
        )
    if report["edge_frames"]:
        print(
            "Check subject edges in frames: "
            + ", ".join(map(str, report["edge_frames"]))
        )
    return 0
