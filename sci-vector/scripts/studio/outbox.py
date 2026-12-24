"""Export from one named revision. Never publish the source index or history."""

from __future__ import annotations

from pathlib import Path
from secrets import token_hex
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from harness.graph import Identifier, Record
from motion import Timeline, animate, reveal
from publication import Profile, publish
from pydantic import Field

from .delivery import deliver, selected
from .detail import DetailSettings, export_detail
from .history import fresh_folder, index, read
from .library import Payload, inside
from .state import EditError


class PaperSettings(Record):
    """A local web form may pick a profile, but must never supply an arbitrary ICC file path."""

    id: str = Field(default="single", max_length=48)
    width_mm: float | None = None
    dpi: int | None = None
    min_font_pt: float | None = None
    min_line_pt: float | None = None
    color_mode: Literal["RGB", "CMYK"] | None = None

    def profile(self) -> Profile:
        return Profile.model_validate(self.model_dump(exclude_none=True))


class Delivery(Record):
    mode: Literal["office", "print", "motion", "detail", "unfold"] = "office"
    expected: int = Field(ge=1)
    only: tuple[Identifier, ...] = ()
    paper: PaperSettings = PaperSettings()
    detail: DetailSettings = DetailSettings()
    formats: tuple[Literal["html", "pptx", "mp4", "gif"], ...] = ("html",)
    fps: int = Field(default=24, ge=1, le=60)
    width: int = Field(default=960, ge=160, le=2560)
    timeline: Timeline | None = None


def export(folder: Path, options: Delivery) -> Payload:
    journal = index(folder)
    if options.expected != journal.head:
        raise EditError("The figure changed. Reload before export.")
    sheet = read(folder, journal, journal.head)
    label = token_hex(8)
    destination = inside(folder, "exports", label)
    with fresh_folder(destination) as stage:
        bundle = stage / "output"
        match options.mode:
            case "office":
                deliver(folder, bundle, only=options.only, expected=options.expected)
            case "print":
                publish(selected(sheet, options.only), bundle, options.paper.profile())
            case "detail":
                export_detail(
                    sheet,
                    bundle,
                    options.only,
                    options.detail,
                    options.formats,
                    options.width,
                    options.fps,
                )
            case "unfold":
                from .unfold import export_parts

                export_parts(
                    sheet,
                    bundle,
                    options.only,
                    options.detail,
                    options.formats,
                    options.width,
                    options.fps,
                )
            case "motion":
                art = selected(sheet, options.only)
                timeline = options.timeline or reveal(art)
                if {"gif", "mp4"} & set(
                    options.formats
                ) and timeline.duration * options.fps > 3600:
                    raise EditError(
                        "For sequences longer than 3600 frames use the offline CLI."
                    )
                animate(
                    art,
                    bundle,
                    timeline,
                    formats=options.formats,
                    width=options.width,
                    fps=options.fps,
                )
        names = sorted(
            f.name for f in bundle.iterdir() if f.is_file() and not f.is_symlink()
        )
        with ZipFile(
            stage / "Sci-Vector.zip", "x", compression=ZIP_DEFLATED, compresslevel=4
        ) as archive:
            for name in names:
                archive.write(bundle / name, name)
    url = f"/api/projects/{folder.name}/download/{label}/"
    return {
        "files": {f: url + f for f in names},
        "zip": url + "Sci-Vector.zip",
        "revision": journal.head,
        "native": bool(sheet.native and options.mode == "office" and not options.only),
    }
