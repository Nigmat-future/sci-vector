"""Find a coordinate file, draw it and write the editable set with its sources."""

from __future__ import annotations

import json
import os
import re
import ssl
from pathlib import Path
from urllib.request import Request, urlopen

import certifi
from harness.exports import render_png, svg_text, write_set
from harness.scene import Box, Scene

from .cif import Model, StructureError, read
from .library import RECIPES, Recipe, prepare, recipe
from .looks import PAPER, draw

SOURCE = "https://files.rcsb.org/download/{}.cif"


def cache() -> Path:
    """Downloaded coordinates stay outside the repository."""
    custom = os.environ.get("SCIVECTOR_STRUCTURES")
    return Path(custom) if custom else Path.home() / ".cache/sci-vector/structures"


def locate(source: str, *, offline=False) -> Path:
    """Return a local file. A four-character PDB ID is downloaded once and cached."""
    path = Path(source)
    if path.is_file():
        return path
    if not re.fullmatch(r"[0-9][A-Za-z0-9]{3}", source):
        raise StructureError(f"{source} is neither a file nor a four-character PDB ID.")
    path = cache() / f"{source.upper()}.cif"
    if path.is_file():
        return path
    if offline:
        raise StructureError(f"{source.upper()} is not in {path.parent}.")
    request = Request(
        SOURCE.format(source.upper()), headers={"User-Agent": "structure-fetch/1.0"}
    )
    # The bundled roots also work where the system certificate store is damaged.
    context = ssl.create_default_context(cafile=certifi.where())
    with urlopen(request, timeout=90, context=context) as reply:
        data = reply.read()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_bytes(data)
    part.replace(path)
    return path


def resolve(source: str, *, offline=False) -> tuple[Model, Recipe | None]:
    """Accept a library name, a PDB ID or a local mmCIF file."""
    try:
        chosen = recipe(source)
    except StructureError:
        if not Path(source).is_file() and not re.fullmatch(
            r"[0-9][A-Za-z0-9]{3}", source
        ):
            raise
        chosen = None
    return read(locate(chosen.pdb if chosen else source, offline=offline)), chosen


def compose(
    model: Model, chosen: Recipe | None, look: str, *, side=1200, turn=None
) -> Scene:
    title = chosen.label if chosen else model.title[:120]
    scene = Scene(side, side, f"{title} ({model.id})")
    draw(scene, prepare(model, chosen, turn=turn), look, Box(0, 0, side, side))
    return scene


def drawn(scene: Scene) -> list[str]:
    """Name the objects that are visible. Fully hidden parts have no layer."""
    names = (
        re.sub(r"^Section \d+, ", "", v.label) for v in scene.layers if v.role == "node"
    )
    return list(dict.fromkeys(names))


def provenance(model: Model, chosen: Recipe | None, look: str, scene: Scene) -> dict:
    return {
        "pdb": model.id,
        "title": model.title,
        "doi": model.doi,
        "source": SOURCE.format(model.id),
        "look": look,
        "assembly": chosen.assembly if chosen else "1",
        "drawn": drawn(scene),
        "note": chosen.note if chosen else "",
        "surface": "Gaussian envelope of deposited heavy atoms. Schematic, not to be measured.",
    }


def write(scene: Scene, folder: Path, record: dict, *, preview=None) -> None:
    """Write SVG, PPTX, PDF and PNG, the source record and a preview on paper."""
    write_set(scene, folder)
    (folder / "source.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if preview:
        (folder / "preview.png").write_bytes(on_paper(scene, preview))


def on_paper(scene: Scene, look: str, width=1200) -> bytes:
    """Render with the page colour of a look. The delivered art stays transparent."""
    page = Scene(scene.w, scene.h, scene.title)
    if look != "darkfield":
        page.layer("paper", "extra", "Paper").rect(
            Box(0, 0, scene.w, scene.h), PAPER[look]
        )
    page.layers += scene.layers
    return bytes(render_png(svg_text(page), width))


__all__ = ["RECIPES", "compose", "locate", "on_paper", "provenance", "resolve", "write"]
