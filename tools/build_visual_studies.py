"""Build the fixed web plates from Studio's renderer and native PowerPoint exports."""

import argparse
import gzip
import json
import re
import sys
from io import BytesIO
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import get_args
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "sci-vector/scripts"
PLAY = ROOT / "docs/play"
sys.path.insert(0, str(SCRIPTS))

from studio import moire
from studio import section_series as sections
from studio.section_plate import Finish


def packed(path, data):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    path.write_bytes(gzip.compress(payload, compresslevel=6, mtime=0))


def build_moire():
    for ext in ("js", "css"):
        name = f"moire-plate.{ext}"
        copyfile(SCRIPTS / "studio/web" / name, PLAY / name)
    # The template contains only XML. The browser changes the upper group rotation
    # and the angle in the notes, then uses the site's existing ZIP writer.
    book = Presentation(BytesIO(moire.powerpoint(5)))
    for rel in list(book.part.rels.values()):
        if rel.reltype == RT.PRINTER_SETTINGS:
            book.part.drop_rel(rel.rId)
    template = BytesIO()
    book.save(template)
    with ZipFile(template) as archive:
        parts = {n: archive.read(n).decode("utf8") for n in archive.namelist()}
    slide = "ppt/slides/slide1.xml"
    notes = "ppt/notesSlides/notesSlide1.xml"
    for name, source, placeholder in (
        (slide, 'rot="300000"', 'rot="{rotation}"'),
        (notes, "Exported at 5.0°", "Exported at {angle}°"),
    ):
        if parts[name].count(source) != 1:
            raise ValueError(f"Unexpected moiré template in {name}")
        parts[name] = parts[name].replace(source, placeholder)
    packed(PLAY / "moire.svz", parts)
    (PLAY / "moire-model.json").write_text(
        json.dumps(moire.model(), indent=2) + "\n", encoding="utf8"
    )


def build_sections():
    dest = PLAY / "section-plates"
    dest.mkdir(exist_ok=True)
    finishes = get_args(Finish)
    for name in sections.CUTS:
        # Save common SVG path data just once per cut. Each style can be restored
        # byte for byte, including its own strokes, hatching and live labels.
        paths, styles = {}, {}
        for finish in finishes:
            print(name, finish, flush=True)
            with TemporaryDirectory() as tmp:
                folder = Path(tmp) / "print"
                sections.export(
                    folder, sections.Delivery(expected=1, asset=name, finish=finish)
                )
                copyfile(folder / f"vesicle-{name}.pdf", dest / f"{name}-{finish}.pdf")
                svg = (folder / f"vesicle-{name}.svg").read_text("utf8")
                chunks = re.split(r'( d="[^"]+")', svg)
                for i in range(1, len(chunks), 2):
                    chunks[i] = paths.setdefault(chunks[i], len(paths))
                styles[finish] = chunks
        frame = sections.describe(name, sections.render(name))
        packed(
            dest / f"{name}.svz",
            {"frame": frame, "paths": list(paths), "styles": styles},
        )
    for finish in finishes:
        print("slides", finish, flush=True)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "slides"
            sections.export(
                folder, sections.Delivery(expected=1, asset="deck", finish=finish)
            )
            # Strip ZIP timestamps so rebuilding the same slides produces a clean diff.
            with (
                ZipFile(folder / "vesicle-sections.pptx") as source,
                ZipFile(dest / f"{finish}.pptx", "w") as deck,
            ):
                for item in source.namelist():
                    deck.writestr(ZipInfo(item), source.read(item), ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("sections", "moire"))
    only = parser.parse_args().only
    if only != "sections":
        build_moire()
    if only != "moire":
        build_sections()
