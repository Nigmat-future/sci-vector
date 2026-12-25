"""Build paired, offline spatial-view evaluations and score actual participant files.

Use a fresh output directory. The public HTML contains neither the key nor private
project files. The private inputs, checksums and key support independent audit.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import random
import secrets
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
LEGACY = ROOT / "out/Release-1.3.1"
BASE_SHA = "a329baea05dbb82e68cfd9c637b500254522fffc48407141d4d8770288f39a7e"
NOW = ROOT / "sci-vector/scripts"
PNG = b"\x89PNG\r\n\x1a\n"
# Each brief is a visual evaluation criterion. The rendering input is the same
# validated recipe on both sides. No language model or free-text parsing is tested.
PROMPTS = {
    "vesicle": [
        ("talk", "组会投影用的囊泡斜剖图。突出膜的厚度、内部颗粒和穿膜通道。"),
        (
            "paper",
            "Show the membrane rim and cargo of a vesicle in a wide journal panel.",
        ),
        ("cover", "封面方图。保持四个内腔颗粒与膜通道的层次，构图应留出呼吸空间。"),
        (
            "talk",
            "For a seminar, make the blue cargo easy to distinguish from the channel tips.",
        ),
        ("paper", "论文插图。图中为斜切的囊泡，表现膜边界及腔内颗粒的位置。"),
    ],
    "cell": [
        (
            "paper",
            "Show a cell section for a paper. Distinguish the nucleus, nucleolus and mitochondria.",
        ),
        ("talk", "宽屏报告。让远处的听众能分辨细胞核和周围的线粒体。"),
        (
            "cover",
            "Square cover artwork. Balance the sliced cell boundary with the internal organelles.",
        ),
        ("paper", "论文配图。让蓝色线粒体与紫色细胞核清楚分离，保留细胞周界。"),
        (
            "talk",
            "For a class, show the nuclear interior and nearby organelles in an oblique section.",
        ),
    ],
    "tissue": [
        ("cover", "上皮组织块封面示意。保留表层、下方基质及两条细小血管的空间层次。"),
        (
            "paper",
            "Wide paper panel. Show the epithelial row, matrix and small vessels as distinct layers.",
        ),
        ("talk", "方形讲义配图。突出上皮细胞排列与下方连续组织层的关系。"),
        (
            "cover",
            "For a cover, balance the block outline with the contrasting pair of vessels.",
        ),
        ("paper", "论文图。展示偏斜剖面下的上皮组织块，保持上、下层关系清楚。"),
    ],
    "kidney": [
        (
            "talk",
            "For a seminar, show a kidney section with the renal pelvis, ureter and major vessels.",
        ),
        ("cover", "宽幅封面。突出肾剖面的外轮廓和内侧红蓝血管，保留周围留白。"),
        (
            "paper",
            "Square paper panel. Distinguish the medullary regions, pelvis and ureter.",
        ),
        ("talk", "课堂投影。让听众识别肾门处的红蓝血管和向下延伸的输尿管。"),
        (
            "cover",
            "Oblique kidney section for a cover. Retain the full ureter and clear branching forms.",
        ),
    ],
}


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_legacy(legacy):
    archive = legacy / "sci-vector.zip"
    if sha(archive.read_bytes()) != BASE_SHA:
        raise ValueError("Expected the v1.3.1 Skill release archive.")
    scripts = legacy / "test-skill/sci-vector/scripts"
    with ZipFile(archive) as z:
        members = {
            p.removeprefix("sci-vector/scripts/"): z.read(p)
            for p in z.namelist()
            if p.startswith("sci-vector/scripts/") and p.endswith(".py")
        }
        paths = {
            p.relative_to(scripts).as_posix(): p.read_bytes()
            for p in scripts.rglob("*.py")
        }
        if not members or paths != members:
            raise ValueError("The extracted baseline differs from the release.")
    return scripts


def cases():
    from spatial.examples import EXAMPLES
    from spatial.model import Recipe

    for name, tasks in PROMPTS.items():
        for n, (purpose, prompt) in enumerate(tasks):
            rec = EXAMPLES[name]().model_dump(mode="json")
            if n == 1:
                rec.update(w=1440, h=810)
            elif n == 2:
                rec.update(w=1080, h=1080)
                rec["light"]["azimuth"] -= 23
                rec["camera"]["span"] *= 1.22
                rec["cuts"][0]["offset"] -= 0.13
            elif n == 3:
                for obj in rec["items"]:
                    if obj["id"].startswith(("mitochondrion-", "cargo-")):
                        obj["color"] = "2B69AD"
                    if obj["id"].startswith(("vessel-", "cargo-", "mitochondrion-")):
                        obj["scale"] *= 1.09
                rec["light"]["elevation"] = 45
                rec["camera"]["azimuth"] -= 18
            elif n == 4:
                rec.update(w=1360, h=960)
                rec["cuts"][0]["azimuth"] += 9
                rec["cuts"][0]["offset"] += 0.16
                rec["camera"]["azimuth"] += 14
                rec["camera"]["elevation"] -= 8
                rec["finish"] = "porcelain"
            yield {
                "case": f"{name}-{n}",
                "split": "fixed" if n < 2 else "holdout",
                "purpose": purpose,
                "prompt": prompt,
                "recipe": Recipe.model_validate(rec).model_dump(mode="json"),
            }


def render(scripts, folder, side):
    sys.path.insert(0, str(scripts))
    from harness.exports import render_png, svg_text
    from PIL import Image
    from spatial.model import Recipe
    from spatial.render import draw

    if side == "candidate":
        from quick import recommend
    inputs = json.loads((folder / "inputs.json").read_bytes())
    output = folder / side
    output.mkdir(exist_ok=True)
    report = {}
    for i, item in enumerate(inputs):
        case = item["case"]
        start = time.monotonic()
        recipe = Recipe.model_validate(item["recipe"])
        if side == "candidate":
            result = recommend(
                recipe, item["purpose"], use_finish=not case.endswith("-4")
            )
            recipe = Recipe.model_validate(result["recipe"])
            dump(output / (case + ".json"), result)
            # Test framing and purpose defaults, preserving explicit material on variant 4.
            original = item["recipe"]
            adjusted = recipe.model_dump(mode="json")
            for field in ("items", "cuts", "w", "h"):
                if original[field] != adjusted[field]:
                    raise ValueError(f"Non-camera mutation in {case}: {field}")
        scene, _ = draw(recipe)
        image = render_png(svg_text(scene), scene.w)
        with Image.open(io.BytesIO(image)) as im:
            if im.size != (scene.w, scene.h) or not any(
                hi > lo for lo, hi in im.getextrema()
            ):
                raise ValueError(f"Blank or wrong-size image for {case}")
            # Normalize headers and remove metadata. No rescaling or image enhancement.
            clean = Image.new("RGBA", im.size)
            clean.paste(im)
            clean.save(output / (case + ".png"))
        report[case] = {
            "sha256": sha((output / (case + ".png")).read_bytes()),
            "render_seconds": round(time.monotonic() - start, 3),
            "dimensions": [scene.w, scene.h],
        }
        print(side, i + 1, case, report[case]["render_seconds"], flush=True)
    dump(output / "render.json", report)


def launch(folder, scripts, side):
    subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).resolve()),
            "_render",
            str(folder),
            str(scripts),
            side,
        ],
        check=True,
    )


CRITERIA = ("faithfulness", "clarity", "adoption")
FLAGS = ("target", "direction", "claim", "other")
TRIAL = (
    "path",
    "participant",
    "machine",
    "download_s",
    "to_first_pptx_s",
    "started",
    "generated",
    "opened",
    "assisted",
    "typed_command_or_json",
    "repeated_question",
    "wrong_target",
    "overwritten_original",
    "unsupported_verification",
    "restored",
    "issues",
)


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def randomize(inputs, rng):
    pairs = []
    for split in ("fixed", "holdout"):
        subset = [q for q in inputs if q["split"] == split]
        rng.shuffle(subset)
        for i, item in enumerate(subset):
            pairs.append((item, "AB"[i % 2]))
    rng.shuffle(pairs)
    return pairs


def package(folder):
    private = folder / "private"
    inputs = json.loads((private / "inputs.json").read_bytes())
    checks = {
        s: json.loads((private / s / "render.json").read_bytes())
        for s in ("base", "candidate")
    }
    if len(inputs) != 20 or len({x["case"] for x in inputs}) != 20:
        raise ValueError("Expected twenty unique inputs.")
    seed = secrets.randbits(128)
    key = {
        "id": secrets.token_hex(8),
        "seed": seed,
        "baseline_sha256": BASE_SHA,
        "items": [],
    }
    public = {"id": key["id"], "items": []}
    archive = folder / "Blind-review.zip"
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as z:
        for i, (task, new_side) in enumerate(randomize(inputs, random.Random(seed)), 1):
            case = task["case"]
            label = f"{i:02d}"
            row = {k: task[k] for k in ("case", "split", "purpose", "prompt")}
            row.update(id=label, candidate=new_side)
            for side in "AB":
                source = "candidate" if side == new_side else "base"
                image = (private / source / (case + ".png")).read_bytes()
                if (
                    not image.startswith(PNG)
                    or sha(image) != checks[source][case]["sha256"]
                ):
                    raise ValueError("Render mismatch")
                row[side] = sha(image)
                # An equal timestamp prevents leaking generation order.
                z.writestr(ZipInfo(f"images/{label}-{side}.png"), image)
            key["items"].append(row)
            public["items"].append({"id": label, "prompt": task["prompt"]})
        page = (
            Path(__file__)
            .with_name("experience_ballot.html")
            .read_text(encoding="utf8")
        )
        page = page.replace(
            "__DATA__", json.dumps(public, ensure_ascii=False).replace("<", r"\u003c")
        )
        z.writestr(ZipInfo("index.html"), page.encode("utf8"))
    key.update(
        archive_sha256=sha(archive.read_bytes()),
        identical_pairs=sum(q["A"] == q["B"] for q in key["items"]),
    )
    dump(private / "key.json", key)
    write_csv(private / "key.csv", key["items"][0].keys(), key["items"])
    write_csv(
        folder / "trials.csv",
        TRIAL,
        [
            {
                "path": channel,
                "participant": channel[0].upper()
                + channel[-1].upper()
                + str(i).zfill(2),
            }
            for channel in ("skill", "studio")
            for i in range(1, 11)
        ],
    )
    (folder / "README.md").write_text(GUIDE, encoding="utf8")
    print(
        f"Created {archive} with {len(inputs)} pairs. Identical pairs: {key['identical_pairs']}. No human results."
    )


def safe_text(value):
    # Spreadsheet cells from review files are untrusted.
    value = value.strip().replace("\x00", "")
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def score(key, records):
    import re

    rows = []
    seen = set()
    if not records:
        raise ValueError("No participant files. Do not report a score.")
    for ballot in records:
        reviewer = ballot.get("reviewer", "")
        if (
            not isinstance(reviewer, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,16}", reviewer)
            or reviewer.lower() in seen
        ):
            raise ValueError("Invalid or repeated reviewer code.")
        seen.add(reviewer.lower())
        if ballot.get("study") != key["id"] or len(ballot.get("answers", [])) != len(
            key["items"]
        ):
            raise ValueError("Unrelated or partial ballot.")
        for q, a in zip(key["items"], ballot["answers"]):
            reason = a.get("reason", "")
            if (
                q["id"] != a.get("id")
                or not isinstance(reason, str)
                or not safe_text(reason)
                or len(reason) > 1000
            ):
                raise ValueError("Check item order and written reasons.")
            row = {
                "reviewer": safe_text(reviewer),
                "id": q["id"],
                "case": q["case"],
                "split": q["split"],
                "purpose": q["purpose"],
            }
            for item in CRITERIA:
                choice = a.get(item)
                if choice not in ("A", "B", "tie"):
                    raise ValueError("Incomplete judgment.")
                row[item] = (
                    "tie"
                    if choice == "tie"
                    else "win"
                    if choice == q["candidate"]
                    else "loss"
                )
            for s in "AB":
                severe = a.get(s)
                if (
                    not isinstance(severe, list)
                    or any(f not in FLAGS for f in severe)
                    or len(severe) != len(set(severe))
                ):
                    raise ValueError("Invalid serious issue.")
                row["candidate_flags" if s == q["candidate"] else "base_flags"] = (
                    " ".join(severe)
                )
            row.update(candidate=q["candidate"], reason=safe_text(reason))
            rows.append(row)

    def tally(part):
        result = {"judgments": len(part)}
        for metric in CRITERIA:
            counts = Counter(row[metric] for row in part)
            result[metric] = {k: counts[k] for k in ("win", "tie", "loss")}
            result[metric]["win_fraction"] = counts["win"] / len(part)
        for field in ("base_flags", "candidate_flags"):
            counts = Counter(flag for row in part for flag in row[field].split())
            result[field] = {k: counts[k] for k in FLAGS}
        return result

    report = {"reviewers": len(seen), "pairs": len(key["items"]), "all": tally(rows)}
    for split in ("fixed", "holdout"):
        report[split] = tally([row for row in rows if row["split"] == split])
    report["adoption_target_met"] = report["all"]["adoption"]["win_fraction"] >= 0.7
    return report, rows


def trials(rows):
    import math

    results = {}
    ids = set()
    for channel in ("skill", "studio"):
        sample = [r for r in rows if r["path"] == channel]
        if len(rows) != 20 or len(sample) != 10:
            raise ValueError("Use ten first-time participants per channel.")
        times = []
        downloads = []
        counts = Counter()
        for r in sample:
            ID = r["participant"].strip().lower()
            if not ID or ID in ids or not r["machine"].strip():
                raise ValueError(
                    "Use distinct anonymous participant codes and machine codes."
                )
            ids.add(ID)
            for field in TRIAL[5:-1]:
                if r[field] not in ("0", "1"):
                    raise ValueError(f"Complete the 0/1 fields, including {field}.")
                counts[field] += int(r[field])

            def seconds(field, row=r):
                s = float(row[field])
                if not math.isfinite(s) or s < 0:
                    raise ValueError("Invalid elapsed time.")
                return s

            if r["download_s"]:
                downloads.append(seconds("download_s"))
            if r["opened"] == "1":
                if (
                    not r["started"] == r["generated"] == "1"
                    or seconds("to_first_pptx_s") <= 0
                ):
                    raise ValueError(
                        "Opening requires all earlier stages and a positive elapsed time."
                    )
                if r["assisted"] == "0":
                    times.append(seconds("to_first_pptx_s"))
            elif r["to_first_pptx_s"]:
                raise ValueError("Failed attempts have no time to first PPTX.")
        median = statistics.median(times) if times else None
        results[channel] = {
            "n": 10,
            "independent": len(times),
            "success_target_met": len(times) >= 9,
            "median_s_independent": median,
            "time_target_met": median is not None and median <= 180,
            "median_download_s": statistics.median(downloads) if downloads else None,
            "downloads_recorded": len(downloads),
            "counts": dict(counts),
        }
    return results


GUIDE = """# Sci Vector · 现场评估说明

这里包含待开展的盲评与初次使用实验。空白表、自动测试及机器计时均不能代替真人结果。

## 研究者匿名配对评审

仅分发 **Blind-review.zip**。评审者先将整个 ZIP 解压到本地，再双击 index.html。请分别分配匿名代号，使用互相独立的浏览器配置。每名评审者独立完成全部 20 题。允许暂存、导入和清除进度，完整填写后交回 review-代号.json。不要提前分发 private、展示脚本或告知哪种画面来自哪个版本。

每一题由同一份空间配方生成两张全精度图。基线使用经过 SHA-256 校验的 v1.3.1 发布包，候选使用本次构图推荐。在未指定材质时启用用途默认值，最后一种变体保留显式瓷质材质。科学对象、切面和画布大小保持一致。四个场景为囊泡、细胞、上皮组织和肾，每个场景包含原版、宽幅两道固定题，以及方幅改切深、修改局部几何与光照、斜切并指定材质三道留出题。共 8 道固定题与 12 道留出题，同一场景的衍生题存在相关性。留出变体不得用于本轮调参。评审用的中英文题干说明预期用途，不衡量自然语言分流、文献证据、分子解析、可编辑性或安装过程。

每个分组内随机且平衡左右位置，题序打乱。记录科学表达、清晰度和直接采用意愿的胜平负。**主指标**为所有完整评审中“直接采用”新版胜的判断次数除以所有判断次数，平局留在分母，目标至少 70%。拆分固定题和留出题，逐条复核返工原因与严重错误。多位评审对于同题的判断均保留，不应把重复判断当作独立题目。仅凭静态图无法判断操作过程或是否实际运行 Office，需另外查验功能测试和日志。

请从仓库根目录执行下列命令，路径根据存放位置调整。仅在收齐评审后打开映射。计分拒绝不完整、错批次和重复代号。明细中的 A、B 位置对应评审者的文字说明。

```text
python tools/experience_benchmark.py score out/Experience/Study/private/key.json review-R01.json review-R02.json --out out/Experience/Study/results
```

## 首次使用测试

分别招募 10 名首次使用 Skill 的参与者和 10 名首次使用 Studio 的参与者，两个组不重复。征得同意后仅记匿名代号与测试机编号。使用同等配置，Office 已安装。Skill 组提供已登录但未安装 Sci Vector 的 Codex，Studio 组提供初始 Windows 用户配置。每轮恢复初始状态，不提供仓库、命令行说明、口头提示或前人的工程。下载单独计时。准备本地 ZIP 与对应公开入门说明，启动计时，交给参与者下列任务。

> 请用手上的 Sci Vector 软件包画出囊泡剖面示例，展示膜和内部颗粒，用于组会。请把可编辑成图在 PowerPoint 里打开。

首次在 PowerPoint 中看见该图时停止计时，核对存在可独立选取的对象组。10 分钟内未完成记失败。遇到卡点先记录，再提供帮助并标记 assisted。后续任务独立记录，不计入首次出图耗时。

> 请只把内部颗粒改蓝，调一下视角，撤销一次再重做。关闭应用再重新打开，确认能接着改图，而且旧版仍可恢复。准备一份发给同事的成图，检查是否包含不应外发的内容。

使用 trials.csv，path 和 participant 预填，machine 填匿名测试机编号。download_s 记录下载秒数，无此数据留空。to_first_pptx_s 记录第一阶段耗时，未打开留空。其余状态列全部填写 0 或 1，issues 用于记录卡点、返工原因和失败时的耗时。started、generated、opened 对应成功安装或启动、生成示例、在 PowerPoint 打开并核对对象组。assisted 表示首次任务得到提示或帮助。typed_command_or_json、repeated_question 记录手工操作和重复提问。wrong_target、overwritten_original、unsupported_verification 分别记录误改、覆盖和虚假验证声明。restored 表示能恢复旧版及继续编辑。

```text
python tools/experience_benchmark.py trials out/Experience/Study/trials.csv
```

按渠道分别报告独立成功人数及独立成功者的首图时间中位数，附失败人数和单独的下载时间。每组至少 9/10 人独立完成且中位数不超过 180 秒。任何严重错误需逐一排查。

## 复现本轮题组

```text
python tools/experience_benchmark.py build out/Experience/NewStudy
```

使用本地完整绘图环境，保留 out/Release-1.3.1 下的 sci-vector.zip 及其 test-skill 解压目录。两套渲染器各自在独立进程中处理同一组配方。新建题组会改变批次、位置与顺序，请勿与已有记录混用。private/key.json 保存随机种子、配对、图像校验和及匿名包校验和。private/inputs.json 和两个渲染目录仅供复核。
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    build = sub.add_parser("build")
    build.add_argument("folder", type=Path)
    build.add_argument("--legacy", type=Path, default=LEGACY)
    child = sub.add_parser("_render")
    child.add_argument("folder", type=Path)
    child.add_argument("scripts", type=Path)
    child.add_argument("side", choices=("base", "candidate"))
    grading = sub.add_parser("score")
    grading.add_argument("key", type=Path)
    grading.add_argument("records", nargs="+", type=Path)
    grading.add_argument("--out", type=Path, required=True)
    experiment = sub.add_parser("trials")
    experiment.add_argument("table", type=Path)
    args = parser.parse_args()
    if args.cmd == "_render":
        render(args.scripts, args.folder, args.side)
    elif args.cmd == "build":
        base = check_legacy(args.legacy)
        private = args.folder / "private"
        private.mkdir(parents=True)
        # Freeze today's geometry once, before either isolated renderer imports
        # its own examples. Both sides must see the same corrected cell recipe.
        sys.path.insert(0, str(NOW))
        dump(private / "inputs.json", list(cases()))
        launch(private, base, "base")
        launch(private, NOW, "candidate")
        package(args.folder)
    elif args.cmd == "trials":
        with args.table.open(encoding="utf-8-sig", newline="") as csvfile:
            print(json.dumps(trials(list(csv.DictReader(csvfile))), indent=2))
    else:
        report, rows = score(
            json.loads(args.key.read_bytes()),
            [json.loads(p.read_bytes()) for p in args.records],
        )
        args.out.mkdir(parents=True)
        dump(args.out / "summary.json", report)
        write_csv(args.out / "ratings.csv", rows[0].keys(), rows)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
