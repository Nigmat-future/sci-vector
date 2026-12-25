"""Extract short Chinese statements while retaining their original noun spans."""

from __future__ import annotations

import re

from .language import ZH_CONTEXT

_LEAD = re.compile(
    r"^(?:(?:摘要|结果|结论|研究结果)[：:]\s*|"
    r"(?:(?:本研究|我们|研究|实验|结果|数据|研究结果|实验结果)(?:进一步|还|均)?"
    r"(?:表明|证实|显示|发现|观察到)|此外|进一步|综上所述|因此|同时)[，,：:]?\s*)+"
)
_UNSAFE = re.compile(
    r"不|未|无|否|尚|或|似乎|有望|有待|猜测|推断|推测|假定|预计|认为|提示|"
    r"能否|可能|可以|可(?=直接|显著|通过|促进|激活|抑制|诱导|增强|降低|增加|上调|下调)|"
    r"如果|若|尽管|虽然|然而|但是|仅|试图|探讨|考察|比较|旨在|分别|依赖|相关|证据|有争议"
)
_VERB = (
    r"正向?调控|负向?调控|激活|活化|促进|诱导|增强|升高|提高|增加|提升|上调|"
    r"抑制|阻断|阻止|降低|减少|下降|下调|削弱|调控|介导|驱动|引发|引起|导致"
)
_ACTION = re.compile(
    rf"(?:显著|明显|大幅|有效|进一步|同时|还|也|则|均)?(?:地)?"
    rf"(?P<verb>(?:直接|部分|间接|共同|协同)?(?:{_VERB}))(?!剂|物|子|因子|状态|作用|效应|能力|通路)了?"
)
_PASSIVE = re.compile(
    rf"(.+?)\s*(?:被|由|受到?)\s*(.+?)\s*(?:的)?(?:显著|明显)?\s*((?:直接|部分)?(?:{_VERB}))了?"
)
_BLOCK = re.compile(
    r"研究|结果|实验|分析|探讨|说明|证实|显示|发现|观察|提示|证明|报道|表明|验证|"
    r"假说|影响|效果|能力|目的|趋势|机制|关系|介导|可|会|(?<!功)能$|在|对|于|将|把|被|受(?!体)|由|"
    r"通过|经过|由于|随着|进行|并|但|而|且|随后|时候|后$|时$|下$|的$|了|是|使|该|其"
)
_LABEL = re.compile(r"[\u3400-\u9fffA-Za-zα-ωΑ-Ω0-9 +/()（）-]{1,24}")
_ALIAS = re.compile(r"[\u3400-\u9fff]{2,16}[（(]([a-zA-Z][\w+-]{1,12})[）)]")
_INTERVENTION = re.compile(r"^(?:敲低|敲除|敲减|沉默|过表达|下调|上调|抑制|阻断|激活)")


def _noun(text: str) -> str:
    text = text.strip()
    if not _LABEL.fullmatch(text) or _BLOCK.search(text):
        return ""
    core = _INTERVENTION.sub("", text)
    if not core.strip() or _ACTION.search(core):
        return ""
    if alias := _ALIAS.fullmatch(text):
        if core == text:
            return alias[1]
    elif any(c in text for c in "()（）"):
        return ""
    return text


def _targets(text: str):
    # Preserve shared heads, as in "X和Y的表达".
    parts = re.split(r"、|和|及|与", text)
    if len(parts) == 1 or re.search(r"的|表达|水平|活性|含量|生长|信号", text):
        parts = [text]
    labels = [_noun(part) for part in parts]
    if all(labels):
        yield from labels


def chinese_phrases(text: str):
    """Use complete clauses. A comma never supplies a new, implicit agent."""
    if _UNSAFE.search(text):
        return
    text = _LEAD.sub("", text).rstrip("。.")
    condition = ""
    for clause in re.split(r"[，,]", text):
        clause = _LEAD.sub("", clause.strip())
        if m := ZH_CONTEXT.match(clause):
            condition = f"（{m[0]}）"
            clause = clause[m.end() :].lstrip()
        if not clause:
            continue
        if clause.endswith(("时", "后", "前", "下")) or clause.startswith(
            ("当", "如果", "在")
        ):
            return
        if m := _PASSIVE.fullmatch(clause):
            if (left := _noun(m[2])) and (right := _noun(m[1])):
                yield left, m[3] + condition, right
            continue
        # Keep a condition between subject and verb local to this clause.
        # Never flatten two conditions into one or drop an unknown modifier.
        local = condition
        if m := ZH_CONTEXT.search(clause):
            if (
                condition
                or not _noun(clause[: m.start()])
                or not _ACTION.match(clause[m.end() :].lstrip())
                or _ACTION.search(m[0])
            ):
                continue
            local = f"（{m[0]}）"
            clause = clause[: m.start()] + clause[m.end() :]
        left = ""
        for part in re.split(r"并且?|且", clause):
            # "抑制X促进Y" states an effect of inhibiting X, not X alone.
            start = _INTERVENTION.match(part) if not left else None
            verb = _ACTION.search(part, start.end() if start else 0)
            if not verb:
                break
            head = part[: verb.start()].strip()
            if head:
                if left and local != condition:
                    break
                left = _noun(head)
            if not left:
                break
            for right in _targets(part[verb.end() :].strip()):
                yield left, verb["verb"] + local, right
