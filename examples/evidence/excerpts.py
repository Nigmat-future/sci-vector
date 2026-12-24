"""Cut the short excerpt each pair needs from a full article, and check every quotation.

Usage: python -I excerpts.py PAIRS.json FULLTEXT_DIR OUT_DIR

The checker is not imported here, so a pair cannot be fitted to it. An excerpt
holds the title, the abstract, every paragraph with a quotation, and the first
paragraph that defines an abbreviation used in a label.
"""

import json
import re
import sys
from pathlib import Path


def main(pairs: Path, texts: Path, out: Path) -> None:
    rows = json.loads(pairs.read_text(encoding="utf8"))
    out.mkdir(parents=True, exist_ok=True)
    for article in dict.fromkeys(r["article"] for r in rows):
        full = (texts / f"{article}.txt").read_text(encoding="utf8")
        paragraphs = [re.sub(r"\s+", " ", p).strip() for p in full.split("\n\n")]
        paragraphs = [p for p in paragraphs if p]
        start = 1 + next((i for i, p in enumerate(paragraphs) if p == "Abstract"), 0)
        while paragraphs[start] in ("Abstract", "Background", "Introduction"):
            start += 1
        keep = {0, start}
        if "Abstract" in paragraphs:
            end = next(
                (
                    i
                    for i in range(start, len(paragraphs))
                    if paragraphs[i].startswith(
                        ("Keywords:", "Introduction", "1. Introduction")
                    )
                ),
                start + 1,
            )
            keep.update(range(start, min(end, start + 10)))
        for row in (r for r in rows if r["article"] == article):
            hits = [i for i, p in enumerate(paragraphs) if row["quote"] in p]
            if not hits:
                raise SystemExit(f"{row['id']}: the quotation is not in {article}.")
            keep.add(hits[0])
            for name in re.findall(
                r"\b\w*[A-Z]\w*[A-Z0-9]\w*\b", " ".join(row["correct"][:3])
            ):
                keep.update(
                    [i for i, p in enumerate(paragraphs) if f"({name}" in p][:1]
                )
        text = "\n\n".join(paragraphs[i] for i in sorted(keep))
        (out / f"{article}.txt").write_text(text + "\n", encoding="utf8", newline="\n")
        print(article, len(keep), "paragraphs", len(text), "characters")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]))
