"""The shared vocabulary and the folder exchange with a coding agent."""

from __future__ import annotations

import argparse

import pytest
from pydantic import BaseModel, ConfigDict
from semantics import lexicon, task


@pytest.mark.parametrize(
    ("label", "kind"),
    [
        ("T cells", "t-cell"),
        ("T 细胞", "t-cell"),
        ("癌细胞", "tumor-cell"),
        ("Infected cells", "cell"),
        ("线粒体 2", "mitochondrion"),
        ("Golgi vesicles (golgi apparatus)", "golgi"),
        ("T cell receptor", "t-cell-receptor"),
    ],
)
def test_a_label_names_its_head_noun(label, kind):
    assert lexicon.head(label) == kind


def test_kinds_follow_the_hierarchy():
    assert lexicon.is_a("CD8 cells", "immune-cell")
    assert lexicon.is_a("Tumour cell 3", "cell")
    assert not lexicon.is_a("T cell receptor", "cell")
    assert not lexicon.is_a("Contour 001", "cell")
    assert not lexicon.head("cars parked near a rater")


def test_specialized_motifs_do_not_change_related_subjects():
    for label, key in [
        ("肺", "lung"),
        ("肺泡", "alveoli"),
        ("phospholipid bilayer", "lipid-bilayer"),
        ("messenger RNA", "mrna"),
        ("transcript", "rna"),
        ("质粒", "plasmid"),
        ("淋巴结", "lymph-node"),
    ]:
        assert lexicon.glyph(label) == key
    assert lexicon.is_a("plasmid", "dna")
    assert not lexicon.is_a("spleen", "lymph-node")


def test_every_parent_exists_and_every_glyph_resolves_to_a_drawing():
    from harness.glyphs import GLYPHS

    for item in lexicon.CONCEPTS.values():
        assert set(item.parents) <= lexicon.CONCEPTS.keys(), item.id
        assert (g := lexicon.glyph(item.label)) == "" or g in GLYPHS


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    names: list[str]


def question(**data):
    return task.Task(
        "demo",
        "Name the parts.",
        data or {"a": 1},
        Answer,
        (task.Picture("p.png", b"png"),),
    )


def test_a_folder_reply_is_bound_to_its_question(tmp_path):
    one = question()
    task.export(one, tmp_path / "ask")
    (tmp_path / "ask/reply.json").write_text(
        '```json\n{"names": ["Nucleus"]}\n```', encoding="utf8"
    )
    assert task.collect(one, tmp_path / "ask").names == ["Nucleus"]
    with pytest.raises(task.ModelError, match="different input"):
        task.collect(question(a=2), tmp_path / "ask")


def test_a_reply_cannot_add_fields_or_choose_a_provider():
    with pytest.raises(task.ModelError):
        question().read('{"names": [], "path": "M0 0"}')
    with pytest.raises(task.ModelError):
        task.ask(question(), "")


def test_picture_instructions_and_bad_task_files(tmp_path):
    from dataclasses import replace

    original = question()
    revised = replace(original, pictures=(task.Picture("p.png", b"png", "Crop 1"),))
    assert original.digest != revised.digest
    folder = tmp_path / "request"
    task.export(original, folder)
    (folder / "reply.json").write_text('{"names": []}', encoding="utf8")
    for bad in ("[]", "{", "null"):
        (folder / "task.json").write_text(bad, encoding="utf8")
        with pytest.raises(task.ModelError, match="Export the task again"):
            task.collect(original, folder)


def test_the_three_options_exclude_each_other(tmp_path):
    parser = argparse.ArgumentParser()
    task.add_arguments(parser)
    assert not task.requested(parser.parse_args([]))
    with pytest.raises(SystemExit):
        parser.parse_args(["--ask", str(tmp_path / "a"), "--model", "codex"])
