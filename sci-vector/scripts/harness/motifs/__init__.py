"""Original editable scientific illustrations, in a centered 200-unit square."""

from __future__ import annotations

import math
import re
from importlib import import_module
from typing import TYPE_CHECKING, Literal, get_args

if TYPE_CHECKING:
    from ..scene import Box, Layer

Style = Literal["atlas", "flat", "ink", "wash", "relief"]
STYLES = get_args(Style)

# Public id -> English label, Chinese label, subject module, default pigment.
# Names are explicit so adding artwork cannot change existing selection ids.
_CATALOG = {
    "neuron": ("Neuron", "神经元", "cells", "229B99"),
    "erythrocyte": ("Erythrocyte", "红细胞", "cells", "D94B49"),
    "neutrophil": ("Neutrophil", "中性粒细胞", "cells", "8161A8"),
    "macrophage": ("Macrophage", "巨噬细胞", "cells", "468EBC"),
    "sperm": ("Sperm cell", "精子", "cells", "4785B1"),
    "t-cell": ("T cell", "T 细胞", "immunity", "5B7FC0"),
    "b-cell": ("B cell", "B 细胞", "immunity", "3E9A8B"),
    "nk-cell": ("NK cell", "NK 细胞", "immunity", "C9803F"),
    "dendritic-cell": ("Dendritic cell", "树突状细胞", "immunity", "8E6BAE"),
    "platelet": ("Platelet", "血小板", "immunity", "CB6A78"),
    "virus": ("Enveloped virus", "有包膜病毒", "pathology", "C75648"),
    "bacterium": ("Bacterium", "细菌", "pathology", "3B9893"),
    "tumor-cell": ("Tumor cell", "肿瘤细胞", "pathology", "C76587"),
    "tumor": ("Solid tumor", "实体瘤", "pathology", "BD5366"),
    "organoid": ("Intestinal organoid", "肠类器官", "pathology", "DE8D67"),
    "plant-cell": ("Plant cell", "植物细胞", "botany", "63A278"),
    "stoma": ("Stoma", "气孔", "botany", "379C70"),
    "pollen": ("Pollen grain", "花粉粒", "botany", "E8A036"),
    "leaf-section": ("Leaf section", "叶片横切面", "botany", "60A052"),
    "root-tip": ("Root tip", "根尖", "botany", "C48048"),
    "mitochondrion": ("Mitochondrion", "线粒体", "organelles", "E07342"),
    "chloroplast": ("Chloroplast", "叶绿体", "organelles", "368F65"),
    "golgi": ("Golgi apparatus", "高尔基体", "organelles", "D98251"),
    "nucleus": ("Nucleus", "细胞核", "organelles", "8061A4"),
    "rough-er": ("Rough ER", "粗面内质网", "organelles", "597FBC"),
    "ribosome": ("Ribosome", "核糖体", "ultrastructure", "268E99"),
    "centriole": ("Centriole", "中心粒", "ultrastructure", "D39B3C"),
    "axoneme": ("Axoneme", "纤毛轴丝", "ultrastructure", "438EAB"),
    "chromosome": ("Chromosome", "染色体", "ultrastructure", "765C9E"),
    "synapse": ("Synapse", "突触", "ultrastructure", "2B9995"),
    "epithelium": ("Ciliated epithelium", "纤毛上皮", "tissues", "D8817F"),
    "artery": ("Artery", "动脉", "tissues", "CD5A53"),
    "sarcomere": ("Sarcomere", "肌节", "tissues", "BA6076"),
    "alveoli": ("Alveoli", "肺泡", "tissues", "E68076"),
    "villus": ("Intestinal villus", "小肠绒毛", "tissues", "D97E67"),
    "brain": ("Brain", "脑", "anatomy", "DA877B"),
    "heart": ("Heart", "心脏", "anatomy", "CB5755"),
    "kidney": ("Kidney", "肾脏", "anatomy", "BF5650"),
    "liver": ("Liver", "肝脏", "anatomy", "B55646"),
    "eye": ("Eye section", "眼球剖面", "anatomy", "478CAC"),
    "mouse": ("Laboratory mouse", "实验小鼠", "physiology", "96A4AC"),
    "human": ("Human", "人体", "physiology", "CE8967"),
    "lung": ("Lungs", "肺", "physiology", "DB8078"),
    "stomach": ("Stomach", "胃", "physiology", "D97665"),
    "lymph-node": ("Lymph node", "淋巴结", "physiology", "5FA28E"),
    "trna": ("Transfer RNA", "转运 RNA", "molecules", "249490"),
    "alpha-helix": ("Alpha helix", "α 螺旋", "molecules", "CC645F"),
    "beta-sheet": ("Beta sheet", "β 折叠", "molecules", "D69A37"),
    "phospholipid": ("Phospholipid", "磷脂", "molecules", "308CA0"),
    "nucleosome": ("Nucleosome", "核小体", "molecules", "527CBA"),
    "double-helix": ("DNA double helix", "DNA 双螺旋", "biochemistry", "24877F"),
    "mrna": ("Messenger RNA", "信使 RNA", "biochemistry", "DE8F35"),
    "plasmid": ("Plasmid", "质粒", "biochemistry", "24877F"),
    "enzyme": ("Enzyme", "酶分子", "biochemistry", "5C9A72"),
    "lipid-nanoparticle": (
        "Lipid nanoparticle",
        "脂质纳米颗粒",
        "biochemistry",
        "8576BD",
    ),
    "lipid-bilayer": ("Lipid bilayer", "磷脂双分子层", "membranes", "308CA0"),
    "receptor": ("Receptor dimer", "受体二聚体", "membranes", "8A6DB1"),
    "gpcr": ("GPCR", "G 蛋白偶联受体", "membranes", "3B9384"),
    "ion-channel": ("Ion channel", "离子通道", "membranes", "5479B8"),
    "exosome": ("Exosome", "外泌体", "membranes", "D2866A"),
    "flask": ("Erlenmeyer flask", "锥形瓶", "labware", "279EAB"),
    "petri-dish": ("Petri dish", "培养皿", "labware", "D8933A"),
    "pipette": ("Micropipette", "微量移液器", "labware", "367FAC"),
    "microtube": ("Microtube", "微量离心管", "labware", "399F9D"),
    "well-plate": ("Multiwell plate", "多孔板", "labware", "3286A6"),
    "balance": ("Lab balance", "实验室天平", "instruments", "4784A5"),
    "centrifuge": ("Centrifuge", "离心机", "instruments", "377F9C"),
    "microfluidic-chip": ("Microfluidic chip", "微流控芯片", "instruments", "2B999A"),
    "mri": ("MRI scanner", "磁共振扫描仪", "instruments", "417FB0"),
    "objective": ("Objective lens", "物镜", "instruments", "438D9D"),
    "light-microscope": ("Light microscope", "光学显微镜", "bench", "4682A1"),
    "sequencer": ("DNA sequencer", "测序仪", "bench", "297EA2"),
    "flow-cytometer": ("Flow cytometer", "流式细胞仪", "bench", "337A96"),
    "syringe": ("Syringe", "注射器", "bench", "359FA5"),
    "capsule": ("Capsule", "胶囊", "bench", "C95442"),
    "atom": ("Atom", "原子", "physics", "398BAE"),
    "magnet": ("Magnetic field", "磁场", "physics", "CB5554"),
    "prism": ("Dispersing prism", "色散棱镜", "physics", "4AA2B9"),
    "crystal": ("Crystal lattice", "晶格", "physics", "4774B2"),
    "diffraction": ("Diffraction", "衍射", "physics", "2A909B"),
}


# Subjects that float or drift. Copies of these may face any way.
_LOOSE = {
    "cells",
    "immunity",
    "biochemistry",
    "membranes",
    "organelles",
    "ultrastructure",
    "molecules",
}


def catalog() -> list[dict[str, str]]:
    """Return a fresh, ordered, bilingual inventory, safe to edit or serialize."""
    return [
        {"id": key, "label": label, "zh": zh, "category": category}
        for key, (label, zh, category, _) in _CATALOG.items()
    ]


def check_arrangement(angle: float, count: int) -> None:
    """Reject a turn or a number of copies that no drawing can use."""
    if (
        isinstance(angle, bool)
        or not isinstance(angle, (int, float))
        or not -180 <= angle <= 180
    ):
        raise ValueError("Motif angle must be a number from -180 to 180.")
    if type(count) is not int or not 1 <= count <= 12:
        raise ValueError("Motif count must be an integer from 1 to 12.")


def draw(
    layer: Layer,
    key: str,
    box: Box,
    *,
    style: Style = "atlas",
    color: str | None = None,
    detail: int = 2,
    seed: int = 0,
    angle: float = 0,
    count: int = 1,
) -> None:
    """Append an illustration, preserving the layer and its existing marks.

    The smaller side sets the aspect-preserving scale. Color is a six-digit
    RGB string without '#'. Detail (1–3) controls structural annotations.
    Seed controls local texture, never the global random state.

    Angle turns the subject clockwise in degrees, while the light still falls
    from above. Count (1–12) draws an evenly spaced cluster in the same square.
    """
    from ..glyphs import Artist, palette
    from ._brush import Brush

    if not isinstance(key, str) or key not in _CATALOG:
        raise ValueError(f"Unknown motif {key!r}. See harness.motifs.catalog().")
    if style not in STYLES:
        raise ValueError(
            f"Unknown motif style {style!r}. Choose from {', '.join(STYLES)}."
        )
    if color is not None and (
        not isinstance(color, str) or not re.fullmatch(r"[0-9A-Fa-f]{6}", color)
    ):
        raise ValueError("Motif color must be RRGGBB without '#'.")
    if type(detail) is not int or not 1 <= detail <= 3:
        raise ValueError("Motif detail must be an integer from 1 to 3.")
    if type(seed) is not int:
        raise ValueError("Motif seed must be an integer.")
    if (
        not all(math.isfinite(v) for v in (box.x, box.y, box.w, box.h))
        or min(box.w, box.h) <= 0
    ):
        raise ValueError("A motif needs a finite box with positive width and height.")

    check_arrangement(angle, count)

    _, _, category, pigment = _CATALOG[key]
    # Lazy loading keeps the inventory available to schema and layout tools
    # without initializing any of the rendering backends.
    paint = getattr(import_module("." + category, __name__), key.replace("-", "_"))

    def once(layer, box, turn, seed):
        artist = Artist(layer, box, palette("estuary"))
        brush = Brush(artist, (color or pigment).upper(), style, detail, seed, turn)
        if style == "ink" and color:
            brush.ink = color.upper()
        paint(brush)

    if not angle and count == 1:
        once(layer, box, 0, seed)
        return
    from ._arrange import arrange

    loose = category in _LOOSE or key in {
        "virus",
        "bacterium",
        "tumor-cell",
        "organoid",
        "capsule",
    }
    arrange(layer, box, once, angle=angle, count=count, seed=seed, loose=loose)
