"""A bilingual vocabulary for scientific figures. A T cell is a cell, and so is a T 细胞.

Labels carry the meaning of a layer. Resolving a phrase such as "all the cells"
therefore needs no extra field in the saved graph.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Concept:
    id: str
    label: str
    zh: str
    parents: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    glyph: str = ""


# id | English | Chinese | parents | other names | glyph in harness.glyphs
_TABLE = """
cell|cell|细胞|||cell
immune-cell|immune cell|免疫细胞|cell|leukocyte, leucocyte, white blood cell, 白细胞|t-cell
lymphocyte|lymphocyte|淋巴细胞|immune-cell||t-cell
t-cell|T cell|T细胞|lymphocyte|T lymphocyte, T-lymphocyte, CD4 cell, CD8 cell, helper cell, cytotoxic T cell, CTL, Treg, T淋巴细胞|t-cell
b-cell|B cell|B细胞|lymphocyte|B lymphocyte, plasma cell, 浆细胞, B淋巴细胞|b-cell
nk-cell|NK cell|NK细胞|lymphocyte|natural killer cell, 自然杀伤细胞|nk-cell
dendritic-cell|dendritic cell|树突状细胞|immune-cell|antigen-presenting cell, APC cell, 抗原呈递细胞|dendritic-cell
macrophage|macrophage|巨噬细胞|immune-cell|monocyte, Kupffer cell, 单核细胞|macrophage
neutrophil|neutrophil|中性粒细胞|immune-cell|granulocyte, 粒细胞|neutrophil
erythrocyte|erythrocyte|红细胞|cell|red blood cell, RBC|erythrocyte
platelet|platelet|血小板|cell|thrombocyte|platelet
tumor-cell|tumor cell|肿瘤细胞|cell|tumour cell, cancer cell, malignant cell, carcinoma cell, HCC cell, 癌细胞|tumor-cell
neuron|neuron|神经元|cell|nerve cell, 神经细胞|neuron
stem-cell|stem cell|干细胞|cell|progenitor cell, progenitor, 祖细胞|cell
fibroblast|fibroblast|成纤维细胞|cell|CAF, stellate cell, 星状细胞|cell
epithelial-cell|epithelial cell|上皮细胞|cell||epithelium
endothelial-cell|endothelial cell|内皮细胞|cell||artery
hepatocyte|hepatocyte|肝细胞|cell||cell
sperm|sperm|精子|cell|spermatozoon, sperm cell|sperm
plant-cell|plant cell|植物细胞|cell||plant-cell
bacterium|bacterium|细菌|organism|bacteria, microbe, E. coli, 微生物|bacterium
virus|virus|病毒|organism|viral particle, virion, phage, 噬菌体, 病毒颗粒|virus
organism|organism|生物|||
mouse|mouse|小鼠|organism|mice, murine model, 鼠|mouse
human|patient|患者|organism|human, participant, volunteer, 人, 受试者|human
organelle|organelle|细胞器|||mitochondrion
nucleus|nucleus|细胞核|organelle|nuclei|nucleus
nucleolus|nucleolus|核仁|organelle|nucleoli|nucleus
nuclear-envelope|nuclear envelope|核膜|membrane|nuclear membrane, 核被膜|nucleus
mitochondrion|mitochondrion|线粒体|organelle|mitochondria, mitochondrial|mitochondrion
chloroplast|chloroplast|叶绿体|organelle||chloroplast
golgi|Golgi apparatus|高尔基体|organelle|Golgi, Golgi body, Golgi complex, Golgi vesicle|golgi
rough-er|rough endoplasmic reticulum|粗面内质网|endoplasmic-reticulum|rough ER|rough-er
smooth-er|smooth endoplasmic reticulum|滑面内质网|endoplasmic-reticulum|smooth ER|rough-er
endoplasmic-reticulum|endoplasmic reticulum|内质网|organelle|ER lumen|rough-er
ribosome|ribosome|核糖体|organelle||ribosome
lysosome|lysosome|溶酶体|organelle, vesicle||vesicle
peroxisome|peroxisome|过氧化物酶体|organelle, vesicle||vesicle
centrosome|centrosome|中心体|organelle|centriole, 中心粒|centriole
cytoskeleton|cytoskeleton|细胞骨架|organelle||
microtubule|microtubule|微管|cytoskeleton||
actin|actin filament|肌动蛋白丝|cytoskeleton, protein|actin, microfilament, 微丝, 肌动蛋白|
intermediate-filament|intermediate filament|中间丝|cytoskeleton||
flagellum|flagellum|鞭毛|organelle|flagella, cilium, cilia, 纤毛|axoneme
cytoplasm|cytoplasm|细胞质|compartment|cytosol, 胞质, 胞浆|
lumen|lumen|内腔|compartment|腔|
compartment|compartment|区室|||
extracellular-space|extracellular space|胞外|compartment|extracellular fluid, extracellular, 细胞外|
vesicle|vesicle|囊泡|organelle|vacuole, 液泡, 小泡|vesicle
extracellular-vesicle|extracellular vesicle|细胞外囊泡|vesicle|exosome, sEV, sEVs, EVs, small extracellular vesicle, microvesicle, 外泌体, 胞外囊泡|exosome
endosome|endosome|内体|vesicle|phagosome, food vacuole, 吞噬体, 核内体|vesicle
liposome|liposome|脂质体|vesicle|lipid nanoparticle, LNP, nanoparticle, 纳米颗粒|vesicle
coated-pit|coated pit|有被小窝|membrane|clathrin-coated pit, coated vesicle, 有被小泡|vesicle
membrane|membrane|膜||bilayer, 双层膜|membrane
plasma-membrane|plasma membrane|细胞膜|membrane|cell membrane, 质膜|membrane
lipid-bilayer|lipid bilayer|脂质双层|membrane|phospholipid bilayer, 磷脂双分子层|lipid-bilayer
phospholipid|phospholipid|磷脂|molecule|lipid, 脂质|phospholipid
molecule|molecule|分子||small molecule, 小分子|
protein|protein|蛋白|molecule|proteins, polypeptide, peptide, 蛋白质, 多肽, 肽|globule
receptor|receptor|受体|protein|membrane receptor, 膜受体|receptor
rtk|receptor tyrosine kinase|受体酪氨酸激酶|receptor, kinase|RTK, EGFR, VEGFR, HER2|receptor
gpcr|G protein-coupled receptor|G蛋白偶联受体|receptor|GPCR|gpcr
t-cell-receptor|T cell receptor|T细胞受体|receptor|TCR, T-cell receptor|receptor
car|chimeric antigen receptor|嵌合抗原受体|receptor|CAR construct|receptor
mhc|MHC|主要组织相容性复合体|protein|MHC molecule, HLA, pMHC, MHC-antigen complex|receptor
channel|ion channel|离子通道|protein|calcium channel, potassium channel, sodium channel, 钙通道, 钾通道, 通道|ion-channel
transporter|transporter|转运蛋白|protein|ion pump, exchanger, antiporter, symporter, 离子泵|ion-channel
enzyme|enzyme|酶|protein|protease, polymerase, nuclease, ligase, phosphatase, caspase, 蛋白酶, 聚合酶|enzyme
kinase|kinase|激酶|enzyme|MAPK, MEK, ERK, AKT|enzyme
transcription-factor|transcription factor|转录因子|protein|TF, 转录调控因子|globule
clathrin|clathrin|网格蛋白|protein|coat protein, 包被蛋白|globule
ligand|ligand|配体|molecule|agonist, antagonist, 激动剂, 拮抗剂|globule
cytokine|cytokine|细胞因子|protein, ligand|chemokine, interleukin, interferon, 趋化因子, 白介素, 干扰素|globule
hormone|hormone|激素|ligand|growth factor, 生长因子|globule
neurotransmitter|neurotransmitter|神经递质|ligand|递质|globule
antigen|antigen|抗原|molecule|epitope, neoantigen, 表位|globule
antibody|antibody|抗体|protein|antibodies, immunoglobulin, IgG, mAb, 免疫球蛋白|immunoglobulin
nucleic-acid|nucleic acid|核酸|molecule||dna
dna|DNA|脱氧核糖核酸|nucleic-acid|gene, genome, promoter, genomic DNA, 基因, 基因组, 启动子|dna
plasmid|plasmid|质粒|dna||plasmid
rna|RNA|核糖核酸|nucleic-acid|RNA strand, lncRNA, ncRNA, siRNA, shRNA, RNA链|rna
mrna|mRNA|信使RNA|rna|messenger RNA|mrna
transcript|transcript|转录本|rna||rna
mirna|miRNA|微小RNA|rna|microRNA|rna
trna|transfer RNA|转运RNA|rna|tRNA|trna
chromosome|chromosome|染色体|nucleic-acid|chromatid, 染色单体|chromosome
chromatin|chromatin|染色质|nucleic-acid||nucleosome
nucleosome|nucleosome|核小体|chromatin|histone, 组蛋白|nucleosome
ion|ion|离子|molecule|calcium, Ca2+, potassium, K+, sodium, Na+, proton, 钙离子, 钾离子, 钠离子|globule
drug|drug|药物|molecule|inhibitor, compound, therapeutic, 抑制剂, 化合物, 治疗药物|globule
metabolite|metabolite|代谢物|molecule|glucose, lactate, ATP, ROS, 葡萄糖, 乳酸|globule
tissue|tissue|组织|||tissue
tumor|tumor|肿瘤|tissue|tumour, cancer, carcinoma, HCC, xenograft, PDX, metastasis, 癌, 移植瘤|tumor
epithelium|epithelium|上皮|tissue|epithelial layer, 上皮组织|epithelium
blood-vessel|blood vessel|血管|tissue|vessel, artery, vein, capillary, vasculature, 动脉, 静脉, 毛细血管|artery
synapse|synapse|突触|tissue|synaptic cleft, presynaptic terminal, 突触间隙|synapse
muscle|muscle|肌肉|tissue|sarcomere, 肌节|sarcomere
organ|organ|器官|||
brain|brain|脑|organ|cortex, hippocampus, 大脑, 海马|brain
heart|heart|心脏|organ|cardiac, 心|heart
liver|liver|肝脏|organ|hepatic, 肝|liver
kidney|kidney|肾脏|organ|renal, 肾|kidney
lung|lung|肺|organ||lung
alveoli|alveoli|肺泡|tissue|alveolus|alveoli
intestine|intestine|肠|organ|gut, villus, colon, 肠道, 小肠|villus
eye|eye|眼睛|organ|retina, 视网膜|eye
lymph-node|lymph node|淋巴结|organ||lymph-node
spleen|spleen|脾脏|organ|脾|tissue
thymus|thymus|胸腺|organ||tissue
plant|plant|植物|organism|leaf, 叶|leaf-section
apparatus|apparatus|仪器||instrument, 设备|
microscope|microscope|显微镜|apparatus|microscopy, imaging, 显微成像|light-microscope
sequencer|sequencer|测序仪|apparatus|sequencing, RNA-seq, scRNA-seq, 测序|sequencer
mass-spectrometer|mass spectrometer|质谱仪|apparatus|mass spectrometry, LC-MS, proteomics, 质谱|sequencer
flow-cytometer|flow cytometer|流式细胞仪|apparatus|flow cytometry, FACS, 流式|flow-cytometer
centrifuge|centrifuge|离心机|apparatus|centrifugation, ultracentrifugation, 离心|centrifuge
petri-dish|Petri dish|培养皿|apparatus|culture dish, cell culture, 细胞培养|petri-dish
tube|tube|离心管|apparatus|microtube, Eppendorf, vial, sample, 样品, 样本|microtube
well-plate|well plate|孔板|apparatus|multiwell plate, 96-well plate, ELISA, assay, 微孔板|well-plate
pipette|pipette|移液器|apparatus|pipetting, 移液枪|pipette
flask|flask|烧瓶|apparatus|锥形瓶|flask
syringe|syringe|注射器|apparatus|injection, 注射|syringe
data|data|数据||dataset, matrix, cohort, database, TCGA, 数据集, 队列|matrix
mark|mark|标记|||
arrow|arrow|箭头|mark|arrows, edge, connector, 连线|
text|text|文字|mark|label, caption, title, heading, legend, 文本, 标签, 标题, 图例|
"""


def _read() -> dict[str, Concept]:
    def split(text: str) -> tuple[str, ...]:
        return tuple(x.strip() for x in text.split(",") if x.strip())

    rows = {}
    for line in _TABLE.strip().splitlines():
        key, label, zh, parents, names, glyph = (c.strip() for c in line.split("|"))
        rows[key] = Concept(key, label, zh, split(parents), split(names), glyph)
    return rows


CONCEPTS: dict[str, Concept] = _read()
_IRREGULAR = {"mitochondrion": "mitochondria", "nucleus": "nuclei", "mouse": "mice"}


def _latin(name: str) -> str:
    """Match a whole word or its plural. Short acronyms keep their capitals."""
    body = re.escape(name).replace(r"\ ", r"[\s-]+")
    if name.isupper() or re.fullmatch(r"(?=.*[A-Z].*[A-Z])\S{2,6}", name):
        return rf"(?<![A-Za-z0-9])(?-i:{body})s?(?![A-Za-z0-9])"
    if name.endswith("y") and name[-2:-1] not in "aeiou":
        body = body[:-1] + "(?:y|ies)"
    elif not name.endswith("s"):
        body += "(?:e?s)?"
    return rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])"


def _han(name: str) -> str:
    """Chinese names may hold a Latin prefix and loose spaces, as in "T 细胞"."""
    edge = r"(?<![A-Za-z0-9])" if name[0].isascii() else ""
    return edge + r"\s*".join(re.escape(ch) for ch in name)


@lru_cache(maxsize=1)
def _patterns() -> tuple[tuple[re.Pattern[str], str], ...]:
    names = [
        (name, c.id)
        for c in CONCEPTS.values()
        for name in dict.fromkeys(
            (c.label, c.zh, *c.aliases, _IRREGULAR.get(c.id, c.label))
        )
    ]
    names.sort(key=lambda row: -len(row[0]))
    return tuple(
        (
            re.compile(
                _latin(name) if name.isascii() else _han(name),
                re.IGNORECASE,
            ),
            key,
        )
        for name, key in names
    )


@lru_cache(maxsize=4096)
def mentions(text: str) -> tuple[tuple[int, int, str], ...]:
    """Return non-overlapping (start, end, concept id) spans, longest names first."""
    taken: list[tuple[int, int, str]] = []
    for pattern, key in _patterns():
        for m in pattern.finditer(text):
            if m.end() > m.start() and all(
                m.end() <= a or m.start() >= b for a, b, _ in taken
            ):
                taken.append((m.start(), m.end(), key))
    return tuple(sorted(taken))


@lru_cache(maxsize=512)
def ancestry(key: str) -> frozenset[str]:
    """The concept and everything it is a kind of."""
    return frozenset((key,)).union(*(ancestry(p) for p in CONCEPTS[key].parents))


@lru_cache(maxsize=4096)
def head(text: str) -> str:
    """The concept a name is about. "T cell receptor" is a receptor, not a cell.

    English and Chinese noun phrases both put the head last, before any
    parenthesis, number or preposition.
    """
    phrase = re.split(
        r"[(（,，:：]|\s(?:of|in|on|with|from|at|for)\s", text, maxsplit=1
    )[0]
    found = mentions(phrase) or mentions(text)
    return found[-1][2] if found else ""


def is_a(text: str, concept: str) -> bool:
    """Whether a label names this kind of thing. Never true for an unknown label."""
    key = head(text)
    return bool(key) and concept in ancestry(key)


def concept(text: str) -> str:
    """Resolve a whole phrase such as "mitochondria" or "癌细胞". Empty if any word is left over."""
    phrase = text.strip()
    found = mentions(phrase)
    return found[0][2] if len(found) == 1 and found[0][:2] == (0, len(phrase)) else ""


def glyph(text: str) -> str:
    """The library drawing that best fits a label, or an empty string."""
    from harness.glyphs import GLYPHS

    pending = [head(text)]
    while pending:
        if (key := pending.pop(0)) and (item := CONCEPTS[key]):
            if item.glyph in GLYPHS:
                return item.glyph
            pending.extend(item.parents)
    return ""
