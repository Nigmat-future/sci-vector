"""Package the drawing engine and the ready specimens for the molecule page."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs" / "play"
# Only what a drawing needs. Add a module here when the engine imports it.
MODULES = {
    "harness": ("__init__", "scene", "exports", "graph", "jobs"),
    "structures": None,  # the whole package
}
SHELF = (
    ("1AOI", "Nucleosome", "layered"),
    ("1IGT", "Antibody", "pattern"),
    ("1BL8", "Ion channel", "darkfield"),
    ("6VXX", "Spike", "porcelain"),
    ("1A3N", "Hemoglobin", "poster"),
    ("1EHZ", "Transfer RNA", "facets"),
    ("1EMA", "GFP", "ribbon"),
    ("1UBQ", "Ubiquitin", "mesh"),
)


def package(scripts: Path) -> Path:
    """Write a reproducible archive of the Python sources."""
    path = SITE / "engine.pyz"
    sources = {"page_engine.py": ROOT / "tools" / "page_engine.py"}
    for name, only in MODULES.items():
        folder = scripts / name
        for file in sorted(folder.glob("*.py")):
            if only is None or file.stem in only:
                sources[f"{name}/{file.name}"] = file
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=9) as out:
        for name, file in sorted(sources.items()):
            text = file.read_text(encoding="utf-8").replace("\r\n", "\n")
            info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            out.writestr(info, text)
    return path


def specimens(scripts: Path, only: list[str]) -> None:
    sys.path[:0] = [str(scripts), str(ROOT / "tools")]
    import page_engine
    from harness.exports import render_png
    from structures.deliver import locate

    folder = SITE / "molecules"
    folder.mkdir(exist_ok=True)
    looks = page_engine.looks()
    listing = {
        "shelf": [{"id": i, "name": n, "look": k} for i, n, k in SHELF],
        "looks": looks,
    }
    (folder / "shelf.json").write_text(
        json.dumps(listing, indent=1) + "\n", encoding="utf-8"
    )
    for pdb, name, favourite in SHELF:
        if only and pdb not in only:
            continue
        path = str(locate(pdb))
        for look, _ in looks:
            data = page_engine.draw(path, pdb, look).encode()
            target = folder / f"{pdb.lower()}-{look}.svz"
            target.write_bytes(gzip.compress(data, 9, mtime=0))
            print(
                name,
                look,
                len(data) // 1024,
                "KB,",
                target.stat().st_size // 1024,
                "KB packed",
                flush=True,
            )
            if look == favourite:
                thumb = folder / f"{pdb.lower()}.png"
                art = json.loads(data)
                thumb.write_bytes(
                    render_png(page_engine.card(art["graph"], art["page"]), 320)
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scripts", type=Path, default=ROOT / "sci-vector" / "scripts")
    parser.add_argument("--engine-only", action="store_true")
    parser.add_argument("only", nargs="*", help="PDB IDs to redraw")
    args = parser.parse_args()
    print(package(args.scripts).stat().st_size // 1024, "KB engine")
    if not args.engine_only:
        specimens(args.scripts, args.only)
