"""Revision, restore, redo, drift and transactional persistence."""

from pathlib import Path

import pytest
from test_object_edits import sample


def test_history_forks_without_overwriting_a_previous_delivery(tmp_path: Path) -> None:
    from studio.document import load_scene
    from studio.history import active, index, restore, start, update
    from studio.language import parse

    folder = tmp_path / "work"
    sheet = sample()
    start(folder, sheet)
    v2 = update(folder, parse(sheet, "将第一个受体改为红色"), expected=1)
    assert v2.head == 2
    assert load_scene(folder).get("receptor-1").marks[0].fill == "CA432D"
    restore(folder, "undo")
    assert active(folder) == sheet
    restore(folder, "redo")
    assert active(folder).graph.layers[0].marks[0].fill == "CA432D"
    restore(folder, 1)
    update(folder, parse(sheet, "将标题向右移 10"), expected=1)
    assert index(folder).head == 3
    assert len(index(folder).items) == 3
    restore(folder, 2)
    assert active(folder).graph.layers[0].marks[0].fill == "CA432D"


def test_rejects_stale_edit_and_corrupted_revision(tmp_path: Path) -> None:
    from studio.history import active, index, start, update
    from studio.language import parse

    folder = tmp_path / "rev"
    sheet = sample()
    start(folder, sheet)
    request = parse(sheet, "删除标题")
    update(folder, request, expected=1)
    with pytest.raises(ValueError, match="changed"):
        update(folder, request, expected=1)
    assert index(folder).head == 2
    (folder / "revisions/000002/graph.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="modified"):
        active(folder)


def test_destination_and_locked_edit_remain_untouched(tmp_path: Path) -> None:
    from studio.history import index, start, update
    from studio.language import parse

    folder = tmp_path / "rev"
    sheet = sample()
    start(folder, sheet)
    with pytest.raises(FileExistsError):
        start(folder, sheet)
    update(folder, parse(sheet, "lock receptor-2"))
    with pytest.raises(ValueError):
        update(folder, parse(sheet, "删除所有受体"))
    assert index(folder).head == 2
    assert len(list((folder / "revisions").iterdir())) == 2


def test_reopening_verifies_the_same_bytes_that_are_loaded(tmp_path, monkeypatch):
    from collections import OrderedDict

    from studio import history

    folder = tmp_path / "work"
    sheet = sample()
    history.start(folder, sheet)
    monkeypatch.setattr(history, "_graphs", OrderedDict())
    path = history.directory(folder, 1) / "graph.json"
    data = path.read_bytes()
    path.write_bytes(data.replace(b'"title":', b'"title": ', 1))
    with pytest.raises(ValueError, match="modified"):
        history.active(folder)
    assert not history._graphs
    path.write_bytes(data)
    assert history.active(folder) == sheet


def test_recover_published_but_unindexed_revision(tmp_path, monkeypatch):
    from studio import history
    from studio.language import parse

    folder = tmp_path / "work"
    sheet = sample()
    first = history.start(folder, sheet)

    def fail(*_):
        raise OSError("simulated failure")

    with monkeypatch.context() as mp:
        mp.setattr(history, "_point", fail)
        with pytest.raises(OSError, match="simulated"):
            history.update(folder, parse(sheet, "hide receptor-1"))
    assert history.index(folder) == first
    retry = history.update(folder, parse(sheet, "hide receptor-3"), expected=1)
    assert retry.head == 2
    assert history.active(folder).hidden == {"receptor-3"}
    assert len(list((folder / "revisions").glob(".orphan-000002-*/graph.json"))) == 1
