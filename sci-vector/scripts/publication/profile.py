"""Local starting points for print artwork. Never fetch rules while exporting."""

from __future__ import annotations

from pathlib import Path
from typing import Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator


class PublicationError(ValueError):
    """The requested artwork cannot be represented safely."""


_NATURE: Final[dict[str, JsonValue]] = {
    "dpi": 450,
    "min_font_pt": 5.0,
    "max_font_pt": 7.0,
    "max_height_mm": 170.0,
    "sources": [
        "https://research-figure-guide.nature.com/figures/building-and-exporting-figure-panels/",
        "https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/",
    ],
}
_PLOS: Final[dict[str, JsonValue]] = {
    "dpi": 600,
    "min_font_pt": 8.0,
    "max_font_pt": 12.0,
    "max_height_mm": 222.3,
    "sources": ["https://journals.plos.org/plosone/s/figures"],
}
PRESETS: Final[dict[str, dict[str, JsonValue]]] = {
    "single": {"label": "Generic single column", "width_mm": 85.0},
    "double": {"label": "Generic double column", "width_mm": 180.0},
    "nature-single": {
        **_NATURE,
        "label": "Nature main figure, single column",
        "width_mm": 89.0,
    },
    "nature-double": {
        **_NATURE,
        "label": "Nature main figure, double column",
        "width_mm": 183.0,
    },
    "plos-column": {
        **_PLOS,
        "label": "PLOS ONE text column TIFF",
        "width_mm": 132.0,
    },
    "plos-page": {
        **_PLOS,
        "label": "PLOS ONE full width TIFF",
        "width_mm": 190.5,
    },
}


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
