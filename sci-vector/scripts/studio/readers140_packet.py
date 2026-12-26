"""Data-only review handoff with quoted material omitted by default."""

from __future__ import annotations

import re

from semantics import lexicon

from .history import index
from .readers140_store import File

_ABBREVIATION = re.compile(r"\b[A-Z][A-Z0-9α-ω-]{1,15}\b")
_AUTHOR_ACTIONS = frozenset(
    {
        "Confirm",
        "Flag",
        "Defer",
        "reverse",
        "delete",
        "uncertain",
        "Layout",
        "Created",
        "Review picture",
        "Correct arrow",
        "Correct inhibition",
        "Correct line",
    }
)
_VERBS = {
    "activates": "激活",
    "inhibits": "抑制",
    "increased": "增加",
    "increases": "增加",
    "reduced": "降低",
    "reduces": "降低",
    "promotes": "促进",
    "is associated with": "与之相关",
}


def _terms(file: File) -> dict:
    nodes = {}
    for key, obj in file.sheet.objects.items():
        if key in file.sheet.invisible or obj.role != "node":
            continue
        if file.spec:
            source = file.review["objects"].get(key, {}).get("label")
        else:
            source = next(
                (o["name"] for o in file.review["objects"] if o["id"] == key), None
            )
        if not source:
            continue
        concept = lexicon.CONCEPTS.get(lexicon.concept(obj.label))
        canonical = lexicon.concept(source) or source.casefold()
        nodes[key] = {
            "id": key,
            "canonical": canonical,
            "label": obj.label,
            "source_name": source,
            "en": concept.label if concept else "",
            "zh": concept.zh if concept else "",
        }
    return nodes


def conflicts(file: File, other: File | None) -> list:
    if not other:
        return []
    variants = {}
    for term in _terms(other).values():
        variants.setdefault(term["canonical"], set()).add(term["label"])
    return [
        {
            "id": term["id"],
            "label": term["label"],
            "other": sorted(variants[term["canonical"]]),
        }
        for term in _terms(file).values()
        if any(
            term["label"] != label for label in variants.get(term["canonical"], set())
        )
    ]


def _expansion(word: str, confirmed: list[dict]) -> dict:
    """Only expand initials that the confirmed sentence spells out unambiguously."""
    matches = {}
    if word.isascii() and word.isalpha():
        for row in confirmed:
            for match in re.finditer(rf"\({re.escape(word)}\)", row["quote"]):
                before = row["quote"][: match.start()].rstrip()
                terms = before.split()[-len(word) :]
                if (
                    all(re.fullmatch(r"[A-Za-z-]+", token) for token in terms)
                    and "".join(t[0].upper() for t in terms) == word
                ):
                    matches[" ".join(terms)] = row["refs"]
    value = next(iter(matches)) if len(matches) == 1 else ""
    return {"term": word, "expansion": value, "refs": matches.get(value, [])}


def packet(
    file: File, rows: list[dict], other: File | None, include_quotes: bool
) -> dict:
    terms = _terms(file)
    confirmed = set()
    captions, pending, linked = [], [], []
    for row in rows:
        if row["status"] != "confirmed":
            item = {key: row[key] for key in ("id", "stable", "label", "status")}
            item["review_count"] = len(row["risks"]) + len(row["checks"])
            if include_quotes:
                item.update(risks=row["risks"], checks=row["checks"])
            pending.append(item)
            continue
        if file.spec is None:
            confirmed.add(row["id"])
            continue
        linked.append(row)
        frm, to = row["source"], row["target"]
        confirmed.update((frm, to))
        left, verb, right = row["left"], row["verb"], row["right"]
        context = row["context"]
        anchor = ", ".join(row["refs"])
        english = f"{left} {verb} {right}" + (f" ({context})" if context else "")
        chinese = " ".join(
            [
                terms.get(frm, {}).get("zh") or left,
                _VERBS.get(verb.casefold(), f"〔{verb}，译文待核〕"),
                terms.get(to, {}).get("zh") or right,
            ]
        ) + (f"（{context}）" if context else "")
        captions.append(
            {
                "stable": row["stable"],
                "objects": [frm, row["id"], to],
                "refs": row["refs"],
                "en": f"{english} [{anchor}].",
                "zh": f"{chinese} [{anchor}]。",
                "quote": row["quote"] if include_quotes else None,
                "conditions": row["conditions"] if include_quotes else None,
                "strength": row["strength"],
                "kind": row["kind"],
            }
        )
    glossary = [value for key, value in terms.items() if key in confirmed]
    abbreviations = sorted(
        {word for node in glossary for word in _ABBREVIATION.findall(node["label"])}
    )
    journal = index(file.folder)
    changes, number = [], file.revision
    while number:
        item = journal.items[number - 1]
        action = item.title.split(" · ")[0]
        if action not in _AUTHOR_ACTIONS:
            action = "reconstruction" if action.startswith("Rebuild / ") else "snapshot"
        changes.append(
            {
                "revision": number,
                "parent": item.parent,
                "objects": list(item.changed),
                "actions": [step.op for step in item.steps] or [action],
                "title": item.title if include_quotes else None,
            }
        )
        number = item.parent
    return {
        "format": "sci-vector.review-handoff/1",
        "revision": file.revision,
        "source_digest": file.digest,
        "stale": file.stale,
        "captions": captions,
        "terms": glossary,
        "changes": changes[::-1],
        "abbreviations": [_expansion(word, linked) for word in abbreviations],
        "decisions": [
            {
                "id": item["id"],
                "stable": item["stable"],
                "status": item["status"],
                "note": item["note"] if include_quotes else None,
            }
            for item in rows
        ],
        "conflicts": conflicts(file, other),
        "pending": pending,
        "removed": [item.stable for item in file.ledger.removed],
        "notice": "Caption drafts. Verify translations, expansions, conditions and evidence before use.",
    }
