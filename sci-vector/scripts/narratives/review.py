"""Evidence review for the figure plan. Rules locate risks, not scientific truth."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from harness.sources import normalize
from harness.spec import FigureSpec

from .arrows import qualifiers, relation, split_clauses, wording_doubts
from .claims import predicates
from .language import (
    ASSOCIATION,
    CAUSE,
    CHINESE,
    CONTRAST,
    CONTROL,
    HEDGE,
    NEGATED,
    SENTENCE,
    TREATMENT,
    condition,
    entries,
    fold,
    literal,
    sign,
)
from .names import Names, split_label
from .selection import complete_sentences, own_text

# Keep the value paired with its unit. Presence of both somewhere in a
# multi-paragraph citation is insufficient. SI prefixes are case sensitive.
_UNIT = (
    r"(?:[fpnumkMGµμ]?(?:mol|[gLlMmsh]|Hz|Pa|J|V|W|A|N|Da|U|Bq|Gy)|"
    r"min|hr|sec|days?|hours?|minutes?|seconds?|mmHg|bpm|rpm|IU|"
    r"°\s*[CF]|℃|K|[%‰％]|倍|毫克|微克|千克|纳克|克|微米|纳米|厘米|毫米|"
    r"米|小时|分钟|秒|天|周|个月|年|毫升|微升|升|例|人|次)"
)
_AMOUNT = re.compile(
    r"(?<![a-zA-Z_\d.])(?P<n>[+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
    r"(?:[eE][+−-]?\d+)?)\s*"
    rf"(?P<u>{_UNIT}(?:\s*/\s*{_UNIT})*(?:[²³])?)?(?![a-zA-Z_\d]|\.\d)"
)
_IDENTIFIER = re.compile(
    r"(?<![A-Za-z0-9_])(?:[A-Z][A-Za-z]{0,9}[-‐‑]?\d+[a-zA-Z0-9+_−-]*|"
    r"p\d+[a-zA-Z0-9]*|[a-z]?[A-Z]{2,}[a-z]?(?:[-‐‑][A-Za-z0-9α-ω]+)?)"
    r"(?![A-Za-z0-9_])"
)


def _amounts(text):
    for m in _AMOUNT.finditer(text):
        # R2, p53, IL-6 and RUN_42 contain no numerical observation.
        if re.fullmatch(r"[A-Za-z_][-‐‑]", text[max(0, m.start() - 2) : m.start()]):
            continue
        n = m["n"].replace("−", "-").replace(",", "")
        unit = re.sub(r"\s", "", m["u"] or "")
        yield n, unit.replace("µ", "μ").replace("％", "%").replace("℃", "°C")


def _numbers(claim, evidence, flag):
    found = set(_amounts(evidence))
    for number, unit in sorted(set(_amounts(claim)) - found):
        units = sorted(u for n, u in found if n == number)
        if not units:
            flag(
                "number_mismatch",
                f"Check the value {number}{unit} against the citation.",
                f"所引文字中找不到数值 {number}{unit}，请复核。",
                "high",
            )
        else:
            expected = ", ".join(u or "∅" for u in units)
            flag(
                "unit_mismatch",
                f"Check the unit for {number} ({unit or '∅'} vs {expected}).",
                f"请核对 {number} 的单位，图中为 {unit or '∅'}，原文为 {expected}。",
                "high" if unit or "%" in units else "review",
            )


def _observation_text(row, points):
    """Keep interval punctuation, but never borrow a neighboring row's value."""
    quote = normalize(row.quote)
    match = literal(row.label).search(quote)
    if not match:
        return quote
    # A quote may describe multiple estimates, e.g. "A 1 [0, 2] and B 3".
    # Ambiguous list forms ("A and B were ...") require individual review.
    start, end = 0, len(quote)
    for other in points:
        if other.label == row.label:
            continue
        for neighbor in literal(other.label).finditer(quote):
            if neighbor.end() <= match.start():
                start = match.start()
            elif neighbor.start() >= match.end():
                start = match.start()
                end = min(end, neighbor.start())
    # A row number in "Sample 3" is not a measured value of 3.
    return quote[start : match.start()] + " " + quote[match.end() : end]


def _scope(passages, label, group=""):
    """Narrow by literal subject and then cohort, without inventing synonyms."""
    clauses = []
    for p in passages:
        for sentence in SENTENCE.split(p["text"]):
            # A leading condition in "In controls, A ..." belongs to A.
            # Split a mixed sentence only where it contrasts two cohorts.
            if CONTROL.search(sentence) and TREATMENT.search(sentence):
                clauses.extend(
                    re.split(
                        r"\s+(?:vs\.?|versus|whereas|while|but|and)\s+|"
                        r"(?:，|,|而|与|和)\s*(?=(?:the\s+)?(?:对照|处理|治疗|实验|control|treated|treatment|experimental))",
                        sentence,
                        flags=re.IGNORECASE,
                    )
                )
            elif condition(sentence):
                clauses.append(sentence)
            else:
                clauses.extend(split_clauses([{"text": sentence}]))
    pattern = literal(label) if label else None
    matches = [c for c in clauses if pattern and pattern.search(c)]
    scope = matches or clauses
    expected = condition(group or label)
    if expected:
        selected = [c for c in scope if condition(c) == expected]
        scope = selected or scope
    return "; ".join(scope)


def _change_name(label: str) -> bool:
    """Distinguish 'reduced X' and 'increases in X' from 'X reduces Y'."""
    verbs = predicates(fold(label))
    if not verbs:
        return bool(split_label(label)[1])
    if len(verbs) != 1:
        return False
    verb = verbs[0]
    return bool(
        (not verb.start and (verb.participle or verb.word.lower().endswith("ing")))
        or re.match(
            r"(?:further )?(?:increases?|decreases?) (?:in|of) ", label, re.IGNORECASE
        )
    )


def _matches(quote: str, passages) -> list[dict]:
    """Offsets are local to the indexed passage, in Unicode code points."""
    return [
        {"ref": p["id"], "start": m.start(), "end": m.end()}
        for p in passages
        for m in re.finditer(re.escape(quote), p["text"])
    ]


def to_check(report: dict[str, Any]) -> list[dict[str, Any]]:
    """Each doubtful arrow in words, with what to look at."""
    objects = report["objects"]
    return [
        {
            "id": key,
            "arrow": " ".join(
                (
                    objects[o["source"]]["label"],
                    o["label"],
                    objects[o["target"]]["label"],
                )
            ),
            "questions": [i["message"] for i in o["issues"] if i["severity"] != "info"],
        }
        for key, o in objects.items()
        if o["role"] == "edge" and any(i["severity"] != "info" for i in o["issues"])
    ]


def audit(spec: FigureSpec, source: dict[str, Any] | None) -> dict[str, Any]:
    """Return JSON-safe passages and bilingual questions keyed by stable object ID."""
    table = entries(source) if source is not None else {}
    objects, issues = {}, []
    names = Names(own_text(table))
    groups = {g.id: g.label for g in spec.groups}
    labels = {**groups, **{c.id: c.label for c in spec.components}}

    def record(key, role, label, ref, **fields):
        refs = list(dict.fromkeys(x.strip() for x in ref.split("+"))) if ref else []
        passages = [
            {
                "id": k,
                "location": table[k]["location"],
                "text": table[k]["text"],
                "href": f"#source-{k}",
            }
            for k in refs
            if k in table
        ]
        item: dict[str, Any] = dict(
            id=key,
            role=role,
            label=label,
            refs=refs,
            passages=passages,
            issues=[],
            **fields,
        )
        objects[key] = item

        def flag(code, message, message_zh, severity="review"):
            issue = {
                "id": key,
                "code": code,
                "severity": severity,
                "message": message,
                "message_zh": message_zh,
            }
            item["issues"].append(issue)
            issues.append(issue)

        if not table:
            flag(
                "missing_source",
                "No source index. References have not been checked.",
                "缺少原文索引，无法复核引用。",
            )
        elif not refs:
            flag("missing_reference", "No passage was cited.", "没有标注原文出处。")
        elif missing := [x or "∅" for x in refs if x not in table]:
            value = ", ".join(missing)
            flag(
                "unknown_reference",
                f"Unresolved passage ID {value}.",
                f"找不到对应的原文编号 {value}。",
                "high",
            )
        if "idea" in refs and "idea" in table:
            flag(
                "brief_reference",
                "An author brief is not study evidence.",
                "引用了用户描述，需要另行核对研究证据。",
                "review" if len(table) > 1 else "info",
            )
        return item, flag

    def inspect_text(item, flag, text, *, anchor="", group="", exact=()):
        passages = item["passages"]
        if not passages:
            if list(_amounts(text)):
                flag(
                    "unverified_number",
                    "A numeric claim has no resolved citation.",
                    "图中数值没有可定位的原文。",
                    "high",
                )
            return
        if item["role"] == "node" and not group and not item["detail"]:
            # A complete excerpt is its own scope. Surrounding clauses can
            # have the opposite sign or belong to a different cohort.
            if exact == [anchor] and any(
                anchor in complete_sentences(p["text"]) for p in passages
            ):
                item["matches"] = _matches(anchor, passages)
                return
            if anchor in {
                f"See passage {item['refs'][0]}",
                f"原文详见 {item['refs'][0]}",
            }:
                flag(
                    "passage_only",
                    "The sentence is too long to display in full. Read the cited passage.",
                    "该句不宜截取展示，请查阅所引段落。",
                )
                return
        scope = _scope(passages, anchor, group)
        _numbers(text, scope, flag)
        full = [normalize(p["text"]) for p in passages]
        for quote in exact:
            if not any(normalize(quote) in s for s in full):
                flag(
                    "quote_mismatch",
                    f"Cannot locate the exact phrase “{quote}”.",
                    f"所引段落中未找到原句“{quote}”。",
                    "high",
                )
        named = anchor and any(names.find(anchor, fold(s)) for s in full)
        if anchor and not named and not any(literal(anchor).search(s) for s in full):
            flag(
                "label_unverified",
                f"Check the name, translation or alias of “{anchor}”.",
                f"请核对“{anchor}”的名称、译名或别名。",
            )
        if item["role"] == "node":
            for token in sorted(set(_IDENTIFIER.findall(text))):
                if not any(
                    literal(token).search(s) or names.find(token, fold(s)) for s in full
                ):
                    flag(
                        "identifier_mismatch",
                        f"Check the exact identifier {token}.",
                        f"请复核分子名称或标识符 {token}。",
                        "high",
                    )
        cohort = condition(group or text)
        if cohort and condition(scope) and condition(scope) != cohort:
            flag(
                "group_mismatch",
                "The cited condition may belong to the other group.",
                "所引条件与图中分组不符，请核对处理组和对照组。",
                "high",
            )
        elif condition(group) and not condition(scope):
            flag(
                "group_unverified",
                "Check which group the cited subject belongs to.",
                "所引文字中未能明确定位该对象所属的组别，请人工核对。",
            )
        if (
            group
            and condition(text)
            and condition(group)
            and condition(text) != condition(group)
        ):
            flag(
                "group_label_mismatch",
                "The node and its group specify different conditions.",
                "对象与所属分组的条件标注不一致。",
                "high",
            )
        # Restrict statement rules to claims. A noun label need not repeat
        # every caveat in its source paragraph. "CAPG suppression" is a noun.
        if (
            named
            and not item.get("detail")
            and not CHINESE.search(text)
            and _change_name(anchor)
        ):
            return
        if any(
            test.search(text) for test in (ASSOCIATION, CAUSE, CONTRAST, HEDGE, NEGATED)
        ) or sign(text):
            qualifiers(text, scope, flag)

    if spec.print_title:
        item, flag = record(
            "heading",
            "title",
            spec.title,
            spec.title_ref,
            subtitle=spec.subtitle,
            kicker=spec.kicker,
        )
        inspect_text(item, flag, f"{spec.title} {spec.subtitle} {spec.kicker}")
    if spec.footer:
        item, flag = record("caption", "legend", spec.footer, spec.title_ref)
        inspect_text(item, flag, spec.footer)
    for g in spec.groups:
        members = [c.id for c in spec.components if c.group == g.id]
        item, flag = record(g.id, "group", g.label, g.ref, members=members)
        if not members:
            flag(
                "empty_group",
                "The plan assigns no members to this group.",
                "图形计划没有为该组指定成员。",
            )
        inspect_text(item, flag, g.label, anchor=g.label)
    for c in spec.components:
        item, flag = record(
            c.id,
            "node",
            c.label,
            c.ref,
            owner=c.group or "",
            detail=c.detail,
            points=[],
        )
        inspect_text(
            item,
            flag,
            f"{c.label} {c.detail}",
            anchor=c.label,
            group=groups.get(c.group or "", ""),
            exact=c.verbatim,
        )
        if c.plot:
            for i, row in enumerate(c.plot.points, 1):
                key = f"point-{c.id}-{i}"
                item["points"].append(key)
                point, warn = record(
                    key,
                    "point",
                    row.label,
                    row.ref,
                    owner=c.id,
                    quote=row.quote,
                    value=row.value,
                    low=row.low,
                    high=row.high,
                )
                values = " ".join(
                    x for x in (row.value, row.low, row.high) if x is not None
                )
                inspect_text(point, warn, "", anchor=row.label, exact=[row.quote])
                quoted = _observation_text(row, c.plot.points)
                _numbers(values, quoted, warn)
                if not literal(row.label).search(row.quote):
                    warn(
                        "point_label_mismatch",
                        "Match the plotted group to the exact quote.",
                        "请确认数据点的分组和原句一致。",
                        "high",
                    )
                if not {n for n, _ in _amounts(values)} <= {
                    n for n, _ in _amounts(quoted)
                }:
                    warn(
                        "point_value_mismatch",
                        "The exact quote must contain every plotted value.",
                        "数据点及区间端点必须同时见于对应原句。",
                        "high",
                    )
                if not point["passages"] or point["refs"] == ["idea"]:
                    warn(
                        "point_unverified",
                        "Check measurements against the original study data.",
                        "请用原始研究材料核对实测值。",
                        "review" if point["passages"] else "high",
                    )
    for n, edge in enumerate(spec.relations, 1):
        from .trace import inspect_claim

        item, flag = record(
            f"edge-{n}",
            "edge",
            edge.label,
            edge.ref,
            source=edge.source,
            target=edge.target,
            kind=edge.kind,
            quote=edge.quote,
        )
        passages = item["passages"]
        item["evidence"] = inspect_claim(
            edge.quote, labels[edge.source], edge.label, labels[edge.target]
        )
        if passages:
            if edge.quote:
                item["matches"] = _matches(edge.quote, passages)
            _numbers(
                edge.label, edge.quote or "; ".join(p["text"] for p in passages), flag
            )
            ends = labels[edge.source], labels[edge.target]
            longer = [
                name
                for name in labels.values()
                if any(end != name and end.lower() in name.lower() for end in ends)
            ]
            relation(edge, *ends, passages, names, flag, longer)
            if edge.quote and all(i["severity"] == "info" for i in item["issues"]):
                wording_doubts(edge, *ends, names, flag)
    counts = Counter(i["severity"] for i in issues)
    return {
        "format": "sci-vector.audit/1",
        "review_required": True,
        "source": {k: (source or {}).get(k) for k in ("file", "kind", "source_sha256")},
        "objects": objects,
        "issues": issues,
        "summary": {k: counts[k] for k in ("high", "review", "info")},
        "notice": "Rule-based review only. Verify every claim and visual encoding in context.",
        "notice_zh": "规则仅用于定位疑点。请结合原文复查每项表述及图形含义。",
    }
