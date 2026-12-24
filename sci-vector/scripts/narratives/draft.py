"""A local, extractive starting point for a researcher to edit."""

from __future__ import annotations

import re
from typing import Any

from harness.motifs import catalog
from harness.sources import normalize
from harness.spec import Component, FigureSpec, Relation

from .language import (
    ASSOCIATION,
    CAUSE,
    CHINESE,
    CONTRAST,
    DOWN,
    HEDGE,
    INHIBITION,
    NEGATED,
    SENTENCE,
    UP,
    entries,
)
from .plan import PAPER_LIMIT
from .selection import complete_sentences, informative, select

_PREFIX = re.compile(
    r"^(?:(?:please )?(?:draw|show|illustrate|sketch|create) (?:an? (?!->|→|⟶|<-|←|⊣|┤|⊢))?"
    r"(?:(?:schematic|diagram|illustration|workflow|figure) (?:of |for )?)?|"
    r"(?:请)?(?:帮我)?(?:画出|绘制|画|展示|制作)(?:一张|一个)?|研究流程|流程图|workflow)"
    r"\s*[:：]?\s*",
    re.IGNORECASE,
)
_ARROW = re.compile(r"\s*(->|→|⟶|<-|←|⊣|┤|⊢)\s*")
# Only a complete, simple subject–verb–object statement. Broader prose, such
# as statements with clauses, remains intact. Never connect adjacent excerpts.
_VERB = re.compile(
    r"([A-Za-z][\w.+-]{0,23})\s+(activates|inhibits|suppresses|promotes|"
    r"stimulates|blocks)\s+([A-Za-z][\w.+-]{0,23})|"
    r"([\u3400-\u9fffA-Za-z0-9+-]{1,16}?)\s*(激活|抑制|促进|阻断)\s*"
    r"([\u3400-\u9fffA-Za-z0-9+-]{1,16})"
)


def _motif_terms():
    # Match exact subject names before the older, broader cell / tissue symbols.
    # English boundaries must still work where prose switches between Latin and Han.
    alternates = {
        "erythrocyte": r"red blood cells?",
        "mitochondrion": r"mitochondria",
        "stoma": r"stomata",
        "leaf-section": r"leaf cross[- ]sections?",
        "trna": r"tRNA",
        "nucleus": r"(?:cell )?nuclei",
        "villus": r"intestinal villi",
        "alveoli": r"alveolus",
        "artery": r"arteries",
        "petri-dish": r"Petri dishes",
        "mri": r"MRI",
    }
    for item in catalog():
        term = item["id"]
        zh = re.escape(item["zh"]).replace(r"\ ", r"\s*")
        if term == "brain":
            zh = r"(?<![电脑大])脑(?!电|机|袋)|大脑"
        en = re.escape(item["label"]) + "s?"
        if term in alternates:
            en += "|" + alternates[term]
        yield term, rf"{zh}|(?<![A-Za-z])(?:{en})(?![A-Za-z])"


_ICONS = (
    *_motif_terms(),
    ("microscope", r"显微镜|显微成像|\b(?:light |optical )?microscop(?:y|es?)\b"),
    ("sensor", r"相机|传感器|摄像机|\b(?:camera|sensor)s?\b"),
    ("vesicle", r"(?:细胞外)?囊泡|外泌体|\b(?:extracellular )?(?:vesicle|exosome)s?\b"),
    ("membrane", r"细胞膜|脂质双层|\b(?:membrane|bilayer)s?\b"),
    ("antibody", r"抗体|\bantibod(?:y|ies)\b"),
    ("tissue", r"组织切片|组织样本|组织|\btissues?(?: sections?| samples?)?\b"),
    ("rna", r"核糖核酸|(?<![A-Za-z])(?:m|si|mi)?RNA(?![A-Za-z])"),
    ("dna", r"脱氧核糖核酸|\bDNA\b"),
    ("protein", r"蛋白|\bproteins?\b"),
    (
        "cell",
        (
            r"(?:供体|受体|受者|靶|免疫|肿瘤|巨噬|上皮|内皮|单个|[TB]\s*)?细胞|"
            r"\b(?:(?:donor|recipient|immune|[TB]|single|tumou?r|cancer|epithelial|endothelial)[ -])?cells?\b"
        ),
    ),
    ("document", r"报告|记录|文稿|\b(?:document|report|record)s?\b"),
    ("lens", r"核查|检查|检索|\b(?:review|inspection|search)\b"),
)


def _icon(text):
    for glyph, pattern in _ICONS:
        if re.search(pattern, text, re.IGNORECASE):
            return glyph
    return "none"


def _mentions(text):
    """Keep each explicitly named subject in a short, verbatim context."""
    if (
        len(text) > (58 if CHINESE.search(text) else 123)
        or re.search(r"[\x00-\x1f]|\$[^$]+\$|[\x21-\x7e]{35}", text)
        or any(x.search(text) for x in (HEDGE, NEGATED, CONTRAST))
        or len([s for s in SENTENCE.split(text) if s.strip()]) != 1
    ):
        return []
    # Longer phrases win, e.g. 细胞外囊泡 should not also generate a cell.
    hits = sorted(
        (m.start(), -m.end(), m[0], icon)
        for icon, pattern in _ICONS
        for m in re.finditer(pattern, text, re.IGNORECASE)
    )
    terms, end = {}, 0
    for start, stop, name, icon in hits:
        if start >= end:
            terms.setdefault(name, icon)
            end = -stop
    return list(terms.items()) if 2 <= len(terms) <= 5 else []


def _statement(text: str):
    """Do not turn a question, contrast, association or qualified claim into a path."""
    if any(x.search(text) for x in (HEDGE, NEGATED, ASSOCIATION, CONTRAST)):
        return None
    body = _PREFIX.sub("", text).strip().rstrip("。.")
    if not body:
        return None
    if _ARROW.search(body):
        parts = _ARROW.split(body)
        plain = _ARROW.sub(" ", body)
        if len(parts) > 11 or any(
            x.search(plain) for x in (CAUSE, UP, DOWN, INHIBITION)
        ):
            return None
        labels = [s.strip() for s in parts[::2]]
        if all(len(s) <= 40 and re.fullmatch(r"[\w.+() /-]+", s) for s in labels):
            return labels, parts[1::2]
        return None
    match = _VERB.fullmatch(body)
    if match:
        a, verb, b = (s for s in match.groups() if s)
        # Keep Chinese nouns such as 抑制剂 and 激活状态 intact.
        if (
            not re.match(
                r"剂|物|素|子|态|状态|因子|作用|过程|信号|机制|效应|活性|能力|程度|水平|通路|功能",
                b,
            )
            and not re.search(
                r"[了被由以将可若如或在后并与则能不拟的该而且使经时会和及]|显著|报告|发现|证据|研究|表明|提示|认为",
                a + b,
            )
            and not any(x.search(a + b) for x in (UP, DOWN, INHIBITION, CAUSE))
            and a != b
        ):
            return [a, b], [verb]
    return None


def _inventory(text):
    """A list of subjects in an author brief is not a directed process."""
    if any(
        x.search(text)
        for x in (CAUSE, UP, DOWN, INHIBITION, HEDGE, NEGATED, ASSOCIATION, CONTRAST)
    ):
        return []
    body = _PREFIX.sub("", text).strip().rstrip("。.").strip()
    labels = re.split(
        r"\s*(?:、|，|,(?:\s+and\b)?|和|与|及|\band\b)\s*", body, flags=re.IGNORECASE
    )
    if not 2 <= len(labels) <= 6 or not all(
        re.fullmatch(r"[\w.+() /-]{1,28}", s)
        and len(s.split()) <= 4
        and (_icon(s) != "none" or re.fullmatch(r"[A-Za-z][\w.+-]{0,15}", s))
        for s in labels
    ):
        return []
    # Remove articles only from complete, recognized noun phrases. Keep the
    # source spelling and case of the name for its verbatim evidence link.
    return [re.sub(r"^(?:a|an|the) +", "", s, flags=re.IGNORECASE) for s in labels]


def _displayable(text: str) -> bool:
    return len(text) <= (56 if CHINESE.search(text) else 130) and not re.search(
        r"[\x21-\x7e]{35}|[\x00-\x1f]|\$[^$]+\$", text
    )


def _excerpts(source: dict[str, Any]) -> list[tuple[str, str]]:
    """Show the strongest intact evidence in paper order, without drawing links."""
    chosen = select(source, PAPER_LIMIT)
    findings = [
        p
        for p in chosen
        if p.section in {"abstract", "results", "conclusion", "discussion"}
    ]
    options = []
    for p in findings or chosen:
        for i, sentence in enumerate(complete_sentences(p.text)):
            options.append(
                (
                    not _displayable(sentence),
                    not informative(sentence),
                    p.section not in ("results", "conclusion"),
                    p.index,
                    i,
                    p.ref,
                    sentence,
                )
            )
    seen, excerpts = set(), []
    for pointer, _, _, index, i, ref, sentence in sorted(options):
        key = normalize(sentence)
        if key in seen or (pointer and any(s[2] == ref for s in excerpts)):
            continue
        seen.add(key)
        excerpts.append((index, i, ref, sentence))
        if len(excerpts) == 4:
            break
    return [(ref, text) for _, _, ref, text in sorted(excerpts)]


def outline(source: dict[str, Any]) -> FigureSpec:
    """Produce a small cited draft, keeping the paper separate from a design brief."""
    table = entries(source)
    keys = [k for k in table if k != "idea"] or ["idea"]
    brief = keys == ["idea"]
    if brief:
        rows = [("idea", normalize(table["idea"]["text"]))]
    else:
        from .paper import mechanism

        if draft := mechanism(source):
            return draft
        rows = _excerpts(source)
    zh = bool(CHINESE.search(" ".join(t for _, t in rows[:4])))
    subtitle = ""
    leaf_inventory = False
    nodes, edges = [], []

    def add(label, ref, glyph, *, exact=True):
        n = len(nodes) + 1
        node = Component(
            id=f"node-{n}",
            label=label,
            glyph=glyph,
            ref=ref,
            verbatim=[label] if exact else [],
            note="人工核对原文后再使用。"
            if zh
            else "Check against the source before use.",
        )
        nodes.append(node)
        return node.id

    # An explicit chain is parsed only if it is the whole input. Otherwise
    # nearby qualifiers and exceptions might be discarded by the extraction.
    chain = (
        _statement(rows[0][1])
        if len(keys) == 1
        and len(rows) == 1
        and rows[0][1] == normalize(table[keys[0]]["text"])
        else None
    )
    if chain:
        labels, links = chain
        ref = keys[0]
        ids = [add(label, ref, _icon(label)) for label in labels]
        for a, b, token in zip(ids, ids[1:], links):
            reverse = token in ("<-", "←", "⊢")
            edges.append(
                Relation(
                    source=b if reverse else a,
                    target=a if reverse else b,
                    label=("抑制" if zh else "inhibits")
                    if token in ("⊣", "┤", "⊢")
                    else ""
                    if _ARROW.fullmatch(token)
                    else token,
                    ref=ref,
                    quote=rows[0][1],
                )
            )
    elif brief and (subjects := _inventory(rows[0][1])):
        for subject in subjects:
            add(subject, keys[0], _icon(subject))
        glyphs = {c.glyph for c in nodes}
        leaf_inventory = "leaf-section" in glyphs and glyphs <= {
            "leaf-section",
            "stoma",
            "plant-cell",
            "chloroplast",
        }
    elif brief and (subjects := _mentions(rows[0][1])):
        subtitle = rows[0][1]
        for subject, icon in subjects:
            add(subject, keys[0], icon)
    else:
        for ref, paragraph in rows:
            for part in SENTENCE.split(paragraph) if brief else [paragraph]:
                text = part.strip()
                if not text:
                    continue
                if not _displayable(text):
                    # A partial quotation can lose its sign, unit or condition.
                    # Point to the passage rather than clipping a long sentence.
                    title = "原文详见" if zh else "See passage"
                    add(
                        f"{title} {ref}",
                        ref,
                        "document" if brief else "none",
                        exact=False,
                    )
                else:
                    subject = _PREFIX.sub("", text).strip().rstrip("。.")
                    icon = (
                        _icon(subject)
                        if len(subject.split()) < 6
                        and len(subject) <= 28
                        and not any(x.search(text) for x in (NEGATED, HEDGE, CONTRAST))
                        else "none"
                    )
                    add(text, ref, "document" if brief and icon == "none" else icon)
                if len(nodes) >= 4:
                    break
            if len(nodes) >= 4:
                break
    if not nodes:
        raise ValueError("The source contains no usable text.")
    if zh:
        title = "原文所述关系" if edges else "原文摘录"
        if leaf_inventory:
            title = "叶片结构"
        kicker = ("需求草图" if brief else "文稿草图") + "  /  需人工核对"
        footer = (
            "内容来自用户描述，使用前请核对研究证据。图形与大小均为示意。"
            if brief
            else "请结合原文复核节选内容。图形、大小与排列均为示意。"
            if edges
            else "仅展示原文摘录，关系和方向需人工核对。"
        )
    else:
        title = "Relations in the source" if edges else "Source excerpts"
        if leaf_inventory:
            title = "Leaf anatomy"
        kicker = "DRAFT FOR REVIEW" if brief else "MANUSCRIPT DRAFT FOR REVIEW"
        footer = (
            "Based on an author brief. Check the evidence before use. Illustrations are schematic."
            if brief
            else "Review excerpts in context. Illustrations, positions and sizes are schematic."
            if edges
            else "Excerpts only. Directed links need manual review."
        )
    return FigureSpec(
        title=title,
        sketch="",
        subtitle=subtitle,
        title_ref="+".join(dict.fromkeys(c.ref for c in nodes)),
        kicker=kicker,
        footer=footer,
        reading_direction="left-to-right",
        aspect_ratio=16 / 9,
        components=nodes,
        relations=edges,
    )
