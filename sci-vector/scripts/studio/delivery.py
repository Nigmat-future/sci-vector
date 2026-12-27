"""Check out figures, re-import hand edits and replay only disjoint local edits."""

from __future__ import annotations

from math import ceil
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from harness.exports import render_png, svg_text, write_pdf, write_powerpoint
from harness.graph import Graph, ObjectLayer, save_graph, save_scene
from harness.scene import Scene, union

from .checkout import Checkout, embedded, page_size, slide_identity, stamp
from .crystal import linked_width
from .edit import Result, apply, difference
from .history import (
    Journal,
    Revision,
    directory,
    fresh_folder,
    index,
    read,
    replace_sheet,
)
from .native import import_slide, patch_deck
from .plates_io import layout_width
from .state import EditError, Sheet, Step
from .transform import transform


def selected(sheet: Sheet, only: tuple[str, ...] = ()) -> Scene:
    """Extract the selected native curves into their own tightly cropped slide."""
    if not only:
        scene = sheet.visible()
        if not scene.layers:
            raise EditError("Show a layer before exporting.")
        return scene
    if set(only) - sheet.objects.keys() or set(only) & sheet.invisible:
        raise EditError("Select visible objects for extraction.")
    layers = [o for o in sheet.graph.layers if o.id in only]
    box = union(o.layer().bounds for o in layers)
    pad = max(
        6, max(box.w, box.h) * 0.055, max(m.width for o in layers for m in o.marks)
    )
    frame = box.grow(pad)
    shift = Step(op="move", ids=only, dx=-frame.x, dy=-frame.y)
    return Scene(
        ceil(frame.w),
        ceil(frame.h),
        sheet.graph.title,
        layers=[transform(sheet.shown(o), shift).layer() for o in layers],
    )


def editable_width(folder: Path, sheet: Sheet) -> float | None:
    """An existing native deck retains its page, including legacy presentation sizes."""
    if sheet.native:
        return sheet.native.page_emu[0] / 36000
    return layout_width(folder)


def deliver(
    folder: Path, dest: Path, *, only: tuple[str, ...] = (), expected: int | None = None
) -> None:
    """Never writes into a previous delivery or opens an Office process."""
    journal = index(folder)
    if expected is not None and journal.head != expected:
        raise EditError("The figure changed. Reload before exporting.")
    sheet = read(folder, journal, journal.head)
    scene = selected(sheet, only)
    with fresh_folder(dest) as stage:
        if only or sheet.invisible or sheet.drawing:
            save_scene(scene, stage / "graph.json")
        else:
            # The complete drawing is already frozen and validated by read().
            save_graph(sheet.graph, stage / "graph.json")
        width_mm = None if only else editable_width(folder, sheet)
        svg = svg_text(scene, width_mm=width_mm)
        (stage / "figure.svg").write_text(svg, encoding="utf8", newline="\n")
        width = max(
            1,
            round(scene.w * min(2400 / max(scene.w, scene.h), max(1, 1200 / scene.w))),
        )
        # The raster backend expects pixel dimensions, even for a print SVG.
        pixels = svg_text(scene) if width_mm is not None else svg
        (stage / "figure.png").write_bytes(render_png(pixels, width))
        write_pdf(scene, stage / "figure.pdf", width_mm=width_mm)
        if sheet.native and not only:
            copyfile(
                directory(folder, journal.head) / "source.pptx", stage / "figure.pptx"
            )
        else:
            write_powerpoint(scene, stage / "figure.pptx", width_mm=width_mm)
        if not only:
            ref = Checkout(
                format="sci-vector.checkout/2",
                project=journal.project_id,
                revision=journal.head,
                digest=journal.current.graph_hash,
                purpose="native" if sheet.native else "editable",
                page_emu=page_size(stage / "figure.pptx"),
            )
            (stage / "checkout.json").write_text(ref.model_dump_json(), encoding="utf8")
            stamp(stage / "figure.pptx", ref)


def _manual(base: Sheet, before: Sheet, after: Sheet) -> tuple[Sheet, set[str]]:
    """Use stable layer IDs and preserve evidence links when PowerPoint rewrites XML."""
    if (before.graph.w, before.graph.h) != (after.graph.w, after.graph.h):
        raise EditError(
            "Slide dimensions changed. Import the deck as a separate project."
        )
    changes = set(difference(before, after))
    shared = before.objects.keys() & after.objects.keys()
    previous = [name for name in before.objects if name in shared]
    current = [name for name in after.objects if name in shared]
    reordered = {a for a, b in zip(previous, current, strict=True) if a != b}
    prior = base.objects
    ids = after.objects.keys() | base.invisible
    if not (set(prior) - {"ppt-background"}) & after.objects.keys():
        raise EditError("This is a different slide. No stable object IDs match.")
    if conflict := (changes | reordered) & base.locked:
        raise EditError(
            "PowerPoint changed locked objects: " + ", ".join(sorted(conflict))
        )
    layers: list[ObjectLayer] = []
    for obj in after.graph.layers:
        original = prior.get(obj.id)
        if original is not None:
            if obj.id not in changes:
                obj = original
            else:
                obj = obj.model_copy(
                    update={
                        "owner": original.owner,
                        "source": obj.source
                        if obj.id in after.connectors
                        else original.source,
                        "target": obj.target
                        if obj.id in after.connectors
                        else original.target,
                        "role": original.role,
                    }
                )
        if obj.id != "ppt-background" or obj.id in prior or obj.id in changes:
            layers.append(obj)
    for pos, original in enumerate(base.graph.layers):
        if original.id in base.invisible and original.id not in after.objects:
            layers.insert(pos, original)
    if any(k and k not in ids for o in layers for k in (o.source, o.target)):
        raise EditError(
            "A connector lost an endpoint. Fix the connection in PowerPoint first."
        )
    locked = (base.locked | after.locked) & {o.id for o in layers}
    native = after.native
    if native and base.native:
        carry = {
            k: i
            for k, i in base.native.shape_ids.items()
            if k in base.invisible and k not in after.objects
        }
        native = native.model_copy(
            update={
                "shape_ids": carry | native.shape_ids,
                "connectors": native.connectors | (base.connectors & carry.keys()),
            }
        )
    graph = Graph(
        w=base.graph.w,
        h=base.graph.h,
        title=base.graph.title,
        poster=base.graph.poster,
        layers=tuple(layers),
    )
    return Sheet(
        graph=graph,
        reference=base.reference,
        locked=locked,
        hidden=base.hidden - after.objects.keys(),
        native=native,
        warnings=after.warnings,
        review=base.review | changes,
        revised=base.revised | changes,
        aliases={
            k: names
            for k, names in base.aliases.items()
            if k in ids and k not in changes
        },
    ), changes | reordered


def _aliases_only(journal: Journal, entry: Revision) -> bool:
    """A local naming revision can be replayed without rewriting any Office shape."""
    if not entry.parent or len(entry.changed) != 1:
        return False
    previous = journal.items[entry.parent - 1]
    names = entry.options.aliases
    old = previous.options.aliases
    return (
        entry.graph_hash == previous.graph_hash
        and entry.native_hash == previous.native_hash
        and entry.options == previous.options.model_copy(update={"aliases": names})
        and {k for k in old.keys() | names.keys() if old.get(k) != names.get(k)}
        == set(entry.changed)
    )


def sync(
    folder: Path,
    deck: Path,
    *,
    base_revision: int | None = None,
    expected: int | None = None,
) -> Journal:
    """Import external edits at their known base, never overwrite an existing branch."""
    journal = index(folder)
    if expected is not None and journal.head != expected:
        raise EditError("The figure changed. Reload before importing.")
    ref = embedded(deck)
    if ref is None:
        path = deck.with_name("checkout.json")
        if not path.is_file():
            raise EditError(
                "No PowerPoint checkout. A version number alone cannot identify the "
                "original export. Use the full Editable figure PPTX or open this copy "
                "as a separate project. The CLI also accepts an adjacent checkout.json."
            )
        ref = Checkout.model_validate_json(path.read_bytes())
    if (
        ref.project != journal.project_id
        or ref.revision > len(journal.items)
        or ref.digest != journal.items[ref.revision - 1].graph_hash
        or base_revision is not None
        and ref.revision != base_revision
    ):
        raise EditError("The deck belongs to another project or revision.")
    base_revision = ref.revision
    base = read(folder, journal, base_revision)
    local = []
    number = journal.head
    while number and number != base_revision:
        entry = journal.items[number - 1]
        if not entry.steps and not _aliases_only(journal, entry):
            raise EditError(
                "An independent import or structural edit needs a separate project."
            )
        local.append(entry)
        number = entry.parent
    if number != base_revision:
        raise EditError("The current branch is not based on this delivery.")
    if any(s.op.startswith("spotlight") for entry in local for s in entry.steps):
        raise EditError(
            "The spotlight changed after this export. Export the figure again and "
            "edit that copy."
        )
    # PowerPoint has no spotlight switch. Take over the exported colours.
    base = base.flat()
    with TemporaryDirectory() as work:
        stage = Path(work)
        original = stage / "before.pptx"
        slide = base.native.slide if base.native else 1
        if base.native:
            original = directory(folder, number) / "source.pptx"
        else:
            # v1 used the default long edge even for a saved multi-panel layout.
            width_mm = (
                linked_width(folder)
                if ref.format == "sci-vector.checkout/1"
                else editable_width(folder, base)
            )
            write_powerpoint(base.visible(), original, width_mm=width_mm)
        # Verify against the local revision. Never infer the scale from an upload.
        if ref.page_emu and (
            ref.purpose != ("native" if base.native else "editable")
            or ref.page_emu != page_size(original)
        ):
            raise EditError(
                "The checkout does not match the original export size or type. "
                "Open the deck as a separate project."
            )
        before = import_slide(
            original,
            slide,
            width=base.graph.w,
            reference_page=base.native.page_emu if base.native else None,
        )
        if before.native is None:
            raise EditError("Cannot verify the original PowerPoint page.")
        reference = before.native.page_emu
        copy = stage / "manual.pptx"
        copyfile(deck, copy)
        slide_id = slide_identity(original)[slide - 1]
        current_slides = slide_identity(copy)
        if slide_id not in current_slides:
            raise EditError(
                "The original slide was removed or replaced. Import this file as a separate project."
            )
        incoming = import_slide(
            copy,
            current_slides.index(slide_id) + 1,
            width=base.graph.w,
            reference_page=reference,
        )
        if incoming.native is None or incoming.native.page_emu != reference:
            raise EditError(
                "Slide dimensions changed. Import the deck as a separate project."
            )
        external, manual = _manual(base, before, incoming)
        if conflict := manual & {k for item in local for k in item.changed}:
            raise EditError(
                "Conflicting edits to these objects: " + ", ".join(sorted(conflict))
            )
        if not manual and list(before.objects) == list(incoming.objects):
            raise EditError("No supported PowerPoint changes were detected.")
        for i, item in enumerate(reversed(local)):
            if not item.steps:
                from .targets import with_aliases

                (key,) = item.changed
                external = with_aliases(
                    external, key, item.options.aliases.get(key, ())
                )
                continue
            replay = apply(external, item.steps)
            dest = stage / f"replay-{i}.pptx"
            external = patch_deck(copy, dest, external, replay, item.steps)
            copy = dest
        return replace_sheet(
            folder,
            Result(external, tuple(sorted(manual))),
            source=copy,
            title="PowerPoint",
            expected=journal.head,
        )
