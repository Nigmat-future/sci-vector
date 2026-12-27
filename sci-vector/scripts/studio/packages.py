"""Two explicit delivery boundaries: a flattened proof and a private workspace."""

from __future__ import annotations

import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copyfile
from typing import get_args
from zipfile import ZipFile

from harness.exports import points_size, render_png, svg_text
from harness.sources import read_json, save_json
from PIL import Image
from pydantic import JsonValue

from .delivery import selected
from .history import Journal, directory, read
from .jobs import checkpoint
from .library import Payload, inside
from .plates_io import layout_width
from .state import EditError, Sheet

# Block common local file references. Label text and diagrams still require
# review by the author. Do not copy unstructured paper excerpts or slide notes.
_LOCAL = re.compile(
    r"(?i)(?:file:/{1,3}|[a-z]:[\\/]|\\\\|(?<![\w:/])(?:~?/|\\)(?!/)\S+)"
)
_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", re.IGNORECASE)


def _local(text: str) -> bool:
    return bool(
        _LOCAL.search(re.sub(r"https?://[^\s]+", "", text, flags=re.IGNORECASE))
    )


def review_copy(folder: Path, sheet: Sheet) -> Payload:
    """Suggest only explicit attribution fields. Never quote source paragraphs."""
    credits = []
    for warning in sheet.warnings:
        if warning.startswith("Source DOI from the file"):
            credits.extend("DOI " + doi for doi in _DOI.findall(warning))
    record = inside(folder, "scene-source.json")
    if record.is_file():
        for item in read_json(record).get("items", []):
            credit = str(item.get("credit") or "").strip()
            if credit and not _local(credit):
                credits.append(credit)
    paths: list[JsonValue] = [
        layer.id
        for layer in sheet.visible().layers
        if any(mark.text and _local(mark.text) for mark in layer.marks)
    ]
    return {
        "layout_width_mm": layout_width(folder),
        "credits": "\n".join(dict.fromkeys(credits)),
        "paths": paths,
        "hidden": len(sheet.invisible),
        "original_deck": bool(sheet.native),
        "references": bool(sheet.reference),
    }


def share(folder: Path, sheet: Sheet, bundle: Path, credits: str, reviewed: bool):
    """Only painted pixels are shared. Flatten alpha to discard invisible RGB."""
    from pptx import Presentation
    from pptx.util import Pt
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen.canvas import Canvas

    if not reviewed:
        raise EditError("Review the visible text and required credits before sharing.")
    info = review_copy(folder, sheet)
    if info["paths"] or _local(credits):
        raise EditError("Remove local file paths from visible text and credits.")
    if not all(c.isprintable() or c in "\r\n\t" for c in credits):
        raise EditError("Use plain text for credits.")
    scene = selected(sheet)
    bundle.mkdir()
    width = max(1, round(3000 * scene.w / max(scene.w, scene.h)))
    raw = render_png(svg_text(scene), width)
    checkpoint("Preparing a flattened proof…")
    with Image.open(BytesIO(raw)) as image:
        rgba = image.convert("RGBA")
        visible = Image.new("RGB", image.size, "white")
        visible.paste(rgba, mask=rgba.getchannel("A"))
    png = bundle / "figure.png"
    visible.save(png)
    mm = info["layout_width_mm"]
    w, h, _ = points_size(scene, width_mm=mm if isinstance(mm, (int, float)) else None)
    pdf = Canvas(str(bundle / "figure.pdf"), pagesize=(w, h))
    pdf.setTitle("Scientific figure")
    pdf.setAuthor("")
    pdf.drawImage(ImageReader(visible), 0, 0, width=w, height=h)
    pdf.showPage()
    pdf.save()
    ppt = Presentation()
    ppt.slide_width, ppt.slide_height = Pt(max(w, 72)), Pt(max(h, 72))
    slide = ppt.slides.add_slide(ppt.slide_layouts[6])
    slide.shapes.add_picture(
        str(png), Pt(max(0, 72 - w) / 2), Pt(max(0, 72 - h) / 2), Pt(w), Pt(h)
    )
    ppt.core_properties.title = "Scientific figure"
    ppt.core_properties.author = ""
    ppt.save(str(bundle / "figure.pptx"))
    if credits.strip():
        (bundle / "CREDITS.txt").write_text(credits.strip() + "\n", encoding="utf8")


def project_files(folder: Path, journal: Journal, bundle: Path):
    """Keep the original recipe distinct from subsequent projection edits."""
    for name in ("scene.json", "scene-source.json", "lineage.json"):
        path = inside(folder, name)
        if path.is_file():
            copyfile(path, bundle / name)
    # The visible graph accompanies office exports. In a private copy the
    # authoritative graph also retains hidden layers and original IDs.
    copyfile(directory(folder, journal.head) / "graph.json", bundle / "graph.json")
    manifest = {
        "format": "sci-vector.workspace/1",
        "project": journal.project_id,
        "key": folder.name,
        "revision": journal.head,
        "source_revision": 1,
        "source_reference": journal.items[0].options.reference,
        "projection": "graph.json",
        "projection_sha256": journal.current.graph_hash,
        "layers": [o.id for o in read(folder, journal, journal.head).graph.layers],
        "recipe": "scene.json" if (bundle / "scene.json").is_file() else None,
        "mapping": "scene-source.json"
        if (bundle / "scene-source.json").is_file()
        else None,
        "files": sorted(f.name for f in bundle.iterdir()),
    }
    save_json(bundle / "workspace.json", manifest)
    (bundle / "REOPEN.txt").write_text(
        "Private project. Keep this archive off shared drives.\n"
        "Choose Tools > Project transfer to restore an independent copy. For large files, "
        "extract into a NEW, empty folder. Start Studio with --workspace pointing "
        "to that folder to recover the revision history, hidden layers and source materials.\n"
        "For a fresh project with only the curves, open graph.json in Studio. "
        "This also exposes hidden layers. Open scene.json, when available, "
        "to rebuild the original geometry without later edits to the projection.\n",
        encoding="utf8",
    )


def archive_history(folder: Path, journal: Journal, archive: ZipFile):
    """Include exactly the referenced revisions and input files, never previous exports."""
    from .portable import REF_FILES, ROOT_FILES

    prefix = folder.name + "/"
    data = journal.model_dump_json().encode()
    archive.writestr(prefix + "project.json", data)
    hashes = {"project.json": sha256(data).hexdigest()}

    def add(*parts: str):
        path = inside(folder, *parts)
        if path.is_file():
            name = "/".join(parts)
            digest = sha256()
            with path.open("rb") as src, archive.open(prefix + name, "w") as dst:
                while chunk := src.read(256 * 1024):
                    checkpoint()
                    digest.update(chunk)
                    dst.write(chunk)
            hashes[name] = digest.hexdigest()

    for name in ROOT_FILES:
        if name != "deliveries.json":
            add(name)
    exports = inside(folder, "exports")
    prior = inside(folder, "deliveries.json")
    records = read_json(prior) if prior.is_file() else []
    if not isinstance(records, list):
        raise EditError("Invalid delivery log.")
    if exports.is_dir():
        for entry in sorted(exports.iterdir()):
            if not re.fullmatch("[0-9a-f]{16}", entry.name):
                continue
            add("exports", entry.name, "variations.json")
            output = inside(folder, "exports", entry.name, "output")
            if output.is_dir():
                records.append({"id": entry.name})
                records[-1]["files"] = [
                    {"name": f.name, "bytes": f.stat().st_size}
                    for f in sorted(output.iterdir())
                    if not f.is_symlink() and f.is_file()
                ]
    manifest = json.dumps(records, ensure_ascii=False).encode()
    archive.writestr(prefix + "deliveries.json", manifest)
    hashes["deliveries.json"] = sha256(manifest).hexdigest()
    from .recovery import Base

    for base in get_args(Base):
        add(f"camera-{base}.json")
    refs = set()
    for number, item in enumerate(journal.items, 1):
        checkpoint(f"Archiving revision {number} of {len(journal.items)}…")
        read(folder, journal, number)
        slot = f"{number:06d}"
        add("revisions", slot, "graph.json")
        if item.native_hash:
            add("revisions", slot, "source.pptx")
        add("timelines", f"{number}.json")
        if item.options.reference:
            refs.add(item.options.reference)
    for ref in sorted(refs):
        for name in REF_FILES:
            add(ref, name)
    archive.writestr("integrity.json", json.dumps(hashes, sort_keys=True))
