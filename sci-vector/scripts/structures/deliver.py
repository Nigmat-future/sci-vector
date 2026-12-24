"""Find a coordinate file, draw it and write the editable set with its sources."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from harness.scene import Box, Scene

from .cif import Model, StructureError, read
from .library import RECIPES, Recipe, choose, prepare, recipe
from .looks import PAPER, draw

SOURCE = "https://files.rcsb.org/download/{}.cif"


def urlopen(*args, **kwargs):
    """The browser passes a local file and needs no network stack."""
    from urllib.request import urlopen as fetch

    return fetch(*args, **kwargs)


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
    import ssl
    from urllib.request import Request

    import certifi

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
    model: Model, chosen: Recipe | None, look: str = "auto", *, side=1200, turn=None
) -> Scene:
    automatic = look == "auto"
    look = choose(model, chosen, look)
    if chosen and chosen.preferred == "ribbon" and look != "ribbon":
        # A fold recipe must not change the original surface views of a PDB ID.
        chosen = None
    title = chosen.label if chosen else model.title[:120]
    scene = Scene(side, side, f"{title} ({model.id})")
    subject = prepare(model, chosen, turn=turn, trace=look == "ribbon")
    scene.look = look
    draw(scene, subject, look, Box(0, 0, side, side))
    if not drawn(scene):
        if automatic and look == "ribbon":
            return compose(model, chosen, "cutout", side=side, turn=turn)
        raise StructureError(
            f"No visible parts for {look}. Try a different look or view."
        )
    return scene


def drawn(scene: Scene) -> list[str]:
    """Name the objects that are visible. Fully hidden parts have no layer."""
    names = (
        re.sub(r"^Section \d+, ", "", v.label) for v in scene.layers if v.role == "node"
    )
    return list(dict.fromkeys(names))


def provenance(model: Model, chosen: Recipe | None, look: str, scene: Scene) -> dict:
    look = getattr(scene, "look", look)
    if chosen and chosen.preferred == "ribbon" and look != "ribbon":
        chosen = None
    if look == "ribbon":
        description = (
            "Backbone ribbons. Short turns are loops. Secondary structure uses "
            "deposited ranges where available and geometry otherwise. "
            "Ligand bonds are inferred from distances."
        )
    elif model.weight > 1:
        description = "Smoothed envelope from weighted backbone sites. Schematic only."
    else:
        description = (
            "Gaussian envelope of deposited heavy atoms. Schematic, not to be measured."
        )
    return {
        "pdb": model.id,
        "title": model.title,
        "doi": model.doi,
        "source": SOURCE.format(model.id),
        "look": look,
        "assembly": chosen.assembly if chosen else "1",
        "drawn": drawn(scene),
        "note": chosen.note if chosen else "",
        "surface": description,
    }


def write(scene: Scene, folder: Path, record: dict, *, preview=None) -> None:
    """Write SVG, PPTX, PDF and PNG, the source record and a preview on paper."""
    from harness.exports import write_set
    from studio.document import save_scene

    write_set(scene, folder)
    save_scene(scene, folder / "graph.json")
    (folder / "source.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if preview:
        (folder / "preview.png").write_bytes(on_paper(scene, preview))


def on_paper(scene: Scene, look: str, width=1200) -> bytes:
    """Render with the page colour of a look. The delivered art stays transparent."""
    from harness.exports import render_png, svg_text

    look = getattr(scene, "look", look) if look == "auto" else look
    page = Scene(scene.w, scene.h, scene.title)
    if look != "darkfield":
        page.layer("paper", "extra", "Paper").rect(
            Box(0, 0, scene.w, scene.h), PAPER[look]
        )
    page.layers += scene.layers
    return bytes(render_png(svg_text(page), width))


__all__ = ["RECIPES", "compose", "locate", "on_paper", "provenance", "resolve", "write"]
