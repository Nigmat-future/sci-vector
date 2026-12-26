"""Assemble only the native, single-slide files produced by write_powerpoint."""

from __future__ import annotations

from io import BytesIO
from xml.etree import ElementTree as ET
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

from .exports import PPT
from .jobs import checkpoint

P = "{" + PPT + "}"


def _copy_slide(source, output, label):
    from lxml import etree

    # Each source uses the same blank layout. Neither media nor external
    # relationships can be transferred by copying a slide alone.
    rels = ET.fromstring(source.read("ppt/slides/_rels/slide1.xml.rels"))
    if (
        len(rels) != 1
        or not rels[0].get("Type", "").endswith("/slideLayout")
        or rels[0].get("TargetMode", "Internal") != "Internal"
    ):
        raise ValueError("Only native Sci Vector paths and text are supported.")

    # Discard completed shapes while validating the stream. A single page can
    # contain hundreds of thousands of control points.
    parser = etree.XMLPullParser(events=("end",), tag=P + "*", resolve_entities=False)
    with source.open("ppt/slides/slide1.xml") as xml:
        block = xml.read(131072)
        if b"<p:cSld>" not in block:
            raise ValueError("Unknown PowerPoint template")
        block = block.replace(
            b"<p:cSld>", f"<p:cSld name={quoteattr(label)}>".encode(), 1
        )
        while block:
            checkpoint()
            parser.feed(block)
            for _, element in parser.read_events():
                parent = element.getparent()
                if parent is None or parent.tag not in (P + "spTree", P + "grpSp"):
                    continue
                if element.tag not in (
                    P + "nvGrpSpPr",
                    P + "grpSpPr",
                    P + "sp",
                    P + "grpSp",
                ):
                    raise ValueError(
                        "Only native Sci Vector paths and text are supported."
                    )
                element.clear()
            output.write(block)
            block = xml.read(131072)
    parser.close()


def write_deck(path, title, slides):
    """Keep only dimensions, relationships and notes in the presentation shell."""
    from pptx import Presentation

    book = Presentation()
    book.core_properties.title = title
    book.core_properties.author = "Sci Vector"
    with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=4) as deck:
        for i, (file, label, notes) in enumerate(slides):
            checkpoint()
            with ZipFile(file) as source:
                doc = ET.fromstring(source.read("ppt/presentation.xml"))
                size = doc.find(P + "sldSz")
                if size is None or len(doc.findall(f"{P}sldIdLst/{P}sldId")) != 1:
                    raise ValueError("Expected a single native slide.")
                w, h = int(size.attrib["cx"]), int(size.attrib["cy"])
                if not i:
                    book.slide_width, book.slide_height = w, h
                elif (w, h) != (book.slide_width, book.slide_height):
                    raise ValueError("The slides must have matching page sizes.")
                slide = book.slides.add_slide(book.slide_layouts[6])
                with deck.open(slide.part.partname.lstrip("/"), "w") as member:
                    _copy_slide(source, member, label)
                slide.notes_slide.notes_text_frame.text = notes
        checkpoint()
        shell = BytesIO()
        book.save(shell)
        written = set(deck.namelist())
        with ZipFile(shell) as template:
            for name in template.namelist():
                if name not in written:
                    deck.writestr(name, template.read(name))
