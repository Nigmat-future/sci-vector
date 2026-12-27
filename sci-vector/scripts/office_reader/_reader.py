"""Single-slide projection into the harness Scene, retaining native top-level IDs."""

from __future__ import annotations

import re
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import BadZipFile

from harness.scene import Box, Layer, Scene, line_ops, mix

from ._geometry import Matrix, arrowhead, custom_paths, flag, number, preset, transform
from ._package import MC, A, P, Package, SafeTree
from ._paint import Color, MaskColor, Palette, child, flat
from ._shading import bands
from ._text import add_text

GROUP = P + "grpSp"
ALT = MC + "AlternateContent"
DRAWING = {
    P + k
    for k in (
        "sp",
        "cxnSp",
        "grpSp",
        "pic",
        "graphicFrame",
        "contentPart",
        "control",
        "oleObj",
    )
} | {ALT}
MAX_LEAF_NODES = 200_000
HARNESS_ID = re.compile(r"([A-Za-z][A-Za-z0-9_-]*)\s*·\s*(.*)", re.DOTALL)
BARE_ID = re.compile(r"(?:node|edge|group)-[A-Za-z0-9_-]+|ground|heading|caption")
GENERIC = re.compile(
    r"(?:text ?box|rectangle|shape|group|placeholder|文本框|矩形|形状|组合)\s*\d*",
    re.IGNORECASE,
)


@dataclass
class SlideResult:
    scene: Scene
    part: str
    shape_ids: dict[str, int]
    warnings: list[str]
    page_emu: tuple[int, int]
    count: int
    connectors: set[str] = field(default_factory=set)


@dataclass
class Context:
    matrix: Matrix
    layer: Layer | None = None
    fill: object = None
    hidden: bool = False


@dataclass
class Defaults:
    shapes: tuple
    styles: tuple


class Notices(Counter):
    """Combine repeated limitations without retaining a reference to the Scene."""

    def __call__(self, text):
        if text not in self and len(self) >= 64:
            text = "Further unsupported features were simplified."
        self[text] += 1


def _present(*nodes):
    return next((n for n in nodes if n is not None), None)


def _nonvisual(shape):
    return child(shape, "*/" + P + "cNvPr")


def _ph(shape):
    return child(shape, "*/" + P + "nvPr/" + P + "ph")


def _template_items(template):
    tree = child(template, P + "cSld/" + P + "spTree")
    return [s for s in tree if s.tag in DRAWING] if tree is not None else []


def _page_cover(mark, scene):
    if not mark.fill or mark.opacity < 1 or not 4 <= len(mark.ops) <= 6:
        return False
    corners = {(x, y) for x in (0, scene.w) for y in (0, scene.h)}
    last = None
    for op in mark.ops:
        if op[0] == "Z":
            continue
        if op[0] not in ("M", "L"):
            return False
        x, y = op[1]
        if last and (op[0] == "M" or min(abs(last[0] - x), abs(last[1] - y)) > 1):
            return False
        last = (x, y)
        corners = {(u, v) for u, v in corners if abs(u - x) > 1 or abs(v - y) > 1}
    return not corners


class Reader:
    def __init__(self, package, slide, width, reference_page=None):
        part, count, page, title, default_style = package.presentation(slide)
        # PowerPoint saves the page on a 1/8 pt grid while preserving drawing
        # coordinates in EMU. A known checkout can supply its original scale.
        if reference_page is not None:
            if len(reference_page) != 2 or not all(
                type(v) is int and 0 < v <= 2_147_483_647 for v in reference_page
            ):
                raise ValueError("Invalid reference page dimensions")
            rounded = tuple(
                round(round(v * 8 / 12700) * 12700 / 8) for v in reference_page
            )
            if page == rounded:
                page = reference_page
        scale = 1600 / max(page) if width is None else width / page[0]
        w, h = (max(1, round(n * scale)) for n in page)
        if max(w, h) > 32768 or w * h > 60_000_000:
            raise ValueError(
                "Requested Scene exceeds 32768 pixels on one edge or 60 megapixels"
            )
        self.scene = Scene(w, h, title, poster=max(page) > 20 * 914400)
        self.result = SlideResult(self.scene, part, {}, [], page, count)
        self.package = package
        self.scale = scale
        self.warn = Notices()
        self._reset()
        self.default_style = default_style
        layout_part, self.layout = package.linked_xml(part, "slideLayout")
        master_part, self.master = (
            package.linked_xml(layout_part, "slideMaster")
            if layout_part
            else (None, None)
        )
        _, theme = (
            package.linked_xml(master_part, "theme") if master_part else (None, None)
        )
        self.palette = Palette(package, package.relationships(part), theme, self.warn)
        self.layout_items = _template_items(self.layout)
        self.master_items = _template_items(self.master)
        self.by_index = {
            ph.get("idx", "0"): s
            for s in self.layout_items
            if (ph := _ph(s)) is not None
        }
        self.by_type = {
            ph.get("type", "obj"): s
            for s in self.master_items
            if (ph := _ph(s)) is not None
        }

        self.master_part = master_part
        self.layout_part = layout_part
        master_map = child(self.master, P + "clrMap")
        if master_map is not None:
            self.palette.mapping.update(master_map.attrib)
        self.master_colors = self.palette.mapping.copy()
        layout_map = child(self.layout, P + "clrMapOvr/" + A + "overrideClrMapping")
        if layout_map is not None:
            self.palette.mapping.update(layout_map.attrib)

    def _reset(self):
        self.result.shape_ids.clear()
        self.result.connectors.clear()
        self.scene.layers.clear()
        self.root = Context(Matrix(a=self.scale, d=self.scale))
        self.warn.clear()
        self.used = {"ppt-background"}
        self.suffix = Counter()
        self.native = {}
        self.links = []
        self.marks_left = 65_000
        self.operations_left = 2_000_000
        self.bands_left = 145_000
        self.text_left = 250_000

    def defaults(self, shape):
        ph = _ph(shape)
        if ph is None:
            return Defaults((), (self.default_style,))
        layout = self.by_index.get(ph.get("idx", "0"))
        inherited = _ph(layout)
        kind = (
            ph.get("type")
            or (inherited.get("type") if inherited is not None else None)
            or "obj"
        )
        if kind in ("title", "ctrTitle"):
            key, style = "title", "titleStyle"
        elif kind in ("body", "obj", "subTitle"):
            key, style = "body", "bodyStyle"
        else:
            key, style = kind, "otherStyle"
        master = self.by_type.get(key)
        tx = child(self.master, P + "txStyles/" + P + style)
        return Defaults((layout, master), (tx, self.default_style))

    def new_layer(self, shape, frame):
        nv = _nonvisual(shape)
        if nv is None or not re.fullmatch(r"[0-9]{1,10}", nv.get("id", "")):
            raise ValueError("A top-level PPTX drawing lacks a numeric cNvPr ID")
        num = int(nv.get("id"))
        name = nv.get("name", "").strip()[:512]
        match = HARNESS_ID.fullmatch(name)
        if match:
            key, label = match.groups()
        else:
            key = name if BARE_ID.fullmatch(name) else f"ppt-{num}"
            label = name
        base = key = key[:160]
        while key in self.used:
            self.suffix[base] += 1
            suffix = f"-{1 + self.suffix[base]}"
            key = base[: 160 - len(suffix)] + suffix
        self.used.add(key)
        if num in self.native:
            self.warn("Duplicate cNvPr IDs. Editing by numeric ID may be ambiguous.")
        self.native.setdefault(num, key)
        role = {"heading": "title", "caption": "legend", "ground": "extra"}.get(
            base, "node"
        )
        if base.startswith("group-") or (
            shape.tag == GROUP and base.startswith("ppt-")
        ):
            role = "group"
        if base.startswith("edge-") or shape.tag == P + "cxnSp":
            role = "edge"
        if shape.tag == P + "cxnSp":
            self.result.connectors.add(key)
        self.result.shape_ids[key] = num
        return Layer(key, role, label, frame)

    def finish(self, layer):
        if layer is None:
            return
        if not layer.marks:
            num = self.result.shape_ids.pop(layer.id)
            self.result.connectors.discard(layer.id)
            if self.native.get(num) == layer.id:
                del self.native[num]
            self.used.discard(layer.id)
            return
        if layer.frame is None:
            layer.frame = layer.bounds
        if not layer.label or GENERIC.fullmatch(layer.label):
            text = " ".join(m.text for m in layer.marks if m.text).strip()
            layer.label = text[:512] or layer.label or layer.id
        if len(self.scene.layers) >= 19_999:
            raise ValueError("PPTX slide has too many layers")
        self.scene.layers.append(layer)

    def group(self, shape, parent):
        nv = _nonvisual(shape)
        if parent.hidden or (nv is not None and flag(nv.get("hidden"))):
            return Context(parent.matrix, hidden=True)
        props = child(shape, P + "grpSpPr")
        m, _, _, frame = transform(parent.matrix, child(props, A + "xfrm"), group=True)
        layer = parent.layer or self.new_layer(shape, frame)
        return Context(m, layer, self.palette.fill(props, group=parent.fill))

    def _placeholder(self, layer, name, matrix, w, h, kind):
        self.warn(
            f"{kind}: shown as a crossed placeholder. Its content was not imported."
        )
        if not w or not h:
            w, h = self.scene.w * 0.12 / self.scale, self.scene.h * 0.09 / self.scale
        points = [matrix(x, y) for x, y in ((0, 0), (w, 0), (w, h), (0, h))]
        layer.path(name, line_ops(points, True), "E4E9EF", "7C8B9B", 1, 0.85)
        layer.path(
            name,
            [("M", points[0]), ("L", points[2]), ("M", points[1]), ("L", points[3])],
            stroke="7C8B9B",
        )

    def _path(self, layer, name, ops, fill, stroke, width, line, matrix, w, h):
        if (
            fill
            and stroke
            and isinstance(fill, Color)
            and fill.alpha == stroke.alpha
            and fill.alpha > 0
        ):
            layer.path(name, ops, fill.rgb, stroke.rgb, width, fill.alpha)
        else:
            for contour, color in bands(fill, ops, matrix, w, h, self.bands_left):
                if color and color.alpha > 0:
                    layer.path(name, contour, color.rgb, opacity=color.alpha)
                    if contour is not ops:
                        self.bands_left -= len(contour)
            if stroke and stroke.alpha > 0:
                layer.path(
                    name, ops, stroke=stroke.rgb, width=width, opacity=stroke.alpha
                )
        if stroke and stroke.alpha > 0 and line is not None:
            for end in ("headEnd", "tailEnd"):
                node = child(line, A + end)
                cap = arrowhead(ops, node, width, end == "headEnd")
                if cap:
                    if node.get("type") == "arrow":
                        layer.path(
                            name,
                            cap,
                            stroke=stroke.rgb,
                            width=width,
                            opacity=stroke.alpha,
                        )
                    else:
                        layer.path(name, cap, stroke.rgb, opacity=stroke.alpha)

    def _geometry(self, shape, props, layer, name, matrix, w, h, group_fill):
        connector = shape.tag == P + "cxnSp"
        style = shape.find(P + "style")
        geom = child(props, A + "prstGeom")
        custom = child(props, A + "custGeom")
        kind = geom.get("prst", "rect") if geom is not None else "rect"
        is_line = (
            connector
            or kind in ("line", "lineInv", "arc", "straightConnector1")
            or kind.startswith(("bentConnector", "curvedConnector"))
        )
        fill = (
            None
            if is_line
            else self.palette.fill(props, child(style, A + "fillRef"), group_fill)
        )
        line, stroke, width = self.palette.line(props, style, self.scale, is_line)
        if isinstance(fill, MaskColor) and custom is not None and not stroke:
            stroke = Color(fill.edge, fill.alpha)
            width = fill.fraction * w * self.scale
        if width > 1e5:
            raise ValueError("Unbounded line width")
        effects = child(props, A + "effectLst")
        soft = child(effects, A + "softEdge")
        radius = number(soft.get("rad")) * self.scale if soft is not None else 0
        if radius:
            self.warn(
                "Soft edges are approximated on strokes and omitted on filled shapes."
            )
        if effects is not None and any(
            effect.tag != A + "softEdge" for effect in effects
        ):
            self.warn("Shadows and other Office effects are omitted.")
        if not fill and not stroke:
            return
        if custom is not None:
            paths = custom_paths(custom, matrix, w, h)
        elif connector and geom is None:
            paths = [(line_ops([matrix(0, 0), matrix(w, h)]), "none", True)]
        else:
            try:
                paths = [(matrix.transform(preset(geom, w, h)), "norm", True)]
            except ValueError:
                self._placeholder(
                    layer, name, matrix, w, h, "Unsupported preset " + kind[:48]
                )
                return
        count = 0
        try:
            for ops, mode, stroked in paths:
                paint = fill if mode != "none" else None
                if paint and mode.startswith(("lighten", "darken")):
                    color = flat(paint)
                    target = "FFFFFF" if mode.startswith("lighten") else "000000"
                    paint = Color(
                        mix(color.rgb, target, 0.2 if mode.endswith("Less") else 0.4),
                        color.alpha,
                    )
                ink = stroke if stroked or isinstance(paint, MaskColor) else None
                if radius > 0 and ink and not paint and len(ops) < 200:
                    # Inset the stroke in steps. Attenuate the centre of a
                    # narrow stroke when both soft edges overlap.
                    fade = min(width, 2 * radius)
                    alpha = ink.alpha * (width / (width + 2 * radius)) ** 2
                    for i in range(6):
                        layer.path(
                            name,
                            ops,
                            stroke=ink.rgb,
                            width=width - fade * i / 6,
                            opacity=alpha / (6 - alpha * i),
                        )
                else:
                    self._path(layer, name, ops, paint, ink, width, line, matrix, w, h)
                count += 1
        except (IndexError, KeyError, ValueError):
            self._placeholder(
                layer, name, matrix, w, h, "Unsupported or invalid custom path"
            )
            return
        if not count:
            self._placeholder(layer, name, matrix, w, h, "Empty custom path")

    def draw(self, shape, parent):
        if parent.hidden:
            return
        if shape.tag == ALT:
            choice = _present(shape.find(MC + "Fallback"), shape.find(MC + "Choice"))
            if choice is not None:
                for item in choice:
                    if item.tag in DRAWING:
                        self.draw(item, parent)
            self.warn("AlternateContent: using one compatibility representation.")
            return
        if shape.tag == GROUP:
            group = self.group(shape, parent)
            for sub in shape:
                if sub.tag in DRAWING:
                    self.draw(sub, group)
            if parent.layer is None:
                self.finish(group.layer)
            return
        nv = _nonvisual(shape)
        if nv is not None and flag(nv.get("hidden")):
            return
        props = shape.find(P + "spPr")
        defaults = self.defaults(shape)
        xfrm = _present(
            child(props, A + "xfrm"),
            shape.find(P + "xfrm"),
            *[child(s, P + "spPr/" + A + "xfrm") for s in defaults.shapes],
        )
        matrix, w, h, frame = transform(parent.matrix, xfrm)
        layer = parent.layer or self.new_layer(shape, frame)
        start = len(layer.marks)
        name = (
            (nv.get("name", "") if nv is not None else "")[:512]
            or layer.label
            or layer.id
        )
        if shape.tag not in (P + "sp", P + "cxnSp"):
            item = {
                P + "pic": "Picture",
                P + "graphicFrame": "Chart, table or embedded object",
            }.get(shape.tag, "Unsupported object")
            self._placeholder(layer, name, matrix, w, h, item)
        else:
            if xfrm is None and _ph(shape) is None:
                self.warn("Missing shape transform. Its position may be inaccurate.")
            self._geometry(shape, props, layer, name, matrix, w, h, parent.fill)
            add_text(
                layer, name, shape, defaults, matrix, w, h, self.palette, self.scale
            )
            if shape.tag == P + "cxnSp" and parent.layer is None:
                spec = child(shape, P + "nvCxnSpPr/" + P + "cNvCxnSpPr")
                for tag, attr in (("stCxn", "source"), ("endCxn", "target")):
                    cxn = child(spec, A + tag)
                    if cxn is not None and cxn.get("id", "").isdigit():
                        self.links.append((layer, attr, int(cxn.get("id"))))
        self.marks_left -= len(layer.marks) - start
        for mark in layer.marks[start:]:
            self.operations_left -= len(mark.ops)
            self.text_left -= len(mark.text)
        if min(self.marks_left, self.operations_left, self.text_left) < 0:
            raise ValueError("Slide exceeds the Scene complexity limit")
        if parent.layer is None:
            self.finish(layer)

    def background(self, root):
        if self.scene.layers and _page_cover(self.scene.layers[0].marks[0], self.scene):
            return
        w, h = self.scene.w, self.scene.h
        bg = None
        for owner, source in (
            (self.result.part, root),
            (self.layout_part, self.layout),
            (self.master_part, self.master),
        ):
            bg = child(source, P + "cSld/" + P + "bg")
            if bg is not None:
                self.palette.rels = self.package.relationships(owner)
                break
        layer = Layer("ppt-background", "extra", "Slide background", Box(0, 0, w, h))
        fill = self.palette.fill(child(bg, P + "bgPr"), child(bg, P + "bgRef"))
        if not fill or flat(fill).alpha < 1:
            layer.rect(layer.frame, "FFFFFF")
        if fill:
            ops = line_ops([(0, 0), (w, 0), (w, h), (0, h)], True)
            self._path(
                layer, "Slide background", ops, fill, None, 0, None, Matrix(), w, h
            )
        context = Context(Matrix(a=self.scale, d=self.scale), layer)
        if flag(root.get("showMasterSp", "1")):
            for part, items in (
                (self.master_part, self.master_items),
                (self.layout_part, self.layout_items),
            ):
                if part:
                    self.palette.rels = self.package.relationships(part)
                    for item in items:
                        if _ph(item) is None:
                            self.draw(item, context)
        if layer.marks:
            self.scene.layers.insert(0, layer)

    def read(self):
        tree = SlideTree(self)
        root = self.package.xml(self.result.part, target=tree)
        if root.tag != P + "sld" or child(root, P + "cSld/" + P + "spTree") is None:
            raise ValueError("Expected a PPTX slide shape tree")
        # clrMapOvr follows the shape tree in PresentationML. Only replay
        # a streamed slide when the override actually changes a used colour.
        override = child(root, P + "clrMapOvr/" + A + "overrideClrMapping")
        mapping = self.master_colors.copy()
        if override is not None:
            mapping.update(override.attrib)
        if (
            override is not None
            or child(root, P + "clrMapOvr/" + A + "masterClrMapping") is not None
        ):
            old = self.palette.mapping
            self.palette.mapping = mapping
            if any(
                mapping.get(k, k) != old.get(k, k) for k in self.palette.scheme_keys
            ):
                self._reset()
                root = self.package.xml(self.result.part, target=SlideTree(self))
        title = root.find(P + "cSld").get("name")
        if title:
            self.scene.title = title[:512]
        self.background(root)
        for layer, attr, num in self.links:
            setattr(layer, attr, self.native.get(num, ""))
        self.result.warnings = [
            message + (f" ({count} occurrences)" if count > 1 else "")
            for message, count in self.warn.items()
        ]
        return self.result


class SlideTree(SafeTree):
    """Consume each leaf in document order. Keep only ancestor group metadata."""

    def __init__(self, reader):
        super().__init__(MAX_LEAF_NODES, DRAWING | {P + "grpSpPr"})
        self.reader = reader
        self.groups = {}
        self.total = 0

    def consume(self, elem):
        if len(self.stack) < 3:
            return
        if self.stack[2].tag != P + "spTree" or any(
            n.tag != GROUP for n in self.stack[3:]
        ):
            return
        if elem.tag == P + "grpSpPr":
            if len(self.stack) == 3:
                self.reader.root.matrix = transform(
                    self.reader.root.matrix, child(elem, A + "xfrm"), group=True
                )[0]
            return
        context = self.reader.root
        for group in self.stack[3:]:
            if group not in self.groups:
                self.groups[group] = self.reader.group(group, context)
            context = self.groups[group]
        if elem.tag == GROUP:
            current = self.groups.pop(elem, None)
            if current is not None and context.layer is None:
                self.reader.finish(current.layer)
        else:
            self.reader.draw(elem, context)
        self.stack[-1].remove(elem)
        elem.clear()
        self.total += MAX_LEAF_NODES - self.remaining
        self.remaining = MAX_LEAF_NODES
        if self.total > 5_000_000:
            raise ValueError("Slide exceeds the XML complexity limit")


def read_slide(
    path: Path,
    slide=1,
    *,
    width: int | None = None,
    reference_page: tuple[int, int] | None = None,
) -> SlideResult:
    """Read one 1-based slide in presentation order, without extracting its ZIP."""
    if type(slide) is not int or slide < 1:
        raise ValueError("Slide must be a positive 1-based integer")
    if width is not None and (type(width) is not int or not 1 <= width <= 32768):
        raise ValueError("Width must be an integer in 1..32768")
    try:
        with Package(Path(path)) as package:
            return Reader(package, slide, width, reference_page).read()
    except (BadZipFile, zlib.error, EOFError, UnicodeError) as exc:
        raise ValueError("Invalid or damaged PPTX ZIP package") from exc
