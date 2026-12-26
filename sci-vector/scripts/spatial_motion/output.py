"""Render each spatial sample independently, then package the reviewed views."""

from __future__ import annotations

import base64
import json
import shutil
from copy import deepcopy
from io import BytesIO
from pathlib import Path

from harness.delivery import new_output
from harness.exports import render_png, svg_text, write_set
from harness.graph import save_scene
from harness.scene import typeface
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from spatial.render import draw

from .flight import Flight


def _json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
    )


def _render(recipe, draft, number):
    try:
        return draw(recipe, draft=draft)
    except ValueError as error:
        raise ValueError(f"Orbit frame {number}: {error}") from error


def _image(svg, width):
    with Image.open(BytesIO(render_png(svg, width))) as image:
        flat = Image.new("RGB", image.size, "white")
        flat.paste(image, mask=image.convert("RGBA").getchannel("A"))
        return flat


def _keyframe(stage, number, recipe, scene, source, draft, deck, svg):
    path = stage / "keys" / f"{number:03}"
    path.mkdir(parents=True)
    (path / "scene.json").write_text(recipe.model_dump_json(), encoding="utf8")
    _json(path / "source.json", dict(source, draft=draft))
    save_scene(scene, path / "graph.json")
    write_set(scene, path, svg=svg)
    single = Presentation(path / "figure.pptx")
    if deck is None:
        deck = single
        slide = deck.slides[0]
    else:
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        # write_set emits only native shapes and groups, without media or
        # linked resources. Reuse just the shape elements, leaving slide
        # relationships and notes to python-pptx.
        for shape in single.slides[0].shapes:
            slide.shapes._spTree.insert_element_before(
                deepcopy(shape.element), "p:extLst"
            )
    slide.name = f"Frame {number:03}"
    notes = [
        f"{recipe.title}  /  frame {number:03}",
        f"Camera {recipe.camera.azimuth:.2f}°, elevation {recipe.camera.elevation:.2f}°",
        f"Light {recipe.light.azimuth:.2f}°",
    ]
    notes.extend(
        f"Plane {i} offset {p.offset:.4g}" for i, p in enumerate(recipe.cuts, 1)
    )
    notes.extend([source["note"], source["visibility"]["message"]])
    slide.notes_slide.notes_text_frame.text = "\n".join(filter(None, notes))
    return deck


def _gif(images, flight, path):
    # Reuse a common palette to avoid flicker between subtly different tones.
    sample = Image.new("RGB", (128 * 8, 128 * ((len(images) + 7) // 8)), "white")
    for i, image in enumerate(images):
        sample.paste(image.resize((128, 128)), (i % 8 * 128, i // 8 * 128))
    palette = sample.quantize(256)
    indexed = [
        image.quantize(palette=palette, dither=Image.Dither.NONE) for image in images
    ]
    sequence = [indexed[i] for i in flight.order]
    # GIF delays are integral centiseconds. Round boundaries rather than
    # every individual delay to keep long loops near the requested duration.
    tick = 100 / flight.plan.fps
    delays = [
        10 * (round((i + 1) * tick) - round(i * tick)) for i in range(len(sequence))
    ]
    sequence[0].save(
        path,
        save_all=True,
        append_images=sequence[1:],
        duration=delays,
        loop=0,
        optimize=False,
        disposal=1,
    )


def _sheet(images, flight, entries, path):
    picks = flight.indices(min(6, len(images)))
    cols = 2 if len(picks) == 4 else 3
    rows = (len(picks) + cols - 1) // cols
    gap, w = 22, 440
    h = min(510, max(190, round(w * images[0].height / images[0].width)))
    width = cols * (w + gap) + gap
    page = Image.new("RGB", (width, 94 + rows * (h + 65)), "#F4F5F1")
    pen = ImageDraw.Draw(page)
    font = ImageFont.truetype(typeface("sans", True)[0], 18)
    small = ImageFont.truetype(typeface("sans")[0], 16)
    large = ImageFont.truetype(typeface("serif")[0], 32)
    ink = "#192F39"
    pen.text((gap, 22), "Spatial sequence", fill=ink, font=large)
    pen.text(
        (width - gap, 34),
        f"SCI VECTOR    /    SCHEMATIC    /    {len(images):02} FRAMES",
        anchor="ra",
        fill="#265E61",
        font=font,
    )
    for j, i in enumerate(picks):
        entry = entries[i]
        x = gap + (j % cols) * (w + gap)
        y = 79 + (j // cols) * (h + 65)
        preview = images[i].copy()
        preview.thumbnail((w, h), Image.Resampling.LANCZOS)
        pen.rectangle((x, y, x + w - 1, y + h - 1), fill=preview.getpixel((0, 0)))
        page.paste(
            preview, (x + (w - preview.width) // 2, y + (h - preview.height) // 2)
        )
        y += h + 13
        pen.text((x, y), f"{i + 1:02}", fill="#137671", font=font)
        caption = f"Az {entry['azimuth']:.1f}°    El {entry['elevation']:.1f}°"
        if flight.plan.light_turn:
            caption += f"    Light {entry['light']:.1f}°"
        if flight.sweep:
            caption += f"    Cut {entry['offset']:.3g}"
        pen.text((x + 43, y + 1), caption, fill=ink, font=small)
    page.save(path)


def _video(path, pngs, report):
    from motion.render import _mp4

    with _mp4(path, report["plan"]["fps"]) as stream:
        for number in report["order"]:
            stream.write(pngs[number - 1])


def _player(stage, report, images):
    template = Path(__file__).with_name("player.html").read_text(encoding="utf8")
    pngs = []
    for image in images:
        data = BytesIO()
        image.save(data, format="PNG")
        pngs.append(data.getvalue())
    if report["plan"]["mp4"]:
        _video(stage / "orbit.mp4", pngs, report)
    encoded = [
        "data:image/png;base64," + base64.b64encode(png).decode("ascii") for png in pngs
    ]
    # Neither a scene title nor any user-defined label is executable markup.
    data = json.dumps(
        dict(report, images=encoded), ensure_ascii=True, allow_nan=False
    ).replace("<", "\\u003c")
    (stage / "index.html").write_text(
        template.replace("/*ORBIT_DATA*/", data), encoding="utf8"
    )


def _entry(flight, i, recipe, scene, source):
    subjects = [layer.bounds for layer in scene.layers if layer.role == "node"]
    edge = any(
        b.x <= 1 or b.y <= 1 or b.right >= scene.w - 1 or b.bottom >= scene.h - 1
        for b in subjects
    )
    return {
        "frame": i + 1,
        "azimuth": recipe.camera.azimuth,
        "elevation": recipe.camera.elevation,
        "light": recipe.light.azimuth,
        "offset": recipe.cuts[flight.cut].offset if recipe.cuts else None,
        "edge": edge,
        "issues": {
            issue["id"]: issue["reason"] for issue in source["visibility"]["issues"]
        },
    }


def checks(entries):
    never = set.intersection(*(set(e["issues"]) for e in entries))
    return {
        "never_clear": sorted(never),
        "always_hidden": sorted(
            key for key in never if all(e["issues"][key] == "hidden" for e in entries)
        ),
        "edge_frames": [e["frame"] for e in entries if e["edge"]],
    }


def build(recipe, plan, out, *, checkpoint=None):
    flight = Flight(recipe, plan)
    if plan.mp4 and not shutil.which("ffmpeg"):
        raise RuntimeError(
            "MP4 needs ffmpeg with libx264 on PATH. Omit --mp4 for GIF and HTML."
        )
    width = round(plan.size * recipe.w / max(recipe.w, recipe.h))
    images, entries = [], []
    deck = None
    with new_output(out) as stage:
        (stage / "scene.json").write_text(recipe.model_dump_json(), encoding="utf8")
        for i in range(plan.frames):
            if checkpoint:
                checkpoint(f"Projecting frame {i + 1} of {plan.frames}…")
            sample = flight.sample(i)
            scene, source = _render(sample, not plan.full, i + 1)
            svg = svg_text(scene)
            images.append(_image(svg, width))
            entries.append(_entry(flight, i, sample, scene, source))
            if i in flight.keys:
                if checkpoint:
                    checkpoint(f"Writing editable keyframe {i + 1}…")
                preview_marks = sum(len(x.marks) for x in scene.layers)
                if not (plan.draft or plan.full):
                    scene, source = _render(sample, False, i + 1)
                    svg = None  # The editable keyframe uses a different projection.
                final = _entry(flight, i, sample, scene, source)
                entries[-1]["key_check"] = {
                    "preview_marks": preview_marks,
                    "export_marks": sum(len(x.marks) for x in scene.layers),
                    "edge": final["edge"],
                    "issues": final["issues"],
                    "changed_flags": (
                        entries[-1]["issues"] != final["issues"]
                        or entries[-1]["edge"] != final["edge"]
                    ),
                }
                deck = _keyframe(
                    stage, i + 1, sample, scene, source, plan.draft, deck, svg
                )
        if checkpoint:
            checkpoint("Assembling editable slides and playback…")
        deck.save(stage / "keyframes.pptx")
        report = {
            "format": "sci-vector.orbit/1",
            "title": recipe.title,
            "origin": "schematic",
            "plan": plan.model_dump(mode="json"),
            "camera_travel": flight.turn,
            "playback": "loop" if flight.periodic else "ping-pong",
            "order": [n + 1 for n in flight.order],
            "keys": [n + 1 for n in flight.keys],
            "frames": entries,
            **checks(entries),
            "preview_draft": not plan.full,
            "keyframe_draft": plan.draft,
            "note": "Schematic playback, not experimental time. Visibility and edges refer to the preview. Compare key_check and each key's source.json for the exported view.",
        }
        _json(stage / "orbit.json", report)
        _gif(images, flight, stage / "orbit.gif")
        if checkpoint:
            checkpoint("Writing the offline viewer…")
        _sheet(images, flight, entries, stage / "contact.png")
        _player(stage, report, images)
        if checkpoint:
            checkpoint()
    return report
