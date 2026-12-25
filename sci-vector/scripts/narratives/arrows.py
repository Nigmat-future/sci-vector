"""Compare one arrow with the sentence it cites. Flags are questions, never proof."""

from __future__ import annotations

import itertools
import re

from .claims import Reading, locate, predicates, read, sentences, wording
from .language import (
    ASSOCIATION,
    CAUSE,
    CHINESE,
    CONTRAST,
    DOWN,
    FORWARD,
    HEDGE,
    INHIBITION,
    MEASURED_CONTEXT,
    NEGATED,
    REVERSE,
    SENTENCE,
    UP,
    ZH_CONTEXT,
    fold,
    literal,
    sign,
)
from .names import Names, neutral, split_label
from .selection import sentence_spans

_PLAIN_WORDS = frozenset(
    [
        "to",
        "by",
        "is",
        "was",
        "were",
        "are",
        "be",
        "does",
        "did",
        "do",
        "may",
        "can",
        "might",
        "could",
        "possibly",
        "not",
        "no",
        "with",
        "on",
    ]
)
_SYMBOL = re.compile(r"→|->|←|<-|⟶|⇒|⊣|⊢|┤")
# "A activates B; this remains uncertain."
_AFTERTHOUGHT = re.compile(
    r"[;,]\s*(?:but |though |although )?(?:this|it|that|which)\b[^;,]*"
    r"\b(?:uncertain|unclear|unknown|unproven|speculative|to be (?:confirmed|determined|established))\b",
    re.IGNORECASE,
)
# These short reporting phrases can sit across a comma from the claim.
# A different predicate in the neighbouring clause is not part of it.
_ZH_HEAD = re.compile(
    r"(?:推测|推断|提示|假设|预测|尚不清楚|是否|未(?:发现|观察到|证实|显示)|"
    r"(?:尚?无|缺乏)(?:充分|明确|直接)?证据(?:表明|显示|证明|支持)?)\s*[，,：:]?\s*$"
)
_ZH_TAIL = re.compile(
    r"^\s*[，,；;]?\s*(?:但(?:是)?|然而|不过)?(?:这[一项]?|该|此)?"
    r"(?:结论|推测|说法|观点|结果|关系|发现|机制|假说)?(?:仍然?|还)?"
    r"(?:尚待|有待|尚未证实|尚不清楚|不确定|[？?])"
)
# "A is disrupted B" says that A was disrupted, when the sentence says that B was.
_NO_AGENT = re.compile(
    r"(?<![^\W_])(?:is|are|was|were|be|been|being|gets?|got)\s+"
    r"(?:(?:then|also|thus|further|[^\W_]+ly)\s+)*"
    r"(?:[\w-]+(?:ed|en|own|awn|ght)|bound|cut|lost|split|made|held|built|found)"
    r"(?:\s+[^\W_]+ly)?\W*$|^\s*被",
    re.IGNORECASE,
)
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
    "relation_unverified": (
        "Check the verb against the specific relation stated between these subjects.",
        "请确认原句中这两个对象之间的具体关系与图中动词一致。",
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
    if r.negated != label.negated:
        found.append(("negation_mismatch", "high"))
    if not r.kind:
        return [*found, ("direction_unverified", "review")] + (
            [("uncertainty_lost", "high")]
            if r.hedge == "strong" and not qualified
            else []
        )
    if r.hedge and not (r.negated and label.negated):
        if qualified:
            found.append(("uncertainty", "info"))
        else:
            found.append(
                ("uncertainty_lost", "high" if r.hedge == "strong" else "review")
            )
    if r.negated or label.negated:
        # A negated predicate reports no effect of that sign. Do not infer
        # the opposite effect by multiplying the signs of the perturbations.
        if (
            r.negated
            and label.negated
            and r.kind in ("acts", "affects")
            and r.forward == label.inverse
        ):
            found.append(("direction_reversed", "high"))
        if r.negated and label.negated and not r.right and r.verb_sign * label.sign < 0:
            found.append(("polarity_mismatch", "high"))
        return found
    if r.kind == "linked":
        if claims:
            return [*found, ("association_as_causation", "high")]
        return found + (
            [("relation_unverified", "review")] if label.kind != "linked" else []
        )
    if r.kind == "compared" or label.kind == "compared":
        return found + (
            [("comparison_unverified", "review")] if r.kind != label.kind else []
        )
    if r.kind == "binds":
        return found + ([("causality_unverified", "review")] if claims else [])
    if not claims:
        return [*found, ("relation_unverified", "review")]
    if r.forward == label.inverse:
        return [*found, ("direction_reversed", "high")]
    a, b = (split_label(x)[1] or 1 for x in (left, right))
    if r.restored and re.match(
        r"rescu|restor|recover|normali", edge.label, re.IGNORECASE
    ):
        b = 1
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


def _shared_object(
    sentence: str, reading: Reading, left: str, right: str, names: Names
) -> bool:
    """In 'X raises A and lowers B', A is an object, not the agent of 'lowers'."""
    start, end = reading.span
    before = sentence[:start]
    if not predicates(before) or not reading.forward:
        return False
    region = sentence[start:end]
    first = names.find(left, region)
    last = names.find(right, region)
    if not first or not last or first[0].end > last[-1].start:
        return False
    gap = region[first[0].end : last[-1].start]
    if not re.match(r"^\s*,?\s*(?:and|but|whereas|while|or)\b", gap, re.IGNORECASE):
        return False
    # Do not cross a full clause boundary before the first name.
    previous = predicates(before)[-1]
    return (
        previous.kind in {"acts", "affects", "binds", "linked"}
        and not re.search(
            r"[,;:]|\b(?:and|but|while|whereas|which)\b",
            before[previous.end :],
            re.IGNORECASE,
        )
        and bool(predicates(gap))
    )


def _statements(found: list[Reading], label: str) -> list[Reading]:
    """The closest reading, and any other statement about the same two names.

    "A stabilizes B, thus loss of A lowers B" says the same thing twice, and
    "A binds B to disrupt B" supports "binds" as well as "disrupts".
    """
    first = found[:1]
    kind = wording(label).kind
    return first + [
        r
        for r in found[1:]
        if (r.kind == kind and kind in ("binds", "linked"))
        or (
            r.kind in ("acts", "affects")
            and r.kind == first[0].kind
            and (r.span[1] <= first[0].span[0] or first[0].span[1] <= r.span[0])
        )
    ]


def _nearby_conditions(prefix, gap, tail):
    """Only conditions adjacent to the pair belong in this check."""
    for pattern in (MEASURED_CONTEXT, ZH_CONTEXT):
        for match in pattern.finditer(prefix):
            if re.fullmatch(
                r"\s*[,，]?\s*(?:the\s+)?", prefix[match.end() :], re.IGNORECASE
            ):
                yield match[0]
    if match := ZH_CONTEXT.match(gap.lstrip()):
        yield match[0]
    if match := MEASURED_CONTEXT.match(tail.lstrip()):
        yield match[0]


def _sentence_frame(passage, left: str, right: str, label: str, flag) -> str:
    """Restore qualifiers, never endpoints, outside a literal quotation."""
    text = passage["text"]
    if not CHINESE.search(text) and not MEASURED_CONTEXT.search(text):
        return ""
    a, b = passage.get("span", (0, len(text)))
    for start, end in sentence_spans(text):
        if start >= b or end <= a:
            continue
        lo, hi = max(start, a), min(end, b)
        one = literal(left).search(text, lo, hi)
        two = literal(right).search(text, lo, hi)
        if not one or not two:
            continue
        if two.start() < one.start():
            one, two = two, one
        if one.end() > two.start():
            continue
        prefix = text[start : one.start()]
        gap = text[one.end() : two.start()]
        tail = text[two.end() : end]
        for condition in _nearby_conditions(prefix, gap, tail):
            # In "我们推测，在低光条件下，甲激活乙", the introductory
            # qualifier governs the claim across its intervening condition.
            if prefix.rstrip(" ，,").endswith(condition):
                prefix = prefix.rstrip(" ，,").removesuffix(condition)
            if condition.casefold() in f"{left} {label} {right}".casefold():
                continue
            flag(
                "condition_omitted",
                f"Check whether the figure preserves the condition “{condition}”.",
                f"请核对图中是否保留了条件“{condition}”。",
            )
        if not CHINESE.search(text[start:end]):
            return ""
        frame = []
        if head := _ZH_HEAD.search(prefix):
            frame.append(head[0])
        if suffix := _ZH_TAIL.match(tail):
            frame.append(suffix[0])
        if any(part not in text[lo:hi] for part in frame):
            flag_as(flag, "quote_clipped")
        return " ".join(frame)
    return ""


def relation(
    edge, left: str, right: str, passages, names: Names, flag, others=()
) -> None:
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
    frame = ""
    if quoted or len(cited) == 1:
        frame = _sentence_frame(cited[0], left, right, edge.label, flag)
    if frame or CHINESE.search(copy) or _SYMBOL.search(copy):
        text = [{"text": edge.quote}] if quoted else cited
        return _by_clause(edge, left, right, text, flag, frame)
    for p in cited:
        span = p.get("span")
        for a, b in sentences(p["text"], span):
            inner = (max(a, span[0]) - a, min(b, span[1]) - a) if span else None
            sentence = p["text"][a:b]
            readings = read(sentence, names, left, right, inner, others)
            for reading in _statements(readings, edge.label):
                codes = _judge(edge, left, right, reading)
                if quoted and _shared_object(sentence, reading, left, right, names):
                    codes.append(("endpoints_unverified", "review"))
                # A sentence that merely mentions both names cannot overturn a statement.
                verdicts.append(
                    (
                        not reading.kind,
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


def _supported_verb(edge) -> bool:
    """Question an invented operation or modifier even if its sign would fit."""
    label, quote = fold(edge.label), fold(edge.quote)
    if (
        (match := re.fullmatch(r"(.+?)（([^（）]+)）", label))
        and ZH_CONTEXT.fullmatch(match[2])
        and match[2] in quote
    ):
        label = match[1]
    if label.lower() in quote.lower():
        return True
    if CHINESE.search(label):
        return False
    claim = wording(label)
    verbs = predicates(label)
    if (
        not claim.kind
        or not verbs
        or len([v for v in verbs if v.kind in ("acts", "affects", "needs")]) > 1
    ):
        return False
    # An extra prepositional phrase can smuggle a third, uncited subject
    # into an otherwise supported arrow, e.g. "activates via X".
    extra = label
    for v in reversed(verbs):
        extra = extra[: v.start] + " " + extra[v.end :]
    for word in re.findall(r"[\w-]+", extra):
        if (
            word.lower() not in _PLAIN_WORDS
            and not HEDGE.search(word)
            and not literal(word).search(quote)
        ):
            return False
    if claim.kind not in ("affects", "acts"):
        return True
    # A generic effect may paraphrase a directional statement. Specific
    # verbs (e.g. "secretes" and "phosphorylates") are not synonyms.
    verb = verbs[-1].word.lower()
    if claim.kind == "acts" and not re.match(
        r"stabili[sz]|destabili[sz]|degrad|recruit|generat|produc|synthesi[sz]|rescu|restor",
        verb,
    ):
        return True
    if re.fullmatch(
        r"(?:affect|influence|regulate|modulate)s?|acts? on|effects? on", verb
    ):
        return True
    stem = re.sub(r"(?:ing|ed|es|s|e)$", "", verb)
    return bool(
        re.search(
            rf"\b{re.escape(stem)}(?:ing|ed|es|s|e|ation|ion|or)?\b",
            quote,
            re.IGNORECASE,
        )
    )


def _whole_name(label: str, text: str, names: Names) -> bool:
    """Whether a sentence names this subject, and not ERK-2 or anti-ERK for ERK."""
    if CHINESE.search(label + text):
        label = re.escape(fold(label))
        return bool(
            re.search(
                rf"(?<![A-Za-z0-9_-]){label}(?![A-Za-z0-9_]|-[A-Z0-9])",
                text,
                re.IGNORECASE,
            )
        )
    found = [
        m.core
        for m in names.find(label, text)
        if not re.match(r"-[A-Z0-9]", text[m.core[1] :])
        and not re.search(r"[^\W_]-$", text[: m.core[0]])
    ]
    # "ERK expression" is not a subject of a sentence that never says expression.
    said = [w for w in re.findall(r"[^\W_]+", fold(label)) if neutral(w)]
    return bool(found) and all(
        re.search(rf"{re.escape(w[:6])}", text, re.IGNORECASE) for w in said
    )


def wording_doubts(edge, left: str, right: str, names: Names, flag) -> None:
    """Questions that only the arrow's own words can raise."""
    quote = fold(edge.quote)
    if not all(_whole_name(name, quote, names) for name in (left, right)):
        flag_as(flag, "endpoints_unverified")
    elif _NO_AGENT.search(edge.label):
        flag(
            "passive_wording",
            f"This reads as something done to {left}. Say what {left} does to {right}.",
            f"这样写会被理解为 {left} 是承受者。请写明 {left} 对 {right} 做了什么。",
            "review",
        )
    elif edge.label and not _supported_verb(edge):
        flag_as(flag, "relation_unverified")
    elif _AFTERTHOUGHT.search(quote) and not (
        edge.kind == "optional" or wording(edge.label).hedged
    ):
        flag_as(flag, "uncertainty_lost")


def _by_clause(edge, left, right, passages, flag, frame=""):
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
            prefix = clause[: first[0]]
            if CHINESE.search(gap):
                # In 甲激活乙并抑制丙, both predicates belong to 甲.
                parts = re.split(r"并且?|且", gap)
                if (
                    len(parts) > 1
                    and (sign(prefix) or FORWARD.search(prefix))
                    and not parts[0].strip()
                ):
                    continue
                if len(parts) > 1 and (sign(parts[0]) or FORWARD.search(parts[0])):
                    final = re.sub(
                        r"^(?:显著|同时|明显|进一步|直接|也|还|可能|不|未)*",
                        "",
                        parts[-1],
                    )
                    if not any(
                        cue.match(final)
                        for cue in (UP, DOWN, INHIBITION, CAUSE, FORWARD)
                    ):
                        continue
                    if not any(cue.search(gap) for cue in (HEDGE, NEGATED)):
                        gap = parts[-1]
                if first[2] and re.search(
                    r"(?:敲除|敲低|敲减|沉默|阻断|抑制)\s*$", prefix
                ):
                    flag_as(flag, "perturbation_dropped", "high")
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
        " ".join([*hits, frame]),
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
