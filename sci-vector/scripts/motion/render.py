"""Generate captioned vector frames, then stream them to the requested encoders."""

from __future__ import annotations

import errno
import math
import shutil
import subprocess
import time
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryFile

import lxml.etree as ET
import resvg_py
from harness.exports import SVG, svg_text
from harness.jobs import checkpoint, current
from harness.scene import Box, Scene, measure, typeface, wrap
from PIL import GifImagePlugin, Image, ImageChops

from .timeline import Timeline, Track


def _lines(text, width, size):
    for line in wrap(text, width, size):
        # Long identifiers may have no word boundary.
        part = ""
        for char in line:
            if part and measure(part + char, size) > width:
                yield part
                part = ""
            part += char
        yield part


def captioned(scene: Scene, timeline: Timeline) -> tuple[Scene, dict[str, str]]:
    """Reserve space outside the artwork. Office and video share this typography."""
    if not timeline.captions:
        return scene, {}
    size = scene.w * 0.024
    lines = {
        cue.text: list(_lines(cue.text, scene.w * 0.93, size))
        for cue in timeline.captions
    }
    leading = 1.28
    extra = math.ceil(size * (1.1 + max(map(len, lines.values())) * leading))
    result = replace(scene, layers=scene.layers.copy(), h=scene.h + extra)
    prefix = "sv-caption"
    while any(layer.id.startswith(prefix) for layer in scene.layers):
        prefix += "-"
    band = result.layer(prefix, "extra", "")
    band.rect(Box(0, scene.h, scene.w, extra), "102B37", name="Caption band")
    cues = {}
    for i, (text, rows) in enumerate(lines.items()):
        key = f"{prefix}-{i}"
        cues[key] = text
        label = result.layer(key, "caption", text)
        top = scene.h + (extra - len(rows) * size * leading) / 2
        label.paragraph(
            rows, scene.w / 2, top, size, "FCFBF8", leading=leading, name="Caption"
        )
    return result, cues


class _Frames:
    def __init__(self, scene, timeline, tracks, cues):
        self.svg = ET.fromstring(svg_text(scene).encode())
        self.groups = {g.get("id"): g for g in self.svg.findall(f"{{{SVG}}}g")}
        self.timeline, self.tracks, self.cues = timeline, tracks, cues
        self.scene = scene
        self.fonts = sorted(
            {
                typeface(mark.family, mark.bold)[0]
                for layer in scene.layers
                for mark in layer.marks
                if mark.text
            }
        )
        self.previous = self.png = None

    def frame(self, t, width):
        checkpoint()
        cue = self.timeline.caption_at(t)
        poses = {key: track.at(t) for key, track in self.tracks.items()}
        state = (width, cue, poses)
        if state != self.previous:
            for key, pose in poses.items():
                group = self.groups[key]
                group.set("transform", pose.svg_transform(self.tracks[key].pivot))
                group.set("opacity", str(pose.opacity))
            for key, text in self.cues.items():
                self.groups[key].set("display", "inline" if cue == text else "none")
            self.png = resvg_py.svg_to_bytes(
                svg_string=ET.tostring(self.svg, encoding="unicode"),
                background="#ffffff",
                width=width,
                skip_system_fonts=True,
                font_files=self.fonts,
            )
            self.previous = state
        return self.png


def _palette(frames, width):
    def swatch_bytes(image, limit):
        colors = image.quantize(limit).getpalette()
        if colors is None:
            raise RuntimeError("Pillow could not build a GIF palette.")
        return bytes(colors[: 3 * limit])

    # Keep the source paints, including brief signals between sampling times.
    paints = sorted(
        {
            bytes.fromhex(color)
            for layer in frames.scene.layers
            for mark in layer.marks
            for color in (mark.fill, mark.stroke)
            if color
        }
    )
    ink = b"".join(paints)
    if len(paints) > 128:
        swatches = Image.frombytes("RGB", (len(paints), 1), ink)
        ink = swatch_bytes(swatches, 128)
    # Use the remaining slots for blends and antialiasing. A fixed palette
    # prevents stationary landmarks from changing color between frames.
    samples = [
        Image.open(
            BytesIO(frames.frame(frames.timeline.duration * i / 8, min(width, 360)))
        )
        for i in range(9)
    ]
    w, h = samples[0].size
    strip = Image.new("RGB", (w, h * len(samples)))
    for i, sample in enumerate(samples):
        strip.paste(sample, (0, h * i))
    palette = Image.new("P", (1, 1))
    palette.putpalette(ink + swatch_bytes(strip, 256 - len(ink) // 3))
    return palette


class _Gif:
    """Write frame differences with one palette and bounded memory."""

    def __init__(self, out, frames, width, fps):
        self.out, self.fps = out, fps
        self.palette = _palette(frames, width)
        self.previous = None

    def write(self, png, i):
        rgb = Image.open(BytesIO(png)).convert("RGB")
        frame = rgb.quantize(palette=self.palette, dither=Image.Dither.NONE)
        if self.previous is None:
            header, _ = GifImagePlugin.getheader(frame, info={"loop": 0})
            self.out.writelines(header)
            box = (0, 0, *frame.size)
        else:
            box = ImageChops.difference(self.previous, frame).getbbox() or (0, 0, 1, 1)
        # GIF stores centiseconds. Round boundaries, not each delay, to avoid drift.
        delay = round((i + 1) * 100 / self.fps) - round(i * 100 / self.fps)
        self.out.writelines(
            GifImagePlugin.getdata(
                frame.crop(box), offset=box[:2], duration=10 * delay, disposal=1
            )
        )
        self.previous = frame


@contextmanager
def _mp4(path: Path, fps: int):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("MP4 needs ffmpeg with libx264 on PATH.")
    command = [
        ffmpeg,
        "-v",
        "error",
        "-nostdin",
        "-n",
        "-f",
        "image2pipe",
        "-framerate",
        str(fps),
        "-c:v",
        "png",
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        "pad=ceil(iw/2)*2:ceil(ih/2)*2:color=white",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(path),
    ]
    with TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=errors)
        assert process.stdin is not None
        pipe_error = None
        try:
            try:
                yield process.stdin
                process.stdin.close()
            except OSError as exc:
                # A pipe closed by an unsuccessful encoder returns EINVAL on Windows.
                if exc.errno not in (errno.EPIPE, errno.EINVAL):
                    raise
                pipe_error = exc
                with suppress(OSError):
                    process.stdin.close()
            if current.get() is None:
                process.wait(timeout=120)
            else:
                deadline = time.monotonic() + 120
                while True:
                    checkpoint()
                    try:
                        process.wait(timeout=0.15)
                        break
                    except subprocess.TimeoutExpired:
                        if time.monotonic() >= deadline:
                            raise
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("ffmpeg timed out finalizing the MP4 file.") from exc
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            with suppress(OSError):
                process.stdin.close()
        if (
            pipe_error
            or process.returncode
            or not path.is_file()
            or not path.stat().st_size
        ):
            errors.seek(0)
            error = errors.read(1600).decode(errors="replace").strip()
            raise RuntimeError(
                f"ffmpeg could not encode H.264. {error}"
            ) from pipe_error


def write_video(
    scene: Scene,
    timeline: Timeline,
    tracks: dict[str, Track],
    cues: dict[str, str],
    paths: dict[str, Path],
    width: int,
    fps: int,
) -> int:
    if "gif" in paths and fps > 50:
        raise ValueError("Use at most 50 fps for GIF playback.")
    count = max(2, math.ceil(timeline.duration * fps))
    height = math.ceil(width * scene.h / scene.w)
    if height > 8192 or height * width > 16_000_000:
        raise ValueError("Choose a smaller output width for this aspect ratio.")
    frames = _Frames(scene, timeline, tracks, cues)
    with ExitStack() as stack:
        video = stack.enter_context(_mp4(paths["mp4"], fps)) if "mp4" in paths else None
        gif = None
        if "gif" in paths:
            out = stack.enter_context(paths["gif"].open("xb"))
            gif = _Gif(out, frames, width, fps)
        for i in range(count):
            png = frames.frame(timeline.duration if i == count - 1 else i / fps, width)
            if video is not None:
                video.write(png)
            if gif is not None:
                gif.write(png, i)
        if gif is not None:
            gif.out.write(b";")
    return count
