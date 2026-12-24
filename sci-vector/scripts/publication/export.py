"""Write and inspect a new handoff. No Office or source-file writes."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from harness.exports import DML, PPT, svg_text, write_pdf, write_powerpoint
from harness.scene import Scene
from harness.sources import fingerprint
from PIL import Image
from pptx.opc.oxml import serialize_part_xml
from pptx.oxml import parse_xml
from pptx.oxml.xmlchemy import OxmlElement
from pypdf import PdfReader
from pypdf.generic import DictionaryObject

from .checks import inspect
from .profile import Profile, PublicationError
from .raster import press_profile, write_rasters
from .report import Report, flag, markdown
from .typography import font_paths


def _powerpoint(scene: Scene, folder: Path, width_mm: float) -> None:
    """Preserve native shapes and translucent text, with fixed ZIP timestamps."""
    raw = folder / ".original.pptx"
    write_powerpoint(scene, raw, width_mm=width_mm)
    labels = [m for layer in scene.layers for m in layer.marks if m.text]
    with ZipFile(raw) as base, ZipFile(folder / "figure.pptx", "w") as result:
        for name in base.namelist():
            data = base.read(name)
            if name == "ppt/presentation.xml":
                size = parse_xml(data).find(f"{{{PPT}}}sldSz")
                expected = (width_mm, width_mm * scene.h / scene.w)
                if size is None or any(
                    abs(int(size.attrib[k]) - mm * 36000) > 1
                    for k, mm in zip(("cx", "cy"), expected, strict=True)
                ):
                    raise PublicationError("PPTX size mismatch.")
            if name == "ppt/slides/slide1.xml":
                slide = parse_xml(data)
                runs = slide.findall(f".//{{{DML}}}r")
                if (
                    len(runs) != len(labels)
                    or slide.find(f".//{{{PPT}}}pic") is not None
                ):
                    raise PublicationError("Expected live PPTX text and native paths.")
                for run, mark in zip(runs, labels, strict=True):
                    if run.findtext(f"{{{DML}}}t") != mark.text:
                        raise PublicationError(
                            "A PowerPoint text run changed during export."
                        )
                    if mark.opacity < 1:
                        fill = run.find(f".//{{{DML}}}srgbClr")
                        if fill is None:
                            raise PublicationError("Missing PowerPoint text colour.")
                        alpha = OxmlElement("a:alpha")
                        alpha.set("val", str(round(100000 * mark.opacity)))
                        fill.append(alpha)
                data = serialize_part_xml(slide)
            result.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    raw.unlink()


def _embedded_fonts(page: DictionaryObject) -> int:
    resources = page["/Resources"]
    if not isinstance(resources, DictionaryObject) or "/Font" not in resources:
        return 0
    fonts = resources["/Font"]
    count = 0
    if isinstance(fonts, DictionaryObject):
        for ref in fonts.values():
            font = ref.get_object()
            if isinstance(font, DictionaryObject) and "/FontDescriptor" in font:
                desc = font["/FontDescriptor"]
                if isinstance(desc, DictionaryObject) and "/FontFile2" in desc:
                    count += 1
    return count


def _check_files(folder: Path, report: Report, profile: Profile) -> None:
    """Read back the files at their actual print size before exposing the folder."""
    size = report["dimensions"]
    for name, mode in (("figure.png", "RGBA"), ("figure.tiff", profile.color_mode)):
        with Image.open(folder / name) as image:
            if (
                image.size != (size["width_px"], size["height_px"])
                or image.mode != mode
                or getattr(image, "n_frames", 1) != 1
                or any(
                    abs(v - profile.dpi) > 0.02 for v in image.info.get("dpi", (0, 0))
                )
            ):
                raise PublicationError(
                    f"Unexpected colour, size or resolution in {name}."
                )
    with (folder / "figure.pdf").open("rb") as stream:
        pdf = PdfReader(stream)
        page = pdf.pages[0]
        if (
            len(pdf.pages) != 1
            or page.images.keys()
            or any(
                abs(float(bound) - mm * 72 / 25.4) > 0.01
                for bound, mm in (
                    (page.mediabox.width, size["width_mm"]),
                    (page.mediabox.height, size["height_mm"]),
                )
            )
        ):
            raise PublicationError("Expected a single vector PDF page at final size.")
        count = _embedded_fonts(page)
        report["metrics"]["embedded_pdf_font_subsets"] = count
        if report["fonts"] and not count:
            flag(
                report, "pdf_font_embedding", "No embedded TrueType font found in PDF."
            )
    count = (folder / "figure.tiff").stat().st_size
    report["metrics"]["tiff_bytes"] = count
    if profile.id.startswith("plos-") and count >= 10_000_000:
        flag(
            report,
            "journal_file_size",
            "TIFF is at least 10 MB. Check PLOS ONE's size limit.",
        )


def _fresh(folder: Path) -> None:
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(
            f"Choose a new output directory. Already exists: {folder}"
        )


def deliver(scene: Scene, folder: Path, profile: Profile) -> Report:
    _fresh(folder)
    press = press_profile(profile.icc_path)
    report = inspect(scene, profile, press=press)
    if report["errors"]:
        raise PublicationError(" ".join(report["errors"][:4]))
    folder.parent.mkdir(exist_ok=True, parents=True)
    stage = folder.parent / (".publication-" + uuid4().hex)
    stage.mkdir()
    try:
        svg = svg_text(scene, width_mm=profile.width_mm)
        (stage / "figure.svg").write_text(svg, encoding="utf8", newline="\n")
        write_rasters(
            stage, svg, report["dimensions"], font_paths(scene), profile, press
        )
        write_pdf(scene, stage / "figure.pdf", width_mm=profile.width_mm)
        _powerpoint(scene, stage, profile.width_mm)
        _check_files(stage, report, profile)
        (stage / "caption.txt").write_text(
            report["caption"] + "\n", encoding="utf8", newline="\n"
        )
        report["files"] = {p.name: fingerprint(p) for p in sorted(stage.iterdir())}
        (stage / "report.md").write_text(
            markdown(report), encoding="utf8", newline="\n"
        )
        (stage / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
            newline="\n",
        )
        _fresh(folder)
        stage.rename(folder)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return report
