"""Score frozen public and synthetic inputs against one local scripts directory."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "reconstruction"
sys.path.insert(0, str(OLD / "external"))

import evaluate

DIAGRAMS = {
    "public": (OLD / "external", evaluate.CASES),
    "published_holdout": (OLD / "heldout", ("feedback", "pert", "pressure")),
    "labels": (HERE, tuple(f"nodes-{i}" for i in range(1, 5))),
    "dense": (HERE, ("dense-12", "dense-18", "dense-23")),
}


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def manifest():
    files = [HERE / "score.py", HERE / "texts.json", OLD / "external" / "evaluate.py"]
    for folder, cases in DIAGRAMS.values():
        for name in cases:
            files += [
                folder / f"{name}{ext}" for ext in (".json", ".png", "-targets.png")
            ]
    for case in load(HERE / "texts.json"):
        key = case["key"]
        if "text" not in case:
            files += [
                HERE.parent / "evidence" / "articles" / f"{key}.txt",
                HERE.parent / "narratives" / f"{key}.reply.json",
            ]
    result = {}
    for path in files:
        value = path.read_bytes()
        if path.suffix != ".png":
            value = value.replace(b"\r\n", b"\n")
        result[path.relative_to(HERE.parent).as_posix()] = sha256(value).hexdigest()
    return result


def image_case(name, mode, replies):
    from reconstruction import apply, reconstruct

    path, spec, truth = evaluate.load_case(name)
    counts = Counter(
        figures=1,
        targets=len(spec["targets"]),
        labels=len(spec["labels"]),
        arrows=sum("arrow" in t for t in spec["targets"]),
        accepted=0,
        points=0,
        named=0,
        exact=0,
        whole=0,
        ordered=0,
    )
    row = {"case": name, "counts": counts}
    try:
        result = reconstruct(path, ocr=not name.startswith("dense-"))
        if mode == "fixture_outlines":
            result = apply(result, {"parts": spec["outlines"]})
        elif mode == "file":
            result = apply(result, load(replies / f"{name}.json"))
        scored = evaluate.score(spec, truth, result)
        names = {obj["id"]: obj["name"] for obj in result.report["objects"]}
        for item in scored["clicks"]:
            item["observed"] = names.get(item["layer"], "")
            counts["points"] += int(item["hit"])
            counts["named"] += int(
                item["hit"] and item["observed"].casefold() == item["name"].casefold()
            )
            counts["whole"] += int(item["hit"] and "arrow" in item)
        counts.update(
            accepted=1,
            exact=scored["counts"]["exact"],
            ordered=scored["counts"]["routes"],
        )
        row.update(
            ocr=result.report["ocr"],
            clicks=scored["clicks"],
            labels=scored["labels"],
            warnings=result.report["warnings"],
            skipped=result.report.get("reading", {}).get("skipped", []),
        )
    except ValueError as exc:
        row["refusal"] = str(exc)
    return row


def aggregate(rows):
    totals = Counter()
    for row in rows:
        totals.update(row["counts"])
    return {"totals": totals, "cases": rows}


def normalize(text):
    return " ".join(text.casefold().split())


def grade(spec, source, case):
    """One exact signed predicate per distinct target. Missing context loses the match."""
    truth = case["truth"]
    counts = Counter(
        documents=1,
        references=len(truth),
        controls=int(not truth),
        proposed=0,
        direction=0,
        matched=0,
        missing_condition=0,
        unresolved=0,
        false_positive=0,
    )
    seen = set()
    details = []
    if spec:
        labels = {x.id: x.label for x in spec.components}
        for edge in spec.relations:
            actual = [labels[edge.source], edge.label, labels[edge.target]]
            start, verb, end = map(normalize, actual)
            quote = normalize(edge.quote)
            anchored = quote and quote in normalize(
                source["entries"].get(edge.ref, {}).get("text", "")
            )
            counts["proposed"] += 1
            outcome = "unresolved" if truth else "false_positive"
            for i, (a, action, b, condition) in enumerate(truth):
                if (start, end) == (normalize(b), normalize(a)):
                    outcome = "false_positive"
                if i in seen or (start, end) != (normalize(a), normalize(b)):
                    continue
                if not anchored or verb.partition(" (")[0] != normalize(action):
                    continue
                counts["direction"] += 1
                seen.add(i)
                context = normalize(condition)
                outcome = (
                    "matched"
                    if context in verb and context in quote
                    else "missing_condition"
                )
                break
            details.append({"arrow": actual, "quote": edge.quote, "outcome": outcome})
            counts[outcome] += 1
    counts["abstained"] = int(not counts["proposed"])
    return {"case": case["key"], "counts": counts, "details": details}


def paper_case(case, folder, mode, replies):
    from harness.sources import extract
    from narratives import Plan, apply_plan
    from narratives.paper import mechanism

    key = case["key"]
    if "text" in case:
        path = folder / f"{key}.txt"
        path.write_text(case["text"], encoding="utf8")
    else:
        path = HERE.parent / "evidence" / "articles" / f"{key}.txt"
    source = extract(path)
    if mode == "offline":
        spec = mechanism(source)
    else:
        reply = (
            replies / f"{key}.json"
            if mode == "file"
            else HERE.parent / "narratives" / f"{key}.reply.json"
        )
        raw = load(reply)
        spec = (
            apply_plan(source, Plan.model_validate(raw))[0] if raw is not None else None
        )
    return grade(spec, source, case)


def run(args):
    frozen = HERE / "frozen.json"
    if args.freeze:
        with frozen.open("x", encoding="utf8") as stream:
            json.dump(manifest(), stream, indent=2)
        return
    if load(frozen) != manifest():
        raise ValueError("Frozen inputs or scorer changed.")
    if (
        not args.scripts
        or not args.output
        or not (args.scripts / "version.json").is_file()
    ):
        raise ValueError("Supply --scripts and --output.")
    sys.path.insert(0, str(args.scripts.resolve()))
    result = dict(
        version=load(args.scripts / "version.json")["version"],
        frozen=sha256(frozen.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        diagrams={},
        manuscripts={},
        external_model="not run",
        human_reader="not run",
    )
    for group, (folder, names) in DIAGRAMS.items():
        evaluate.HERE = folder
        modes = ["offline"]
        if group == "labels":
            modes.append("fixture_outlines")
        if args.replies:
            modes.append("file")
        for mode in modes:
            rows = [image_case(name, mode, args.replies) for name in names]
            result["diagrams"][f"{group}_{mode}"] = aggregate(rows)
    cases = load(HERE / "texts.json")
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        for group in ("synthetic", "articles"):
            modes = (
                ["offline"] if group == "synthetic" else ["offline", "existing_replies"]
            )
            if args.replies:
                modes.append("file")
            for mode in modes:
                metrics = aggregate(
                    [
                        paper_case(case, Path(tmp), mode, args.replies)
                        for case in cases
                        if ("text" in case) == (group == "synthetic")
                    ]
                )
                total = metrics["totals"]
                total["coverage"] = total["matched"] / total["references"]
                total["precision"] = (
                    total["matched"] / total["proposed"]
                    if total["proposed"]
                    else "not estimable"
                )
                result["manuscripts"][f"{group}_{mode}"] = metrics
    for name in ("diagrams", "manuscripts"):
        for group, row in result[name].items():
            print(group, dict(row["totals"]), flush=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--scripts", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--replies",
        type=Path,
        help="Optional supplied JSON per case. No service calls.",
    )
    run(parser.parse_args())
