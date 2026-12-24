"""Corrections belong to their revision, including the original EXIF-aware image."""

from __future__ import annotations

from pathlib import Path
from secrets import token_hex
from shutil import copyfile
from tempfile import TemporaryDirectory
from typing import Literal

from harness.graph import Graph, Record
from harness.sources import save_json
from PIL import Image, ImageOps
from pydantic import Field
from reconstruction import Correction, correct, reconstruct
from reconstruction.model import MAX_EDITS

from .edit import Result, difference
from .history import active, fresh_folder, replace_sheet
from .library import Payload, Source, inside, install, snapshot
from .state import EditError, Sheet


class Recipe(Record):
    ocr: bool
    detail: bool
    partition: str = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")
    edits: tuple[Correction, ...] = Field(default=(), max_length=MAX_EDITS)


def _save(folder: Path, key: str, report: Payload, recipe: Recipe) -> None:
    with fresh_folder(inside(folder, key)) as dest:
        save_json(dest / "review.json", report)
        (dest / "recipe.json").write_text(recipe.model_dump_json(), encoding="utf8")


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


def correct_picture(folder: Path, expected: int, change: Correction) -> Payload:
    old = active(folder)
    if old.native or not old.reference or not (folder / "original.png").is_file():
        raise EditError("Open a reconstructed picture first.")
    settings = inside(folder, old.reference, "recipe.json")
    options = Recipe.model_validate_json(settings.read_bytes())
    source = reconstruct(
        inside(folder, "input.bin"), ocr=options.ocr, detail=options.detail
    )
    partition = source.report["initial_partition_sha256"]
    if options.partition and options.partition != partition:
        raise EditError(
            "The original boundaries changed. Import the image as a new project before correcting it."
        )
    if options.edits:
        source = correct(source, list(options.edits))
    initial = Sheet(graph=Graph.model_validate(source.scene))
    result = correct(source, [change])
    key = token_hex(8)
    rebuilt = Sheet(
        graph=Graph.model_validate(result.scene),
        warnings=result.report["warnings"],
        review=result.report["review"],
        reference=key,
    )
    affected = set(difference(initial, rebuilt))
    modified = set(difference(initial, old))
    if unsafe := affected & (modified | old.locked):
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
            "revised": old.revised,
            "review": rebuilt.review | (old.review - affected),
        }
    )
    steps = Recipe(
        ocr=options.ocr,
        detail=options.detail,
        partition=partition,
        edits=(*options.edits, change),
    )
    _save(folder, key, result.report, steps)
    replace_sheet(
        folder,
        Result(updated, tuple(sorted(affected))),
        expected=expected,
        title=f"Rebuild / {change.op}",
    )
    return snapshot(folder)


StructureLook = Literal["auto", "ribbon", "cutout", "engraving", "darkfield"]


def _structure(path: Path, look: StructureLook) -> Sheet:
    """Read only the upload. A local file may differ from its published assembly."""
    from structures.cif import read
    from structures.deliver import compose

    try:
        model = read(path)
        scene = compose(model, None, look)
    except (IndexError, KeyError, UnicodeError, OverflowError) as exc:
        raise EditError("Check the atom records in this mmCIF file.") from exc
    notes = ["Schematic from local coordinates. Check the assembly before publication."]
    if model.doi:
        notes.append(f"Source DOI from the file · {model.doi}")
    return Sheet(
        graph=Graph.model_validate(scene),
        locked=frozenset(o.id for o in scene.layers if o.role == "extra"),
        warnings=tuple(notes),
    )


def load_file(
    root: Path,
    kind: Source,
    content: bytes,
    slide: int,
    ocr: bool,
    detail: bool,
    name: str = "",
    look: StructureLook = "auto",
) -> Payload:
    from .document import load_scene
    from .native import import_slide

    if name and (len(name) > 200 or not name.isprintable()):
        raise EditError("Invalid display name.")
    with TemporaryDirectory(dir=root, prefix=".read-") as stage:
        path = Path(stage) / ("input." + kind)
        path.write_bytes(content)
        match kind:
            case "png" | "jpg" | "jpeg":
                return open_picture(root, path, ocr, detail, name)
            case "json":
                sheet = Sheet(graph=Graph.model_validate(load_scene(path)))
            case "pptx":
                sheet = import_slide(path, slide)
            case "cif" | "mmcif":
                sheet = _structure(path, look)
        with install(root, sheet, path if sheet.native else None, name=name) as (
            _,
            dest,
        ):
            pass
    return snapshot(dest)
