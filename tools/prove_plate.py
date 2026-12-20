"""Optional maintainer demo. Every frame is exported by desktop PowerPoint.

Use only on the generated Recognition sample. This never writes the source.
"""

import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path


def channels(rgb):
    return [rgb >> k & 255 for k in (0, 8, 16)]


def tint(rgb, f):
    src = channels(rgb)
    v = 0.33 * src[0] + 0.55 * src[1] + 0.12 * src[2]
    # Recolor only the immunoglobulin, preserving its original tonal layers.
    dst = (
        max(0, min(252, 1.43 * v - 66)),
        max(9, min(250, 1.28 * v - 90)),
        min(255, 0.96 * v + 108),
    )
    return sum(round((1 - f) * c + f * d) << k for k, c, d in zip((0, 8, 16), src, dst))


def objects(page):
    return {
        obj.Name.split("  ·  ", 1)[0]: obj
        for obj in (page.Shapes(i) for i in range(1, page.Shapes.Count + 1))
    }


def rest(page):
    return {
        key: [
            round(getattr(obj, k), 1)
            for k in ("Left", "Top", "Width", "Height", "Rotation")
        ]
        for key, obj in objects(page).items()
        if key != "node-igg"
    }


def verify(source, out, frames=14):
    import win32com.client as win

    out.mkdir(parents=True, exist_ok=False)
    app = win.Dispatch("PowerPoint.Application")
    doc = app.Presentations.Open(str(source.resolve()), True, True, False)
    try:
        page = doc.Slides(1)
        fixed = rest(page)
        obj = objects(page)["node-igg"]
        x, y, w, h = obj.Left, obj.Top, obj.Width, obj.Height
        names = [obj.GroupItems(i).Name for i in range(1, obj.GroupItems.Count + 1)]
        colors = [
            obj.GroupItems(i).Fill.ForeColor.RGB
            for i in range(1, obj.GroupItems.Count + 1)
        ]
        assert len(names) >= 10 and any(n.startswith("Surface") for n in names)
        obj.LockAspectRatio = 0
        for i in range(frames + 1):
            f = (1 - math.cos(math.pi * i / frames)) * 0.5
            obj.Rotation = 0
            obj.Width = w * (1 - 0.215 * f)
            obj.Height = h * (1 - 0.215 * f)
            obj.Left = x + (0.1075 * w + 46) * f
            obj.Top = y + (0.1075 * h + 32) * f
            obj.Rotation = -32 * f
            for j, c in enumerate(colors, 1):
                obj.GroupItems(j).Fill.ForeColor.RGB = tint(c, f)
            page.Export(str((out / f"move-{i:02d}.png").resolve()), "PNG", 640, 762)
        with tempfile.TemporaryDirectory() as folder:
            dest = str(Path(folder) / "altered.pptx")
            doc.SaveCopyAs(dest, 24)
            altered = app.Presentations.Open(dest, True, False, False)
            try:
                other = altered.Slides(1)
                moved = objects(other)["node-igg"]
                assert rest(other) == fixed
                assert (moved.Left - x) > 30 and moved.Width < w * 0.8
                assert moved.GroupItems.Count == len(names)
                assert (
                    abs(moved.Rotation - 328) < 0.05 or abs(moved.Rotation + 32) < 0.05
                )
                for j, c in enumerate(colors, 1):
                    assert moved.GroupItems(j).Fill.ForeColor.RGB == tint(c, 1)
                proof = dict(
                    moved="node-igg",
                    other_objects_unchanged=len(fixed),
                    members_after_reopening=len(names),
                    before=[x, y, w, h],
                    after=[moved.Left, moved.Top, moved.Width, moved.Height],
                    rotation=moved.Rotation,
                    verified_fills=len(colors),
                )
                print(json.dumps(proof, indent=2))
                (out / "edit-test.json").write_text(
                    json.dumps(proof, indent=2) + "\n", encoding="utf8"
                )
            finally:
                altered.Close()
    finally:
        doc.Saved = True
        doc.Close()
    # No tweened or generated frames. The encoder just loops the native exports.
    seq = (
        [0] * 10
        + list(range(frames + 1))
        + [frames] * 10
        + list(range(frames - 1, 0, -1))
    )
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-n",
        "-f",
        "image2pipe",
        "-framerate",
        "12",
        "-c:v",
        "png",
        "-i",
        "-",
        "-filter_complex",
        "[0:v]split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
        "-loop",
        "0",
        str(out / "recognition.gif"),
    ]
    subprocess.run(
        cmd,
        input=b"".join((out / f"move-{k:02d}.png").read_bytes() for k in seq),
        check=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pptx", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    verify(args.pptx, args.output)
