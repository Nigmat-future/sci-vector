"""Reproducible molecular projections. Only the explicit fetch route accepts a PDB ID."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from fastapi import APIRouter
from harness.graph import Graph, Record, load_graph
from harness.sources import read_json, save_json
from pydantic import Field

from .history import index
from .jobs import checkpoint
from .library import Key, inside, install, project, snapshot
from .panels import StructureLook, _divide
from .state import Drawing, EditError, Sheet

Angle = Annotated[float, Field(ge=-360, le=360)]
Chain = Annotated[str, Field(min_length=1, max_length=80)]
Name = Annotated[str, Field(max_length=100)]


class Projection(Record):
    look: StructureLook = "auto"
    turn: tuple[Angle, Angle, Angle] = (0, 0, 0)
    ranges: str = Field(default="", max_length=4000)
    use_domains: bool = True
    ligands: tuple[Annotated[str, Field(min_length=1, max_length=16)], ...] | None = (
        Field(default=None, max_length=1024)
    )
    angle: Literal["fixed", "auto"] = "auto"
    pocket: str = Field(default="", max_length=200)
    grouping: Literal["chain", "entity"] = "chain"
    chains: tuple[Chain, ...] | None = Field(
        default=None, min_length=1, max_length=2048
    )


class Fetch(Record):
    pdb: str = Field(min_length=4, max_length=12)
    look: StructureLook = "auto"


class Redraw(Record):
    expected: int = Field(ge=1)
    settings: Projection


class Explode(Record):
    expected: int = Field(ge=1)
    draft: bool
    names: list[Name] = Field(default_factory=list, max_length=128)


def _read(path: Path):
    from structures.cif import read

    checkpoint("Reading the local mmCIF…")
    try:
        return read(path)
    except (IndexError, KeyError, UnicodeError, OverflowError) as exc:
        raise EditError("Check the atom records in this mmCIF file.") from exc


def _source(folder: Path, expected: int | None = None, *, crystal: bool = False):
    from .crystal import FORMAT

    if expected is not None and index(folder).head != expected:
        raise EditError("The source changed. Reopen its latest version first.")
    coordinates = inside(folder, "structure.cif")
    metadata = inside(folder, "structure.json")
    if not coordinates.is_file() or not metadata.is_file():
        raise EditError(
            "This project has no saved coordinates. Open the original mmCIF to redraw."
        )
    record = read_json(metadata)
    if (
        coordinates.stat().st_size > 72_000_000
        or sha256(coordinates.read_bytes()).hexdigest() != record["sha256"]
    ):
        raise EditError(
            "The stored coordinates changed. Open the original mmCIF again."
        )
    if (record.get("format") == FORMAT) != crystal:
        raise EditError("Open this project with its original structure controls.")
    return coordinates, record


def _publish(
    root, sheet, path, record, name, parent=None, expected=None, destination=None
):
    checkpoint("Saving a new project…")
    with install(root, sheet, name=name, destination=destination) as (stage, dest):
        copyfile(path, stage / "structure.cif")
        save_json(stage / "structure.json", record)
        if parent:
            if index(parent).head != expected:
                raise EditError("The source changed. Reopen its latest version first.")
            save_json(
                stage / "lineage.json", {"parent": parent.name, "revision": expected}
            )
        checkpoint()
    return snapshot(dest)


def draw(
    root,
    path,
    settings,
    *,
    name="",
    pdb="",
    features=None,
    parent=None,
    expected=None,
    destination=None,
):
    from structures.editor import render

    model = _read(path)
    from structures import domains, pocket

    features = features or {}
    ranges = (
        domains.manual_ranges(settings.ranges)
        if settings.ranges.strip()
        else (domains.regions(model, features) if settings.use_domains else [])
    )
    options = settings.model_dump(exclude={"ranges", "use_domains", "pocket"})
    options["regions"] = ranges or None
    checkpoint("Projecting chains into editable shapes…")
    choices = pocket.options(model, chains=settings.chains)
    detail = None
    if settings.pocket:
        if not any(choice["selector"] == settings.pocket for choice in choices):
            raise EditError(
                "The selected ligand is not in these chains. Check the chain selection."
            )
        checkpoint("Measuring nearby residues…")
        scene, detail = pocket.view(model, selector=settings.pocket, **options)
        info = detail["info"]
    else:
        scene, info = render(model, **options)
    checkpoint("Checking visible components…")
    if not detail and scene.look == "darkfield":
        _divide(scene)
    notes = ["Schematic from local coordinates. Check the assembly before publication."]
    if pdb:
        notes[0] = (
            f"RCSB PDB {pdb}. Check the assembly and cite the original structure."
        )
    if model.doi:
        notes.append(f"Source DOI from the file · {model.doi}")
    if len(info["chains"]) == 1 and settings.use_domains and not ranges:
        notes.append(
            "No usable region boundaries. Showing one chain colour. Enter author residue ranges in Structure settings."
        )
    notes.extend(info["warnings"])
    sheet = Sheet(
        graph=Graph.model_validate(scene),
        locked=frozenset(o.id for o in scene.layers if o.role == "extra"),
        warnings=tuple(notes),
        drawing=None if detail else Drawing(look=scene.look, page=scene.page),
    )
    record = {
        "format": "sci-vector.structure/1",
        "pdb": pdb,
        "settings": settings.model_dump(mode="json"),
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "chains": info["chains"],
        "look": info["look"],
        "rotation": info.get("rotation"),
        "features": features,
        "regions": info.get("regions", ranges),
        "ligands": info.get("ligands", []),
        "pockets": choices,
        "detail": detail["selection"]["pocket"] if detail else None,
    }
    return _publish(root, sheet, path, record, name, parent, expected, destination)


def register(router: APIRouter, root: Path):
    from . import crystal

    crystal.register(router, root)
    @router.post("/structures/fetch")
    def fetch(body: Fetch):
        from structures.deliver import fetch_pdb
        from structures.domains import fetch_domains

        path = fetch_pdb(body.pdb, checkpoint=checkpoint)
        features = fetch_domains(path.stem, checkpoint=checkpoint)
        return draw(
            root,
            path,
            Projection(look=body.look),
            name=path.stem,
            pdb=path.stem,
            features=features,
        )

    @router.get("/projects/{key}/structure/layers")
    def layers(key: Key):
        from exploded.library import analyze

        path, _ = _source(project(root, key))
        return analyze(_read(path))

    @router.post("/projects/{key}/structure/redraw")
    def redraw(key: Key, body: Redraw):
        parent = project(root, key)
        path, source = _source(parent, body.expected)
        return draw(
            root,
            path,
            body.settings,
            pdb=source["pdb"],
            features=source.get("features"),
            parent=parent,
            expected=body.expected,
        )

    @router.post("/projects/{key}/structure/explode")
    def explode(key: Key, body: Explode):
        from .structure_worker import run_explode

        parent = project(root, key)
        path, source = _source(parent, body.expected)
        with TemporaryDirectory(dir=root, prefix=".explode-") as tmp:
            output = Path(tmp) / "view"
            checkpoint("Separating the full assembly…")
            run_explode(path, output, body.names, body.draft)
            checkpoint("Checking the exploded drawing…")
            graph = load_graph(output / "graph.json")
            info = read_json(output / "source.json")
            warnings = [
                "Exploded view of the full assembly. Spacing is illustrative. Ligands and water omitted.",
                *([str(info["drawn"])] if info.get("drawn") else []),
            ]
            if source["pdb"]:
                warnings.append(f"Source · RCSB PDB {source['pdb']}")
            sheet = Sheet(
                graph=graph,
                locked=frozenset(o.id for o in graph.layers if o.role == "ground"),
                warnings=tuple(warnings),
            )
            record = {**source, "exploded": {"draft": body.draft, "names": body.names}}
            name = ("Draft · " if body.draft else "Exploded · ") + graph.title
            return _publish(
                root, sheet, path, record, name[:200], parent, body.expected
            )
