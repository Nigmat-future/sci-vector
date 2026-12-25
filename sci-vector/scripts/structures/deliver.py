"""Find a coordinate file, draw it and write the editable set with its sources."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from harness.scene import Box, Scene

from .cif import Model, StructureError, read
from .common import PAPER
from .library import RECIPES, Recipe, choose, prepare, recipe
from .looks import GROUNDED, draw, page_of, tones_of

SOURCE = "https://files.rcsb.org/download/{}.cif"
# What the marks of a look stand for, where the general sentence is not enough.
SURFACES = {
    "layered": "Each stack of sheets is the visible outline of one chain with contour "
    "steps of a smoothed envelope of its deposited atoms. The number and height of the "
    "steps carry no measurement.",
    "porcelain": "Nested tones are level sets of studio light on a smoothed envelope of "
    "the deposited atoms. Reflections and shadows are drawn for effect.",
    "facets": "Flat facets span corners placed on a smoothed envelope of the deposited "
    "atoms. Their size, roughness and sparkle are decorative.",
    "pattern": "Each piece of cloth is the visible outline of one chain from a smoothed "
    "envelope of the deposited atoms. The printed motif only tells chains apart.",
    "embroidery": "Stitches fill the visible outline of each chain's smoothed surface "
    "and take their tone from its light. A stitch is not an atom, residue or bond.",
    "atoms": "Each disc is a deposited atom at its van der Waals radius. In large "
    "assemblies and models with one point per residue it is a group of atoms, a residue "
    "or a run of residues, at the size of a ball that holds as many atoms.",
    "mesh": "The net is a smoothed envelope of the deposited atoms, not experimental "
    "density. The bold line is a smoothed path through the CA or P positions. Crowded "
    "chains show only their nearest stretches.",
    "bricks": "Each block fills lattice cells where the deposited atoms of one chain are "
    "dense. Blocks show the volume of a chain at the size of a cell, not residues.",
}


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
    model: Model,
    chosen: Recipe | None,
    look: str = "auto",
    *,
    side=1200,
    turn=None,
    focus=None,
    page=None,
) -> Scene:
    """Draw one structure. `focus` and `page` are described in `looks.draw`."""
    automatic = look == "auto"
    page = page or (chosen.page if chosen else "red")
    look = choose(model, chosen, look)
    if chosen and chosen.preferred == "ribbon" and look != "ribbon":
        # A fold recipe must not change the original surface views of a PDB ID.
        chosen = None
    title = chosen.label if chosen else model.title[:120]
    scene = Scene(side, side, f"{title} ({model.id})")
    subject = prepare(model, chosen, turn=turn, trace=look == "ribbon")
    subject.page = page
    scene.look = look
    scene.page, scene.tones = page_of(look, subject), tones_of(look, subject)
    scene.parts = {p.label: scene.tones[p.tone] for p in subject.parts}
    scene.accent = [p.label for p in subject.parts if p.key in subject.accent]
    draw(scene, subject, look, Box(0, 0, side, side), focus=focus)
    if not drawn(scene):
        if automatic and look == "ribbon":
            return compose(
                model, chosen, "cutout", side=side, turn=turn, focus=focus, page=page
            )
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
    elif look in SURFACES:
        description = SURFACES[look] + " Schematic, not to be measured."
        if model.weight > 1:
            description += " Drawn from weighted backbone sites."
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
    if look not in GROUNDED:
        page.layer("paper", "extra", "Paper").rect(
            Box(0, 0, scene.w, scene.h), PAPER[look]
        )
    page.layers += scene.layers
    return bytes(render_png(svg_text(page), width))


__all__ = ["RECIPES", "compose", "locate", "on_paper", "provenance", "resolve", "write"]
