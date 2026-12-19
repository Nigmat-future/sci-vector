from hashlib import sha256
import re
import xml.etree.ElementTree as ET


def validate(data, report):
    if sha256(data).hexdigest() != report["svg_sha256"] or b"<!" in data or b"<?" in data:
        raise ValueError("Use an unchanged SVG produced by sci-vector.")
    tags = {"svg","defs","linearGradient","stop","g","title","rect","ellipse","path","text"}
    attrs = set("version width height viewBox id fill x y cx cy rx ry d font-size font-family font-weight gradientUnits x1 y1 x2 y2 stop-color offset".split())
    root = ET.fromstring(data)
    for e in root.iter():
        if e.tag not in {"{http://www.w3.org/2000/svg}"+t for t in tags} or set(e.attrib)-attrs:
            raise ValueError("Unexpected markup in SVG.")
        for key in ("fill","stop-color"):
            if key in e.attrib and not re.fullmatch(r"#[0-9a-fA-F]{6}|url\(#gradient_[0-9]+\)", e.attrib[key]):
                raise ValueError("External or unsupported paint in SVG.")
