"""Post-development external passages, scored offline or from supplied replies."""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from score import HERE, aggregate, grade, load, manifest


def run(args):
    paths = ("independent.json", "unfamiliar.py", "score.py")
    hashes = {
        name: sha256((HERE / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for name in paths
    }
    frozen = HERE / "independent-frozen.json"
    if args.freeze:
        with frozen.open("x", encoding="utf8") as stream:
            json.dump(hashes, stream, indent=2)
        return
    if hashes != load(frozen) or manifest() != load(HERE / "frozen.json"):
        raise ValueError("Inputs or grading rules changed.")
    sys.path.insert(0, str(args.scripts.resolve()))
    from harness.sources import extract
    from narratives import apply_plan, plan_task
    from narratives.paper import mechanism
    from studio.advice import Suggestion, question

    rows = []
    mode = "offline"
    if args.questions:
        args.questions.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        for case in load(HERE / "independent.json"):
            name = case["key"]
            path = Path(tmp) / f"{name}.txt"
            path.write_text(case["excerpt"], encoding="utf8")
            source = extract(path)
            if args.questions:
                (args.questions / f"{name}.zip").write_bytes(
                    question(plan_task(source))
                )
            if args.author or args.model:
                mode = "author files" if args.author else "model files"
                reply = (args.author or args.model) / f"{name}.json"
                raw = reply.read_text(encoding="utf8")
                # An explicit JSON null records abstention. An absent file is an error.
                plan = (
                    Suggestion(file=raw).resolve(plan_task(source))
                    if json.loads(raw) is not None
                    else None
                )
                spec = apply_plan(source, plan)[0] if plan else None
            else:
                spec = mechanism(source)
            row = grade(spec, source, case)
            for detail in row["details"]:
                detail.pop("quote")
            rows.append(row)
    data = aggregate(rows)
    counts = data["totals"]
    counts["coverage"] = counts["matched"] / counts["references"]
    counts["precision"] = (
        counts["matched"] / counts["proposed"]
        if counts["proposed"]
        else "not estimable"
    )
    data.update(
        mode=mode, version=load(args.scripts / "version.json")["version"], hashes=hashes
    )
    args.output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    print(mode, counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze", action="store_true")
    cli.add_argument("--scripts", type=Path)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--questions", type=Path)
    files = cli.add_mutually_exclusive_group()
    files.add_argument("--author", type=Path)
    files.add_argument("--model", type=Path)
    run(cli.parse_args())
