"""Publication handoff. Inspect bytes actually delivered, alongside reader decisions."""

from __future__ import annotations

from base64 import b64decode
from binascii import Error as Base64Error
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile

from harness.exports import svg_text
from harness.scene import Scene
from harness.sources import fingerprint, save_json
from PIL import Image
from publication import Profile, publish
from publication.report import Report

from .history import fresh_folder
from .jobs import checkpoint
from .plates import Handoff
from .plates_io import load, new_export, pack, require
from .state import EditError


def _size(width: float, height: float, divisor: float = 1.0) -> dict:
    return {"width_mm": width / divisor, "height_mm": height / divisor}


def _readback(folder: Path, report: Report) -> dict:
    from publication.raster import srgb
    from pypdf import PdfReader

    files = {}
    for suffix in ("png", "tiff", "svg", "pdf", "pptx"):
        path = folder / f"figure.{suffix}"
        digest = fingerprint(path)
        if digest != report["files"][path.name]:
            raise EditError(
                f"The delivered file changed during inspection: {path.name}."
            )
        item = files[path.name] = {"sha256": digest, "bytes": path.stat().st_size}
        if suffix in ("png", "tiff"):
            with Image.open(path) as image:
                dpi_x, dpi_y = map(float, image.info["dpi"])
                profile = image.info.get("icc_profile")
                icc = sha256(profile).hexdigest() if profile else None
                expected = (
                    sha256(srgb()).hexdigest()
                    if image.mode in {"RGBA", "RGB"}
                    else report["color"].get("icc_sha256")
                )
                if icc != expected:
                    raise EditError(f"Unexpected embedded ICC profile in {path.name}.")
                item.update(
                    mode=image.mode,
                    width_px=image.width,
                    height_px=image.height,
                    dpi=[dpi_x, dpi_y],
                    icc_sha256=icc,
                    icc_status="embedded" if icc else "unmanaged",
                    width_mm=25.4 * image.width / dpi_x,
                    height_mm=25.4 * image.height / dpi_y,
                )
        elif suffix == "svg":
            doc = ElementTree.parse(path).getroot()
            for dimension in ("width", "height"):
                val = doc.attrib[dimension]
                if not val.endswith("mm"):
                    raise EditError("The SVG is missing its physical dimensions.")
                item[f"{dimension}_mm"] = float(val[:-2])
        elif suffix == "pptx":
            with ZipFile(path) as deck:
                size = ElementTree.fromstring(deck.read("ppt/presentation.xml")).find(
                    "{*}sldSz"
                )
                if size is None:
                    raise EditError("Missing PowerPoint slide dimensions.")
                item.update(
                    _size(int(size.attrib["cx"]), int(size.attrib["cy"]), 36000)
                )
        elif suffix == "pdf":
            with path.open("rb") as stream:
                page = PdfReader(stream).pages[0]
                item.update(
                    _size(
                        float(page.mediabox.width),
                        float(page.mediabox.height),
                        72 / 25.4,
                    )
                )
                item["embedded_subsets"] = report["metrics"][
                    "embedded_pdf_font_subsets"
                ]
        if suffix not in ("png", "tiff"):
            if any(
                abs(item[k] - report["dimensions"][k]) > 0.01
                for k in ("width_mm", "height_mm")
            ):
                raise EditError(f"Unexpected physical dimensions in {path.name}.")
            item.update(mode="RGB", dpi=None, icc_status="not_checked")
    return files


def _manifest(folder: Path, body: Handoff, report: Report) -> dict:
    from bootstrap import VERSION

    decisions = {
        k: "confirmed" if v else "not_checked"
        for k, v in body.review.model_dump(exclude={"notes"}).items()
    }
    return {
        "format": "sci-vector.print-handoff/1",
        "version": VERSION,
        "checked_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "preset_revision": f"Sci Vector {VERSION}",
        "profile": report["profile"],
        "project_revision": body.expected,
        "status": report["status"],
        "review": decisions,
        "review_notes": body.review.notes.strip(),
        "findings": report["issues"],
        "fonts": report["fonts"],
        "files": _readback(folder, report),
        "limits": (
            "Status describes local preflight only. Unchecked items require separate review. "
            "No journal acceptance, scientific validation or press colour accuracy is implied."
        ),
    }


def _profile(body: Handoff, work: Path, profile: Profile) -> Profile:
    if body.icc_base64 is None:
        return profile
    try:
        data = b64decode(body.icc_base64, validate=True)
    except (Base64Error, ValueError) as exc:
        raise EditError("Supply a valid local CMYK output ICC profile.") from exc
    path = work / "press.icc"
    path.write_bytes(data)
    return Profile.model_validate({**profile.model_dump(), "icc_path": path})


def _pixel_proof(folder: Path, body: Handoff, title: str) -> dict:
    from figure_tools.colour_proof import build

    checkpoint("Checking the final PNG in six views…")
    with TemporaryDirectory(dir=folder.parent) as tmp:
        proof = Path(tmp) / "pixels"
        result = build(
            [folder / "figure.png"],
            proof,
            paper=body.background,
            keep_views=True,
            figure_title=title,
        )
        for file in proof.iterdir():
            name = "pixel-report.json" if file.name == "report.json" else file.name
            file.rename(folder / name)
    return result["sheets"][0]


def _pixels_only(scene: Scene, profile: Profile, folder: Path) -> None:
    from publication.raster import dimensions, write_rasters
    from publication.typography import font_paths

    folder.mkdir()
    rgb = profile.model_copy(update={"color_mode": "RGB", "icc_path": None})
    write_rasters(
        folder,
        svg_text(scene, width_mm=rgb.width_mm),
        dimensions(scene, rgb),
        font_paths(scene),
        rgb,
        None,
    )
    (folder / "figure.tiff").unlink()


def deliver(folder: Path, body: Handoff, *, pixels_only: bool = False) -> dict:
    scene = load(folder, body.expected).visible()
    profile = body.paper.profile(folder)
    dest = new_export(folder)
    with fresh_folder(dest) as stage:
        output = stage / "output"
        checkpoint("Preparing final-size artwork…")
        manifest = None
        if pixels_only:
            _pixels_only(scene, profile, output)
        else:
            with TemporaryDirectory(dir=stage) as tmp:
                report = publish(scene, output, _profile(body, Path(tmp), profile))
                checkpoint("Reading back print dimensions, fonts and profiles…")
                manifest = _manifest(output, body, report)
        stats = _pixel_proof(output, body, scene.title)
        if manifest:
            manifest["pixel_proof"] = {
                "background": body.background,
                "eligible_pairs": stats["eligible_pairs"],
                "marked_pixels": stats["marked_pixels"],
                "status": "no_samples" if not stats["eligible_pairs"] else "review",
            }
            save_json(output / "handoff.json", manifest)
        result = pack(stage, folder, dest.name)
        require(folder, body.expected)
    return {**result, "pixels": stats, "handoff": manifest}
