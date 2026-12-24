"""Check the written artwork, not just the requested dimensions."""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from PIL import Image, ImageCms
from pypdf import PdfReader

SCRIPTS = Path(__file__).resolve().parents[1] / "sci-vector" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from harness.exports import DML, PPT, SVG, points_size, svg_text
from harness.scene import Box, Scene


def artwork() -> Scene:
    scene = Scene(163, 93, "Reference & test")
    layer = scene.layer("panel-a", "node", "Reference")
    layer.rect(Box(12, 10, 56, 30), "FF0000", opacity=0.5)
    layer.line([(10, 80), (145, 80)], "174D55", width=1.2)
    layer.text("Control", 79, 60, 8, "123456")
    layer.marks[-1].opacity = 0.8
    return scene


def test_width_override_preserves_legacy_slide_and_svg() -> None:
    scene = artwork()
    assert points_size(scene)[0] == pytest.approx(960)
    assert ET.fromstring(svg_text(scene)).get("width") == "163"
    scene.poster = True
    assert points_size(scene)[0] == pytest.approx(2592)
    assert points_size(scene, width_mm=76.2)[0] == pytest.approx(216)
    assert ET.fromstring(svg_text(scene, width_mm=76.2)).get("width") == "76.2mm"


@pytest.fixture
def bundle(tmp_path: Path) -> Path:
    from publication import Profile, publish

    folder = tmp_path / "out"
    publish(artwork(), folder, Profile(width_mm=84.75, dpi=300))
    return folder


def test_rasters_have_actual_dpi_correct_rounding_and_alpha(bundle: Path) -> None:
    expected = (round(84.75 * 300 / 25.4), round(84.75 * 93 / 163 * 300 / 25.4))
    for name in ("figure.png", "figure.tiff"):
        with Image.open(bundle / name) as image:
            assert image.size == expected
            assert image.info["dpi"] == pytest.approx((300, 300), abs=0.02)
            assert image.info["icc_profile"][16:20] == b"RGB "
            if name.endswith("png"):
                assert image.mode == "RGBA"
                assert image.getpixel((0, 0))[3] == 0
                assert image.getpixel((135, 135))[3] == pytest.approx(128, abs=1)
            else:
                assert image.mode == "RGB"
                assert image.getpixel((0, 0)) == (255, 255, 255)
                assert image.getpixel((135, 135)) == pytest.approx(
                    (255, 127, 127), abs=1
                )
                assert image.tag_v2[259] == 5  # LZW
                assert image.n_frames == 1


def test_live_vector_formats_share_physical_canvas(bundle: Path) -> None:
    mm = (84.75, 84.75 * 93 / 163)
    svg = ET.parse(bundle / "figure.svg").getroot()
    assert svg.get("viewBox") == "0 0 163 93"
    for key, value in zip(("width", "height"), mm, strict=True):
        assert svg.attrib[key].endswith("mm")
        assert float(svg.attrib[key][:-2]) == pytest.approx(value)
    assert svg.findtext(f".//{{{SVG}}}text") == "Control"
    assert svg.find(f".//{{{SVG}}}image") is None
    page = PdfReader(bundle / "figure.pdf").pages[0]
    assert "Control" in page.extract_text()
    assert not page.images.keys()
    assert [float(page.mediabox.width), float(page.mediabox.height)] == pytest.approx(
        [x * 72 / 25.4 for x in mm], abs=0.001
    )
    assert b"/FontFile2" in (bundle / "figure.pdf").read_bytes()
    scale = mm[0] * 72 / 25.4 / 163
    ops = page.get_contents().operations
    assert any(
        op == b"Tf" and float(args[1]) == pytest.approx(8 * scale, abs=0.001)
        for args, op in ops
    )
    assert any(
        op == b"w" and float(args[0]) == pytest.approx(1.2 * scale, abs=0.001)
        for args, op in ops
    )
    ns = {"p": PPT, "a": DML}
    with ZipFile(bundle / "figure.pptx") as file:
        pres = ET.fromstring(file.read("ppt/presentation.xml"))
        slide = ET.fromstring(file.read("ppt/slides/slide1.xml"))
    size = pres.find("p:sldSz", ns)
    assert size is not None
    assert [int(size.attrib[k]) for k in ("cx", "cy")] == pytest.approx(
        [x * 36000 for x in mm], abs=1
    )
    assert slide.find(".//p:pic", ns) is None
    assert len(slide.findall(".//a:custGeom", ns)) == 2
    assert slide.findtext(".//a:t", namespaces=ns) == "Control"
    alpha = slide.find(".//a:rPr/a:solidFill/a:srgbClr/a:alpha", ns)
    assert alpha is not None and alpha.get("val") == "80000"
    run = slide.find(".//a:rPr", ns)
    stroke = slide.find(".//a:ln[@w]", ns)
    assert run is not None and int(run.attrib["sz"]) == round(100 * 8 * scale)
    assert stroke is not None and int(stroke.attrib["w"]) == round(12700 * 1.2 * scale)


def test_reproducibility_and_input_protection(tmp_path: Path) -> None:
    from publication import Profile, publish

    scene = artwork()
    original = deepcopy(scene)
    first, second = tmp_path / "first", tmp_path / "second"
    result = publish(scene, first, Profile())
    assert scene == original
    assert result == json.loads((first / "report.json").read_text("utf8"))
    assert "Reference" in result["caption"] and "Author draft" in result["caption"]
    assert "Reference & test" in (first / "caption.txt").read_text("utf8")
    assert "DPI" in (first / "report.md").read_text("utf8")
    assert result == publish(scene, second, Profile())
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes(), path.name
    empty = tmp_path / "empty"
    empty.mkdir()
    for path in (first, first / "figure.png", tmp_path, empty):
        with pytest.raises(FileExistsError):
            publish(scene, path, Profile())
    assert (first / "figure.png").read_bytes() == (second / "figure.png").read_bytes()


def test_author_labels_remain_plain_text_in_report(tmp_path: Path) -> None:
    from publication import Profile, publish

    scene = artwork()
    scene.layers[0].marks[-1].text = "![image](https://example.org/x)"
    folder = tmp_path / "proof"
    result = publish(scene, folder, Profile(min_font_pt=15))
    assert "![image]" in json.dumps(result)
    assert "![image]" not in (folder / "report.md").read_text("utf8")
    assert {"Pillow", "reportlab", "resvg_py", "python-pptx"} <= result[
        "versions"
    ].keys()


def test_unmanaged_cmyk_is_explicit_and_does_not_relabel_png(tmp_path: Path) -> None:
    from publication import Profile, publish

    folder = tmp_path / "cmyk"
    report = publish(artwork(), folder, Profile(color_mode="CMYK", dpi=150))
    assert "unmanaged_cmyk" in {issue["code"] for issue in report["issues"]}
    with Image.open(folder / "figure.tiff") as tiff:
        assert tiff.mode == "CMYK" and not tiff.info.get("icc_profile")
        assert tiff.getpixel((0, 0)) == (0, 0, 0, 0)
    with Image.open(folder / "figure.png") as png:
        assert png.mode == "RGBA"
        assert png.info["icc_profile"][16:20] == b"RGB "


def test_cmyk_rejects_wrong_or_missing_icc_without_partial_files(
    tmp_path: Path,
) -> None:
    from publication import Profile, publish

    rgb = tmp_path / "wrong.icc"
    rgb.write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    folder = tmp_path / "out"
    for file in (rgb, tmp_path / "absent.icc"):
        with pytest.raises((OSError, ValueError)):
            publish(artwork(), folder, Profile(color_mode="CMYK", icc_path=file))
        assert not folder.exists()


def test_cmyk_icc_transform_embeds_exact_profile(tmp_path: Path) -> None:
    from publication import Profile, publish

    icc = Path("C:/Windows/System32/spool/drivers/color/CoatedFOGRA39.icc")
    if not icc.is_file():
        pytest.skip("A local CMYK output profile is needed to exercise LittleCMS.")
    folder = tmp_path / "managed"
    result = publish(artwork(), folder, Profile(color_mode="CMYK", icc_path=icc))
    assert "unmanaged_cmyk" not in {issue["code"] for issue in result["issues"]}
    assert str(icc.parent) not in json.dumps(result)
    with Image.open(folder / "figure.tiff") as tiff:
        assert tiff.mode == "CMYK"
        assert tiff.info["icc_profile"] == icc.read_bytes()
        assert tiff.getpixel((135, 135)) != (0, 128, 128, 0)


def test_mixed_script_text_is_visible_and_extractable(tmp_path: Path) -> None:
    from harness.scene import typeface
    from publication import Profile, publish

    try:
        typeface("cjk", False)
    except (OSError, ValueError):
        pytest.skip("No CJK typeface is installed.")
    scene = Scene(800, 420, "Mixed scripts")
    layer = scene.layer("panel", "node", "Cells")
    strings = ["细胞 β-2", "Lymphocyte α", "µm · 10²"]
    for i, text in enumerate(strings):
        layer.text(text, 400, 90 + 110 * i, 30, "152F43")
    folder = tmp_path / "paper"
    report = publish(scene, folder, Profile())
    pdf = PdfReader(folder / "figure.pdf").pages[0]
    if any(issue["code"] == "pdf_fallback" for issue in report["issues"]):
        assert report["status"] == "review"
    else:
        assert pdf.extract_text().splitlines() == strings
    with Image.open(folder / "figure.png") as image:
        for i in range(3):
            y = round((90 + i * 110) * image.height / scene.h)
            with image.crop((0, y - 36, image.width, y + 36)) as row:
                assert row.getbbox() is not None
