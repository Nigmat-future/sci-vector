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
    "kidney": (
        "Kidney",
        "One half, with vessels, pyramids and pelvis",
        r"肾脏?|kidney",
    ),
    "tissue": (
        "Lining tissue",
        "A block of epithelium, stroma and muscle",
        r"上皮|组织块|epitheli|tissue block",
    ),
    "cell": (
        "Animal cell",
        "Cut level, with the organelles in place",
        r"细胞|\bcell\b",
    ),
}
