"""Theme, colour, alpha and bounded approximations for non-solid paints."""

from __future__ import annotations

import colorsys
import math
import re
import struct
from dataclasses import dataclass
from io import BytesIO

from harness.scene import mix
from PIL import Image, ImageChops, ImageColor, ImageStat

from ._geometry import DEG, flag, number
from ._package import MAX_IMAGE, A, R

DEFAULTS = {
    "dk1": "000000",
    "lt1": "FFFFFF",
    "dk2": "1F497D",
    "lt2": "EEECE1",
    "accent1": "4F81BD",
    "accent2": "C0504D",
    "accent3": "9BBB59",
    "accent4": "8064A2",
    "accent5": "4BACC6",
    "accent6": "F79646",
    "hlink": "0000FF",
    "folHlink": "800080",
}
FILL_TAGS = {
    A + k
    for k in ("solidFill", "gradFill", "noFill", "pattFill", "blipFill", "grpFill")
}


def clamp(v):
    return min(1, max(0, v))


def pct(value, default=0):
    if value is None:
        return default
    return number(value[:-1]) / 100 if value.endswith("%") else number(value) / 100000


def hex_rgb(vals):
    return "".join(f"{round(255 * clamp(v)):02X}" for v in vals)


@dataclass(frozen=True, slots=True)
class Color:
    rgb: str
    alpha: float = 1


@dataclass(frozen=True, slots=True)
class MaskColor(Color):
    edge: str = ""
    fraction: float = 0


def _pigment(image):
    """Take separate samples from the opaque interior and mask boundary."""
    alpha = image.getchannel("A")
    counts = alpha.histogram()
    visible = sum(counts[1:])
    if not visible:
        return Color("000000", 0)
    opacity = sum(i * n for i, n in enumerate(counts)) / (255 * visible)
    rgb = image.convert("RGB")
    w, h = rgb.size
    if min(w, h) > 8 and counts[0] and counts[255] == visible:
        # Four shifted copies estimate a two-pixel inset. Use black padding,
        # not a cyclic offset, at the crop boundary.
        core = alpha
        for x, y in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            core = ImageChops.darker(core, alpha.crop((x, y, w + x, h + y)))
        rim = ImageChops.subtract(alpha, core)
        if core.getbbox() and rim.getbbox():
            inner = ImageStat.Stat(rgb, core).mean
            border = ImageStat.Stat(rgb, rim).mean
            if max(abs(a - b) for a, b in zip(inner, border)) >= 10:
                return MaskColor(
                    hex_rgb(c / 255 for c in inner),
                    opacity,
                    hex_rgb(c / 255 for c in border),
                    4 / w,
                )
    return Color(hex_rgb(c / 255 for c in ImageStat.Stat(rgb, alpha).mean), opacity)


@dataclass(frozen=True, slots=True)
class Gradient:
    stops: list
    angle: float = 0
    scaled: bool = False
    center: tuple | None = None

    def at(self, pos):
        lo, c = self.stops[0]
        if pos <= lo:
            return c
        for hi, d in self.stops[1:]:
            if pos < hi:
                t = (pos - lo) / (hi - lo)
                return Color(mix(c.rgb, d.rgb, t), c.alpha + (d.alpha - c.alpha) * t)
            lo, c = hi, d
        return c


def flat(paint):
    return paint.at(0.5) if isinstance(paint, Gradient) else paint


def child(node, path):
    return node.find(path) if node is not None else None


def _modifiers(node, base):
    rgb = tuple(x / 255 for x in bytes.fromhex(base.rgb))
    alpha = base.alpha
    for mod in node:
        key = mod.tag.removeprefix(A)
        v = pct(mod.get("val"))
        if key == "alpha":
            alpha = v
        elif key == "alphaMod":
            alpha *= v
        elif key == "alphaOff":
            alpha += v
        elif key == "tint":
            rgb = tuple(1 - (1 - x) * v for x in rgb)
        elif key == "shade":
            rgb = tuple(x * v for x in rgb)
        elif key == "inv":
            rgb = tuple(1 - x for x in rgb)
        elif key == "gray":
            rgb = (sum(a * b for a, b in zip(rgb, (0.22, 0.72, 0.06))),) * 3
        elif key.startswith(("lum", "sat", "hue")):
            h, l, s = colorsys.rgb_to_hls(*rgb)
            if key == "lumMod":
                l *= v
            elif key == "lumOff":
                l += v
            elif key == "lum":
                l = v
            elif key == "satMod":
                s *= v
            elif key == "satOff":
                s += v
            elif key == "sat":
                s = v
            elif key == "hueMod":
                h *= v
            elif key == "hueOff":
                h += number(mod.get("val")) / (360 * DEG)
            rgb = colorsys.hls_to_rgb(h % 1, clamp(l), clamp(s))
    return Color(hex_rgb(rgb), clamp(alpha))


class Palette:
    def __init__(self, package, rels, theme, warn):
        self.package, self.rels, self.warn = package, rels, warn
        self.colors = {k: Color(v) for k, v in DEFAULTS.items()}
        self.mapping = {"bg1": "lt1", "bg2": "lt2", "tx1": "dk1", "tx2": "dk2"}
        self.scheme_keys = set()
        self.images = {}
        self.fonts = {}
        self.styles = child(theme, A + "themeElements/" + A + "fmtScheme")
        scheme = child(theme, A + "themeElements/" + A + "clrScheme")
        if scheme is not None:
            for item in scheme:
                self.colors[item.tag.removeprefix(A)] = self.color(item)
        for family, key in (("majorFont", "+mj-lt"), ("minorFont", "+mn-lt")):
            face = child(
                theme,
                A
                + "themeElements/"
                + A
                + "fontScheme/"
                + A
                + family
                + "/"
                + A
                + "latin",
            )
            if face is not None:
                self.fonts[key] = face.get("typeface", "")

    def color(self, container, placeholder=None, default="000000"):
        if container is None or not len(container):
            return Color(default)
        node = container[0]
        key = node.tag.removeprefix(A)
        value = node.get("val", "")
        if key == "schemeClr":
            self.scheme_keys.add(value)
            if value == "phClr" and placeholder is not None:
                base = placeholder
            else:
                base = self.colors.get(self.mapping.get(value, value), Color(default))
        else:
            if key == "sysClr":
                value = node.get(
                    "lastClr",
                    {"window": "FFFFFF", "windowText": "000000"}.get(value, default),
                )
            elif key == "prstClr":
                for short, long in (("dk", "dark"), ("lt", "light"), ("med", "medium")):
                    if value.startswith(short):
                        value = long + value[len(short) :]
                        break
                value = (
                    bytes(ImageColor.getrgb(value)).hex()
                    if value.lower() in ImageColor.colormap
                    else default
                )
            elif key == "scrgbClr":
                value = hex_rgb(clamp(pct(node.get(c))) ** (1 / 2.2) for c in "rgb")
            elif key == "hslClr":
                value = hex_rgb(
                    colorsys.hls_to_rgb(
                        number(node.get("hue")) / (360 * DEG),
                        pct(node.get("lum")),
                        pct(node.get("sat")),
                    )
                )
            if not re.fullmatch("[a-fA-F0-9]{6}", value):
                self.warn("An unknown colour was replaced with a theme default.")
                value = default
            base = Color(value.upper())
        return _modifiers(node, base) if len(node) else base

    def _image(self, node):
        # Only a local, embedded PNG can supply a representative pigment.
        # Never load a linked file, thumbnail, entire slide or vector image.
        blip = child(node, A + "blip")
        rid = blip.get(R + "embed") if blip is not None else None
        rel = self.rels.get(rid)
        if (
            not rel
            or rel.kind != "image"
            or not rel.target
            or not rel.target.lower().endswith(".png")
        ):
            return None
        if rel.target in self.images:
            return self.images[rel.target]
        pkg = self.package
        self.images[rel.target] = None
        try:
            data = b"".join(
                pkg.chunks(rel.target, min(MAX_IMAGE, pkg.image_bytes_left))
            )
            pkg.image_bytes_left -= len(data)
            if len(data) < 33 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
                return None
            w, h = struct.unpack(">II", data[16:24])
            if (
                not min(w, h)
                or max(w, h) > 8192
                or w * h > min(4_000_000, pkg.image_pixels_left)
            ):
                return None
            pkg.image_pixels_left -= w * h
            with Image.open(BytesIO(data), formats=["PNG"]) as img:
                self.images[rel.target] = _pigment(img.convert("RGBA"))
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            return None
        return self.images[rel.target]

    def paint(self, node, placeholder=None, group=None):
        if node is None or node.tag == A + "noFill":
            return None
        if node.tag == A + "grpFill":
            return group
        if node.tag == A + "solidFill":
            return self.color(node, placeholder)
        if node.tag == A + "blipFill":
            color = self._image(node)
            if color is not None:
                self.warn(
                    "Image mask: the original outline uses sampled PNG colours. Texture is omitted."
                )
                return color
            self.warn(
                "Image fill: grey placeholder. External, missing or unsupported images were not loaded."
            )
            return Color("BBC6D3")
        if node.tag == A + "pattFill":
            self.warn("Pattern fills use their foreground colour.")
            return self.color(child(node, A + "fgClr"), placeholder)
        if node.tag == A + "gradFill":
            self.warn("Gradients are approximated with solid colours or bands.")
            items = node.findall(A + "gsLst/" + A + "gs")
            if not items or len(items) > 128:
                return placeholder or Color("B7C3D0")
            stops = sorted(
                [
                    (clamp(pct(gs.get("pos"))), self.color(gs, placeholder))
                    for gs in items
                ],
                key=lambda k: k[0],
            )
            path = node.find(A + "path")
            if path is not None:
                rect = path.find(A + "fillToRect")
                center = (
                    (0.5, 0.5)
                    if rect is None
                    else tuple(clamp(pct(rect.get(c), 0.5)) for c in ("l", "t"))
                )
                return Gradient(stops, center=center)
            lin = node.find(A + "lin")
            if lin is not None:
                return Gradient(
                    stops,
                    math.radians(number(lin.get("ang")) / DEG),
                    flag(lin.get("scaled", "1")),
                )
            return Gradient(stops)
        return None

    def reference(self, ref, lines=False):
        if ref is None:
            return None, None
        index = int(ref.get("idx", 0))
        key = "lnStyleLst" if lines else "fillStyleLst"
        if index >= 1000:
            key, index = "bgFillStyleLst", index - 1000
        styles = child(self.styles, A + key)
        style = (
            styles[index - 1]
            if styles is not None and 1 <= index <= len(styles)
            else None
        )
        return style, self.color(ref) if index else None

    def fill(self, props, ref=None, group=None):
        node = (
            next((n for n in props if n.tag in FILL_TAGS), None)
            if props is not None
            else None
        )
        if node is not None:
            return self.paint(node, group=group)
        style, color = self.reference(ref)
        return self.paint(style, color, group) if style is not None else color

    def line(self, props, style, scale, connector=False):
        ref = child(style, A + "lnRef")
        base, color = self.reference(ref, lines=True)
        line = child(props, A + "ln")
        if line is None and base is None and color is None and not connector:
            return None, None, 0
        paint = None
        for src in (line, base):
            if src is not None:
                fill = next((n for n in src if n.tag in FILL_TAGS), None)
                if fill is not None:
                    paint = self.paint(fill, color)
                    break
        else:
            paint = color or Color("000000")
        width = number(base.get("w"), 12700) if base is not None else 12700
        if line is not None:
            width = number(line.get("w"), width)
        else:
            line = base
        if paint is not None and line is not None:
            dash = line.find(A + "prstDash")
            if (dash is not None and dash.get("val") != "solid") or line.find(
                A + "custDash"
            ) is not None:
                self.warn("Dashed lines are shown as continuous strokes.")
        return line, flat(paint), max(0.001, width * scale)
