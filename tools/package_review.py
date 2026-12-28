"""Prepare a local review bundle from the same checkout as the gallery engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from shutil import copyfile, copytree
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "sci-vector"
WEB = ROOT / "docs/play"


def skill_files():
    yield SKILL / "SKILL.md"
    yield SKILL / "requirements.txt"
    for name, extensions in [
        ("agents", {".yaml"}),
        ("references", {".md", ".txt", ".jpg"}),
        (
            "scripts",
            {
                ".py",
                ".pyw",
                ".html",
                ".js",
                ".css",
                ".woff2",
                ".svg",
                ".webp",
                ".txt",
                ".json",
            },
        ),
    ]:
        for p in sorted((SKILL / name).rglob("*")):
            if p.suffix in extensions and p.is_file() and not p.is_symlink():
                yield p


def check_engine():
    with ZipFile(WEB / "engine.pyz") as engine:
        expected = {
            "structures/" + f.name for f in (SKILL / "scripts/structures").glob("*.py")
        }
        if not expected <= set(engine.namelist()):
            raise ValueError("Missing structure modules. Rebuild the browser engine.")
        for item in engine.namelist():
            source = ROOT / "tools" if "/" not in item else SKILL / "scripts"
            if (source / item).read_text(encoding="utf-8") != engine.read(
                item
            ).decode():
                raise ValueError(
                    f"{item} differs. Run tools/build_molecules.py --engine-only."
                )


def build(folder: Path):
    check_engine()
    sys.path.insert(0, str(SKILL / "scripts"))
    from harness.delivery import new_output

    with new_output(folder) as target:
        with ZipFile(target / "sci-vector.zip", "x", ZIP_DEFLATED) as archive:
            for path in skill_files():
                archive.write(path, path.relative_to(ROOT))
            archive.write(ROOT / "LICENSE", "LICENSE")
        copytree(WEB, target / "docs/play")
        (target / "tools").mkdir()
        copyfile(ROOT / "tools/preview_site.py", target / "tools/preview_site.py")
        for name in ("LICENSE", "CREDITS.md"):
            copyfile(ROOT / name, target / name)
        version = json.loads((SKILL / "scripts/version.json").read_bytes())["version"]
        for name in (
            "browser.md",
            f"v{version}.md",
            "chemistry.md",
            "structures.md",
            "exploded.md",
            "composition.md",
            "studio.md",
            "connections.md",
        ):
            copyfile(ROOT / "docs" / name, target / "docs" / name)
        for name in ("membrane.json", "leaf.json"):
            dest = target / "examples/composition" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            copyfile(ROOT / "examples/composition" / name, dest)
        (target / "Open gallery.cmd").write_text(
            '@echo off\ncd /d "%~dp0"\npython "tools\\preview_site.py"\nif errorlevel 1 pause\n',
            encoding="ascii",
        )
        (target / "Open Studio.cmd").write_text(
            '@echo off\ncd /d "%~dp0"\npython "tools\\preview_site.py" --studio --port 8736\nif errorlevel 1 pause\n',
            encoding="ascii",
        )
        (target / "Read me.txt").write_text(
            "Sci Vector local review build\n\n"
            "Extract the entire folder. Use Python 3.11 and run python tools/preview_site.py --studio --port 8736.\n"
            "Windows users can double-click Open Studio.cmd. The local server stops after four hours.\n"
            "Use Projects to enable local recovery. Return in the same browser profile on the same port.\n"
            "Download a private project before changing device, address or browser. It is unencrypted.\n"
            "The gallery includes complete editable examples. Choose Remix to edit a copy.\n"
            "For a private file, choose Open graph. AI editing has a separate entry point.\n"
            "Save a graph before closing the editor. Read CREDITS.md before reusing material.\n"
            "For updates visit https://github.com/Nigmat-future/sci-vector/releases/latest. Keep the same browser profile, host and port 8736.\n"
            "The separate skill archive is for review and does not update your installation.\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
