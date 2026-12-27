"""Corrections belong to their revision, including the original EXIF-aware image."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from secrets import token_hex
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Literal

from harness.graph import Graph, Record
from harness.scene import Mark, Scene
from harness.sources import fingerprint, read_json, save_json
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
from reconstruction import Correction, Reconstruction, apply, correct, reconstruct
from reconstruction.model import MAX_EDITS
from semantics.task import Task

from .advice import Suggestion
from .edit import Result, difference
from .history import fresh_folder, index, read, replace_sheet
from .library import Payload, Source, inside, install, snapshot
from .state import EditError, Sheet

if TYPE_CHECKING:
    from reconstruction.reading import Reading


class Recipe(Record):
    ocr: bool
    detail: bool
    partition: str = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")
    edits: tuple[Correction, ...] = Field(default=(), max_length=MAX_EDITS)


def _save(
    folder: Path, key: str, report: Payload, recipe: Recipe, previous: str = ""
) -> None:
    with fresh_folder(inside(folder, key)) as dest:
        save_json(dest / "review.json", report)
        (dest / "recipe.json").write_text(recipe.model_dump_json(), encoding="utf8")
        if previous and (ledger := inside(folder, previous, "readers.json")).is_file():
            copyfile(ledger, dest / "readers.json")
        else:
            from .readers140_store import Ledger, checksum

            source = checksum(
                [report["source_sha256"], fingerprint(inside(folder, "original.png"))]
            )
            (dest / "readers.json").write_text(
                Ledger(source=source).model_dump_json(), encoding="utf8"
            )


def open_picture(
    root: Path,
    path: Path,
    ocr: bool,
    detail: bool,
    name: str = "",
    *,
    destination: Path | None = None,
) -> Payload:
    with Image.open(path) as im:
        if (
            im.format not in {"PNG", "JPEG"}
            or im.width * im.height > 18_000_000
            or getattr(im, "n_frames", 1) != 1
        ):
            raise EditError(
                "Choose a single PNG or JPEG schematic up to 18 megapixels."
            )
        source = ImageOps.exif_transpose(im).convert("RGBA")
    result = reconstruct(path, ocr=ocr, detail=detail)
    key = token_hex(8)
    sheet = Sheet(
        graph=Graph.model_validate(result.scene),
        warnings=result.report["warnings"],
        review=result.report["review"],
        reference=key,
    )
    with install(root, sheet, name=name, destination=destination) as (stage, dest):
        source.save(stage / "original.png", format="PNG")
        copyfile(path, stage / "input.bin")
        _save(
            stage,
            key,
            result.report,
            Recipe(
                ocr=ocr,
                detail=detail,
                partition=result.report["initial_partition_sha256"],
            ),
        )
    return snapshot(dest)


def _replay(folder: Path, expected: int) -> tuple[Sheet, Recipe, Reconstruction]:
    journal = index(folder)
    if journal.head != expected:
        raise EditError("The picture changed. Reload before reviewing it.")
    old = read(folder, journal, expected)
    if old.native or not old.reference or not (folder / "original.png").is_file():
        raise EditError("Open a reconstructed picture first.")
    settings = inside(folder, old.reference, "recipe.json")
    options = Recipe.model_validate_json(settings.read_bytes())
    source = reconstruct(
        inside(folder, "input.bin"), ocr=options.ocr, detail=options.detail
    )
    report = read_json(inside(folder, old.reference, "review.json"))
    if report.get("source_sha256") != source.report["source_sha256"]:
        raise EditError("The source image changed. Import it as a new project.")
    partition = source.report["initial_partition_sha256"]
    if options.partition and options.partition != partition:
        raise EditError(
            "The original boundaries changed. Import the image as a new project before correcting it."
        )
    if options.edits:
        source = correct(source, list(options.edits))
    return old, options, source


def _question(source: Reconstruction) -> Task[Reading]:
    from reconstruction.reading import reading_task

    task = reading_task(source)
    return replace(
        task,
        data={**task.data, "previous_corrections": source.report["corrections"]},
    )


def picture_question(folder: Path, expected: int) -> Task[Reading]:
    return _question(_replay(folder, expected)[2])


def preview_picture(folder: Path, expected: int, answer: Suggestion) -> Payload:
    """Run the real gather operation before showing viable choices, without writing."""
    _, options, source = _replay(folder, expected)
    task = _question(source)
    result = apply(source, answer.resolve(task))
    return {
        "expected": expected,
        "digest": task.digest,
        "changes": result.report["corrections"][len(options.edits) :],
        "skipped": result.report["reading"]["skipped"],
    }


def correct_picture(folder: Path, expected: int, change: Correction) -> Payload:
    return correct_batch(folder, expected, (change,))


def correct_batch(
    folder: Path,
    expected: int,
    changes: tuple[Correction, ...],
    digest: str | None = None,
) -> Payload:
    old, options, source = _replay(folder, expected)
    if digest is not None:
        if not changes or any(
            c.op != "gather" and not (c.op == "text" and c.ids) for c in changes
        ):
            raise EditError("Choose a proposed object or transcription.")
        if _question(source).digest != digest:
            raise EditError("The picture changed. Review the outlines again.")
    initial = Sheet(graph=Graph.model_validate(source.scene))
    result = correct(source, list(changes))
    key = token_hex(8)
    rebuilt = Sheet(
        graph=Graph.model_validate(result.scene),
        warnings=result.report["warnings"],
        review=result.report["review"],
        reference=key,
    )
    affected = set(difference(initial, rebuilt))
    modified = set(difference(initial, old))
    if unsafe := affected & (modified | old.locked | old.hidden):
        raise EditError(
            "Undo edits to these parts before changing their boundaries: "
            + ", ".join(sorted(unsafe))
        )
    merged = rebuilt.objects
    current = old.objects
    for ident in modified:
        if ident in current:
            merged[ident] = current[ident]
        else:
            merged.pop(ident, None)
    # An absorbed ID can move to a different plane, e.g. the nucleus inside
    # a cell. Preserve manual ordering only when it actually differs.
    if list(current) == list(initial.objects):
        order = list(merged)
    else:
        order = [key for key in current if key in merged]
        additions = [key for key in merged if key not in current]
        pos = max(
            (i + 1 for i, key in enumerate(order) if key in affected),
            default=len(order),
        )
        order[pos:pos] = additions
    layers = tuple(merged[key] for key in order)
    updated = rebuilt.model_copy(
        update={
            "graph": rebuilt.graph.model_copy(update={"layers": layers}),
            "hidden": old.hidden,
            "locked": old.locked,
            "revised": old.revised - affected,
            "aliases": {
                k: names
                for k, names in old.aliases.items()
                if k in merged and k not in affected
            },
            "review": rebuilt.review | (old.review - affected),
        }
    )
    steps = Recipe(
        ocr=options.ocr,
        detail=options.detail,
        partition=source.report["initial_partition_sha256"],
        edits=(*options.edits, *changes),
    )
    annotated = read_json(inside(folder, old.reference, "review.json")).get(
        "reviewed_routes", {}
    )
    if annotated:
        result.report["reviewed_routes"] = {
            k: v for k, v in annotated.items() if k in merged and k not in affected
        }
    _save(folder, key, result.report, steps, old.reference)
    replace_sheet(
        folder,
        Result(updated, tuple(sorted(affected))),
        expected=expected,
        title="Review picture" if digest else f"Rebuild / {changes[0].op}",
    )
    return snapshot(folder)


StructureLook = Literal[
    "auto",
    "ribbon",
    "cutout",
    "poster",
    "layered",
    "porcelain",
    "facets",
    "pattern",
    "embroidery",
    "atoms",
    "mesh",
    "bricks",
    "engraving",
    "darkfield",
]


def _divide(scene: Scene) -> None:
    """Give every subject its own layer in each section of a darkfield drawing.

    The sections run through the whole molecule. Divided, one subject can be
    selected, moved or put in the spotlight.
    """
    layers = []
    for layer in scene.layers:
        if layer.role != "node" or not layer.id.startswith("section-"):
            layers.append(layer)
            continue
        number = int(layer.id.split("-")[1])
        subjects: dict[str, list[Mark]] = {}
        for mark in layer.marks:
            subjects.setdefault(mark.name.partition(", ")[2], []).append(mark)
        for i, (name, marks) in enumerate(subjects.items(), 1):
            label = f"{name}, section {number}"
            layers.append(
                replace(layer, id=f"{layer.id}-{i}", label=label, marks=marks)
            )
    scene.layers = layers


class _JSONHeader(BaseModel):
    """Check the format without decoding every curve in a large uploaded graph."""

    format: str = ""


def _json_sheet(content: bytes, staging: Path) -> tuple[Sheet, Payload | None]:
    kind = _JSONHeader.model_validate_json(content).format
    if kind == "sci-vector.spatial/1":
        from spatial.model import Recipe as SpatialRecipe
        from spatial.render import draw

        if len(content) > 1_048_576:
            raise EditError("Use a spatial recipe up to 1 MiB.")
        spatial = SpatialRecipe.model_validate_json(content)
        scene, record = draw(spatial)
        visibility = record["visibility"]["message"]
        return Sheet(
            graph=Graph.model_validate(scene),
            locked=frozenset({"paper"}) if spatial.paper else frozenset(),
            warnings=(
                (
                    "Schematic section. Reopen the original in 2.5D to relight or recut. "
                    "Edits to this projection stay in this project."
                ),
                *((visibility,) if visibility else ()),
            ),
        ), record
    if kind != "sci-vector.scene/1":
        return Sheet(graph=Graph.model_validate_json(content)), None

    from composition.scene import Recipe as SceneRecipe
    from composition.scene import assemble

    if len(content) > 1_048_576:
        raise EditError("Use a scene recipe up to 1 MiB.")
    recipe = SceneRecipe.model_validate_json(content)
    # A browser upload grants access only to this one file. Reject external
    # inputs before layout, including any new kinds added to the CLI later.
    if any(
        item.kind not in {"bilayer", "motif", "text", "callout"}
        for item in recipe.items
    ):
        raise EditError(
            "This scene needs separate drawing files. From the repository run "
            "python sci-vector/scripts/sci_vector.py scene scene.json -o out/new-scene "
            "with your recipe path, then open out/new-scene/graph.json here."
        )
    scene, _, record = assemble(recipe, staging)
    sheet = Sheet(
        graph=Graph.model_validate(scene),
        locked=frozenset({"paper"}) if recipe.paper else frozenset(),
        warnings=(
            (
                "Schematic scene. Check the illustrative scales and callout positions after edits. "
                "The original recipe stays unchanged."
            ),
        ),
    )
    return sheet, record


def load_file(
    root: Path,
    kind: Source,
    content: bytes,
    slide: int,
    ocr: bool,
    detail: bool,
    name: str = "",
    look: StructureLook = "auto",
    *,
    destination: Path | None = None,
    lineage: dict | None = None,
) -> Payload:
    from .native import import_slide

    if name and (len(name) > 200 or not name.isprintable()):
        raise EditError("Invalid display name.")
    with TemporaryDirectory(dir=root, prefix=".read-") as stage:
        path = Path(stage) / ("input." + kind)
        path.write_bytes(content)
        scene_record = None
        match kind:
            case "png" | "jpg" | "jpeg":
                return open_picture(root, path, ocr, detail, name)
            case "json":
                sheet, scene_record = _json_sheet(content, path.parent)
            case "pptx":
                sheet = import_slide(path, slide)
            case "cif" | "mmcif":
                from .molecule import Projection, draw

                return draw(
                    root,
                    path,
                    Projection(look=look),
                    name=name,
                    destination=destination,
                )
        with install(
            root,
            sheet,
            path if sheet.native else None,
            name=name,
            destination=destination,
        ) as (
            folder,
            dest,
        ):
            if scene_record is not None:
                copyfile(path, folder / "scene.json")
                save_json(folder / "scene-source.json", scene_record)
                if lineage:
                    save_json(folder / "lineage.json", lineage)
    return snapshot(dest)
