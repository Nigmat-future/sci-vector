"""Local intent hints and a reversible, geometry-aware start for sectional figures."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

PROFILES = {
    "paper": (
        0.095,
        "paper",
        "Check type, line weights and evidence at final print width.",
    ),
    "talk": (
        0.06,
        "gouache",
        "Maximize visible subject size and separate editable parts.",
    ),
    "cover": (0.15, "nacre", "Allow room for a masthead and check the finish."),
}


def balance_view(camera, view, art, margin, *, masthead=False):
    """Fit the measured silhouette, preserving depth and the subject's world coordinates."""
    boxes = [
        layer.bounds
        for layer in art.layers
        if layer.role == "node" or layer.id == "shadow"
    ]
    left, right = min(b.x for b in boxes), max(b.right for b in boxes)
    top, bottom = min(b.y for b in boxes), max(b.bottom for b in boxes)
    # Reserve extra top space for a cover heading. Never magnify an already cropped shadow.
    extra = margin * 0.4 if masthead else 0
    scale = max(
        (right - left) / art.w / (1 - 2 * margin),
        (bottom - top) / art.h / (1 - 2 * margin - extra),
    )
    if scale <= 0 or min(left, top, art.w - right, art.h - bottom) <= 1:
        return False
    dx = ((left + right) - art.w) / (2 * art.h)
    dy = (art.h - (top + bottom)) / (2 * art.h) + extra * scale / 2
    if max(abs(dx), abs(dy), abs(scale - 1)) < 0.004:
        return False
    target = view.origin + camera["span"] * (dx * view.basis[0] + dy * view.basis[1])
    if max(abs(target)) >= 10000:
        return False
    camera["target"] = [round(float(c), 6) for c in target]
    camera["span"] = min(10000, max(0.0001, round(camera["span"] * scale, 4)))
    return True


def recommend(
    recipe,
    purpose="talk",
    focus=(),
    *,
    use_finish=False,
    previews=None,
    checkpoint=None,
):
    """Change camera only unless choosing a finish for a new starter."""
    from spatial.geometry import View, world_objects
    from spatial.model import Recipe
    from spatial.render import draw

    margin, finish, _ = PROFILES[purpose]
    targets = set(focus)
    camera = recipe.camera
    views = []
    bodies = list(world_objects(recipe))
    ids = {body.item.id for body, _ in bodies}
    if not targets <= ids:
        raise ValueError("Unknown or hidden focus ID. Select a visible part.")
    for index, (azimuth, elevation) in enumerate(((0, 0), (-22, 13), (17, -10))):
        if checkpoint:
            checkpoint(f"Comparing view {index + 1} of 3…")
        record = recipe.model_dump(mode="json")
        if use_finish:
            record["finish"] = finish
        cam = record["camera"]
        cam.update(
            azimuth=(camera.azimuth + azimuth + 180) % 360 - 180,
            elevation=max(-89, min(89, camera.elevation + elevation)),
        )
        candidate = Recipe.model_validate(record)
        view = View.camera(candidate, 540)
        scale = 0
        for body, _ in bodies:
            x, y, _ = view.project(body.vertices)
            scale = max(
                scale,
                abs((x + 0.5) / view.w - 0.5).max(),
                abs((y + 0.5) / view.h - 0.5).max(),
            )
        # Restore a purpose-specific safe margin without moving scientific objects.
        cam["span"] = min(
            10000, max(0.0001, round(float(camera.span * scale / (0.5 - margin)), 4))
        )
        candidate = Recipe.model_validate(record)
        pixels = {}
        try:
            scene, source = draw(candidate, draft=True, coverage=pixels)
        except ValueError as exc:
            views.append(
                {
                    "camera": cam,
                    "score": -10000,
                    "missing": sorted(ids),
                    "margin": 0,
                    "error": str(exc),
                }
            )
            continue

        def margin_of(art):
            boxes = [
                layer.bounds
                for layer in art.layers
                if layer.role == "node" or layer.id == "shadow"
            ]
            return min(
                min(b.x / art.w, b.y / art.h, 1 - b.right / art.w, 1 - b.bottom / art.h)
                for b in boxes
            )

        # Mesh bounds overestimate the silhouette after clipping. Re-measure the actual section.
        first = margin_of(scene)
        adjusted = balance_view(cam, view, scene, margin, masthead=purpose == "cover")
        if not adjusted and abs(first - margin) > 0.012 and first < 0.44:
            cam["span"] = max(
                0.0001,
                min(10000, round(cam["span"] * (0.5 - first) / (0.5 - margin), 4)),
            )
            adjusted = True
        if adjusted:
            candidate = Recipe.model_validate(record)
            scene, source = draw(candidate, draft=True, coverage=pixels)
        # A floor shadow can extend beyond the projected solids. Allow it to clear the paper edge.
        for _ in range(2):
            if margin_of(scene) >= 0.012:
                break
            cam["span"] = min(10000, round(cam["span"] * 1.12, 4))
            scene, source = draw(
                Recipe.model_validate(record), draft=True, coverage=pixels
            )
        visibility = source["visibility"]
        missing = sorted(i["id"] for i in visibility["issues"])
        edge = margin_of(scene)
        score = (
            sum(min(1, math.sqrt(pixels[k] / 300)) for k in ids) / len(ids)
            + sum(min(1, math.sqrt(pixels[k] / 800)) for k in targets)
            - abs(edge - margin) * 5
            - (30 if edge < 0.012 else 0)
            - len(missing) * 10
            - len(targets.intersection(missing)) * 100
        )
        views.append(
            {
                "camera": cam,
                "score": round(score, 5),
                "missing": missing,
                "visibility": visibility,
                "margin": round(edge, 4),
            }
        )
        if previews is not None:
            from harness.exports import render_png, svg_text

            (previews / f"view-{index + 1}.png").write_bytes(
                render_png(svg_text(scene), 620)
            )
    best = max(range(len(views)), key=lambda i: views[i]["score"])
    winner = views[best]
    if "error" in winner or targets.intersection(winner["missing"]):
        detail = winner.get("error") or winner["visibility"]["message"]
        raise ValueError(f"No clear view of required parts. {detail}")
    record["camera"] = winner["camera"]
    return {"recipe": record, "views": views, "selected": best}


_WORKFLOWS = {
    "editions": (
        (
            r"\beditions?\b|(?:compar\w*|different|multiple|several|preview).{0,24}(?:finish|material)"
            r"|(?:finish|material)\w*.{0,15}compar|(?:比较|对比|不同|几种|多种|多个).{0,14}(?:材质|表面效果)"
            r"|材质.{0,10}(?:版本|比较|对比|方案)"
        ),
        "Open Editions with a spatial recipe or starter. CLI: editions SCENE --finishes gouache halo -o NEW_FOLDER.",
    ),
    "palette": (
        (
            r"batch (?:re)?colou?r|recolou?r (?:the )?(?:selection|selected|all|whole)|map colou?rs|colou?r map"
            r"|(?:use|change|switch|apply) (?:the |a )?palette|批量(?:改色|换色|配色)|(?:整图|全图|选区).{0,8}(?:改色|换色|配色)|颜色映射|色彩映射"
        ),
        "Open the figure first. In Studio choose Colour, set the scope, preview and check the legend before applying.",
    ),
    "orbit": (
        (
            r"\borbit\b|turntable|sweep.{0,12}(?:cut|section|light)|(?:animate|rotat\w*).{0,16}(?:camera|light|section|cut plane)"
            r"|(?:camera|light|section).{0,10}(?:sweep|animation|orbit)|绕一圈|环绕动画|环视动画|(?:相机|光照|切面|剖切|剖面).{0,8}(?:扫动|动画|环绕|旋转)"
        ),
        "Open Orbit with a spatial recipe or starter. CLI: orbit SCENE --turn 360 --frames 32 -o NEW_FOLDER.",
    ),
    "atlas": (
        (
            r"\batlas\b|(?:pdb|protein|structure|molecular).{0,12}(?:style comparison|angles)|compar\w*.{0,12}(?:protein|structure|pdb).{0,10}(?:views?|styles?|angles?)"
            r"|(?:结构|分子|蛋白质?).{0,8}(?:图谱|多角度|多视角)|(?:对比|比较).{0,10}结构风格|不同视角的结构"
        ),
        "Open Atlas with local mmCIF coordinates or a cached ID. CLI: atlas MODEL.cif --looks ribbon cutout --angles 0 95 -o NEW_FOLDER.",
    ),
}


def route(text, source=None, purpose=None):
    text = text.lower()
    suffix = Path(source or "").suffix.lower()

    def has(pattern):
        return re.search(pattern, text)

    accession = has(
        r"(?<![a-z0-9])(?:pdb_[a-z0-9]{8}|[0-9](?![0-9]{3})(?![0-9]{2}[dwph])[a-z0-9]{3})(?![a-z0-9])"
    )
    if purpose is None:
        purpose = (
            "cover"
            if has("封面|cover")
            else "paper"
            if has("投稿|论文图|期刊|journal|publication|print|for (?:a |the )?paper")
            else "talk"
        )
    example = next(
        (
            name
            for name, pattern in [
                ("vesicle", "囊泡|vesicle"),
                ("chloroplast", r"叶绿体|\bchloroplasts?\b"),
                ("mitochondrion", r"线粒体|\bmitochondri(?:on|a)\b"),
                ("planet", r"岩质行星|岩石行星|\brocky planet\b"),
                ("cable", r"电缆|\b(?:power |seven.conductor )?cable\b"),
                ("spiral", r"对数螺旋|\blogarithmic (?:chamber )?spiral\b"),
                ("weave", r"平纹织物|平纹编织|\bplain weave\b"),
                ("kidney", "肾脏?|kidney"),
                ("tissue", "上皮|组织块|epitheli|tissue block"),
                ("cell", "细胞|\\bcell\\b"),
            ]
            if has(pattern)
        ),
        None,
    )
    from sculpt.subjects import SUBJECTS

    drawn = next(
        (
            {"name": name, "title": title}
            for name, (title, _, words) in SUBJECTS.items()
            if has(words)
        ),
        None,
    )
    editable_copy = has(
        r"(?:能|可|方便|以后|单独|独立|后续|在\s*(?:ppt|powerpoint))[^。！？\n]{0,16}改色|(?:can |to |individually )recolou?r"
    )
    workflow = next((k for k, (regex, _) in _WORKFLOWS.items() if has(regex)), None)
    if suffix == ".pptx" or has(
        r"上一版|上一张|原稿|旧版|现有的?幻灯片|已有的?演示|[.]pptx\b|(?:existing|previous|last|original) (?:pptx?|powerpoint|version|slide|deck)"
    ):
        task = "edit"
    elif workflow:
        task = workflow
    elif has(
        "改成|改蓝|上一版|上一张|undo|redo|[调改]大|只改|不动|其他别动|make (?:the )?.* (?:blue|red|green)|change (?:the )?.* colou?r"
    ) or (has("改色|recolou?r") and not editable_copy):
        task = "edit"
    elif has("拉开|拆开|分解图|爆炸图|explod|disassembl"):
        task = "explode"
    elif suffix in (".cif", ".pdb", ".mmcif") or accession or has(r"\bpdb\b"):
        task = "structures"
    elif suffix in (".pdf", ".docx", ".md", ".txt") or has(
        "这篇|这篇文章|from (this |the )?paper|根据论文"
    ):
        task = "evidence"
    elif suffix in (".svg", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp") or has(
        "这张图|重建|rebuild|trace this|convert this"
    ):
        task = "reconstruct"
    elif has("剖面|剖切|切面|cutaway|cross.section|sectional|2[.]5d") or (
        (example or drawn)
        and not has(
            "机制|通路|途径|过程|流程|转运|pathway|transport|signall?ing|mechanism|process|uptake"
        )
    ):
        task = "spatial"
    else:
        task = "compose"
    return {
        "task": task,
        **(
            {"pdb": accession.group().upper()}
            if accession and task in {"structures", "explode", "atlas"}
            else {}
        ),
        **({"guidance": _WORKFLOWS[task][1]} if task in _WORKFLOWS else {}),
        "purpose": purpose,
        "example": example if task in {"spatial", "orbit", "editions"} else None,
        "illustration": drawn
        if task == "spatial"
        and not (
            example
            and has(r"2[.]5d|配方|空间场景|可调视角|recipe|spatial|adjustable camera")
        )
        else None,
        "check": PROFILES[purpose][2],
    }


def register(sub):
    p = sub.add_parser(
        "quick",
        help="Choose a task, draw a sectional starter or revise an existing recipe",
    )
    p.add_argument("brief", nargs="?", default="")
    p.add_argument("--source", type=Path, help="Source hint for routing")
    p.add_argument(
        "--from",
        dest="previous",
        type=Path,
        help="Previous spatial output folder or recipe",
    )
    p.add_argument("--purpose", choices=PROFILES)
    p.add_argument("--focus", action="append", default=[])
    p.add_argument("--color", action="append", default=[], metavar="ID=HEX")
    p.add_argument("--cut-offset", type=float, help="Offset for a single section plane")
    p.add_argument("--finish")
    p.add_argument("--compare", action="store_true")
    p.add_argument("--route", action="store_true")
    p.add_argument("-o", "--out", type=Path)
    p.set_defaults(handler=run)


def run(args):
    info = route(args.brief, args.source, args.purpose)
    if args.previous:
        info.update(task="spatial-edit", example=None, illustration=None)
    if args.route:
        print(json.dumps(info, ensure_ascii=False))
        return 0
    if info["task"] in _WORKFLOWS:
        raise ValueError(info["guidance"])
    if info["illustration"] and not info["example"]:
        raise ValueError(f"Use sculpt {info['illustration']['name']} -o FOLDER.")
    if not args.out or args.source or not (args.previous or info["example"]):
        raise ValueError(
            f"Suggested workflow: {info['task']}. Use --route for guidance. Drawing requires -o and a supported starter or --from spatial recipe."
        )
    from bootstrap import VERSION, inspect_sample
    from harness.delivery import new_output
    from harness.exports import write_set
    from harness.graph import save_scene
    from spatial.examples import EXAMPLES
    from spatial.model import Recipe
    from spatial.render import draw

    parent = None
    revision = 1
    if args.previous:
        parent = (
            args.previous / "scene.json" if args.previous.is_dir() else args.previous
        )
        if parent.stat().st_size > 1048576:
            raise ValueError("Use a spatial recipe up to 1 MiB.")
        recipe = Recipe.model_validate_json(parent.read_bytes())
        history = parent.with_name("project.json")
        if history.is_file():
            old = json.loads(history.read_bytes())
            if old.get("format") == "sci-vector.quick/1":
                revision = old["revision"] + 1
                if not args.purpose and not re.search(
                    "组会|封面|投稿|论文|talk|cover|paper|journal", args.brief.lower()
                ):
                    info["purpose"] = old["purpose"]
    else:
        recipe = EXAMPLES[info["example"]]()
    data = recipe.model_dump(mode="json")
    if args.cut_offset is not None:
        if len(data["cuts"]) != 1:
            raise ValueError("Specify a recipe with exactly one cut.")
        data["cuts"][0]["offset"] = args.cut_offset
    if args.finish:
        data["finish"] = args.finish
    objects = {o["id"]: o for o in data["items"]}
    changes = {}
    for change in args.color:
        key, _, color = change.partition("=")
        if key not in objects or not re.fullmatch(r"#?[\da-fA-F]{6}", color):
            raise ValueError(
                "Use an exact ID and six hex digits. Available IDs: "
                + ", ".join(objects)
            )
        objects[key]["color"] = changes[key] = color.lstrip("#").upper()
    recipe = Recipe.model_validate(data)
    purpose = info["purpose"]
    with new_output(args.out) as stage:
        decision = {}
        if not parent:
            decision = recommend(
                recipe,
                purpose,
                args.focus,
                use_finish=not args.finish,
                previews=stage if args.compare else None,
            )
            recipe = Recipe.model_validate(decision.pop("recipe"))
        scene, record = draw(recipe)
        visibility = record["visibility"]
        missing = [i["id"] for i in visibility["issues"]]
        layers = {i["item"] for i in record["items"] if i["layers"]}
        required = set(args.focus) | set(changes)
        unavailable = required.difference(layers) | required.intersection(missing)
        if unavailable:
            names = ", ".join(
                f"{objects[k]['label']} ({k})" if k in objects else k
                for k in sorted(unavailable)
            )
            raise ValueError(
                f"Requested parts hidden or too small: {names}. Check the camera and cut plane."
            )
        save_scene(scene, stage / "graph.json")
        write_set(scene, stage)
        (stage / "scene.json").write_text(recipe.model_dump_json(), encoding="utf8")

        def save(name, d):
            (stage / name).write_text(
                json.dumps(d, ensure_ascii=False, indent=2), encoding="utf8"
            )

        save("source.json", record)
        groups = inspect_sample(stage)
        report = {
            "format": "sci-vector.quick/1",
            "version": VERSION,
            "revision": revision,
            "parent": parent.resolve().as_uri() if parent else None,
            "title": recipe.title,
            "purpose": purpose,
            "check": PROFILES[purpose][2],
            "hidden_or_tiny": missing,
            "visibility": visibility,
            "groups": groups,
            "office": "not tested",
            "science": "schematic; author review required",
            "changed_colors": changes,
            "cut_offset": args.cut_offset,
            "decision": decision,
            "files": [
                "scene.json",
                "graph.json",
                "source.json",
                "figure.png",
                "figure.pptx",
                "figure.svg",
                "figure.pdf",
            ],
        }
        if purpose == "paper":
            from publication import Profile, preflight

            proof = preflight(scene, Profile(id="single"))
            save("print-check.json", proof)
            report["print"] = proof["status"]
            report["files"].append("print-check.json")
        if parent and parent.with_name("figure.png").is_file():
            from PIL import Image

            with (
                Image.open(parent.with_name("figure.png")) as before,
                Image.open(stage / "figure.png") as after,
            ):
                pair = Image.new("RGB", (1452, 560), "white")
                for x, image in ((0, before), (732, after)):
                    image.thumbnail((720, 560))
                    pair.paste(
                        image, (x + (720 - image.width) // 2, (560 - image.height) // 2)
                    )
                pair.save(stage / "comparison.png")
            report["files"].append("comparison.png")
        report["status"] = (
            "review"
            if missing or report.get("print", "pass") != "pass"
            else "structure checked"
        )
        save("project.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0
