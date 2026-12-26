"""Reproducible atlas editions from validated local coordinate snapshots."""

from __future__ import annotations

import itertools
from pathlib import Path
from shutil import copyfile

from harness.exports import render_png, svg_text, write_pdf, write_powerpoint
from harness.graph import Graph, save_scene
from harness.sources import fingerprint, save_json

from .jobs import checkpoint
from .library import install, snapshot
from .molecule import _read, _source
from .plates import Atlas
from .plates_io import new_export, pack
from .state import EditError, Sheet


def inventory(folder: Path, expected: int, assembly: str | None) -> dict:
    import numpy as np
    from structures.cif import assemble

    path, source = _source(folder, expected)
    model = _read(path)
    previous = source.get("atlas", {}).get("settings", {})
    default = "1" if "1" in model.assemblies else next(iter(model.assemblies), None)
    selected = assembly or previous.get("assembly") or default
    if selected and selected not in model.assemblies:
        raise EditError("This assembly is unavailable in the selected file.")
    whole = assemble(model, selected or "1")
    groups = {}
    for chain, number, copy in zip(
        whole.chain[whole.polymer],
        whole.seq[whole.polymer],
        whole.copy[whole.polymer],
        strict=True,
    ):
        key = str(chain), int(copy) + 1
        seq = int(number)
        if key not in groups:
            groups[key] = [seq, seq]
        else:
            limits = groups[key]
            limits[0], limits[1] = min(limits[0], seq), max(limits[1], seq)
    return {
        "assemblies": list(model.assemblies),
        "assembly": selected,
        "sha256": source["sha256"],
        "doi": model.doi,
        "entry": model.id,
        "nonpolymer_sites": int(np.count_nonzero(~whole.polymer)),
        "chains": [
            {"chain": chain, "copy": copy, "span": span}
            for (chain, copy), span in groups.items()
        ],
    }


def _notes(record: dict, whole) -> list[str]:
    notes = [
        "Artwork uses schematic envelopes or backbones. Check occlusion and the deposited assembly.",
        "Only observed polymer sites are drawn. Water, ligands and other nonpolymer sites are omitted.",
    ]
    if record["doi"]:
        notes.append("Source DOI · " + record["doi"])
    if selection := record["selection"]:
        observed = selection["observed_author_numbers"]
        gaps = [[a + 1, b - 1] for a, b in itertools.pairwise(observed) if b - a > 1]
        if selection["selector"].startswith("range:"):
            import re

            interval = selection["selector"].split(":")[2].split("@")[0]
            span = re.fullmatch(r"(-?\d+)-(-?\d+)", interval)
            if span:
                left, right = map(int, span.groups())
                if left < observed[0]:
                    gaps.insert(0, [left, observed[0] - 1])
                if right > observed[-1]:
                    gaps.append([observed[-1] + 1, right])
        selection["unobserved_author_intervals"] = gaps
        if gaps:
            intervals = ", ".join(
                f"{a}–{b}" if a != b else str(a) for a, b in gaps[:12]
            )
            notes.append(
                f"Unobserved author numbers · {intervals}. Check numbering gaps against the source."
            )
    record["omitted_nonpolymer_sites"] = int((~whole.polymer).sum())
    record["occlusion"] = {
        "method": "Compare visible groups within each style across the selected rotations.",
        "limits": "A group hidden in every selected view may be absent from this comparison.",
        "panels": {},
    }
    for panel in record["panels"]:
        labels = {
            label
            for other in record["panels"]
            if other["look"] == panel["look"]
            for label in other["visible_layers"].values()
        }
        hidden = labels - set(panel["visible_layers"].values())
        if hidden:
            record["occlusion"]["panels"][panel["id"]] = sorted(hidden)
            notes.append(
                f"Check occlusion in {panel['id']} · " + ", ".join(sorted(hidden)[:12])
            )
    return notes


def build(root: Path, parent: Path, body: Atlas) -> dict:
    from structure_atlas import board
    from structure_atlas.viewer import viewer
    from structures.cif import assemble
    from structures.deliver import write

    path, source = _source(parent, body.expected)
    if body.linked and not body.selector:
        raise EditError("Select a polymer chain or author range before linking views.")
    checkpoint("Registering views at one scale…")
    settings = body.model_dump(mode="json", exclude={"expected"})
    scene, record = board.build(
        path,
        looks=body.looks,
        angles=body.angles,
        axis=body.axis,
        selector=body.selector or None,
        assembly=body.assembly,
    )
    if record["source_sha256"] != source["sha256"]:
        raise EditError("The coordinate file changed while preparing this atlas.")
    checkpoint("Checking observed author numbers and assembly copies…")
    whole = assemble(_read(path), body.assembly or "1")
    notes = _notes(record, whole)
    linked = None
    if body.linked:
        from .plates_linked import compose

        linked, metadata = compose(whole, record)
        record["linked"] = metadata
        notes.append(metadata["limits"].strip())
        for key, view in metadata["views"].items():
            if view["check_occlusion"]:
                notes.append(
                    f"Check occlusion in {key} · " + ", ".join(view["check_occlusion"])
                )
    record["studio_settings"] = settings
    record["warnings"] = notes
    provenance = {
        **source,
        "atlas": {"settings": settings, "record": record},
    }
    sheet = Sheet(
        graph=Graph.model_validate(scene),
        warnings=tuple(notes),
        locked=frozenset(layer.id for layer in scene.layers if layer.id == "paper"),
    )
    with install(root, sheet, name=("Atlas · " + scene.title)[:200]) as (stage, dest):
        copyfile(path, stage / "structure.cif")
        if fingerprint(stage / "structure.cif") != source["sha256"]:
            raise EditError("The coordinate file changed. Reopen the original mmCIF.")
        save_json(stage / "structure.json", provenance)
        save_json(
            stage / "lineage.json", {"parent": parent.name, "revision": body.expected}
        )
        export = new_export(stage)
        output = export / "output"
        output.mkdir(parents=True)
        checkpoint("Writing the editable atlas and offline comparison…")
        write(scene, output, record)
        svg = (output / "figure.svg").read_text(encoding="utf8")
        (output / "compare.html").write_text(viewer(svg, record), encoding="utf8")
        (output / "preview.png").write_bytes(render_png(svg, min(scene.w, 1200)))
        if linked:
            checkpoint("Writing the linked views…")
            save_scene(linked, output / "linked.json")
            (output / "linked.svg").write_text(svg_text(linked), encoding="utf8")
            write_powerpoint(linked, output / "linked.pptx")
            write_pdf(linked, output / "linked.pdf")
        result = pack(export, dest, export.name)
        _source(parent, body.expected)
        checkpoint()
    return {**result, "project": snapshot(dest)}
