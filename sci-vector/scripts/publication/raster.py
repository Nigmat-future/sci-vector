"""Render at the requested pixel grid and flatten only the TIFF onto paper."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from struct import pack
from typing import Final
from xml.etree import ElementTree as etree

import resvg_py
from harness.exports import points_size
from harness.scene import Scene
from harness.sources import digest
from PIL import Image, ImageCms

from .profile import Profile, PublicationError
from .report import Dimensions

MAX_PIXELS: Final = 40_000_000
MAX_EDGE: Final = 32_767
MAX_ICC: Final = 16 * 1024 * 1024


def dimensions(scene: Scene, profile: Profile) -> Dimensions:
    """Calculate both pixel axes from physical units, rounding only once."""
    if not (0 < scene.w <= 32768 and 0 < scene.h <= 32768):
        raise PublicationError("Invalid source canvas dimensions.")
    height_mm = profile.width_mm * scene.h / scene.w
    width = round(profile.width_mm * profile.dpi / 25.4)
    height = round(height_mm * profile.dpi / 25.4)
    if width * height > MAX_PIXELS or max(width, height) > MAX_EDGE:
        raise PublicationError(
            f"Requested {width} × {height} pixels. Reduce DPI or width to fit "
            f"{MAX_PIXELS:,} pixels and {MAX_EDGE:,} pixels per edge."
        )
    if not 914400 <= round(height_mm * 36000) <= 51206400:
        raise PublicationError(
            f"Height {height_mm:.3f} mm falls outside PowerPoint's 25.4–1422.4 mm "
            "slide range. Change width or canvas proportions."
        )
    return Dimensions(
        width_mm=profile.width_mm,
        height_mm=height_mm,
        width_px=width,
        height_px=height,
        dpi=profile.dpi,
        pt_per_unit=points_size(scene, width_mm=profile.width_mm)[2],
    )


@lru_cache(maxsize=1)
def srgb() -> bytes:
    # LittleCMS writes the current UTC time to the ICC header. Normalize the
    # synthetic profile only. An input press profile must remain byte-identical.
    data = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    return data[:24] + pack(">6H", 2000, 1, 1, 0, 0, 0) + data[36:]


@dataclass(frozen=True, slots=True)
class Press:
    """Keep the checked profile and its transform together through delivery."""

    data: bytes
    transform: ImageCms.ImageCmsTransform


def press_profile(path: Path | None) -> Press | None:
    if path is None:
        return None
    if not path.is_file() or path.stat().st_size > MAX_ICC:
        raise PublicationError("Supply a local CMYK ICC output profile up to 16 MiB.")
    with path.open("rb") as file:
        data = file.read(MAX_ICC + 1)
    if len(data) > MAX_ICC or data[16:20] != b"CMYK" or data[36:40] != b"acsp":
        raise PublicationError("Expected a CMYK ICC output profile.")
    try:
        transform = ImageCms.buildTransform(
            ImageCms.ImageCmsProfile(BytesIO(srgb())),
            ImageCms.ImageCmsProfile(BytesIO(data)),
            "RGB",
            "CMYK",
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
        )
    except (ImageCms.PyCMSError, OSError, ValueError) as exc:
        raise PublicationError(
            "Could not build the sRGB to CMYK ICC transform."
        ) from exc
    return Press(data, transform)


def color_info(profile: Profile, press: Press | None) -> dict[str, str]:
    info = {
        "png": "PNG retains alpha with embedded sRGB.",
        "vectors": "SVG, PDF and PPTX use RGB colours. PDF uses DeviceRGB.",
        "paper": "TIFF is one LZW-compressed page composited on white with no alpha.",
    }
    if press:
        info["tiff"] = (
            "LittleCMS converts sRGB to embedded CMYK using relative colorimetric intent."
        )
        info["icc_sha256"] = digest(press.data)
    elif profile.color_mode == "CMYK":
        info["tiff"] = "Unmanaged CMYK conversion. No press ICC profile or ink limit."
    else:
        info["tiff"] = "RGB TIFF with embedded sRGB."
    return info


def pixels(
    svg: str,
    width: int,
    height: int,
    fonts: tuple[str, ...] = (),
    *,
    white: bool = False,
) -> bytes:
    # resvg scales to fit and can add a pixel when given only a width. Supply
    # an integral viewport for the raster copy, leaving the vector file intact.
    root = etree.fromstring(svg.encode("utf8"))
    root.set("width", str(width))
    root.set("height", str(height))
    root.set("preserveAspectRatio", "none")
    return resvg_py.svg_to_bytes(
        svg_string=etree.tostring(root, encoding="unicode"),
        skip_system_fonts=True,
        font_files=list(fonts),
        background="#FFFFFF" if white else None,
    )


def write_rasters(
    folder: Path,
    svg: str,
    size: Dimensions,
    fonts: tuple[str, ...],
    profile: Profile,
    press: Press | None,
) -> None:
    width, height = size["width_px"], size["height_px"]
    dpi = (profile.dpi, profile.dpi)
    # Allocate the white sheet after resvg releases its buffers, then release
    # the decoded RGBA and compressed PNG before allocating a CMYK image.
    with ExitStack() as images:
        with (
            BytesIO(pixels(svg, width, height, fonts)) as stream,
            Image.open(stream) as proof,
        ):
            if proof.size != (width, height) or proof.mode != "RGBA":
                raise PublicationError(
                    "Rasterizer returned an unexpected size or colour mode."
                )
            if proof.getbbox() is None:
                raise PublicationError("The rendered canvas is fully transparent.")
            proof.save(folder / "figure.png", dpi=dpi, icc_profile=srgb())
            paper = images.enter_context(Image.new("RGB", (width, height), "white"))
            paper.paste(proof, mask=proof)
        dest = folder / "figure.tiff"
        if profile.color_mode == "RGB":
            paper.save(dest, dpi=dpi, icc_profile=srgb(), compression="tiff_lzw")
            return
        cmyk = press.transform.apply(paper) if press else paper.convert("CMYK")
        with cmyk:
            cmyk.save(
                dest,
                dpi=dpi,
                compression="tiff_lzw",
                icc_profile=press.data if press else None,
            )
