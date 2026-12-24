"""Map live DrawingML runs onto the Scene's horizontal, editable text marks."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

from harness.scene import CJK, Box, Mark, typeface

from ._geometry import flag, number
from ._package import A, P
from ._paint import Color, child, flat, pct

WORDS = re.compile(
    r"[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]|\s+|[^\s\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]+"
)


def _attr(nodes, key, default=None):
    return next(
        (n.get(key) for n in nodes if n is not None and key in n.attrib), default
    )


def _first(nodes, tag):
    for node in nodes:
        found = child(node, tag)
        if found is not None:
            return found
    return None


def _spacing(nodes, key, size, scale, default):
    part = _first(nodes, A + key)
    if part is None or not len(part):
        return default
    value = part[0].get("val")
    return (
        number(value) * 127 * scale
        if part[0].tag == A + "spcPts"
        else pct(value) * size
    )


@dataclass(frozen=True, slots=True)
class Run:
    text: str
    size: float
    bold: bool
    family: str
    color: Color
    rise: float
    width: float

    def piece(self, text):
        font = typeface(self.family, self.bold)[2]
        return replace(self, text=text, width=font.getlength(text) * self.size / 128)


def _run(text, props, font_ref, palette, scale):
    size = number(_attr(props, "sz", "1800")) * 127 * scale
    if not 0.001 <= size <= 10000:
        raise ValueError("Invalid text size")
    bold = flag(_attr(props, "b"))
    latin = _first(props, A + "latin")
    face = latin.get("typeface", "") if latin is not None else ""
    name = palette.fonts.get(face, face).lower()
    family = (
        "serif"
        if any(
            k in name
            for k in (
                "georgia",
                "times",
                "cambria",
                "garamond",
                "baskerville",
                "palatino",
            )
        )
        else "sans"
    )
    if CJK.search(text):
        try:
            typeface("cjk", bold)
            family = "cjk"
        except ValueError:
            palette.warn("No CJK typeface was found. Some glyphs may be missing.")
    base = palette.color(font_ref)
    color = base
    for prop in props:
        if prop is None:
            continue
        if prop.find(A + "noFill") is not None:
            color = Color(base.rgb, 0)
            break
        paint = flat(palette.fill(prop))
        if paint is not None:
            color = paint
            break
    if (
        flag(_attr(props, "i"))
        or number(_attr(props, "spc"))
        or _attr(props, "u", "none") != "none"
    ):
        palette.warn(
            "Some text styling (italic, underline or character spacing) is simplified."
        )
    rise = pct(_attr(props, "baseline")) * size
    if rise:
        size *= 0.65
    return Run(text, size, bold, family, color, rise, 0).piece(text)


def _wrap(runs, width, wrap):
    if not wrap or width <= 0 or sum(r.width for r in runs) <= width + 0.25:
        yield runs
        return
    # Split only when necessary. Retain whole runs on each visual line.
    line = []
    used = 0
    for run in runs:
        chunk = []
        for match in WORDS.finditer(run.text):
            word = match[0]
            length = run.piece(word).width
            if used and not word.isspace() and used + length > width + 0.25:
                if chunk:
                    line.append(run.piece("".join(chunk).rstrip()))
                yield line
                line, chunk, used = [], [], 0
            if used or word.strip():
                chunk.append(word)
                used += length
        if chunk:
            line.append(run.piece("".join(chunk)))
    yield line


def add_text(layer, name, shape, defaults, matrix, w, h, palette, page_scale):
    body = child(shape, P + "txBody")
    if body is None or not any(t.text for t in body.iter(A + "t")):
        return
    if sum(len(t.text or "") for t in body.iter(A + "t")) > 32768:
        raise ValueError("PPTX text box exceeds character limit")
    bodies = [body, *[child(x, P + "txBody") for x in defaults.shapes]]
    bprops = [child(b, A + "bodyPr") for b in bodies]
    font_ref = child(shape, P + "style/" + A + "fontRef")
    if (
        abs(matrix.b) > 1e-10
        or abs(matrix.c) > 1e-10
        or (matrix.a < 0 and matrix.d < 0)
        or number(_attr(bprops, "rot"))
        or _attr(bprops, "vert", "horz") != "horz"
    ):
        palette.warn(
            "Rotated or vertical text is kept editable and shown horizontally at its transformed position."
        )
    sx, sy = math.hypot(matrix.a, matrix.b), math.hypot(matrix.c, matrix.d)
    if sx <= 0 or sy <= 0:
        return
    l, r, t, b = (
        number(_attr(bprops, k), v)
        for k, v in (("lIns", 91440), ("rIns", 91440), ("tIns", 45720), ("bIns", 45720))
    )
    width, height = (w - l - r) * sx, (h - t - b) * sy
    anchor = _attr(bprops, "anchor", "t")
    wrap = _attr(bprops, "wrap") != "none"
    auto = _first(bprops, A + "normAutofit")
    # The group transform locates the text box. Font sizes and absolute
    # spacing are specified in points relative to the slide itself.
    scale = page_scale * (pct(auto.get("fontScale"), 1) if auto is not None else 1)
    rows = []
    ypos = 0
    for para in body.findall(A + "p"):
        pp = para.find(A + "pPr")
        level = int(pp.get("lvl", "0")) if pp is not None else 0
        level_tag = A + f"lvl{min(9, max(1, level + 1))}pPr"
        styles = [child(x, A + "lstStyle") for x in bodies] + list(defaults.styles)
        pprops = [
            pp,
            *[child(x, key) for x in styles for key in (level_tag, A + "defPPr")],
        ]
        rprops = [child(n, A + "defRPr") for n in pprops]
        align = _attr(pprops, "algn", "l")
        left = number(_attr(pprops, "marL")) * sx
        avail = width - left - number(_attr(pprops, "marR")) * sx
        indent = number(_attr(pprops, "indent")) * sx
        lines = [[]]
        for item in para:
            if item.tag == A + "br":
                lines.append([])
            elif item.tag in (A + "r", A + "fld"):
                value = item.findtext(A + "t", "")
                if value:
                    lines[-1].append(
                        _run(
                            value,
                            [item.find(A + "rPr"), *rprops],
                            font_ref,
                            palette,
                            scale,
                        )
                    )
        if lines[0]:
            bullet = next(
                (
                    n
                    for src in pprops
                    if src is not None
                    for n in src
                    if n.tag in (A + "buChar", A + "buAutoNum", A + "buNone")
                ),
                None,
            )
            if bullet is not None and bullet.tag != A + "buNone":
                lines[0].insert(0, lines[0][0].piece(bullet.get("char", "•")[:1] + " "))
        size = max(
            (r.size for line in lines for r in line),
            default=number(_attr(rprops, "sz"), 1800) * 127 * scale,
        )
        ypos += _spacing(pprops, "spcBef", size, page_scale, 0)
        for line in lines:
            for parts in _wrap(line, avail, wrap):
                weight = max((r.size for r in parts), default=size)
                leading = _spacing(
                    pprops, "lnSpc", weight * 1.16, page_scale, weight * 1.16
                )
                remainder = avail - sum(r.width for r in parts)
                xpos = left + {"ctr": remainder / 2, "r": remainder}.get(align, indent)
                for run in parts:
                    if run.text.strip() and run.color.alpha > 0:
                        rows.append(
                            (run, xpos + run.width / 2, ypos + leading / 2 - run.rise)
                        )
                    xpos += run.width
                ypos += leading
                indent = 0
        ypos += _spacing(pprops, "spcAft", size, page_scale, 0)
    dy = {"ctr": (height - ypos) / 2, "b": height - ypos}.get(anchor, 0)
    for run, x, y in rows:
        cx, cy = matrix(l + x / sx, t + (dy + y) / sy)
        if not all(math.isfinite(v) and abs(v) <= 1e6 for v in (cx, cy, run.width)):
            raise ValueError("Unbounded text position")
        box = Box(cx - run.width / 2, cy - run.size * 0.54, run.width, run.size * 1.08)
        layer.marks.append(
            Mark(
                name,
                box,
                run.color.rgb,
                opacity=run.color.alpha,
                text=run.text,
                size=run.size,
                family=run.family,
                bold=run.bold,
                owner=layer.id,
            )
        )
