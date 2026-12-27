"""Carry an opaque project and revision reference through normal Office saves."""

from __future__ import annotations

from copy import copy
from pathlib import Path
from typing import Literal, Self
from zipfile import ZIP_DEFLATED, ZipFile

import lxml.etree as ET
from harness.graph import Record
from office_reader._package import P, Package
from pydantic import Field, model_validator

from .jobs import checkpoint
from .state import EditError

CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
TYPES = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
CONTENT = "http://schemas.openxmlformats.org/package/2006/content-types"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NAME = "SciVector.Checkout.v1"
CURRENT_NAME = "SciVector.Checkout.v2"
MIME = "application/vnd.openxmlformats-officedocument.custom-properties+xml"


class Checkout(Record):
    format: Literal["sci-vector.checkout/1", "sci-vector.checkout/2"] = (
        "sci-vector.checkout/1"
    )
    project: str = Field(pattern="^[0-9a-f]{32}$")
    revision: int = Field(ge=1)
    digest: str = Field(pattern="^[0-9a-f]{64}$")
    purpose: Literal["editable", "native"] | None = None
    page_emu: tuple[int, int] | None = None

    @model_validator(mode="after")
    def dimensions(self) -> Self:
        if self.format == "sci-vector.checkout/1":
            if self.purpose is not None or self.page_emu is not None:
                raise EditError("Unexpected legacy checkout metadata.")
        elif not self.purpose or not self.page_emu or min(self.page_emu) <= 0:
            raise EditError("Incomplete PowerPoint checkout. Open a separate project.")
        return self


def page_size(path: Path) -> tuple[int, int]:
    """Read the actual, unrounded size from the generated or original slide deck."""
    with Package(path) as package:
        return package.presentation(1)[2]


def _custom(package: Package) -> str | None:
    relations = [
        r for r in package.relationships("").values() if r.kind == "custom-properties"
    ]
    if not relations:
        return None
    if len(relations) != 1 or not relations[0].target:
        raise EditError("Ambiguous document properties.")
    return relations[0].target


def embedded(path: Path) -> Checkout | None:
    with Package(path) as package:
        key = _custom(package)
        if key is None:
            return None
        hits = [p for p in package.xml(key) if p.get("name") in {NAME, CURRENT_NAME}]
        if not hits:
            return None
        if len(hits) != 1:
            raise EditError("Ambiguous PowerPoint checkout metadata.")
        ref = Checkout.model_validate_json(hits[0].findtext(f"{{{TYPES}}}lpwstr", ""))
        if (hits[0].get("name") == NAME) != (ref.format == "sci-vector.checkout/1"):
            raise EditError("Inconsistent PowerPoint checkout metadata.")
        return ref


def slide_identity(path: Path) -> list[int]:
    """Slide IDs stay stable when users reorder pages and Office renumbers parts."""
    with Package(path) as package:
        _, root = package.linked_xml("", "officeDocument")
        if root is None:
            root = package.xml("ppt/presentation.xml")
        identifiers = [
            int(i.get("id", 0)) for i in root.findall(P + "sldIdLst/" + P + "sldId")
        ]
        if (
            not identifiers
            or min(identifiers) <= 0
            or len(set(identifiers)) != len(identifiers)
        ):
            raise EditError("This presentation has no unique slide IDs.")
        return identifiers


def _tree(package: Package, key: str) -> ET._Element:
    # Enforce the Office reader's bounded, no-DTD metadata policy first.
    package.xml(key)
    return ET.fromstring(
        package.zip.read(key), ET.XMLParser(resolve_entities=False, no_network=True)
    )


def stamp(path: Path, reference: Checkout) -> None:
    """Change only the package metadata in this staged export. Do not touch the source."""
    temp = path.with_suffix(".checkout")
    with Package(path) as package:
        parts = package.zip.infolist()
        if sum(item.file_size for item in parts) > 512_000_000:
            raise EditError("Split this deck before making an editable checkout.")
        if any(p.filename.lower().startswith("_xmlsignatures/") for p in parts):
            return  # Leave signed files intact. The sidecar is still available.
        key = _custom(package)
        output = {}
        if key is None:
            key = "docProps/custom.xml"
            if key in package.zip.NameToInfo:
                raise EditError(
                    "Unlinked custom properties part. Save a fresh copy first."
                )
            props = ET.Element(
                f"{{{CUSTOM}}}Properties", nsmap={None: CUSTOM, "vt": TYPES}
            )
            rels = _tree(package, "_rels/.rels")
            rid = "rIdSciVector"
            while rid in package.relationships(""):
                rid += "X"
            ET.SubElement(
                rels,
                f"{{{REL}}}Relationship",
                Id=rid,
                Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties",
                Target=key,
            )
            output["_rels/.rels"] = rels
            types = _tree(package, "[Content_Types].xml")
            ET.SubElement(
                types, f"{{{CONTENT}}}Override", PartName="/" + key, ContentType=MIME
            )
            output["[Content_Types].xml"] = types
        else:
            props = _tree(package, key)
            if props.tag != f"{{{CUSTOM}}}Properties":
                raise EditError("Unexpected custom-properties part.")
        for node in list(props):
            if node.get("name") in {NAME, CURRENT_NAME}:
                props.remove(node)
        pid = max([1, *[int(p.get("pid", "1")) for p in props]]) + 1
        ref = ET.SubElement(
            props,
            f"{{{CUSTOM}}}property",
            fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}",
            pid=str(pid),
            name=CURRENT_NAME if reference.page_emu else NAME,
        )
        ET.SubElement(ref, f"{{{TYPES}}}lpwstr").text = reference.model_dump_json(
            exclude_none=True
        )
        output[key] = props
        with ZipFile(temp, "x", ZIP_DEFLATED) as target:
            target.comment = package.zip.comment
            for item in parts:
                if item.filename not in output:
                    # Writing mutates ZipInfo offsets and CRC. Keep the reader's
                    # original metadata intact until the last chunk is verified.
                    with (
                        package.zip.open(item) as src,
                        target.open(copy(item), "w") as dst,
                    ):
                        while chunk := src.read(256 * 1024):
                            checkpoint()
                            dst.write(chunk)
            for name, root in output.items():
                target.writestr(
                    name,
                    ET.tostring(
                        root, encoding="UTF-8", xml_declaration=True, standalone=True
                    ),
                )
    temp.replace(path)
