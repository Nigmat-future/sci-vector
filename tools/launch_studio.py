"""Double-click entry point for the optional desktop bundle."""

import argparse
import sys
from multiprocessing import freeze_support
from pathlib import Path


def main() -> int:
    if not getattr(sys, "frozen", False):
        sys.path.insert(
            0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts")
        )

    for output in (sys.stdout, sys.stderr):
        if hasattr(output, "reconfigure") and not output.isatty():
            output.reconfigure(encoding="utf-8")

    if sys.argv[1:] == ["--self-test"]:
        import json
        import tempfile

        from bootstrap import DESKTOP, VERSION
        from harness.exports import svg_text
        from harness.graph import Graph
        from studio.plate import specimen
        from studio.service import ASSETS, application
        from updates.archive import VERSIONS

        with tempfile.TemporaryDirectory() as work:
            app = application(Path(work))
            if not app.routes or not (ASSETS / "updates.js").is_file():
                raise RuntimeError("Incomplete Studio.")
            if getattr(sys, "frozen", False) and any(
                json.loads((DESKTOP / name).read_bytes())["version"] != VERSION
                for name in VERSIONS
            ):
                raise RuntimeError("Mismatched application files.")
            if "<svg" not in svg_text(Graph.model_validate(specimen()).scene()):
                raise RuntimeError("Cannot draw a test figure.")
        print(VERSION)
        return 0
    if getattr(sys, "frozen", False):
        from updates.swap import ROOT, incomplete

        if incomplete(ROOT):
            print(
                "Update pending. Close Studio and run Recover Sci Vector.cmd beside the program folder.",
                file=sys.stderr,
            )
            return 2
    if sys.argv[1:2] == ["--skill"]:
        import bootstrap

        return bootstrap.installed()
    if sys.argv[1:2] == ["--cli"]:
        from sci_vector import main as cli

        del sys.argv[1]
        return cli()
    if sys.argv[1:2] == ["--install-skill"]:
        import bootstrap

        sys.argv[1] = "install"
        return bootstrap.entry()
    from studio.service import serve

    parser = argparse.ArgumentParser(description="Sci Vector · local figure studio")
    parser.add_argument("--workspace", type=Path, default=Path.home() / "Sci Vector")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--resume", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    print("Sci Vector  /  Keep this window open while editing. Ctrl+C to quit.")
    return serve(
        args.workspace,
        args.port,
        not args.no_browser and not args.resume,
        resume=args.resume,
    )


if __name__ == "__main__":
    freeze_support()
    raise SystemExit(main())
