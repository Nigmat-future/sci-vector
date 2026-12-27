"""A fixed three-section comparison, independent of project edits and study drafts."""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal

from fastapi import APIRouter
from harness.exports import svg_text, write_pdf, write_powerpoint
from harness.graph import load_graph
from harness.slides import write_deck
from harness.sources import save_json
from sculpt.adjust import starter

from .jobs import checkpoint
from .library import Key, project
from .section_plate import (
    CX,
    CY,
    TARGET,
    ZOOM,
    Finish,
    Projection,
    R,
    compose,
    project_view,
)
from .state import EditError
from .structure_worker import _command, _run
from .variations_io import Revision, checked, preview, publish

CUTS = {"shallow": 0.55, "middle": 0.0, "deep": -0.55}
WIDTH_MM = 183
TITLE = "Vesicle in section"
LIMIT = "Schematic. Offsets locate the cut in model units. No time course or physical scale is implied."


class Series(Revision):
    finish: Finish = "focused"


class Preview(Series):
    cut: Literal["shallow", "middle", "deep"] | None = None


class Delivery(Series):
    asset: Literal["shallow", "middle", "deep", "deck"]


# All inputs to the child worker come from the bundled preset. Do not cache user
# recipes, workspace paths, generated download links or mutable Scene instances.
@lru_cache(maxsize=len(CUTS))
def render(name: str) -> Projection:
    recipe = starter("vesicle").model_copy(update={"section": CUTS[name]})
    with TemporaryDirectory(prefix="sv-section-") as tmp:
        work = Path(tmp)
        (work / "recipe.json").write_text(recipe.model_dump_json(), encoding="utf8")
        _run(
            [
                *_command(),
                "sculpt",
                "--recipe",
                "recipe.json",
                "--graph",
                "-o",
                "drawing",
            ],
            work,
            f"Unable to render the {name} vesicle section. Please try again.",
        )
        checkpoint(f"Drawing the {name} section detail…")
        scene = load_graph(work / "drawing" / "graph.json").scene()
    return project_view(scene)


def describe(name, projection):
    return {
        "name": name,
        "offset": CUTS[name],
        "visible_pixels": projection.pixels,
        "marker_source_xy": projection.point,
        "status": projection.status,
    }


@lru_cache(maxsize=len(CUTS) * 3)
def _image(name: str, finish: Finish) -> str:
    return preview(compose(render(name), name, CUTS[name], finish), size=1600)


def proof(request: Preview) -> dict:
    frames = []
    for name in (request.cut,) if request.cut else CUTS:
        checkpoint(f"Drawing the {name} section…")
        frame = describe(name, render(name))
        frames.append({**frame, "preview": _image(name, request.finish)})
    return {
        "frames": frames,
        "finish": request.finish,
        "target": TARGET,
        "magnification": ZOOM,
    }


def _notes(name: str, projection: Projection):
    guidance = {
        "shallow": "Locate the two rows of lipid heads along the raised edge of the opening.",
        "middle": "Compare the rim with the previous section. The observation circle stays in place.",
        "deep": "Look just inside the lower rim and compare the newly exposed region.",
    }
    dot = " The dot marks the exposed area." if projection.point else ""
    return f"{guidance[name]} {projection.status}.{dot} The right view enlarges the same field 3×. {LIMIT}"


def export(bundle: Path, request: Delivery) -> dict:
    """Provide both paper formats for one cut, or a deck with live text and speaker notes."""
    bundle.mkdir()
    frames = []
    deck = request.asset == "deck"
    names = CUTS if deck else (request.asset,)
    with TemporaryDirectory(dir=bundle) as tmp:
        slides = []
        for name in names:
            checkpoint(f"Writing the {name} section…")
            projection = render(name)
            frames.append(describe(name, projection))
            scene = compose(projection, name, CUTS[name], request.finish)
            if deck:
                path = Path(tmp) / f"{name}.pptx"
                write_powerpoint(scene, path)
                slides.append(
                    (path, f"{name.capitalize()} cut", _notes(name, projection))
                )
            else:
                file = bundle / f"vesicle-{name}"
                file.with_suffix(".svg").write_text(
                    svg_text(scene, width_mm=WIDTH_MM), encoding="utf8"
                )
                write_pdf(scene, file.with_suffix(".pdf"), width_mm=WIDTH_MM)
        if deck:
            write_deck(bundle / "vesicle-sections.pptx", TITLE, slides)
    report = {
        "format": "sci-vector.section-series/1",
        "subject": "vesicle",
        "target": TARGET,
        "finish": request.finish,
        "notice": LIMIT,
        "base_recipe": starter("vesicle").model_dump(mode="json"),
        "source_page": [1440, 1080],
        "field": {"center": [CX, CY], "radius": R, "magnification": ZOOM},
        "mask": {"width": 2880, "height": 2160, "threshold_exclusive": 200},
        "frames": frames,
    }
    save_json(bundle / "sections.json", report)
    return report


def register(router: APIRouter, root: Path) -> None:
    # Limit peak memory across tabs. Reuse the same lock for previews and downloads.
    busy = Lock()

    @contextmanager
    def active(key, expected):
        folder = project(root, key)
        checked(folder, expected)
        if not busy.acquire(blocking=False):
            raise EditError(
                "A vesicle series is already being prepared. Try again when it finishes."
            )
        try:
            yield folder
        finally:
            busy.release()

    @router.post("/projects/{key}/study/sections/draw")
    def draw(key: Key, body: Preview):
        with active(key, body.expected) as folder:
            result = proof(body)
            checkpoint()
            checked(folder, body.expected)
            return result

    @router.post("/projects/{key}/study/sections/deliver")
    def deliver(key: Key, body: Delivery):
        with active(key, body.expected) as folder:
            return publish(
                folder, body.expected, "sections", lambda path: export(path, body)
            )
