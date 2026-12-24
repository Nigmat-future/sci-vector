"""Detect horizontal labels locally and turn reviewed boxes into editable SVG text."""
import re

import cv2
import numpy as np
from PIL import ImageFont

def box(raw, w, h):
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError("Use box: [left, top, right, bottom] in source pixels.")
    x, y, r, b = (round(float(n)) for n in raw)
    if not 0 <= x < r <= w or not 0 <= y < b <= h:
        raise ValueError(f"Out of bounds box {raw} (canvas {w} x {h})")
    return x, y, r, b


def detect(rgba, threshold):
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
    h, w = rgba.shape[:2]
    a = rgba[:, :, 3:4].astype(np.float32) / 255
    rgb = np.uint8(rgba[:, :, :3] * a + 255 * (1 - a))
    # RapidOCR expects BGR arrays. Add a quiet border for edge labels.
    frame = cv2.copyMakeBorder(rgb[:, :, ::-1], 16, 16, 16, 16,
                               cv2.BORDER_CONSTANT, value=(255, 255, 255))
    results, _ = engine(frame, text_score=0.35)
    labels, rejected = [], []
    for quad, value, score in (results or []):
        pts = np.array(quad) - 16
        left, top = np.maximum(0, np.floor(pts.min(axis=0))).astype(int)
        right, bottom = np.minimum([w, h], np.ceil(pts.max(axis=0))).astype(int)
        entry = dict(text=value, box=list(map(int, [left, top, right, bottom])),
                     confidence=round(float(score), 4))
        if score < threshold or not value.strip() or not any(c.isalnum() for c in value):
            entry["reason"] = "weak recognition"
        elif (right <= left or bottom <= top or
              abs(pts[1, 1] - pts[0, 1]) > max(3, 0.08 * (right-left)) or
              bottom-top > 1.65*(right-left) and len(value) > 1):
            entry["reason"] = "vertical, clipped or rotated"
        elif any(min(right, e["box"][2]) > max(left, e["box"][0]) and
                 min(bottom, e["box"][3]) > max(top, e["box"][1]) for e in labels):
            entry["reason"] = "overlap"
        (rejected if "reason" in entry else labels).append(entry)
    return labels, rejected


def _font(text, bold):
    cjk = bool(re.search(r"[\u3000-\u9fff]", text))
    names = ([("Arial", "msyhbd.ttc" if bold else "msyh.ttc"),
              ("Noto Sans CJK SC", "NotoSansCJK-Regular.ttc")] if cjk else [])
    names += [("Arial", "arialbd.ttf" if bold else "arial.ttf"),
              ("Liberation Sans", "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"),
              ("DejaVu Sans", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")]
    for family, filename in names:
        try:
            return family, ImageFont.truetype(filename, 100)
        except OSError:
            continue
    raise ValueError("No supported font for measuring labels. Install Arial, Liberation Sans or DejaVu Sans.")


def hexcolor(rgb):
    return "#" + "".join("%02X" % int(i) for i in rgb[:3])


def recover(rgba, labels, strict):
    """Return cleaned RGBA, fitted text and uncertain boxes. Avoid erasing uncertain labels."""
    h, w = rgba.shape[:2]
    clean = rgba.copy()
    texts, rejected = [], []
    for entry in labels:
        x, y, r, b = box(entry["box"], w, h)
        word = entry["text"]
        if not isinstance(word, str) or not word.strip() or re.search(r"[\x00-\x1f]", word):
            raise ValueError(f"Expected one line of text at {entry['box']}")
        tile = rgba[y:b, x:r].astype(np.int16)
        edge = np.concatenate([tile[0], tile[-1], tile[:, 0], tile[:, -1]])
        bg = np.median(edge, axis=0).astype(np.int16)
        delta = np.max(np.abs(tile - bg), axis=2)
        peak = np.percentile(delta, 98)
        mask = (delta >= max(16, peak * .25)) & (tile[:, :, 3] >= 100)
        yy, xx = np.nonzero(mask)
        if not xx.size or (not strict and (mask.mean() > .61 or
                (np.max(abs(edge - bg), axis=1) > 38).mean() > .24)):
            if strict:
                raise ValueError(f"Cannot distinguish text from background at {entry['box']}")
            rejected.append(dict(entry, reason="background or contrast"))
            continue
        left, top = x + int(xx.min()), y + int(yy.min())
        width, height = int(np.ptp(xx))+1, int(np.ptp(yy))+1
        ink = np.median(tile[mask & (delta >= np.percentile(delta[mask], 65))], axis=0)
        color = entry.get("fill", hexcolor(ink))
        if not re.fullmatch("#[0-9a-fA-F]{6}", color):
            raise ValueError("Use #rrggbb for label fill")
        # Fit using visible ink, not the font's side bearings. Match the two weights
        # against the actual silhouette, since text density depends on the letters.
        sample = mask[yy.min():yy.max()+1,xx.min():xx.max()+1].astype("float32")
        def match(bold):
            family,font = _font(word,bold)
            glyph,offset=font.getmask2(word,mode="L",anchor="ls")
            inkbox=glyph.getbbox()
            if not inkbox:
                raise ValueError(f"Missing glyph for {word}")
            a,c,d,e=inkbox
            model=np.array(glyph,dtype="uint8").reshape(glyph.size[::-1])[c:e,a:d]
            fitted=cv2.resize(model,(width,height),interpolation=cv2.INTER_AREA)
            score=float(np.abs(sample-fitted/255).mean())
            return score,bold,family,(a+offset[0],c+offset[1],d+offset[0],e+offset[1])
        weights = [entry["bold"]] if "bold" in entry else [False,True]
        _,bold,family,(l,t,rr,bb) = min(match(b) for b in weights)
        factor = min(width / max(1, rr-l), height / max(1, bb-t) * 1.09)
        size = float(entry.get("size", round(factor * 100, 2)))
        if not 0 < size <= h*2:
            raise ValueError(f"Invalid font size {size}")
        tx = left + width/2 - (rr+l) * size / 200
        ty = top + height/2 - (bb+t) * size / 200
        text = dict(entry, x=round(tx, 2), y=round(ty, 2), size=size,
                    font=family, fill=color, bold=bool(bold))
        texts.append(text)
        # Inpaint only the strokes and their anti-aliasing fringes inside the box.
        ink_mask = cv2.dilate(mask.astype("uint8"), np.ones((3, 3), np.uint8))
        if np.percentile(np.max(abs(edge-bg), axis=1), 80) <= 4 or bg[3] < 250:
            clean[y:b, x:r][ink_mask > 0] = bg
        else:
            clean[y:b, x:r, :3] = cv2.inpaint(tile[:, :, :3].astype("uint8"),
                                              ink_mask, 3, cv2.INPAINT_TELEA)
    return clean, texts, rejected
