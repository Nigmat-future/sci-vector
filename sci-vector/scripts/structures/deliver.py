"""Find a coordinate file, draw it and write the editable set with its sources."""

from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError

from harness.scene import Box, Scene

from .cif import Model, StructureError, read
from .common import PAPER
from .library import RECIPES, Recipe, choose, prepare, recipe
from .looks import GROUNDED, draw, page_of, tones_of

SOURCE = "https://files.rcsb.org/download/{}.cif"
PDB_ID = re.compile(r"[0-9][a-z0-9]{3}|pdb_[a-z0-9]{8}", re.IGNORECASE | re.ASCII)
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
    """Import network support only when a public structure is explicitly fetched."""
    from urllib.request import urlopen as fetch

    return fetch(*args, **kwargs)


def cache() -> Path:
    """Downloaded coordinates stay outside the repository."""
    custom = os.environ.get("SCIVECTOR_STRUCTURES")
    return Path(custom) if custom else Path.home() / ".cache/sci-vector/structures"


def _accession(source: str) -> tuple[str, str]:
    """Canonical download name and a cache key shared by legacy/extended IDs."""
    if not PDB_ID.fullmatch(source):
        raise StructureError("Enter a PDB ID such as 6X18 or pdb_00006X18.")
    code = source.upper()
    if len(code) == 4:
        return code, code
    code = "pdb_" + code[4:]
    return code, code[-4:] if re.fullmatch(r"pdb_0000[0-9]...", code) else code


def _download(request, out, key, limit, checkpoint):
    import ssl

    import certifi

    context = ssl.create_default_context(cafile=certifi.where())
    too_big = f"{key} exceeds the {limit:,}-byte limit. Open a smaller local mmCIF."
    try:
        with urlopen(request, timeout=15, context=context) as reply:
            size = getattr(reply, "headers", {}).get("Content-Length")
            size = int(size) if size and str(size).isdigit() else None
            if size is not None and size > limit:
                raise StructureError(too_big)
            receive = getattr(reply, "read1", reply.read)
            total = f" / {size:,}" if size else ""
            while chunk := receive(64 * 1024):
                count = out.tell() + len(chunk)
                if count > limit:
                    raise StructureError(too_big)
                out.write(chunk)
                checkpoint(f"Downloading {key} · {count:,}{total} bytes…")
            if size is not None and size != out.tell():
                raise StructureError(
                    "Incomplete RCSB download. Retry or open a local mmCIF."
                )
    except HTTPError as exc:
        exc.close()
        if exc.code in (404, 410):
            raise StructureError(
                f"RCSB has no entry for {key}. Check the ID or open a local mmCIF."
            ) from exc
        raise StructureError(
            f"RCSB returned HTTP {exc.code}. Retry or open a local mmCIF."
        ) from exc
    except (OSError, HTTPException) as exc:
        raise StructureError(
            "Could not download from RCSB. Check your connection or open a local mmCIF."
        ) from exc
    out.seek(0)
    header = out.readline(128).strip().decode("ascii", "replace")
    if not (
        header.lower().startswith("data_")
        and PDB_ID.fullmatch(header[5:])
        and _accession(header[5:])[1] == key
    ):
        raise StructureError(f"RCSB did not return the requested mmCIF for {key}.")


def fetch_pdb(
    source: str, *, checkpoint=lambda stage: None, max_bytes=72_000_000, offline=False
) -> Path:
    """Only an explicit ID may use this network path. Never interpret it as a file."""
    from urllib.request import Request

    code, key = _accession(source)
    path = cache() / f"{key}.cif"
    too_big = (
        f"{code} exceeds the {max_bytes:,}-byte limit. Open a smaller local mmCIF."
    )
    if path.is_file():
        checkpoint(f"Using cached structure {code}…")
        if path.stat().st_size > max_bytes:
            raise StructureError(too_big)
        return path
    if offline:
        raise StructureError(f"{key} is not in {path.parent}.")
    checkpoint(f"Contacting RCSB for {code}…")
    request = Request(
        SOURCE.format(code), headers={"User-Agent": "structure-fetch/1.0"}
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    part = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as out:
            part = Path(out.name)
            _download(request, out, key, max_bytes, checkpoint)
        checkpoint(f"Saving {code} to the local cache…")
        part.replace(path)
    finally:
        if part is not None:
            part.unlink(missing_ok=True)
    return path


def locate(source: str, *, offline=False) -> Path:
    """Resolve a local coordinate path first. Only a valid PDB ID may be fetched."""
    path = Path(source)
    if path.is_file():
        return path
    if not PDB_ID.fullmatch(source):
        raise StructureError(f"{source} is neither a file nor a PDB ID.")
    return fetch_pdb(source, offline=offline)


def resolve(source: str, *, offline=False) -> tuple[Model, Recipe | None]:
    """Accept a library name, a PDB ID or a local mmCIF file."""
    try:
        chosen = recipe(source)
    except StructureError:
        if not Path(source).is_file() and not PDB_ID.fullmatch(source):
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
    info = None
    if chosen is None and (not model.polymer.all() or len(model.names) > 1):
        # A local CLI drawing uses the same automatic nonpolymer choices as
        # Studio. This path never queries external annotations.
        from .editor import recipe_for

        chosen, info = recipe_for(model, look=look)
    title = chosen.label if chosen else "Molecular structure"
    scene = Scene(side, side, f"{title} ({model.id})")
    subject = prepare(model, chosen, turn=turn, trace=look == "ribbon")
    subject.page = page
    scene.look = look
    scene.page, scene.tones = page_of(look, subject), tones_of(look, subject)
    scene.parts = {p.label: scene.tones[p.tone] for p in subject.parts}
    scene.accent = [p.label for p in subject.parts if p.key in subject.accent]
    draw(scene, subject, look, Box(0, 0, side, side), focus=focus)
    overlays = {part.key for part in subject.parts if part.overlay}
    if not any(
        layer.role == "node" and layer.id not in overlays for layer in scene.layers
    ):
        if automatic and look == "ribbon":
            if chosen and chosen.id == "projection":
                chosen = replace(chosen, preferred="cutout")
            return compose(
                model, chosen, "cutout", side=side, turn=turn, focus=focus, page=page
            )
        raise StructureError(
            f"No visible parts for {look}. Try a different look or view."
        )
    if info is not None:
        from .editor import _report

        _report(scene, info)
        scene.selection_info = info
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
    record = {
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
    if hasattr(scene, "selection_info"):
        record["warnings"] = scene.selection_info["warnings"]
        record["ligands"] = scene.selection_info["ligands"]
    return record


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


__all__ = [
    "RECIPES",
    "compose",
    "fetch_pdb",
    "locate",
    "on_paper",
    "provenance",
    "resolve",
    "write",
]
