"""Independent inspection of written files, object identities and drawn geometry."""

from __future__ import annotations

import math
import re
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image, ImageStat

from .exports import DML, PPT, SVG, points_size
from .regions import compare
from .routing import crossing, hit
from .scene import Box, d_path, union
from .sources import digest


def compact(s):
    return re.sub(r"\s+", "", s)


def check_text(spec, layers, errors, medium):
    """Collect actual visible content, ignoring only renderer-induced word wraps."""
    labels = {
        c.id: (
            ("".join(c.plot.labels()) if c.plot else "") + c.label + c.detail
            if c.print_label
            else ""
        )
        for c in spec.components
    }
    labels.update({g.id: g.label for g in spec.groups})
    labels.update({f"edge-{i}": r.label for i, r in enumerate(spec.relations, 1)})
    if spec.print_title:
        labels["heading"] = spec.kicker + spec.title + spec.subtitle
    if spec.footer:
        labels["caption"] = spec.footer
    for key, value in labels.items():
        if key not in layers:
            errors.append(f"{medium} is missing {key}.")
        elif compact(value) != compact(layers[key]):
            errors.append(f"{medium} label drift on {key}.")


def inspect_svg(scene, spec, folder, errors):
    doc = ET.parse(folder / "figure.svg").getroot()
    ns = "{" + SVG + "}"
    if doc.get("viewBox") != f"0 0 {scene.w} {scene.h}":
        errors.append("SVG canvas drift.")
    invalid = {
        t.tag.rsplit("}", 1)[-1]
        for t in doc.iter()
        if t.tag not in [ns + k for k in ("svg", "title", "g", "text", "path")]
    }
    if invalid:
        errors.append(f"Unexpected SVG tags {sorted(invalid)}.")
    keys = [k.attrib["id"] for k in doc.iter() if "id" in k.attrib]
    if len(set(keys)) != len(keys):
        errors.append("Duplicate SVG ids.")
    by_id = {obj.get("id"): obj for obj in doc.findall(ns + "g")}
    if set(by_id) != {layer.id for layer in scene.layers}:
        errors.append("SVG layer inventory differs from the plan.")
    actual = {}
    for layer in scene.layers:
        g = by_id.get(layer.id)
        if g is None:
            continue
        for attr, val in (
            ("role", layer.role),
            ("owner", layer.owner),
            ("from", layer.source),
            ("to", layer.target),
            ("label", layer.label),
        ):
            if g.get("ph-" + attr, "") != val:
                errors.append(f"{layer.id}: wrong ph-{attr}.")
        if len(g) != len(layer.marks):
            errors.append(f"{layer.id}: SVG mark count changed.")
        for tag, m in zip(g, layer.marks):
            if tag.get("data-sv-part") != m.name or tag.get("fill") != (
                ("#" + m.fill) if m.fill else "none"
            ):
                errors.append(f"{layer.id}: changed SVG part {m.name}.")
                break
            if m.text:
                if (
                    tag.tag != ns + "text"
                    or tag.get("ph-owner") != layer.id
                    or m.text != tag.text
                ):
                    errors.append(f"{layer.id}: detached or altered text.")
            elif (
                tag.tag != ns + "path"
                or tag.get("d") != d_path(m.ops)
                or tag.get("stroke", "") != (("#" + m.stroke) if m.stroke else "")
            ):
                errors.append(f"{layer.id}: changed SVG path {m.name}.")
                break
        actual[layer.id] = "".join(m.text or "" for m in g.findall(ns + "text"))
    for i, r in enumerate(spec.relations, 1):
        g = by_id.get(f"edge-{i}")
        if g is None or g.get("ph-from") != r.source or g.get("ph-to") != r.target:
            errors.append(f"edge-{i}: missing or reversed relation.")
        elif not g.findall(ns + "path[@data-sv-part='Arrowhead']"):
            errors.append(f"edge-{i}: missing arrowhead.")
    check_text(spec, actual, errors, "SVG")
    return {k: digest(ET.tostring(v, encoding="utf8")) for k, v in by_id.items()}


def inspect_pptx(scene, spec, folder, errors):
    ns = {"a": DML, "p": PPT}
    with ZipFile(folder / "figure.pptx") as ppt:
        bad = [
            k
            for k in ppt.namelist()
            if k.startswith(("ppt/media/", "ppt/embeddings/"))
            or (
                k.endswith(".bin")
                and not re.fullmatch(r"ppt/printerSettings/printerSettings\d+\.bin", k)
            )
        ]
        if bad:
            errors.append("Native PPTX expected. Found embedded media or objects.")
        if ppt.testzip():
            errors.append("Damaged PowerPoint archive.")
        for file in ppt.namelist():
            if file.endswith(".rels") and b'TargetMode="External"' in ppt.read(file):
                errors.append("External relationship in PowerPoint file.")
        pres = ET.fromstring(ppt.read("ppt/presentation.xml"))
        if len(pres.findall("p:sldIdLst/p:sldId", ns)) != 1:
            errors.append("Expected one slide.")
        size = pres.find("p:sldSz", ns)
        if size is None or any(
            abs(int(size.get(k)) / 12700 - v) > 0.02
            for k, v in zip(("cx", "cy"), points_size(scene)[:2])
        ):
            errors.append("PowerPoint slide dimensions changed.")
        slide = ET.fromstring(ppt.read("ppt/slides/slide1.xml"))
    if slide.findall(".//p:pic", ns) or slide.findall(".//p:graphicFrame", ns):
        errors.append("Flattened slide object.")
    ids = [n.get("id") for n in slide.findall(".//p:cNvPr", ns)]
    if len(ids) != len(set(ids)):
        errors.append("Duplicate PowerPoint shape ids.")
    tree = slide.find("p:cSld/p:spTree", ns)
    actual = {}
    group_count = 0
    for child in tree:
        if child.tag not in (f"{{{PPT}}}sp", f"{{{PPT}}}grpSp"):
            continue
        name = child.find(".//p:cNvPr", ns).attrib["name"]
        k = name.split("  ·  ", 1)[0]
        if k in actual:
            errors.append(f"PPTX duplicate layer {k}.")
        actual[k] = "".join((m.text or "") for m in child.findall(".//a:t", ns))
        top = next((layer for layer in scene.layers if layer.id == k), None)
        if not top:
            errors.append(f"Unknown PPTX object {k}.")
            continue
        group = child.tag.endswith("}grpSp")
        # Older releases used bare IDs for unnamed objects.
        if name != k + "  ·  " + top.label[:112] and (top.label or name != k):
            errors.append(f"{k}: PowerPoint selection name drift.")
        group_count += int(group)
        marks = child.findall("p:sp", ns) if group else [child]
        if (len(marks) != len(top.marks)) or (len(top.marks) > 1 and not group):
            errors.append(f"{k}: PowerPoint lost the semantic group.")
        for s, m in zip(marks, top.marks):
            txt = s.find(".//a:t", ns)
            if m.text:
                if txt is None or txt.text != m.text:
                    errors.append(f"{k}: missing live text.")
            else:
                curves = s.find("p:spPr/a:custGeom/a:pathLst/a:path", ns)
                if curves is None or len(curves) != len(m.ops):
                    errors.append(f"{k}: PowerPoint path count drift.")
                    break
    if set(actual) != {layer.id for layer in scene.layers}:
        errors.append("PowerPoint selection inventory mismatch.")
    check_text(spec, actual, errors, "PPTX")
    return {
        "native_shapes": len(slide.findall(".//p:sp", ns)),
        "selection_groups": group_count,
        "top_level_objects": len(actual),
        "text_boxes": len(slide.findall(".//a:t", ns)),
    }


def inspect_proofs(scene, folder, errors, warnings):
    from pypdf import PdfReader

    reader = PdfReader(folder / "figure.pdf")
    if len(reader.pages) != 1:
        errors.append("Wrong number of PDF pages.")
    page = reader.pages[0]
    if any(
        abs(float(x) - y) > 0.1
        for x, y in zip(
            (page.mediabox.width, page.mediabox.height), points_size(scene)[:2]
        )
    ):
        errors.append("Incorrect PDF canvas.")
    if page.images.keys():
        errors.append("PDF contains raster objects.")
    actual = compact(page.extract_text() or "")
    missing = [
        m.text
        for layer in scene.layers
        for m in layer.marks
        if m.text and compact(m.text) not in actual
    ]
    if missing:
        errors.append(f"PDF did not reproduce text {missing[:2]!r}.")
    with Image.open(folder / "figure.png") as im:
        if im.width != scene.w or abs(im.height - scene.h) > 1:
            errors.append("Wrong proof dimensions.")
        if max(ImageStat.Stat(im.convert("RGB")).stddev) < 1.5:
            errors.append("The PNG proof appears blank.")


def ratio(ca, cb):
    def lum(c):
        a = [int(c[k : k + 2], 16) / 255 for k in (0, 2, 4)]
        return sum(
            (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) * w
            for v, w in zip(a, (0.2126, 0.7152, 0.0722))
        )

    a, b = sorted([lum(ca), lum(cb)])
    return (b + 0.05) / (a + 0.05)


def geometry(scene, spec, errors, warnings):
    sheet = Box(0, 0, scene.w, scene.h)
    u = min(scene.w, scene.h) / 780
    paper = scene.get("ground").marks[0].fill
    nodes = [layer for layer in scene.layers if layer.role == "node"]
    art = {
        layer.id: union(m.box for m in layer.marks if m.ops)
        for layer in nodes
        if any(m.ops for m in layer.marks)
    }
    texts = []
    scale = points_size(scene)[2]
    colors = []
    for layer in scene.layers:
        if layer.bounds.outside(sheet, 1.0):
            errors.append(f"{layer.id}: leaves the canvas.")
        if layer.owner and layer.bounds.outside(scene.get(layer.owner).frame, 1.0):
            errors.append(f"{layer.id}: outside {layer.owner}.")
        for m in layer.marks:
            if m.text:
                if m.box.outside(sheet, 1):
                    errors.append(f"{layer.id}: text outside canvas.")
                texts.append((layer.id, m))
                contrast = ratio(m.fill, paper)
                colors.append(contrast)
                if contrast < 2.8:
                    errors.append(
                        f"{layer.id}: text contrast too low ({contrast:.1f} to 1)."
                    )
                elif contrast < 4.45:
                    warnings.append(
                        f"{layer.id}: check contrast for small text ({contrast:.1f} to 1)."
                    )
    for (k, m), (n, t) in combinations(texts, 2):
        if m.box.overlap(t.box) > min(m.size, t.size) ** 2 * 0.04:
            errors.append(f"{k} / {n}: text collision near {m.text[:26]!r}.")
    for k, m in texts:
        for i, box in art.items():
            if i == k and m.name.startswith("Plot "):
                continue
            if m.box.overlap(box) > 0.11 * m.box.w * m.box.h:
                errors.append(f"{k}: {m.text[:30]!r} overlaps illustration {i}.")
    occluded = 0
    depth = {layer.id: layer.plane for layer in nodes}
    for (ka, a), (kb, b) in combinations(art.items(), 2):
        if a.overlap(b) > 0.006 * min(a.w * a.h, b.w * b.h):
            if spec.mode == "plate" and depth[ka] != depth[kb]:
                occluded += 1
            else:
                errors.append(f"{ka} overlaps {kb}.")
    groups = [g for g in scene.layers if g.role == "group"]
    for g in groups:
        for layer in nodes:
            if (
                g.id != layer.owner
                and g.frame.overlap(layer.frame) > 0.15 * layer.frame.w * layer.frame.h
            ):
                errors.append(f"{g.id}: encloses unrelated member {layer.id}.")
    edges = {}
    spans = {}
    for edge in (layer for layer in scene.layers if layer.role == "edge"):
        src = scene.get(edge.source)
        dst = scene.get(edge.target)
        route = next(m for m in edge.marks if m.name == "Route")
        tip = next(m for m in edge.marks if m.name == "Arrowhead")
        start = route.ops[0][1]
        finish = tip.ops[0][1]
        # Connector ends must actually touch the vicinity of their owners.
        for layer, pt in ((src, start), (dst, finish)):
            if not layer.frame.grow(22 * max(u, 1)).contains(pt):
                errors.append(f"{edge.id}: endpoint misses {layer.id}.")
        paths = []
        last = None
        for action, point in route.ops:
            if action == "L":
                paths.append((last, point))
            last = point
        paths.append((last, finish))
        edges[edge.id] = (edge.source, edge.target)
        spans[edge.id] = paths
        if math.dist(start, finish) < 11 * u:
            errors.append(f"{edge.id}: endpoints too close.")
        if ratio(route.stroke, paper) < 1.7:
            errors.append(f"{edge.id}: connector disappears into the background.")
        for k, m in texts:
            if any(hit(a, b, m.box) for a, b in paths):
                errors.append(f"{edge.id} runs through text on {k}.")
        for k, box in art.items():
            if any(hit(a, b, box.grow(-0.6)) for a, b in paths):
                errors.append(f"{edge.id} runs through {k}.")
    crossings = 0
    for k, v in combinations(spans, 2):
        if any(crossing(a, b, c, d) for a, b in spans[k] for c, d in spans[v]):
            crossings += 1
            warnings.append(f"{k} crosses {v}.")
    fs = min((m.size * scale for _, m in texts), default=0)
    if texts and fs < (15 if scene.poster else 6.5):
        warnings.append(
            f"Check the smallest text at final publication size ({fs:.1f} pt)."
        )
    if occluded:
        warnings.append(
            f"{occluded} overlapping bounding boxes across declared depth planes. Check occlusion visually."
        )
    return {
        "crossings": crossings,
        "smallest_font_pt": round(fs, 2),
        "minimum_text_contrast": round(min(colors, default=0), 2),
        "depth_overlaps": occluded,
        "ink_box_share": round(
            sum(layer.frame.w * layer.frame.h for layer in nodes) / (scene.w * scene.h),
            4,
        ),
        "connector_length": round(
            sum(math.dist(a, b) for ss in spans.values() for a, b in ss) / scene.w, 3
        ),
    }


def compare_reference(blueprint, render, scene):
    comp = compare(blueprint, render, (scene.w, scene.h))
    return {
        "flagged_grid_fraction": round(float(comp.share), 6),
        "regions": [
            {
                "kind": d.kind,
                "reference": d.blueprint.coords(),
                "canvas": d.canvas.coords(),
            }
            for d in comp.regions[:16]
        ],
    }


def inspect(scene, spec, folder, blueprint=None):
    errors = []
    warnings = []
    svg = inspect_svg(scene, spec, folder, errors)
    stats = inspect_pptx(scene, spec, folder, errors)
    inspect_proofs(scene, folder, errors, warnings)
    stats.update(geometry(scene, spec, errors, warnings))
    result = {
        "status": "blocked" if errors else "pass",
        "errors": list(dict.fromkeys(errors)),
        "warnings": list(dict.fromkeys(warnings)),
        "metrics": stats,
        "layer_hashes": svg,
    }
    if blueprint:
        result["blueprint"] = compare_reference(
            blueprint, (folder / "figure.png").read_bytes(), scene
        )
    return result


def preference(review):
    """Tie-breaker only. No score masquerades as a scientific or visual verdict."""
    m = review["metrics"]
    return (
        review.get("blueprint", {}).get("flagged_grid_fraction", 0),
        m["crossings"],
        len(review["warnings"]),
        -min(m["smallest_font_pt"], 10),
        abs(0.42 - m["ink_box_share"]),
        m["connector_length"],
    )


def verify_office(scene, folder):
    """Use only a locally compiled file that passed inspect. Leave user slides alone."""
    from tempfile import TemporaryDirectory

    import win32com.client as win

    power = win.Dispatch("PowerPoint.Application")
    width = min(scene.w, round(2800 * scene.w / scene.h))
    height = round(width * scene.h / scene.w)
    dest = folder.resolve() / "PowerPoint.png"
    # Use an untitled scratch copy even if the user already has the file open.
    doc = power.Presentations.Open(
        str((folder / "figure.pptx").resolve()), True, True, False
    )
    try:
        page = doc.Slides(1)
        page.Export(str(dest), "PNG", width, height)
        names = {
            page.Shapes(i).Name.split("  ·  ", 1)[0]: i
            for i in range(1, page.Shapes.Count + 1)
        }
        if list(names) != [layer.id for layer in scene.layers]:
            raise ValueError("Desktop PowerPoint changed object order or grouping.")
        nodes = [
            layer
            for layer in scene.layers
            if layer.role == "node" and len(layer.marks) > 1
        ]
        for layer in nodes:
            if page.Shapes(names[layer.id]).GroupItems.Count != len(layer.marks):
                raise ValueError(f"PowerPoint lost part of {layer.id}.")
        chosen = max(
            nodes or [layer for layer in scene.layers if layer.role == "node"],
            key=lambda layer: layer.frame.w * layer.frame.h,
        )
        obj = page.Shapes(names[chosen.id])
        x = float(obj.Left)
        obj.Left = x + 15
        with TemporaryDirectory() as temp:
            file = str(Path(temp) / "move-test.pptx")
            doc.SaveCopyAs(file, 24)
            check = power.Presentations.Open(file, True, False, False)
            try:
                moved = check.Slides(1).Shapes(names[chosen.id])
                delta = float(moved.Left) - x
                if abs(delta - 15) > 0.03 or moved.Name != obj.Name:
                    raise ValueError("Reopened PowerPoint move test failed.")
                if len(chosen.marks) > 1 and moved.GroupItems.Count != len(
                    chosen.marks
                ):
                    raise ValueError("PowerPoint lost group members after the move.")
                for k, i in names.items():
                    if k == chosen.id:
                        continue
                    before = page.Shapes(i)
                    after = check.Slides(1).Shapes(i)
                    if before.Name != after.Name or any(
                        abs(getattr(before, a) - getattr(after, a)) > 0.05
                        for a in ("Left", "Top", "Width", "Height")
                    ):
                        raise ValueError(
                            f"Moving {chosen.id} unexpectedly affected {k}."
                        )
            finally:
                check.Close()
    finally:
        doc.Saved = True
        doc.Close()
    diff = compare_reference(
        (folder / "figure.png").read_bytes(), dest.read_bytes(), scene
    )
    if diff["flagged_grid_fraction"] > 0.08:
        raise ValueError(f"PowerPoint export differs substantially. Inspect {dest}")
    return {
        "application": "Microsoft PowerPoint",
        "top_level": len(names),
        "verified_node_groups": len(nodes),
        "moved_in_temporary_copy": chosen.id,
        "other_positions_checked": len(names) - 1,
        "delta_pt": round(delta, 3),
        "render_comparison": diff,
    }
