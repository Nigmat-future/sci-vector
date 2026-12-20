"""Headless entry point for the Paper Harness Codex skill."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import import_module
from pathlib import Path
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / ".deps").is_dir():
    import site

    # Process wheel-specific search paths, including the Windows COM bridge.
    site.addsitedir(str(ROOT / ".deps"))
    sys.path.insert(0, str(ROOT / ".deps"))


def doctor():
    from importlib.metadata import version

    status = {
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "packages": {},
    }
    bad = []
    if sys.version_info < (3, 11):
        bad.append("Use Python 3.11 or newer.")
    for mod, name in (
        ("resvg_py", "resvg-py"),
        ("pptx", "python-pptx"),
        ("pydantic", "pydantic"),
        ("fontTools", "fonttools"),
        ("pypdf", "pypdf"),
        ("reportlab", "reportlab"),
        ("numpy", "numpy"),
        ("PIL", "Pillow"),
        ("cv2", "opencv-python"),
    ):
        try:
            obj = import_module(mod)
            if mod == "pydantic" and not hasattr(obj, "model_validator"):
                raise ImportError("Pydantic 2 is required.")
            status["packages"][name] = getattr(obj, "__version__", None) or version(
                name
            )
        except (OSError, ImportError) as e:
            bad.append(f"{mod}: {e}")
    try:
        from harness.scene import typeface

        status["fonts"] = {family: typeface(family)[1] for family in ("sans", "serif")}
        try:
            status["fonts"]["cjk"] = typeface("cjk")[1]
        except ValueError:
            status["fonts"]["cjk"] = "not installed (optional)"
    except (ValueError, ImportError, OSError) as e:
        bad.append(str(e))
    status["desktop_verification"] = "optional, requires Windows PowerPoint and pywin32"
    status["errors"] = bad
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 2 if bad else 0


def main(argv=None):
    from harness.cli import register, run

    tool = argparse.ArgumentParser(description=__doc__)
    register(root_parser=tool)
    args = sys.argv[1:] if argv is None else argv
    if args == ["doctor"]:
        return doctor()
    tool.epilog = "Run python scripts/paper_harness.py doctor to inspect the local Python environment."
    try:
        return run(tool.parse_args(args))
    except (
        ValueError,
        TypeError,
        OSError,
        ImportError,
        RuntimeError,
        KeyError,
        BadZipFile,
    ) as exc:
        print(f"paper-harness: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
