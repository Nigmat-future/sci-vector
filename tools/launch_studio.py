"""Double-click entry point for the optional desktop bundle."""

import argparse
import sys
from multiprocessing import freeze_support
from pathlib import Path


def main() -> int:

    for output in (sys.stdout, sys.stderr):
        if hasattr(output, "reconfigure") and not output.isatty():
            output.reconfigure(encoding="utf-8")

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
    args = parser.parse_args()
    print("Sci Vector  /  Keep this window open while editing. Ctrl+C to quit.")
    return serve(args.workspace, args.port, not args.no_browser)


if __name__ == "__main__":
    freeze_support()
    raise SystemExit(main())
