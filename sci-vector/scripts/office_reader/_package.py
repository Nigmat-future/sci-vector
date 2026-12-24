"""Bounded, read-only OPC access. Relationship targets are ZIP member names only."""

from __future__ import annotations

import posixpath
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
STRICT = {
    "{http://purl.oclc.org/ooxml/presentationml/main}": P,
    "{http://purl.oclc.org/ooxml/drawingml/main}": A,
    "{http://purl.oclc.org/ooxml/officeDocument/relationships}": R,
}

MIB = 1024 * 1024
MAX_SLIDE = 96 * MIB
MAX_METADATA = 2 * MIB
MAX_IMAGE = 4 * MIB


def _transitional(tag):
    ns, _, local = tag.partition("}")
    return STRICT.get(ns + "}", ns + "}") + local if local else tag


class SafeTree(ET.TreeBuilder):
    """Also used by the slide stream, which frees each completed leaf shape."""

    def __init__(self, max_nodes=60_000, watch=()):
        super().__init__()
        self.remaining = max_nodes
        self.stack = []
        self.strict = False
        self.watch = watch

    def doctype(self, name, pubid, system):
        raise ValueError("PPTX XML must not contain a DTD or entity declarations")

    def start(self, tag, attrs):
        if not self.stack:
            self.strict = tag.startswith("{http://purl.oclc.org/")
        if self.strict:
            tag = _transitional(tag)
            attrs = {_transitional(k): v for k, v in attrs.items()}
        self.remaining -= 1
        if self.remaining < 0 or len(self.stack) >= 96:
            raise ValueError("PPTX XML exceeds element or nesting limits")
        self.stack.append(ET.TreeBuilder.start(self, tag, attrs))

    def end(self, tag):
        self.stack.pop()
        element = ET.TreeBuilder.end(self, _transitional(tag) if self.strict else tag)
        if element.tag in self.watch:
            self.consume(element)

    def consume(self, element):
        """Optional close-tag handler, outside the hot path for point elements."""
        raise NotImplementedError


class _BoundedFile:
    """Stop ZipFile allocating an unbounded central directory before infolist()."""

    def __init__(self, stream):
        self.stream = stream
        self.seek = stream.seek
        self.tell = stream.tell
        self.seekable = stream.seekable

    def read(self, size=-1):
        # ZipFile only needs unqualified reads for the small end-of-file records.
        if size > 4 * MIB:
            raise ValueError("PPTX ZIP directory is too large")
        return self.stream.read(4 * MIB if size < 0 else size)


def _target(part, target):
    """Resolve package-relative paths without ever touching the host filesystem."""
    path = unquote(target)
    if not path or path.startswith("//") or any(c in path for c in "\\:?#\0"):
        return None
    parts = [] if path.startswith("/") else part.split("/")[:-1]
    for segment in path.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(segment)
    return "/".join(parts)


@dataclass(frozen=True)
class Relationship:
    kind: str
    target: str | None


class Package:
    def __init__(self, path: Path):
        self.path = path
        self.metadata_left = 12 * MIB
        self.image_bytes_left = 48 * MIB
        self.image_pixels_left = 48_000_000
        self._relationships = {}

    def __enter__(self):
        if str(self.path).startswith(("\\\\", "//")):
            raise ValueError("Choose a local PPTX file")
        if self.path.stat().st_size > 512 * MIB:
            raise ValueError("PPTX file exceeds 512 MiB")
        self.stream = self.path.open("rb")
        try:
            self.zip = ZipFile(_BoundedFile(self.stream))
            members = self.zip.infolist()
            if len(members) > 10_000:
                raise ValueError("Too many PPTX ZIP members")
            if len({m.filename for m in members}) != len(members):
                raise ValueError("Duplicate PPTX ZIP member names")
            return self
        except BaseException:
            self.stream.close()
            raise

    def __exit__(self, *args):
        self.zip.close()
        self.stream.close()

    def chunks(self, part, limit):
        if not part or part not in self.zip.NameToInfo:
            raise ValueError(f"Missing internal PPTX part: {part!r}")
        info = self.zip.getinfo(part)
        if info.file_size > limit:
            raise ValueError(f"PPTX part exceeds size budget: {part}")
        if info.flag_bits & 1 or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
            raise ValueError("Encrypted or unsupported PPTX ZIP member")
        with self.zip.open(info) as stream:
            while data := stream.read(64 * 1024):
                limit -= len(data)
                if limit < 0:
                    raise ValueError("PPTX part exceeds size budget")
                yield data

    def xml(self, part, *, target=None):
        metadata = target is None
        parser = ET.XMLParser(target=SafeTree() if metadata else target)
        limit = min(MAX_METADATA, self.metadata_left) if metadata else MAX_SLIDE
        try:
            for data in self.chunks(part, limit):
                if metadata:
                    self.metadata_left -= len(data)
                parser.feed(data)
            return parser.close()
        except (ET.ParseError, LookupError) as exc:
            raise ValueError(f"Invalid PPTX XML in {part}: {exc}") from exc

    def relationships(self, part):
        if part in self._relationships:
            return self._relationships[part]
        name = posixpath.join(
            posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels"
        )
        if name not in self.zip.NameToInfo:
            return {}
        rels = {}
        for node in self.xml(name):
            rid = node.get("Id")
            if not rid or rid in rels:
                raise ValueError("Invalid or duplicate PPTX relationship ID")
            internal = node.get("TargetMode", "Internal") == "Internal"
            rels[rid] = Relationship(
                node.get("Type", "").rsplit("/", 1)[-1],
                _target(part, node.get("Target", "")) if internal else None,
            )
        self._relationships[part] = rels
        return rels

    def linked_xml(self, part, kind):
        rel = next(
            (rel for rel in self.relationships(part).values() if rel.kind == kind),
            None,
        )
        if rel and rel.target:
            return rel.target, self.xml(rel.target)
        return None, None

    def presentation(self, number):
        rels = self.relationships("")
        main = next((r for r in rels.values() if r.kind == "officeDocument"), None)
        part = main.target if main else "ppt/presentation.xml"
        root = self.xml(part)
        slides = root.findall(P + "sldIdLst/" + P + "sldId")
        if not 1 <= number <= len(slides):
            raise ValueError(f"Slide {number} is outside 1..{len(slides)}")
        rid = slides[number - 1].get(R + "id")
        rel = self.relationships(part).get(rid)
        if not rel or rel.kind != "slide" or not rel.target:
            raise ValueError("Slide must reference an internal PPTX slide part")
        size = root.find(P + "sldSz")
        if size is None:
            raise ValueError("Missing PPTX slide size")
        page = int(size.get("cx", 0)), int(size.get("cy", 0))
        if min(page) <= 0 or max(page) > 2_147_483_647:
            raise ValueError("Invalid PPTX slide size")
        title = self.path.stem
        core = next((r for r in rels.values() if r.kind == "core-properties"), None)
        if core and core.target and core.target in self.zip.NameToInfo:
            title = (
                self.xml(core.target).findtext(
                    "{http://purl.org/dc/elements/1.1/}title"
                )
                or title
            )
        return (
            rel.target,
            len(slides),
            page,
            title[:512],
            root.find(P + "defaultTextStyle"),
        )
