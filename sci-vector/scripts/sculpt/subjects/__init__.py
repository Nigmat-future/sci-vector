"""Finished scenes. Studio, the brief and `sculpt --list` all read this table."""

# Name: (title, how it is opened, words in a brief that ask for it). The first match wins,
# so a part of a cell comes before the cell.
SUBJECTS = {
    "synapse": (
        "Chemical synapse",
        "Two cells cut flat, one vesicle opening into the gap",
        r"突触|synap(?:se|tic)",
    ),
    "vesicle": (
        "Vesicle",
        "A wedge lifted out of the bilayer",
        r"囊泡|vesicle|liposome|脂质体",
    ),
    "neuron": (
        "Neuron",
        "Cell body opened, with spiny dendrites and a myelinated axon",
        r"神经元|神经细胞|\bneurons?\b|nerve cell",
    ),
    "artery": (
        "Artery wall",
        "Five layers stepped back, from endothelium to adventitia",
        r"动脉|血管壁|\barter(?:y|ies|ial)\b|vessel wall",
    ),
    "alveolus": (
        "Pulmonary alveoli",
        "Two sacs opened in their capillary net",
        r"肺泡|alveol",
    ),
    "kidney": (
        "Kidney",
        "One half, with vessels, pyramids and pelvis",
        r"肾脏?|kidney",
    ),
    "villus": (
        "Intestinal villus",
        "One villus and two crypts split lengthwise",
        r"绒毛|隐窝|\bvill(?:us|i)\b|intestinal crypt",
    ),
    "tissue": (
        "Lining tissue",
        "A block of epithelium, stroma and muscle",
        r"上皮|组织块|epitheli|tissue block",
    ),
    "bacterium": (
        "Gram-negative bacterium",
        "Cut along the rod, with both membranes, nucleoid and plasmid",
        r"细菌|杆菌|bacteri|\be\. ?coli\b",
    ),
    "plant": (
        "Plant cell",
        "Cut level among its neighbours, with chloroplasts and vacuole",
        r"植物细胞|plant cell",
    ),
    "cell": (
        "Animal cell",
        "Cut level, with the organelles in place",
        r"细胞|\bcell\b",
    ),
}
