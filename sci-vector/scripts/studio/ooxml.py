"""Index top-level DrawingML objects without normalizing unrelated XML.

A large watercolor has over a million points. Only materialise the trees of
objects the user touches. All other sibling fragments stay byte-identical.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final
from xml.parsers import expat
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import lxml.etree as ET

from .state import EditError

P: Final = "http://schemas.openxmlformats.org/presentationml/2006/main"
A: Final = "http://schemas.openxmlformats.org/drawingml/2006/main"
NI: Final = {"p": P, "a": A}
OBJECTS: Final = {"sp", "grpSp", "cxnSp", "pic", "graphicFrame", "contentPart"}


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    stop: int
    key: int


class SlideXML:
    """UTF-8 transitional OOXML. Other encodings and dialects are read-only."""

    def __init__(self, data: bytes):
        self.data = data
        self.slots: list[Span] = []
        self.last_id = 1
        self.namespaces: dict[str, str] = {}
        self.references: set[int] = set()
        self.tree_end = 0
        self._scan()

    def _scan(self) -> None:
        if b"\0" in self.data or b"<!DOCTYPE" in self.data or b"<!ENTITY" in self.data:
            raise EditError("PowerPoint edits require a UTF-8 XML slide without a DTD.")
        parser = expat.ParserCreate(namespace_separator="}")
        level, root, number, start = 0, 0, 0, 0

        def namespace(prefix: str | None, uri: str) -> None:
            if level < 3:
                self.namespaces["xmlns:" + prefix if prefix else "xmlns"] = uri

        def begin(name: str, attrs: dict[str, str]) -> None:
            nonlocal level, root, number, start
            level += 1
            if level > 128:
                raise EditError("Excessive nesting in slide.")
            if name == P + "}spTree" and level == 3:
                root = level
            elif (
                root
                and level == root + 1
                and name.startswith(P + "}")
                and name.rsplit("}", 1)[1] in OBJECTS
            ):
                number, start = 0, parser.CurrentByteIndex
            elif name == P + "}cNvPr":
                ident = int(attrs["id"])
                self.last_id = max(self.last_id, ident)
                if start and level == root + 3:
                    number = ident
            elif name == P + "}spTgt" and "spid" in attrs:
                self.references.add(int(attrs["spid"]))

        def end(name: str) -> None:
            nonlocal level, root, number, start
            if root and start and level == root + 1:
                if not number:
                    raise EditError("Top-level object has no usable ID.")
                stop = self.data.index(b">", parser.CurrentByteIndex) + 1
                self.slots.append(Span(start, stop, number))
                start = number = 0
            elif name == P + "}spTree" and level == 3:
                self.tree_end = parser.CurrentByteIndex
                root = 0
            level -= 1

        parser.StartNamespaceDeclHandler = namespace
        parser.StartElementHandler = begin
        parser.EndElementHandler = end
        try:
            parser.Parse(self.data, True)
        except (expat.ExpatError, KeyError) as exc:
            raise EditError("Cannot index this slide.") from exc
        if not self.tree_end or len({slot.key for slot in self.slots}) != len(
            self.slots
        ):
            raise EditError(
                "Missing slide tree or duplicate shape IDs. Use a new vector export."
            )

    def fragments(self) -> dict[int, bytes]:
        return {s.key: self.data[s.start : s.stop] for s in self.slots}

    def element(self, raw: bytes) -> ET._Element:
        attrs = " ".join(f"{k}={quoteattr(v)}" for k, v in self.namespaces.items())
        parser = ET.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
        root = ET.fromstring(f"<root {attrs}>".encode() + raw + b"</root>", parser)
        return root[0]

    def rebuild(
        self, fragments: dict[int, bytes], order: list[int], anchors: set[int]
    ) -> bytes:
        """Preserve invisible and unsupported objects at their original positions."""
        output = bytearray()
        last = 0
        visible = iter(order)
        for span in self.slots:
            output.extend(self.data[last : span.start])
            last = span.stop
            key = next(visible, None) if span.key in anchors else span.key
            if key is not None:
                output.extend(fragments[key])
        output.extend(self.data[last : self.tree_end])
        for key in visible:
            output.extend(fragments[key])
        output.extend(self.data[self.tree_end :])
        return bytes(output)


def identity(element: ET._Element) -> ET._Element:
    nv = element.find("*/p:cNvPr", NI)
    if nv is None:
        raise EditError("This PowerPoint object cannot be addressed.")
    return nv


def rewrite(original: Path, target: Path, part: str, payload: bytes) -> None:
    """Copy all relationships, notes and other slides without interpreting them."""
    with (
        ZipFile(original) as before,
        ZipFile(target, "x", compression=ZIP_DEFLATED) as after,
    ):
        if sum(item.file_size for item in before.infolist()) > 512_000_000:
            raise EditError(
                "Split the deck before editing more than 512 MB of unpacked data."
            )
        if any(
            name.lower().startswith("_xmlsignatures/") for name in before.namelist()
        ):
            raise EditError("The signed deck is read-only. Export a new slide.")
        after.comment = before.comment
        for item in before.infolist():
            after.writestr(
                item, payload if item.filename == part else before.read(item)
            )
