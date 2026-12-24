"""Local starting points for print artwork. Never fetch rules while exporting."""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal, NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class PublicationError(ValueError):
    """The requested artwork cannot be represented safely."""


class Journal(NamedTuple):
    """One publisher's rules for final artwork, with the page they came from."""

    name: str
    widths: dict[str, tuple[str, float]]
    rules: dict[str, JsonValue]
    dpi: tuple[int, int | None]
    note: str


JOURNALS: Final[dict[str, Journal]] = {
    "nature": Journal(
        "Nature main figure",
        {"single": ("single column", 89.0), "double": ("double column", 183.0)},
        {
            "dpi": 450,
            "min_font_pt": 5.0,
            "max_font_pt": 7.0,
            "max_height_mm": 170.0,
            "sources": [
                "https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/",
                "https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/",
            ],
        },
        (300, None),
        "Nature main figures use 89 or 183 mm width and at most 170 mm height. "
        "Check 5–7 pt text and 8 pt bold lowercase panel letters manually. "
        "Supply editable vector artwork. The 450 DPI setting is for raster copies.",
    ),
    "cell": Journal(
        "Cell Press",
        {
            "single": ("1 column", 85.0),
            "middle": ("1.5 columns", 114.0),
            "double": ("full width", 174.0),
        },
        {
            "dpi": 300,
            "min_font_pt": 6.0,
            "max_font_pt": 8.0,
            "min_line_pt": 0.5,
            "max_height_mm": 200.0,
            "sources": ["https://www.cell.com/information-for-authors/figure-guidelines"],
        },
        (300, None),
        "Cell Press asks for Arial at 6–8 pt, 0.5–1.5 pt lines and RGB. Do not use red and "
        "green together. Black-and-white art needs 500 DPI and line art 1000 DPI. Chem, "
        "Matter, iScience and STAR Protocols use other widths.",
    ),
    "science-advances": Journal(
        "Science Advances",
        {"single": ("1 column", 90.0), "double": ("2 columns", 184.0)},
        {
            "dpi": 300,
            "min_font_pt": 6.0,
            "sources": [
                "https://www.science.org/cms/asset/a720088d-4243-48fb-92d8-14a24f180a0f/sciadv_guide_to_preparing_figures_2026.pdf"
            ],
        },
        (300, None),
        "Science Advances gives 8 pt as the default label size and 6 pt as the minimum. "
        "Line art needs 1200 DPI. A figure narrower than two columns should stay within 144 mm.",
    ),
    "pnas": Journal(
        "PNAS",
        {
            "single": ("1 column", 87.0),
            "middle": ("1.5 columns", 114.0),
            "double": ("2 columns", 178.0),
        },
        {
            "dpi": 300,
            "min_font_pt": 6.0,
            "max_font_pt": 12.0,
            "max_height_mm": 225.0,
            "sources": ["https://www.pnas.org/pb-assets/authors/digitalart-1675347574760.pdf"],
        },
        (300, None),
        "PNAS suggests 6–8 pt text and allows 6–12 pt after reduction. The 225 mm height is "
        "a recommendation that leaves room for the legend. Vector files are preferred.",
    ),
    "acs": Journal(
        "ACS",
        {"single": ("single column", 84.6), "double": ("double column", 177.8)},
        {
            "dpi": 600,
            "min_font_pt": 4.5,
            "min_line_pt": 0.5,
            "max_height_mm": 232.8,
            "sources": ["https://researcher-resources.acs.org/publish/author_guidelines/pdf?coden=jacs"],
        },
        (300, None),
        "ACS counts the caption in the 660 pt (232.8 mm) maximum depth, 12 pt per line. "
        "Colour art needs 300 DPI, grayscale 600 and black-and-white line art 1200. "
        "Double-column art may be any width from 105.8 to 177.8 mm.",
    ),
    "elsevier": Journal(
        "Elsevier",
        {
            "single": ("single column", 90.0),
            "middle": ("1.5 columns", 140.0),
            "double": ("double column", 190.0),
        },
        {
            "dpi": 500,
            "min_font_pt": 7.0,
            "sources": [
                "https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/artwork-sizing"
            ],
        },
        (300, None),
        "Elsevier asks for 7 pt text and at least 6 pt for subscripts and superscripts. "
        "Combination art needs 500 DPI and line art 1000 DPI. Check the journal's own guide.",
    ),
    "elife": Journal(
        "eLife",
        {"column": ("minimum width", 100.0), "page": ("full page width", 200.0)},
        {
            "dpi": 300,
            "sources": ["https://elife-rp.msubmit.net/html/elife-rp_author_instructions.html"],
        },
        (300, None),
        "eLife asks for RGB, at least 300 DPI, a minimum width of 10 cm and 20 cm for a figure "
        "as wide as the page. A PDF has to contain vector art. The 7 pt text limit here is ours.",
    ),
    "frontiers": Journal(
        "Frontiers",
        {"single": ("one column", 85.0), "double": ("two columns", 180.0)},
        {
            "dpi": 300,
            "min_font_pt": 8.0,
            "min_line_pt": 2.0,
            "sources": ["https://www.frontiersin.org/guidelines/author-guidelines"],
        },
        (300, None),
        "Frontiers asks for 8 pt text, lines no smaller than 2 pt, 300 DPI and RGB. "
        "Submit TIFF or JPEG. EPS is accepted after acceptance.",
    ),
    "jcb": Journal(
        "Journal of Cell Biology",
        {"page": ("full width", 175.0)},
        {
            "dpi": 600,
            "min_font_pt": 5.0,
            "min_line_pt": 0.5,
            "max_height_mm": 228.0,
            "sources": ["https://rupress.org/jcb/pages/fig-vid-guidelines"],
        },
        (300, None),
        "JCB asks for 8 pt text, 5 pt only for subscripts and superscripts, and 0.5–1 pt lines. "
        "Art that mixes photographs with lettering needs 600 DPI and line art 1000 DPI.",
    ),
    "plos": Journal(
        "PLOS ONE",
        {"column": ("text column TIFF", 132.0), "page": ("full width TIFF", 190.5)},
        {
            "dpi": 600,
            "min_font_pt": 8.0,
            "max_font_pt": 12.0,
            "max_height_mm": 222.3,
            "sources": ["https://journals.plos.org/plosone/s/figures"],
        },
        (300, 600),
        "PLOS ONE TIFF checks use the canvas including whitespace. Verify cropped content, "
        "8–12 pt Arial, Times or Symbol, figure naming (Fig1.tif etc.) and manuscript captions.",
    ),
}
PRESETS: Final[dict[str, dict[str, JsonValue]]] = {
    "single": {"label": "Generic single column", "width_mm": 85.0},
    "double": {"label": "Generic double column", "width_mm": 180.0},
    **{
        f"{key}-{size}": {**j.rules, "label": f"{j.name}, {label}", "width_mm": width}
        for key, j in JOURNALS.items()
        for size, (label, width) in j.widths.items()
    },
}


def journal(profile_id: str) -> Journal | None:
    return JOURNALS.get(profile_id.rpartition("-")[0])


class Profile(BaseModel):
    """Dimensions refer to the complete canvas. Only TIFF can be CMYK."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    id: str = "custom"
    label: str = Field(default="Custom print settings", min_length=1, max_length=160)
    sources: tuple[str, ...] = ()
    width_mm: float = Field(default=85.0, ge=25.4, le=1422.4)
    max_height_mm: float | None = Field(default=None, gt=0)
    dpi: int = Field(default=300, ge=72, le=2400, strict=True)
    color_mode: Literal["RGB", "CMYK"] = "RGB"
    icc_path: Path | None = None
    min_font_pt: float = Field(default=7.0, gt=0, le=400)
    max_font_pt: float | None = Field(default=None, gt=0, le=400)
    min_line_pt: float = Field(default=0.25, gt=0, le=100)
    min_contrast: float = Field(default=4.5, ge=1, le=21)
    min_cvd_delta_e: float = Field(default=15.0, ge=0, le=100)

    @model_validator(mode="before")
    @classmethod
    def apply_preset(cls, values: dict[str, JsonValue]) -> dict[str, JsonValue]:
        if not isinstance(values, dict) or "id" not in values:
            return values
        name = values["id"]
        if not isinstance(name, str) or (name != "custom" and name not in PRESETS):
            raise PublicationError(f"Unknown publication profile {name!r}.")
        return {**PRESETS.get(name, {}), **values}

    @model_validator(mode="after")
    def check_settings(self) -> Self:
        if self.max_font_pt is not None and self.max_font_pt < self.min_font_pt:
            raise PublicationError("max_font_pt must be at least min_font_pt.")
        if self.icc_path is not None and self.color_mode != "CMYK":
            raise PublicationError(
                "A CMYK output ICC profile requires color_mode=CMYK."
            )
        return self
