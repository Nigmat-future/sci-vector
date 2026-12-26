"""Conservative, model-free separation of visible ink into disjoint editable regions."""

from __future__ import annotations

import cv2
import numpy as np
from labels import hexcolor
from scipy.ndimage import find_objects
from segments import components

from .frames import group_fills, measure_frames
from .geometry import arrow, endpoints
from .model import MAX_OBJECTS, Part
from .strokes import callouts, pointers
from .surface import CROSS, PHOTO, drawn_surface, paper_delta

DENSE = (
    "Too many small contours for a diagram. Crop a schematic panel. "
    "Begin with one cluster and its labels, then retrace simplified layers in Review."
)
MAX_REGIONS = 4096  # fine paint markers before repeated texture is grouped


class _Crowded(ValueError):
    """Only marker exhaustion is recoverable, never an unbounded geometry cost."""


def check_surface(rgb):
    """Reject texture before allocating connected-component statistics or running OCR."""
    h, w = rgb.shape[:2]
    sample = rgb[:: max(1, h // 600), :: max(1, w // 600)]
    variation = cv2.morphologyEx(sample, cv2.MORPH_GRADIENT, CROSS).max(2)
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    paper = np.median(edge, axis=0).astype(np.int16)
    delta = paper_delta(rgb, paper)
    drawn = drawn_surface(rgb, delta, screen=True)
    if (variation > 24).mean() > 0.55 and (variation < 10).mean() < 0.18 and not drawn:
        raise ValueError(PHOTO)
    check_axes((delta > 65).astype(np.uint8), drawn=drawn)
    # JPEG pasted into a lossless file still has oscillating halos. Look only
    # beyond the antialiasing fringe, ignoring distant pale or tinted paper.
    strong = (delta >= 50).astype(np.uint8)
    near = cv2.dilate(strong, np.ones((5, 5), np.uint8))
    halo = (near == 0) & (cv2.dilate(strong, np.ones((15, 15), np.uint8)) > 0)
    grad = cv2.morphologyEx(delta, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    noisy = halo & (delta >= 5) & (delta <= 22) & (grad >= 6) & (grad < 42)
    return noisy.sum() > max(70, 0.025 * halo.sum())


def check_axes(ink, *, drawn=False):
    """Reject a strong plot cue, two long perpendicular axes with exterior ticks."""
    h, w = ink.shape
    if min(w, h) < 80:
        return

    def ticked_lines(binary):
        length = max(40, binary.shape[1] // 3)
        long = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))
        contours, _ = cv2.findContours(long, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for line in contours:
            x, y, span, thickness = cv2.boundingRect(line)
            if thickness > max(7, binary.shape[0] * 0.015):
                continue
            strip = binary[y + thickness : y + thickness + 2, x : x + span]
            if len(strip) < 2:
                continue
            runs = np.flatnonzero(np.diff(np.r_[False, strip.all(axis=0), False]))
            ticks = runs.reshape(-1, 2)
            if (ticks[:, 1] - ticks[:, 0] <= max(8, thickness * 3)).sum() >= 3:
                yield x, y + thickness - 1, span, strip.mean()

    horizontal = list(ticked_lines(ink))
    if horizontal:
        for top, left, height, outside in ticked_lines(np.flipud(ink.T)):
            # Recover the coordinate system after the transpose and reflection.
            left = w - 1 - left
            if any(
                abs(x - left) <= 12
                and abs(top + height - y) <= 12
                # At a crossing inside a painted pattern the supposed gaps
                # *outside both* axes are themselves mostly ink.
                and not (drawn and min(below, outside) > 0.60)
                for x, y, _, below in horizontal
            ):
                raise ValueError(
                    "Likely quantitative plot with ticked axes. Use source data or crop a schematic."
                )


def paper_and_ink(rgb, visible, jpeg, warnings):
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    alpha_edge = np.concatenate(
        [visible[0], visible[-1], visible[:, 0], visible[:, -1]]
    )
    clear = visible.mean() < 0.95 and alpha_edge.mean() <= 0.2
    # Keep the existing component detector's definition of flat paper and alpha.
    ink, labels, _ = components(rgb, visible)
    paper = np.median(edge, axis=0).astype(np.int16)
    if ink is None:
        # A figure abutting an edge can obscure the median. Use the densest
        # boundary colour bin only if it has enough observed support.
        bins, counts = np.unique(edge // 16, axis=0, return_counts=True)
        best = bins[counts.argmax()]
        same = (edge // 16 == best).all(axis=1)
        if same.mean() < 0.18:
            if drawn_surface(rgb, paper_delta(rgb, paper)):
                # A tight crop can contain art all the way to every edge.
                # Without observed paper, keep every visible pixel as paint.
                warnings.append(
                    "No stable paper colour. All visible pixels retained as artwork."
                )
                _, labels = cv2.connectedComponents(visible.astype(np.uint8))
                return visible, labels, None
            raise ValueError("No stable page colour. Crop a diagram on flat paper.")
        paper = np.median(edge[same], axis=0).astype(np.int16)
        warnings.append(
            "Paper colour estimated from a non-uniform border. Check edge objects."
        )
    if ink is None or labels is None or (jpeg and not clear):
        difference = np.max(abs(rgb.astype(np.int16) - paper), axis=2)
        ink = visible & (difference > (26 if jpeg else 14))
        if jpeg:
            # Suppress isolated ringing, keeping weak strokes attached to solid ink.
            solid = (difference > 44).astype(np.uint8)
            ink &= (cv2.dilate(solid, CROSS) > 0) | (
                cv2.medianBlur(ink.astype(np.uint8), 3) > 0
            )
        _, labels = cv2.connectedComponents(ink.astype(np.uint8))
    return ink, labels, None if clear else hexcolor(paper)[1:]


def nearest(seeds):
    """Expand non-empty numbered seed masks. No generated pixel is added to the domain."""
    _, zones = cv2.distanceTransformWithLabels(
        (seeds == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_CCOMP
    )
    hit = seeds > 0
    keys = np.zeros(int(zones.max()) + 1, np.uint16)
    keys[zones[hit]] = seeds[hit]
    return keys[zones]


def necks(mask):
    """Look for comparable compact lobes separated by a constriction in solid paint."""
    h, w = mask.shape
    if min(w, h) < 7 or mask.mean() > 0.94:
        return None
    # A pinhole left by antialiasing can create two distance maxima in a
    # convex disk. A physical neck also has to indent the outer silhouette.
    outer, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if len(outer) != 1 or cv2.contourArea(outer[0]) >= 0.965 * cv2.contourArea(
        cv2.convexHull(outer[0])
    ):
        return None
    dist = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)[
        1:-1, 1:-1
    ]
    peak = float(dist.max())
    if peak < 3.0:
        return None
    # At a high threshold a smaller neighbour can have only one pixel of
    # support. Try wider cores, keeping the most well-separated valid cut.
    area = mask.sum()
    for level in (0.87, 0.76, 0.60, 0.52):
        n, zones, stats, centers = cv2.connectedComponentsWithStats(
            (dist >= peak * level).astype(np.uint8)
        )
        if not 3 <= n <= 65:
            continue
        # Rings, lettering and branched strokes also have multiple maxima.
        # Require plausible lobe sizes and shapes at the same scale.
        areas = stats[1:, cv2.CC_STAT_AREA]
        widths = stats[1:, 2:4]
        plausible = (
            areas.min() >= max(2, areas.max() * 0.20)
            and (widths.max(1) <= widths.min(1) * 2.45).all()
            and 0.60 <= area / ((n - 1) * np.pi * peak**2) <= 1.70
        )
        if level <= 0.76 and plausible:
            return zones.astype(np.uint16)
        # A shallow constriction or an elongated ellipse can leave only a
        # narrow high core. Require separated, comparable peaks. An elongated
        # high core needs repeated spacing as additional evidence.
        if (
            level > 0.76
            and peak >= 6
            and areas.min() >= max(3, areas.max() * 0.50)
            and 0.65 <= area / ((n - 1) * np.pi * peak**2) <= 2.1
        ):
            pts = centers[1:]
            gaps = np.linalg.norm(pts[:, None] - pts, axis=2)
            np.fill_diagonal(gaps, np.inf)
            spacing = gaps.min(1)
            if spacing.min() > 1.12 * peak and (
                plausible or (n >= 4 and spacing.max() < 1.20 * spacing.min())
            ):
                return zones.astype(np.uint16)
    return None


def _rings(mask):
    """A chain of touching hollow outlines can still have separate round holes."""
    if mask.mean() > 0.4 or min(mask.shape) < 10:
        return None
    n, holes, stats, centers = cv2.connectedComponentsWithStats(
        (~mask).astype(np.uint8)
    )
    if not 4 <= n <= 200:
        return None
    h, w = mask.shape
    x, y, dx, dy, area = stats.T
    inside = (x > 0) & (y > 0) & (x + dx < w) & (y + dy < h) & (area >= 50)
    selected = np.flatnonzero(inside)
    if (
        not 3 <= len(selected) <= 64
        or area[inside].min() < 0.48 * area[inside].max()
        or area[inside].sum() < mask.sum()
    ):
        return None
    width, height = dx[inside], dy[inside]
    if (np.maximum(width, height) > 1.4 * np.minimum(width, height)).any() or (
        abs(area[inside] / (width * height) - np.pi / 4) > 0.09
    ).any():
        return None
    pts = centers[inside]
    gaps = np.linalg.norm(pts[:, None] - pts, axis=2)
    np.fill_diagonal(gaps, np.inf)
    if (gaps.min(1) > 1.35 * np.maximum(width, height)).any():
        return None
    lut = np.zeros(n, np.uint16)
    lut[selected] = np.arange(1, len(selected) + 1)
    zones = nearest(lut[holes])
    zones[~mask] = 0
    return zones


def _bridges(mask, zones):
    """Recover a visible same-paint arrow between lobes without extending it."""
    if min(mask.shape) < 20:
        return
    depth = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)[
        1:-1, 1:-1
    ]
    radius = round(float(depth.max()) * 0.45)
    if radius < 6:
        return
    distance = cv2.distanceTransform((depth < radius).astype(np.uint8), cv2.DIST_L2, 5)
    thin = mask & (distance > radius + 0.75)
    count, bits, stats, _ = cv2.connectedComponentsWithStats(thin.astype(np.uint8))
    if count > 4096 or count < 2:
        return
    _, broad, broad_stats, _ = cv2.connectedComponentsWithStats(
        (mask & ~thin).astype(np.uint8)
    )
    sizes = np.bincount(zones.ravel())
    key = len(sizes) - 1
    budget = 0
    for i in np.flatnonzero(stats[1:, 4] >= 30) + 1:
        x, y, w, h, _ = map(int, stats[i])
        budget += w * h
        if budget > mask.size * 4:
            return
        roi = np.s_[y : y + h, x : x + w]
        candidate = bits[roi] == i
        route = arrow(candidate)
        if route is None:
            continue
        a, b = endpoints(broad, 0, route, np.array([x, y]))
        if not a or not b or min(broad_stats[a, 4], broad_stats[b, 4]) < radius**2:
            continue
        # Antialiasing can already isolate the tip, the shaft, or the entire
        # arrow as a paint marker. Reuse a dedicated marker when present.
        owners, areas = np.unique(zones[roi][candidate], return_counts=True)
        dedicated = owners[areas * 2 >= sizes[owners]]
        if len(dedicated) > 1:
            continue
        if len(dedicated):
            target = int(dedicated[0])
        else:
            key += 1
            target = key
        zones[roi][candidate] = target
        sizes[owners] -= areas
        if target < len(sizes):
            sizes[target] += areas.sum()


def _seam(cc, stats, key):
    """A narrow sliver sandwiched between two large fills is often shared ink."""
    x, y, w, h, area = map(int, stats[key])
    if max(w, h) < 2 * min(w, h) or area > max(w, h) * 3:
        return False
    if w > h:
        cc, x, y, w, h = cc.T, y, x, h, w
    line = cc[y + h // 2]
    sides = (line[max(0, x - h // 2) : x][::-1], line[x + w : x + w + h // 2])
    neighbours = []
    for side in sides:
        filled = side[side > 0]
        if not len(filled) or stats[filled[0], 4] < area * 6:
            return False
        neighbours.append(filled[0])
    return neighbours[0] != neighbours[1]


def _cores(mask, smooth):
    """Use flat interiors as markers. Leave thin outlines with their enclosed fill."""
    if min(mask.shape) < 5 or mask.sum() < 60:
        return None
    solid = mask & smooth
    n, cc, stats, _ = cv2.connectedComponentsWithStats(solid.astype(np.uint8))
    if n > 16_000:
        raise _Crowded(DENSE)
    seeds = np.zeros(mask.shape, np.uint16)
    min_area = max(7, min(26, int(mask.sum()) // 1200))
    count, cut = 0, False
    budget = 0
    for j in np.flatnonzero(stats[1:, 4] >= min_area) + 1:
        x, y, w, h, area = map(int, stats[j])
        budget += w * h
        if budget > 12 * mask.size:
            raise ValueError(DENSE)
        roi = np.s_[y : y + h, x : x + w]
        core = cc[roi] == j
        if _seam(cc, stats, j):
            continue
        # Compression can break an outline into open arcs with no enclosed
        # hole. Only absorb a sparse arc that closely follows a larger fill.
        if area < 0.12 * w * h:
            field = cc[roi]
            larger = (field > 0) & (stats[field, 4] >= max(90, area * 3))
            if larger.any():
                nearby = cv2.dilate(
                    larger.astype(np.uint8), np.ones((13, 13), np.uint8)
                )
                if nearby[core].mean() > 0.88 and arrow(core) is None:
                    continue
        if area < 0.54 * w * h and min(w, h) > 4:
            # An outline encloses an independently observed fill. A long narrow
            # connector or a Y, in contrast, does not enclose a large cavity.
            contours, parents = cv2.findContours(
                core.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
            )
            cavities = sum(
                cv2.contourArea(c)
                for c, parent in zip(contours, parents[0])
                if parent[3] >= 0
            )
            if cavities > w * h * 0.32:
                continue
        if (
            area < 24
            and not cv2.erode(
                core.astype(np.uint8),
                CROSS,
                borderType=cv2.BORDER_CONSTANT,
                borderValue=0,
            ).any()
        ):
            continue
        lobes = necks(core)
        if lobes is None:
            count += 1
            seeds[roi][core] = count
        else:
            active = lobes > 0
            seeds[roi][active] = lobes[active] + count
            count += int(lobes.max())
            cut = True
        if count > MAX_REGIONS:
            raise _Crowded(DENSE)
    if count < 2:
        lobes = necks(mask)
        if lobes is None:
            return None
        seeds, cut = lobes, True
    # Different paint markers may meet diagonally. Use pixel labels in that
    # case to avoid merging independent markers in the 8-connected transform.
    return seeds, cut


def grow_points(seeds):
    """Assign to nearest distinct marker, including adjacent or diagonal seeds."""
    _, zones = cv2.distanceTransformWithLabels(
        (seeds == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    return np.r_[np.uint16(0), seeds[seeds > 0]][zones]


def instances(mask):
    """Separate repeated silhouettes inside an explicit colour selection."""
    lobes = necks(mask)
    if lobes is not None:
        return grow_points(lobes)
    rings = _rings(mask)
    return rings if rings is not None else mask.astype(np.uint16)


def split_component(mask, smooth, rgb=None, *, frames=True):
    if frames and (rings := _rings(mask)) is not None:
        return rings, "neck"
    if frames and (found := measure_frames(mask)) is not None:
        zones, remaining = found
        # Split only substantial residual strokes. A stray fringe or a
        # tiny self-contact stays with its measured rim.
        _, bits, stats, _ = cv2.connectedComponentsWithStats(remaining.astype(np.uint8))
        key = int(zones.max())
        budget = 0
        for i in np.flatnonzero(stats[1:, 4] >= 10) + 1:
            x, y, w, h, _ = map(int, stats[i])
            budget += w * h
            if budget > 8 * mask.size:
                raise ValueError(DENSE)
            if key >= MAX_OBJECTS:
                raise _Crowded(DENSE)
            roi = np.s_[y : y + h, x : x + w]
            piece = bits[roi] == i
            current, _ = split_component(
                piece, smooth[roi], None if rgb is None else rgb[roi], frames=False
            )
            zones[roi][piece] = current[piece] + key
            key += int(current.max())
        return zones, "frame" if key > 1 else "component"
    # A narrow, continuous shaft can break into several paint markers after
    # compression. Preserve it when the complete outer geometry is decisive.
    found = None if arrow(mask) is not None else _cores(mask, smooth)
    if found is None:
        return mask.astype(np.uint16), "component"
    seeds, cut = found
    zones = nearest(seeds)
    hit = seeds > 0
    if not np.array_equal(zones[hit], seeds[hit]):
        zones = grow_points(seeds)
    zones[~mask] = 0
    _bridges(mask, zones)
    zones = group_fills(mask, rgb, zones)
    if zones.max() == 1:
        return zones, "component"
    return zones, "neck" if cut else "paint"


def _separate_pointers(mask, rgb, zones, method):
    if method in ("frame", "neck") or (
        method == "component" and arrow(mask) is not None
    ):
        return zones, method
    sizes = np.bincount(zones.ravel())
    key = len(sizes) - 1
    for roi, hit in pointers(mask, rgb):
        owners, counts = np.unique(zones[roi][hit], return_counts=True)
        dedicated = owners[counts * 2 > sizes[owners]]
        if len(dedicated) > 1:
            continue
        if len(dedicated) and len(owners) > 1:
            target = int(dedicated[0])
        elif len(owners) == 1 and counts[0] >= 0.80 * sizes[owners[0]]:
            continue
        else:
            key += 1
            target = key
        zones[roi][hit] = target
        sizes[owners] -= counts
        if target < len(sizes):
            sizes[target] += counts.sum()
        method = "paint"
    return zones, method


def _symbol_grid(index, areas):
    """Accept a dense, regular symbol lattice. Random dust stays unsupported."""
    nonzero = areas[1:][areas[1:] > 0]
    if len(nonzero) < 500 or np.median(nonzero) < 20:
        return False
    if np.max(np.bincount(nonzero)) < 0.90 * len(nonzero):
        return False
    boxes = [roi for roi in find_objects(index) if roi]
    centres = np.array([[a.start + a.stop for a in roi] for roi in boxes])
    count = 1
    for dimension in centres.T:
        points = np.unique(dimension)
        if len(points) < 4:
            return False
        steps = np.diff(points)
        if np.count_nonzero(steps == np.median(steps)) < 0.90 * len(steps):
            return False
        count *= len(points)
    return len(boxes) >= count * 0.90


def _texture(index, parts=None, *, rgb=None):
    """Cluster small marks by neighbourhood inside a larger illustrated surface."""
    areas = np.bincount(index.ravel())
    if len(areas) < 2 or (areas[1:].max() < 500 and not _symbol_grid(index, areas)):
        raise ValueError(DENSE)
    # Keep the largest regions independent. Never cut a mark on a tile boundary.
    keep = set(np.argsort(-areas[1:])[:100] + 1)
    step = max(48, round(max(index.shape) / 13))
    if rgb is not None:
        # Separate the three commonest pigments before spatial pooling. With
        # one residual bin, ten tiles per axis leave room for 100 large parts.
        step = max(48, (max(index.shape) + 9) // 10)
        pigments = np.zeros(len(areas), np.int32)
        for channel in rgb.transpose(2, 0, 1):
            total = np.bincount(index.ravel(), weights=channel.ravel())
            pigments = pigments * 8 + (total / np.maximum(areas, 1) / 32).astype(
                np.int32
            )
        common = np.argsort(-np.bincount(pigments[1:]), kind="stable")[:3]
        bins = np.zeros(512, np.uint8)
        bins[common] = np.arange(1, len(common) + 1)
        pigments = bins[pigments]
    mapping = np.zeros(len(areas), np.uint16)
    groups, keys = {}, {}
    for k, roi in enumerate(find_objects(index), 1):
        if not roi:
            continue
        row, col = roi
        tile = (
            (row.start + row.stop) // (2 * step),
            (col.start + col.stop) // (2 * step),
            0 if rgb is None else int(pigments[k]),
        )
        if k in keep:
            mapping[k] = len(groups) + 1
            groups[int(mapping[k])] = Part("paint") if parts is None else parts[k]
        else:
            if tile not in keys:
                keys[tile] = len(groups) + 1
                groups[keys[tile]] = Part("texture")
            mapping[k] = keys[tile]
    return mapping[index], groups


def _bounded(ink, labels, areas, smooth, rgb, paper, min_area):
    """Pool whole islands or flat cores before materialising any Part per mark."""
    background = (
        np.array(list(bytes.fromhex(paper)), dtype=np.int16)
        if paper
        else np.full(3, 255, np.int16)
    )
    if not drawn_surface(rgb, paper_delta(rgb, background)):
        raise ValueError(DENSE)
    keep = areas >= min_area
    keep[0] = False
    domain = keep[labels]
    if keep.sum() > MAX_REGIONS:
        # Every retained connected component gets exactly one owner. Compact
        # after speck removal so gaps cannot consume the marker budget.
        islands = np.cumsum(keep, dtype=np.uint16)[labels]
        islands[~domain] = 0
        index, parts = _texture(islands, rgb=rgb)
    else:
        # Inside a connected illustration a large smooth area can contain
        # thousands of distinct enclosed fills. Pool their interiors first.
        n, seeds = cv2.connectedComponents((smooth & domain).astype(np.uint8))
        sizes = np.bincount(seeds.ravel(), minlength=n)
        stable = sizes >= 5
        stable[0] = False
        if not 2 <= stable.sum() <= 20_000:
            raise ValueError(DENSE)
        cores = np.cumsum(stable, dtype=np.uint16)[seeds]
        cores[~stable[seeds]] = 0
        grouped, parts = _texture(cores, rgb=rgb)
        # Never let a marker in another connected component own this one.
        # A thin unseeded stroke remains an independent observed island.
        index = np.zeros_like(grouped)
        budget = 0
        for k, roi in enumerate(find_objects(labels), 1):
            if not keep[k]:
                continue
            budget += ink[roi].size
            if budget > 10 * ink.size:
                raise ValueError(DENSE)
            mask = labels[roi] == k
            local = np.where(mask, grouped[roi], np.uint16(0))
            if local.any():
                index[roi][mask] = nearest(local)[mask]
            else:
                if len(parts) >= MAX_OBJECTS - 32:
                    raise ValueError(DENSE)
                parts[len(parts) + 1] = Part("component")
                index[roi][mask] = len(parts)
    return index, parts, int(ink.sum() - domain.sum())


def partition(rgb, visible, jpeg, detail, warnings):
    ink, labels, paper = paper_and_ink(rgb, visible, jpeg, warnings)
    if int(labels.max()) > 20_000:
        raise ValueError(DENSE)
    if not ink.any():
        return np.zeros(visible.shape, np.uint16), {}, paper, 0
    # A cross detects a change on either side of a shared contour even when
    # two objects have almost the same hue. The original RGB is kept for paths.
    ref = cv2.bilateralFilter(rgb, 5, 32, 1.3) if jpeg else rgb
    smooth = cv2.morphologyEx(ref, cv2.MORPH_GRADIENT, CROSS).max(2) <= (
        21 if jpeg else 11
    )
    smooth &= cv2.erode(ink.astype(np.uint8), CROSS) > 0
    min_area = max(3 if detail else 5, labels.size // (500_000 if detail else 220_000))
    areas = np.bincount(labels.ravel())
    try:
        if (areas[1:] >= min_area).sum() > MAX_REGIONS:
            raise _Crowded(DENSE)
        result, parts, dropped = _fine(labels, areas, min_area, smooth, rgb)
    except _Crowded:
        result, parts, dropped = _bounded(
            ink, labels, areas, smooth, rgb, paper, min_area
        )
        warnings.append(
            "Fine marker budget reached. Small marks grouped by location. Inspect the texture layers."
        )
    else:
        if len(parts) > MAX_OBJECTS - 32:
            result, parts = _texture(result, parts)
            warnings.append(
                "Small repeated marks grouped by location. Inspect the texture layers."
            )
    if dropped:
        warnings.append(
            f"Omitted {dropped} working pixels in isolated specks. Inspect fine marks."
        )
    return result, parts, paper, dropped


def _fine(labels, areas, min_area, smooth, rgb):
    result = np.zeros(labels.shape, np.uint16)
    parts = {}
    dropped = budget = 0
    for i, roi in enumerate(find_objects(labels), 1):
        if areas[i] < min_area:
            dropped += int(areas[i])
            continue
        budget += labels[roi].size
        if budget > 10 * labels.size:
            raise ValueError(DENSE)
        mask = labels[roi] == i
        zones, method = split_component(mask, smooth[roi], rgb[roi])
        zones, method = _separate_pointers(mask, rgb[roi], zones, method)
        zones = callouts(mask, rgb[roi], zones)
        count = int(zones.max())
        if len(parts) + count > MAX_REGIONS:
            raise _Crowded(DENSE)
        result[roi][mask] = zones[mask] + len(parts)
        for _ in range(count):
            parts[len(parts) + 1] = Part(method)
    return result, parts, dropped
