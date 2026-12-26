"""Export from one revision. Only a private workspace includes source history."""

from __future__ import annotations

import os
from collections import OrderedDict
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter
from harness.graph import Identifier, Record
from harness.sources import fingerprint
from motion import Timeline, animate, reveal
from publication import Profile, publish
from pydantic import Field

from .delivery import deliver, selected
from .detail import DetailSettings, export_detail
from .history import fresh_folder, index, read
from .jobs import checkpoint
from .library import Key, Payload, inside, project
from .packages import archive_history, project_files, review_copy, share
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
    mode: Literal[
        "office", "print", "motion", "detail", "unfold", "share", "project"
    ] = "office"
    credits: str = Field(default="", max_length=4096)
    reviewed: bool = False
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
    if options.mode in {"project", "share"} and options.only:
        raise EditError("Use Editable figure to export a selection.")
    sheet = read(folder, journal, journal.head)
    label = token_hex(8)
    destination = inside(folder, "exports", label)
    with fresh_folder(destination) as stage:
        bundle = stage / "output"
        checkpoint("Preparing the selected revision…")
        match options.mode:
            case "share":
                share(folder, sheet, bundle, options.credits, options.reviewed)
            case "office" | "project":
                deliver(folder, bundle, only=options.only, expected=options.expected)
                if options.mode == "project":
                    project_files(folder, journal, bundle)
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
        checkpoint("Packaging the files…")
        names = sorted(
            f.name for f in bundle.iterdir() if f.is_file() and not f.is_symlink()
        )
        with ZipFile(
            stage / "Sci-Vector.zip", "x", compression=ZIP_DEFLATED, compresslevel=4
        ) as archive:
            for name in names:
                checkpoint()
                archive.write(bundle / name, name)
            if options.mode == "project":
                archive_history(folder, journal, archive)
        native = bool(
            sheet.native and options.mode in {"office", "project"} and not options.only
        )
        launchable = (
            options.mode in {"share", "office", "project"}
            and not native
            and "figure.pptx" in names
        )
        digest = fingerprint(bundle / "figure.pptx") if launchable else None
    if os.name == "nt":
        with _lock:
            _recent[destination] = digest
            while len(_recent) > 64:
                _recent.popitem(last=False)
    url = f"/api/projects/{folder.name}/download/{label}/"
    return {
        "files": {f: url + f for f in names},
        "zip": url + "Sci-Vector.zip",
        "revision": journal.head,
        "native": native,
        "powerpoint": (
            {
                "roundtrip": not bool(options.only),
                "kind": "selection"
                if options.only
                else "native"
                if native
                else "editable",
                "checkout": "checkout.json" if not options.only else None,
                "warnings": list(sheet.warnings) if sheet.native else [],
            }
            if options.mode in {"office", "project"}
            else None
        ),
        "desktop": url.replace("/download/", "/open/") if os.name == "nt" else None,
        "open_pptx": launchable and os.name == "nt",
    }


# Limit desktop actions to exports produced in this process. No path parameter,
# executable, shell command, imported deck or session-persistent authorization.
_recent: OrderedDict[Path, str | None] = OrderedDict()
_lock = Lock()


def _launch(folder: Path, export_key: str, kind: Literal["folder", "pptx"]) -> None:
    base = inside(folder, "exports", export_key)
    with _lock:
        if os.name != "nt" or base not in _recent:
            raise EditError("Prepare a new copy in this desktop session first.")
        digest = _recent[base]
    target = inside(base, "output")
    if base.resolve() != base or target.resolve() != target or not target.is_dir():
        raise EditError("Export moved. Prepare a new copy.")
    if kind == "pptx":
        target = inside(target, "figure.pptx")
        if not digest or not target.is_file() or fingerprint(target) != digest:
            raise EditError("Open only an unchanged, newly generated presentation.")
    try:
        os.startfile(str(target))
    except OSError as exc:
        raise EditError(
            "Download this file and open it in your preferred application."
        ) from exc


def register(router: APIRouter, root: Path) -> None:
    @router.post("/projects/{key}/open/{export_key}/{kind}")
    def launch(key: Key, export_key: Key, kind: Literal["folder", "pptx"]):
        _launch(project(root, key), export_key, kind)
        return {"opened": True}

    @router.get("/projects/{key}/sharing")
    def check_sharing(key: Key, expected: int):
        path = project(root, key)
        journal = index(path)
        if expected != journal.head:
            raise EditError("Reload the latest revision before sharing.")
        return review_copy(path, read(path, journal, journal.head))

    @router.post("/preferences/print")
    def save_settings(body: PaperSettings):
        body.profile()
        with TemporaryDirectory(dir=root) as temporary:
            file = Path(temporary) / "settings.json"
            file.write_text(body.model_dump_json(), encoding="utf8")
            file.replace(inside(root, "print-settings.json"))
        return body

    @router.get("/preferences/print")
    def load_settings():
        path = inside(root, "print-settings.json")
        if not path.is_file():
            raise EditError("Save a print preset in this workspace first.")
        return PaperSettings.model_validate_json(path.read_bytes())
