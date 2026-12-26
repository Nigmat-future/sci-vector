"""Exercise raster colour proofs independently of the Studio and main CLI."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
from figure_tools import colour_proof as proof
from PIL import Image
from publication.colour import _lab
from pypdf import PdfReader


def bars():
    rgb = np.zeros((12, 24, 3), np.uint8)
    rgb[:, :12] = [255, 0, 0]
    rgb[:, 12:] = [0, 149, 0]
    return rgb


def test_srgb_roundtrip_and_grayscale():
    ramp = np.arange(256, dtype=np.uint8)
    assert np.array_equal(proof.encode(proof.DECODE[ramp]), ramp)
    pixels = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255]]], dtype=np.uint8)
    mono = proof.transform(pixels, "grayscale")
    assert mono[0, :, 0].tolist() == [127, 220, 76]
    assert np.array_equal(mono[..., 0], mono[..., 1])
    assert np.array_equal(mono[..., 0], mono[..., 2])


@pytest.mark.parametrize("mode", list(proof._CVD))
def test_neutrals_and_publication_matrix(mode):
    rgb = np.array(
        [[[0, 0, 0], [255, 255, 255], [128, 128, 128], [220, 15, 64]]], dtype=np.uint8
    )
    new = proof.transform(rgb, mode)
    assert np.array_equal(rgb[0, :3], new[0, :3])
    transformed = np.asarray(proof._CVD[mode]) @ proof.DECODE[rgb[0, 3]]
    assert np.array_equal(new[0, 3], proof.encode(transformed))


def test_lab_matches_reference():
    rgb = np.array(
        [[[0, 0, 0], [255, 255, 255], [82, 131, 250], [103, 24, 72]]], dtype=np.uint8
    )
    linear = proof.DECODE[rgb]
    expected = np.array([_lab(tuple(float(v) for v in colour)) for colour in linear[0]])
    np.testing.assert_allclose(proof.lab(linear)[0], expected, atol=5e-5)


def test_boundary_coordinates_and_luminance():
    rgb = bars()
    views, result = proof.analyse(rgb)
    assert result["eligible_pairs"] == 12 * proof.GAP
    assert result["modes"]["original"]["lost_pairs"] == 0
    assert result["modes"]["grayscale"]["lost_percent"] == 100
    assert result["modes"]["original"]["relative_luminance"]["p05"] == pytest.approx(
        0.2126, abs=0.002
    )
    loss = result["modes"]["grayscale"]["largest_loss"]
    assert loss["before_rgb"] == ["#FF0000", "#009500"]
    (x, y), (u, v) = loss["xy"]
    assert y == v and u - x == proof.GAP and x < 12 <= u
    assert loss["after_delta_e76"] < 1
    assert tuple(views) == (*proof.MODES, "map")
    assert result["marked_pixels"] == int(
        np.sum(np.all(np.asarray(views["map"]) == [211, 52, 26], axis=-1))
    ), "Map should cover CVD endpoints only"


def test_red_green_confusion_is_spatially_localised():
    rgb = bars()
    rgb[:, 12:] = [0, 160, 0]
    views, result = proof.analyse(rgb)
    assert result["modes"]["deuteranopia"]["lost_percent"] == 100
    marked = np.all(np.asarray(views["map"]) == [211, 52, 26], axis=-1)
    assert (
        marked[:, 9:15].all() and not marked[:, :9].any() and not marked[:, 15:].any()
    )
    assert result["marked_pixels"] == 72


@pytest.mark.parametrize("size", [(1, 1), (2, 3), (20, 40)])
def test_flat_or_tiny_is_not_a_pass(size):
    _, result = proof.analyse(np.full((*size, 3), 255, np.uint8))
    assert result["eligible_pairs"] == 0
    assert result["marked_pixels"] == 0
    assert all(
        m["lost_percent"] is None and "largest_loss" not in m
        for m in result["modes"].values()
    )
    json.dumps(result, allow_nan=False)


def test_alpha_and_profile(tmp_path):
    image = Image.new("RGBA", (5, 5), (0, 200, 90, 0))
    image.putpixel((1, 1), (255, 0, 0, 128))
    image.save(tmp_path / "a.png", icc_profile=proof.srgb())
    rgb, meta = proof.read_png(tmp_path / "a.png", "0000FF")
    assert meta["colour_management"] == "ICC to sRGB" and meta["transparent_pixels"]
    assert rgb[0, 0].tolist() == [0, 0, 255]
    assert rgb[1, 1].tolist() == [128, 0, 127]


def test_reject_animated_and_high_depth_grayscale(tmp_path):
    frame = Image.new("RGB", (8, 8), "white")
    frame.save(
        tmp_path / "clip.png",
        save_all=True,
        append_images=[Image.new("RGB", (8, 8), "red")],
    )
    with pytest.raises(ValueError, match="static PNG"):
        proof.read_png(tmp_path / "clip.png", "FFFFFF")
    Image.fromarray(np.full((8, 8), 1024, dtype=np.uint16)).save(tmp_path / "raw.png")
    with pytest.raises(ValueError, match="8-bit display"):
        proof.read_png(tmp_path / "raw.png", "FFFFFF")


def test_heading_keeps_identifiers_and_fits_long_titles():
    assert proof.heading("mRNA tRNA", 3)[0] == "mRNA tRNA"
    title, face = proof.heading("W" * 255, 1)
    assert face.getlength(title) <= 2250
    assert proof.heading("叶绿体", 3)[0] in ("叶绿体", "Figure 3")


def test_print_bundle_and_new_folder_only(tmp_path):
    src = tmp_path / "test-figure.png"
    Image.fromarray(bars()).save(src)
    before = src.read_bytes()
    target = tmp_path / "proof"
    assert (
        proof.main([str(src), "--views", "--paper", "#ffeedd", "-o", str(target)]) == 0
    )
    report = json.loads((target / "report.json").read_text(encoding="utf8"))
    assert report["sheets"][0]["paper_rgb"] == "#FFEEDD"
    assert report["sheets"][0]["proof"] == "proof.png"
    assert report["limitations"]
    assert all((target / f"{m}.png").is_file() for m in (*proof.MODES, "map"))
    with Image.open(target / "proof.png") as page:
        assert page.size == (3508, 2480)
        assert page.info["dpi"][0] == pytest.approx(300, abs=0.01)
    pdf = PdfReader(target / "proof.pdf")
    assert len(pdf.pages) == 1
    assert float(pdf.pages[0].mediabox.width) == pytest.approx(
        297 * 72 / 25.4, abs=0.01
    )
    assert float(pdf.pages[0].mediabox.height) == pytest.approx(
        210 * 72 / 25.4, abs=0.01
    )
    with pytest.raises(FileExistsError):
        proof.build([src], target)
    assert src.read_bytes() == before


def test_archive_and_atomic_rollback(tmp_path):
    src = tmp_path / "archive"
    for name in ("b", "a", ".sv-output-unfinished"):
        folder = src / name
        folder.mkdir(parents=True)
        Image.fromarray(bars()).save(folder / "figure.png")
    target = tmp_path / "sheets"
    data = proof.build([src], target)
    assert [r["title"] for r in data["sheets"]] == ["A", "B"]
    assert all((target / r["proof"]).is_file() for r in data["sheets"])
    assert len(PdfReader(target / "proof.pdf").pages) == 2
    (src / "b/figure.png").write_bytes(b"bad png")
    with pytest.raises(OSError):
        proof.build([src], tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()
    assert not list(tmp_path.glob(".sv-output-*"))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"paper": "NOPE00"},
        {"threshold": math.nan},
        {"threshold": 0},
        {"threshold": 101},
    ],
)
def test_bad_args_do_not_create_output(tmp_path, kwargs):
    with pytest.raises(ValueError):
        proof.build([tmp_path / "missing.png"], tmp_path / "out", **kwargs)
    assert not (tmp_path / "out").exists()
