"""Sync the crystal editor. Optionally build a standalone Cloudflare Pages ZIP."""

import argparse
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sci-vector/scripts/studio/web/crystal"


def build(play: Path) -> None:
    target = play / "crystal"
    target.mkdir(exist_ok=True, parents=True)
    for item in SOURCE.iterdir():
        if item.suffix in {".js", ".css"}:
            copyfile(item, target / item.name)


def pages(play: Path, output: Path) -> None:
    """Only the browser app, a fixed COD endpoint and the distribution licence."""
    html = (play / "crystals.html").read_text(encoding="utf8")
    html = html.replace(" https://datasets-server.huggingface.co/rows", "")
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("index.html", html)
        archive.write(ROOT / "LICENSE", "LICENSE.txt")
        archive.write(ROOT / "tools/crystal_pages.mjs", "_worker.js")
        archive.write(ROOT / "tools/crystal_entry.js", "crystals.js")
        for name in (
            "crystals.css",
            "sign.svg",
            "icon.svg",
            "wordmark.svg",
            "drawing.js",
            "files.js",
            "pptx.js",
        ):
            archive.write(play / name, name)
        for item in sorted(SOURCE.iterdir()):
            if item.suffix in {".js", ".css"}:
                archive.write(item, "crystal/" + item.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=Path, help="Write a new Pages ZIP")
    args = parser.parse_args()
    site = ROOT / "docs/play"
    build(site)
    if args.pages:
        pages(site, args.pages)
