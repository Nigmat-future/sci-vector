"""Small bilingual cues. A match prompts review, never proof of entailment."""

from __future__ import annotations

import re
from typing import Any

from harness.sources import normalize

CHINESE = re.compile(r"[\u3400-\u9fff]")
_FOLD = str.maketrans("’‘ʼ“”‐‑‒–—−\u00a0\u2009\u202f", "'''\"\"------   ")
# A period that does not end a sentence: "Fig. 1A", "Huang et al., 2012", "E. coli".
_STOPS = re.compile(
    r"(?<![A-Za-z])(?:figs?|al|e\.g|i\.e|vs|approx|ca|cf|nos?|dr|sp|spp|pv|var|subsp|eqs?|refs?|suppl|resp)\.$",
    re.IGNORECASE,
)
_GENUS = re.compile(r"(?<![A-Za-z0-9])[A-Z]\.$")


def fold(text: str) -> str:
    """Plain quotes, dashes and spaces at unchanged positions."""
    return text.translate(_FOLD)


class _Sentences:
    """Split like a pattern, without breaking after "Fig." or inside parentheses."""

    _break = re.compile(r"(?<=[。！？!?])|(?<=\.)\s+|[;；]\s*")

    def spans(self, text: str) -> list[tuple[int, int]]:
        result, start = [], 0
        for m in self._break.finditer(text):
            before = text[start : m.start()]
            inside = before.count("(") > before.count(")")
            genus = _GENUS.search(before) and text[m.end() : m.end() + 1].islower()
            if m.start() == start or genus or _STOPS.search(before):
                continue
            if inside and "(" in before[-160:]:
                continue
            result.append((start, m.start()))
            start = m.end()
        result.append((start, len(text)))
        return result

    def split(self, text: str) -> list[str]:
        return [text[a:b] for a, b in self.spans(text)]


SENTENCE = _Sentences()

# Keep the preposition. "After 2 h" and "for 2 h" describe different claims.
MEASURED_CONTEXT = re.compile(
    r"\b(?:(?:after|at|for|within) \d+(?:\.\d+)?\s*(?:hours?|minutes?|seconds?|days?|min|hr|sec|h|s)"
    r"|at [+-]?\d+(?:\.\d+)?\s*(?:°\s*[CF]|℃|K))(?!\w)",
    re.IGNORECASE,
)
ZH_CONTEXT = re.compile(
    r"在[^，,。；;]{1,16}?(?:条件下|状态下|作用下|期间|下|时|中|内)"
)


def cue(english: str, chinese: str) -> re.Pattern[str]:
    # Python's \b also treats Han characters as words. CD8抑制IL-2 must match.
    return re.compile(rf"(?<![a-z])(?:{english})(?![a-z])|(?:{chinese})", re.IGNORECASE)


UP = cue(
    r"activat\w*|induc\w*|promot\w*|enhanc\w*|stimulat\w*|up[- ]?regulat\w*|"
    r"increas\w*|positively regulat\w*|boost\w*|elevat\w*",
    r"激活|活化|诱导|促进|增强|升高|提高|上调|增加|增多|提升|正向?调控|↑",
)
INHIBITION = cue(
    r"inhibit\w*|inactivat\w*|block\w*|suppress\w*|repress\w*|"
    r"down[- ]?regulat\w*|negatively regulat\w*",
    r"抑制|失活|阻断|阻止|下调|负向?调控|⊣|┤|⊢",
)
DOWN = cue(
    r"reduc\w*|decreas\w*|attenuat\w*|lower(?:s|ed|ing)?",
    r"削弱|降低|下降|减少|↓",
)
ASSOCIATION = cue(
    r"associat\w*|correlat\w*|linked|co[- ]?occur\w*|observational|"
    r"co[- ]?locali[sz]\w*|relationship|covaried",
    r"相关|关联|有关|共表达|共定位|相伴|伴随|共现|观察性|联系",
)
CONTRAST = cue(
    r"versus|vs\.?|compared (?:to|with)|difference between|higher than|lower than",
    r"相比|比较|高于|低于|差异|对比",
)
CAUSE = cue(
    r"caus\w*|driv(?:e|es|en|ing)|drove|leads? to|led to|results? (?:in|from)|"
    r"resulted (?:in|from)|triggers?|mediates?|produces?|depends? on",
    r"引起|引发|导致|因果|造成|驱动|使得|源于|归因于|介导",
)
FORWARD = cue(
    r"followed by|precedes?|yields?|feeds? (?:into|to)|sends? (?:to|into)|"
    r"transfers? to|moves? to|maps? to|becomes?|binds? (?:to )?|regulat\w*|"
    r"flows? (?:to|into)|passes? (?:to|into)|then|enters?|targets?",
    r"→|->|⟶|⇒|随后|接着|转为|转化为|传递给|进入|转运至|流入|调控|结合",
)
REVERSE = cue(
    r"(?:activated|inactivated|induced|inhibited|promoted|driven|suppressed|reduced|increased|"
    r"caused|triggered|regulated|blocked|stimulated|mediated|enhanced|decreased|"
    r"up[- ]?regulated|down[- ]?regulated) by|results? from|resulted from|"
    r"depends? on|follows|preceded by",
    r"←|<-|⊢|被|受(?:到)?|由|源于|归因于",
)
HEDGE = cue(
    r"may|might|could|possibly|possible|likely|presumably|putative|propos\w*|"
    r"seems?|appears?|potential\w*|suggest\w*|hypothes\w*|speculat\w*|"
    r"predicted|tentative\w*|uncertain\w*|inconclusive|unclear|whether|(?-i:[Cc]an)",
    r"可能|或许|或可|也许|推测|假说|假设|提示|尚待|尚不清楚|有待|未证实|"
    r"或将|不确定|预测|似乎|或能|是否|疑似|推断|[?？]",
)
NEGATED = cue(
    r"not(?! only)|no|neither|never|without|failed to|lack(?:ed|s)?|"
    r"cannot|(?:did|does|was|were|is|could)n['’]t|unable to|absence of|unaffected|unchanged",
    r"未(?!处理|治疗)(?:能|见|发现|观察到|证实|显示|检测到)?|没有|不能|无(?:明显|显著|关|效|法|差异|变化)|"
    r"(?:尚?无|缺乏)(?:充分|明确|直接)?证据|"
    r"并非|并不|否认|不(?:会|能|是|存在|导致|影响|相关|抑制|激活|促进|显著|改变|支持|增加|降低|足以)",
)
CONTROL = cue(
    r"controls?|untreated|placebo|vehicle|sham|wild[- ]?type",
    r"对照|未处理|空白组|安慰剂|假手术|野生型",
)
TREATMENT = cue(
    r"treated|treatment|experimental|intervention|therapy arm",
    r"(?<!未)处理组|治疗组|实验组|试验组|干预组|给药组",
)


def sign(text: str) -> str:
    up = bool(UP.search(text))
    down = bool(INHIBITION.search(text) or DOWN.search(text))
    return "mixed" if up and down else "up" if up else "down" if down else ""


def condition(text: str) -> str:
    a, b = bool(CONTROL.search(text)), bool(TREATMENT.search(text))
    return "" if a == b else "control" if a else "treatment"


def literal(label: str) -> re.Pattern[str]:
    label = normalize(label)
    left = r"(?<![a-z0-9_])" if re.match("[a-z0-9]", label, re.IGNORECASE) else ""
    right = r"(?![a-z0-9_])" if re.search("[a-z0-9]$", label, re.IGNORECASE) else ""
    # Preserve case for a single-letter label, e.g. A is not the article "a".
    return re.compile(
        left + re.escape(label) + right, 0 if len(label) == 1 else re.IGNORECASE
    )


def entries(source: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Accept indexes produced by harness.sources.extract, keeping their IDs inert."""
    if not isinstance(source, dict) or source.get("format") != "sci-vector.source/1":
        raise ValueError("Invalid source index. Use harness read or sources.extract().")
    if any(
        source.get(k) is not None and not isinstance(source[k], str)
        for k in ("kind", "file", "source_sha256")
    ):
        raise ValueError("Invalid source metadata. Rebuild the source index.")
    table = source.get("entries")
    if not isinstance(table, dict) or not table:
        raise ValueError("The source index has no passages.")
    for key, row in table.items():
        if (
            not isinstance(key, str)
            or not re.fullmatch(r"idea|s[0-9]+", key)
            or not isinstance(row, dict)
            or not isinstance(row.get("location"), str)
            or not isinstance(row.get("text"), str)
            or not row["text"].strip()
        ):
            raise ValueError("Invalid indexed passage. Rebuild the source index.")
    return table
