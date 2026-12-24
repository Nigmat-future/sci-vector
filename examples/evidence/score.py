"""Score the evidence check on pairs of correct and wrong arrows.

    python examples/evidence/score.py examples/evidence/tuning.json
    python examples/evidence/score.py PAIRS.json --scripts OTHER/sci-vector/scripts --json OUT.json

A pair counts as caught when its wrong version gets a high-risk flag, and as a
false alarm when its correct version does. Review questions are counted apart.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def codes(audit, spec_type, source, refs, quote, arrow):
    """Flags on one arrow and its two ends."""
    left, label, right, kind = (*arrow, "flow")[:4]
    spec = spec_type.model_validate(
        {
            "title": "Pair",
            "title_ref": refs,
            "reading_direction": "left-to-right",
            "aspect_ratio": 1.6,
            "components": [
                {"id": "node-a", "label": left, "ref": refs, "glyph": "cell"},
                {"id": "node-b", "label": right, "ref": refs, "glyph": "cell"},
            ],
            "relations": [
                {
                    "source": "node-a",
                    "target": "node-b",
                    "label": label,
                    "ref": refs,
                    "kind": kind,
                    "quote": quote,
                }
            ],
        }
    )
    issues = [i for i in audit(spec, source)["issues"] if i["id"] != "heading"]
    return tuple(
        sorted({i["code"] for i in issues if i["severity"] == s})
        for s in ("high", "review")
    )


def score(pairs: Path, articles: Path) -> dict:
    from harness.sources import extract, normalize
    from harness.spec import FigureSpec
    from narratives import audit

    sources, rows = {}, []
    for row in json.loads(pairs.read_text(encoding="utf8")):
        key = row["article"]
        if key not in sources:
            sources[key] = extract(articles / f"{key}.txt")
        source = sources[key]
        quote = normalize(row["quote"])
        found = [k for k, v in source["entries"].items() if quote in v["text"]]
        if not found:
            raise SystemExit(f"{row['id']}: the quotation is not in one passage.")
        if len(quote) > 600:
            raise SystemExit(f"{row['id']}: quotation exceeds the relation limit.")
        good, bad = (
            codes(audit, FigureSpec, source, found[0], quote, row[k])
            for k in ("correct", "wrong")
        )
        rows.append(
            {
                "id": row["id"],
                "article": key,
                "change": row["change"],
                "caught": bool(bad[0]),
                "false_alarm": bool(good[0]),
                "correct": {"high": good[0], "review": good[1]},
                "wrong": {"high": bad[0], "review": bad[1]},
            }
        )
    total = Counter(r["change"] for r in rows)
    caught = Counter(r["change"] for r in rows if r["caught"])
    return {
        "pairs": len(rows),
        "caught": sum(r["caught"] for r in rows),
        "missed": [r["id"] for r in rows if not r["caught"]],
        "false_alarms": [r["id"] for r in rows if r["false_alarm"]],
        "correct_with_a_review_question": sum(
            bool(r["correct"]["review"]) for r in rows
        ),
        "missed_but_questioned": [
            r["id"] for r in rows if not r["caught"] and r["wrong"]["review"]
        ],
        "by_change": {k: f"{caught[k]}/{n}" for k, n in sorted(total.items())},
        "rows": rows,
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf8")
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("pairs", type=Path)
    p.add_argument("--articles", type=Path, default=HERE / "articles")
    p.add_argument(
        "--scripts", type=Path, default=HERE.parents[1] / "sci-vector/scripts"
    )
    p.add_argument("--json", type=Path, help="Write every flag to this file")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    sys.path.insert(0, str(args.scripts.resolve()))
    result = score(args.pairs, args.articles)
    if args.json:
        args.json.write_text(
            json.dumps(result, ensure_ascii=False, indent=1) + "\n",
            encoding="utf8",
            newline="\n",
        )
    rows = result.pop("rows")
    if args.verbose:
        for r in rows:
            mark = ("caught" if r["caught"] else "MISSED") + (
                "  FALSE ALARM" if r["false_alarm"] else ""
            )
            print(
                f"{r['id']:10s} {r['change']:12s} {mark}\n    correct {r['correct']}\n    wrong   {r['wrong']}"
            )
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
