"""Store a local coreCIF alongside a native crystal drawing and its view settings."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from fastapi import APIRouter
from harness.graph import Graph, Record
from pydantic import Field, model_validator

from .library import Key, inside, project
from .state import EditError, Sheet

FORMAT = "sci-vector.crystal/1"
MAX_CIF = 16 * 1024 * 1024


class SiteInstance(Record):
    """The source digest and block live on the parent crystal record.

    A wrapped fractional position, not the transient expanded vertex index,
    identifies the symmetry image. Its lattice offset identifies one instance.
    """

    label: str = Field(min_length=1, max_length=64, pattern=r"^[^\x00-\x1f]+$")
    position: tuple[float, float, float]
    offset: tuple[int, int, int]

    @model_validator(mode="after")
    def wrapped(self):
        if not all(0 <= v < 1 for v in self.position):
            raise ValueError("Invalid wrapped site position.")
        return self


class LinkedViews(Record):
    site: SiteInstance
    scope: Literal["all", "instance"]
    cell: Literal[0, 1]
    width: Literal[89, 183]


class CrystalView(Record):
    look: Literal[
        "porcelain",
        "facet",
        "engrave",
        "halo",
        "poster",
        "ink",
        "enamel",
        "wire",
        "press",
        "paper",
        "chrome",
        "satin",
    ] = "porcelain"
    block: int = Field(ge=0, lt=128)
    view: int = Field(ge=0, le=16)
    turn: tuple[float, float, float, float]
    focus: str = Field(default="", pattern="^([A-Z][a-z]?)?$")
    size: int = Field(ge=65, le=130)
    hydrogens: bool
    contacts: bool
    accent: bool = True
    linked: LinkedViews | None = None

    @model_validator(mode="after")
    def rotation(self):
        if abs(sum(x * x for x in self.turn) - 1) > 1e-5:
            raise ValueError("Invalid crystal orientation.")
        return self


class Drawing(Record):
    graph: Graph
    settings: CrystalView
    cif: str = Field(min_length=1, max_length=MAX_CIF)
    note: str = Field(default="", max_length=4096)
    parent: Key | None = None
    expected: int | None = Field(default=None, ge=1)


def linked_width(folder: Path) -> int | None:
    """Use the same physical scale for a plate and its Office return baseline."""
    from harness.sources import read_json

    path = inside(folder, "structure.json")
    if path.is_file():
        record = read_json(path)
        if record.get("format") == FORMAT:
            linked = record["settings"].get("linked")
            if linked is not None:
                return LinkedViews.model_validate(linked).width
    return None


def fetch_cod(code: str) -> str:
    """Fetch one public COD record. Local files and CCDC IDs never enter this path."""
    import re
    import ssl
    import time
    from http.client import HTTPException, HTTPSConnection

    import certifi

    if not re.fullmatch(r"[1-9][0-9]{6}", code):
        raise EditError("Enter a seven-digit COD ID.")
    connection = HTTPSConnection(
        "www.crystallography.net",
        timeout=15,
        context=ssl.create_default_context(cafile=certifi.where()),
    )
    try:
        # A fixed HTTPS origin and path, with no redirects or browser cookies.
        deadline = time.monotonic() + 30
        connection.request(
            "GET", f"/cod/{code}.cif", headers={"User-Agent": "Sci-Vector-Crystals"}
        )
        with connection.getresponse() as response:
            if response.status in (404, 410):
                raise EditError(f"COD has no public record for {code}.")
            if response.status != 200:
                raise EditError(f"COD returned HTTP {response.status}.")
            size = response.length
            if size is not None and size > MAX_CIF:
                raise EditError("The CIF exceeds 16 MiB.")
            data = bytearray()
            while chunk := response.read1(64 * 1024):
                if time.monotonic() > deadline:
                    raise EditError("COD took too long to respond.")
                if len(data) + len(chunk) > MAX_CIF:
                    raise EditError("The CIF exceeds 16 MiB.")
                data.extend(chunk)
            if size is not None and len(data) != size:
                raise EditError("Incomplete CIF from COD.")
        text = data.decode("utf8")
        if not re.search(
            rf"(?im)^[ \t]*_cod_database_code[ \t]+['\"]?{code}['\"]?(?:\s|$)", text
        ):
            raise EditError("The CIF does not match the requested COD ID.")
        return text
    except (OSError, HTTPException, UnicodeDecodeError) as exc:
        raise EditError("Could not read a CIF from COD.") from exc
    finally:
        connection.close()


def register(router: APIRouter, root: Path):
    from .molecule import _publish, _source

    @router.get("/crystals/cod/{code}")
    def cod(code: str):
        from fastapi.responses import PlainTextResponse

        return PlainTextResponse(fetch_cod(code))

    @router.get("/projects/{key}/crystal")
    def original(key: Key, expected: int):
        path, record = _source(project(root, key), expected, crystal=True)
        return {
            "cif": path.read_bytes().decode("utf8"),
            "settings": CrystalView.model_validate(record["settings"]),
        }

    @router.post("/crystals/draw")
    def create(body: Drawing):
        data = body.cif.encode("utf8")
        if len(data) > MAX_CIF or "_atom_site_label" not in body.cif.lower():
            raise EditError("Choose a coreCIF coordinate file up to 16 MiB.")
        digest = sha256(data).hexdigest()
        parent = None
        if body.parent is not None:
            if body.expected is None:
                raise EditError("Reopen the source project before redrawing.")
            parent = project(root, body.parent)
            _, source = _source(parent, body.expected, crystal=True)
            if source["sha256"] != digest:
                raise EditError("The crystal source changed. Open the file again.")
        graph = body.graph
        if not graph.layers or not any(v.role == "node" for v in graph.layers):
            raise EditError("This projection has no crystal sites.")
        sheet = Sheet(
            graph=graph,
            locked=frozenset(v.id for v in graph.layers if v.role == "ground"),
            warnings=tuple(
                filter(
                    None,
                    (
                        "Local CIF projection. Check the geometry and cite the source.",
                        body.note,
                    ),
                )
            ),
        )
        metadata = {
            "format": FORMAT,
            "sha256": digest,
            "settings": body.settings.model_dump(mode="json", exclude_none=True),
        }
        with TemporaryDirectory(dir=root, prefix=".crystal-") as tmp:
            path = Path(tmp) / "structure.cif"
            path.write_bytes(data)
            return _publish(
                root, sheet, path, metadata, graph.title[:160], parent, body.expected
            )
