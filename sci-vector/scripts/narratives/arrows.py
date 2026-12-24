"""Compare one arrow with the sentence it cites. Flags are questions, never proof."""

from __future__ import annotations

import itertools
import re

from .claims import Reading, locate, read, sentences, wording
from .language import (
    ASSOCIATION,
    CAUSE,
    CHINESE,
    CONTRAST,
    FORWARD,
    HEDGE,
    INHIBITION,
    NEGATED,
    REVERSE,
    SENTENCE,
    literal,
    sign,
)
from .names import Names, split_label

_SYMBOL = re.compile(r"→|->|←|<-|⟶|⇒|⊣|⊢|┤")
_MESSAGES = {
    "uncertainty_lost": (
        "The source is qualified. Retain its uncertainty.",
        "原文有推测或不确定措辞，请保留限定条件。",
    ),
    "uncertainty": (
        "Review the scope of this qualified claim.",
        "请核对推测或不确定措辞的适用范围。",
    ),
    "negation_mismatch": (
        "Check omitted or added negation.",
        "请检查是否漏写或增添了否定条件。",
    ),
    "polarity_mismatch": (
        "Activation/increase and inhibition/decrease may be reversed.",
        "激活或上调与抑制或下调可能写反。",
    ),
    "polarity_ambiguous": (
        "Both directions of effect occur. Check the endpoints.",
        "同处出现相反效应，请核对各自的作用对象。",
    ),
    "polarity_unverified": (
        "Check support for the stated sign of the effect.",
        "未找到支持所标作用正负方向的明确措辞。",
    ),
    "inhibition_omitted": (
        "An ordinary arrow may hide an inhibitory effect.",
        "原文有抑制或下调措辞，普通箭头可能掩盖负向作用。",
    ),
    "association_as_causation": (
        "A reported association does not establish a causal arrow.",
        "原文描述相关性，不能据此确定因果方向。",
    ),
    "causality_unverified": (
        "Check support for the proposed causal claim.",
        "请查证因果表述的直接依据。",
    ),
    "comparison_unverified": (
        "Check the comparison, reference group and endpoint.",
        "原文中未找到对应比较，请复核参照组和指标。",
    ),
    "endpoints_unverified": (
        "The cited clauses do not name both endpoints together.",
        "同一原文分句未同时找到两端名称，请核对别名、引用和方向。",
    ),
    "direction_unverified": (
        "Check the arrow direction. The wording is ambiguous.",
        "原文方向不明确或有冲突，请人工确认箭头。",
    ),
    "indirect_relation": (
        "An intermediate step may have been bypassed.",
        "原文中存在中间步骤，请核对是否可以直接连接两端。",
    ),
    "perturbation_dropped": (
        "The sentence reports the effect of removing or blocking a subject. The arrow names the subject itself.",
        "原文描述的是去除或阻断该对象后的效应，图中却直接写成该对象本身的作用。",
    ),
    "inferred_effect": (
        "This effect is inferred from an experiment that removed or blocked a subject.",
        "该作用是由去除或阻断实验反推得到的，请确认是否可以这样表述。",
    ),
    "quote_mismatch": (
        "The quotation is not in the cited passage.",
        "所引段落中未找到该引文。",
    ),
    "quote_clipped": (
        "The quotation leaves out a qualifier or negation from its own sentence.",
        "引文略去了同一句中的限定或否定词。",
    ),
}


def flag_as(flag, code: str, severity: str = "review") -> None:
    flag(code, *_MESSAGES[code], severity)


def split_clauses(passages):
    for p in passages:
        for sentence in SENTENCE.split(p["text"]):
            for clause in re.split(
                r"，|,(?!\d)|\b(?:whereas|but)\b|而(?=对照|处理|实验)",
                sentence,
                flags=re.IGNORECASE,
            ):
                if clause.strip():
                    yield clause.strip()


def _judge(edge, left: str, right: str, r: Reading) -> list[tuple[str, str]]:
    """Codes for one reading of one sentence."""
    found: list[tuple[str, str]] = []
    label = wording(edge.label)
    qualified = label.hedged or edge.kind == "optional"
    claims = label.kind in ("", "acts", "affects")
    if r.clipped:
        found.append(("quote_clipped", "review"))
    if not r.kind:
        return [*found, ("direction_unverified", "review")] + (
            [("uncertainty_lost", "high")]
            if r.hedge == "strong" and not qualified
            else []
        )
    if r.negated != label.negated:
        found.append(("negation_mismatch", "high"))
    if r.hedge and not (r.negated and label.negated):
        if qualified:
            found.append(("uncertainty", "info"))
        else:
            found.append(
                ("uncertainty_lost", "high" if r.hedge == "strong" else "review")
            )
    if r.negated or label.negated:
        return found
    if r.kind == "linked":
        return found + ([("association_as_causation", "high")] if claims else [])
    if r.kind == "compared" or label.kind == "compared":
        return found + (
            [("comparison_unverified", "review")] if r.kind != label.kind else []
        )
    if r.kind == "binds":
        return found + (
            [("causality_unverified", "review")] if label.kind == "acts" else []
        )
    if not claims:
        return found
    if r.forward == label.inverse:
        return [*found, ("direction_reversed", "high")]
    a, b = (split_label(x)[1] or 1 for x in (left, right))
    expected = r.sign * a * b
    changed = (r.left or 1) != a or (r.right or 1) != b
    if not label.sign:
        if expected < 0:
            found.append(
                ("inhibition_omitted", "review" if label.kind == "affects" else "high")
            )
    elif not expected:
        found.append(("polarity_unverified", "review"))
    elif expected != label.sign:
        dropped = r.left == -1 and a == 1 and expected == -label.sign
        found.append(
            ("perturbation_dropped" if dropped else "polarity_mismatch", "high")
        )
    elif changed and (r.left == -1) != (a == -1):
        found.append(("inferred_effect", "review"))
    return found


def relation(edge, left: str, right: str, passages, names: Names, flag) -> None:
    """Judge a relation by its quotation, inside the sentence it was taken from.

    Without a quotation, use the cited sentence that supports the arrow best.
    """
    rank = {"high": 100, "review": 1, "info": 0}
    verdicts = []
    quoted = False
    cited = passages
    if edge.quote:
        spots = [(p, span) for p in passages if (span := locate(edge.quote, p["text"]))]
        if spots:
            quoted, cited = True, [{**spots[0][0], "span": spots[0][1]}]
        else:
            flag_as(flag, "quote_mismatch", "high")
            return
    copy = left + right + (edge.quote if quoted else " ".join(p["text"] for p in cited))
    if CHINESE.search(copy) or _SYMBOL.search(copy):
        text = [{"text": edge.quote}] if quoted else cited
        return _by_clause(edge, left, right, text, flag)
    for p in cited:
        span = p.get("span")
        for a, b in sentences(p["text"], span):
            inner = (max(a, span[0]) - a, min(b, span[1]) - a) if span else None
            if found := read(p["text"][a:b], names, left, right, inner):
                codes = _judge(edge, left, right, found[0])
                # A sentence that merely mentions both names cannot overturn a statement.
                verdicts.append(
                    (
                        not found[0].kind,
                        sum(rank[s] for _, s in codes),
                        len(verdicts),
                        codes,
                    )
                )
    if not verdicts:
        return flag_as(flag, "endpoints_unverified")
    for code, severity in min(verdicts)[-1]:
        if code == "direction_reversed":
            flag(
                code,
                f"The cited order suggests {right} → {left}.",
                f"原文可能表示 {right} → {left}，请检查方向。",
                severity,
            )
        else:
            flag_as(flag, code, severity)


def _by_clause(edge, left, right, passages, flag):
    """Chinese text and arrow chains: use only clauses that mention both endpoints."""
    a, b = literal(left), literal(right)
    hits, directions = [], set()
    for clause in split_clauses(passages):
        terms = sorted(
            [(m.start(), m.end(), True) for m in a.finditer(clause)]
            + [(m.start(), m.end(), False) for m in b.finditer(clause)]
        )
        for first, last in itertools.pairwise(terms):
            if first[2] == last[2] or first[1] > last[0]:
                continue
            gap = clause[first[1] : last[0]]
            if len(re.findall(r"(?:→|->|←|<-|⟶|⇒|⊣|⊢|┤)", gap)) > 1:
                flag(
                    "indirect_relation",
                    "An intermediate step may have been bypassed.",
                    "原文中存在中间步骤，请核对是否可以直接连接两端。",
                    "high",
                )
                hits.append(gap)
                continue
            known = (
                sign(gap)
                or FORWARD.search(gap)
                or REVERSE.search(gap)
                or CAUSE.search(gap)
            )
            # Scope a chain such as A → B ⊣ C to the actual pair. Keep the
            # sentence around an unresolved relation or a Chinese passive.
            context = clause
            if known and not re.search(r"由|被|受", gap):
                prefix = clause[: first[0]]
                if FORWARD.search(prefix) or sign(prefix):
                    prefix = ""
                context = prefix + " " + gap
                # Preserve trailing qualifications, e.g. "A激活B尚待证实",
                # while excluding a different predicate ("and inhibits C").
                tail = clause[last[1] :]
                if not (
                    FORWARD.search(tail)
                    or sign(tail)
                    or CAUSE.search(tail)
                    or re.search(r"\b(?:and|or|but)\b|[但而并]", tail, re.IGNORECASE)
                ):
                    context += " " + tail
            hits.append(context)
            if not known or ASSOCIATION.search(gap) or CONTRAST.search(gap):
                continue
            # "B was inhibited by A" and "B 被 A 抑制" both read B first.
            directions.add(first[2] != bool(REVERSE.search(gap)))
    if not hits:
        flag(
            "endpoints_unverified",
            "The cited clauses do not name both endpoints together.",
            "同一原文分句未同时找到两端名称，请核对别名、引用和方向。",
        )
        return
    neutral = ASSOCIATION.search(edge.label) or CONTRAST.search(edge.label)
    if not neutral:
        if directions == {False}:
            flag(
                "direction_reversed",
                f"The cited order suggests {right} → {left}.",
                f"原文可能表示 {right} → {left}，请检查方向。",
                "high",
            )
        elif directions != {True}:
            flag(
                "direction_unverified",
                "Check the arrow direction. The wording is ambiguous.",
                "原文方向不明确或有冲突，请人工确认箭头。",
            )
    qualifiers(
        edge.label,
        " ".join(hits),
        flag,
        directed=not neutral,
        optional=edge.kind == "optional",
    )


def qualifiers(claim, text, flag, *, directed=False, optional=False):
    if HEDGE.search(text):
        if not (optional or HEDGE.search(claim)):
            flag(
                "uncertainty_lost",
                "The source is qualified. Retain its uncertainty.",
                "原文有推测或不确定措辞，请保留限定条件。",
                "high",
            )
        else:
            flag(
                "uncertainty",
                "Review the scope of this qualified claim.",
                "请核对推测或不确定措辞的适用范围。",
                "info",
            )
    if bool(NEGATED.search(text)) != bool(NEGATED.search(claim)):
        flag(
            "negation_mismatch",
            "Check omitted or added negation.",
            "请检查是否漏写或增添了否定条件。",
            "high",
        )
    actual, expected = sign(claim), sign(text)
    if actual and expected and actual != expected and "mixed" not in (actual, expected):
        flag(
            "polarity_mismatch",
            "Activation/increase and inhibition/decrease may be reversed.",
            "激活或上调与抑制或下调可能写反。",
            "high",
        )
    elif actual == "mixed" or expected == "mixed":
        flag(
            "polarity_ambiguous",
            "Both directions of effect occur. Check the endpoints.",
            "同处出现相反效应，请核对各自的作用对象。",
        )
    elif actual and not expected:
        flag(
            "polarity_unverified",
            "Check support for the stated sign of the effect.",
            "未找到支持所标作用正负方向的明确措辞。",
        )
    elif directed and INHIBITION.search(text) and not actual:
        flag(
            "inhibition_omitted",
            "An ordinary arrow may hide an inhibitory effect.",
            "原文有抑制或下调措辞，普通箭头可能掩盖负向作用。",
            "high",
        )
    causal = bool(CAUSE.search(claim) or actual) and not (
        ASSOCIATION.search(claim) or CONTRAST.search(claim) or NEGATED.search(claim)
    )
    if ASSOCIATION.search(text) and (
        causal or directed and not ASSOCIATION.search(claim)
    ):
        flag(
            "association_as_causation",
            "A reported association does not establish a causal arrow.",
            "原文描述相关性，不能据此确定因果方向。",
            "high",
        )
    elif causal and not (CAUSE.search(text) or expected):
        flag(
            "causality_unverified",
            "Check support for the proposed causal claim.",
            "请查证因果表述的直接依据。",
        )
    if CONTRAST.search(claim) and not CONTRAST.search(text):
        flag(
            "comparison_unverified",
            "Check the comparison, reference group and endpoint.",
            "原文中未找到对应比较，请复核参照组和指标。",
        )
