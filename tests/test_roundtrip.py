"""Resolve PowerPoint modifications against a known export, never guess conflicts."""

from pathlib import Path

import pytest
from pptx import Presentation
from pptx.util import Inches
from studio.history import active, directory, index, start, update
from studio.language import parse
from test_object_edits import sample


def hand_edit(path: Path, target: str) -> None:
    deck = Presentation(path)
    obj = next(s for s in deck.slides[0].shapes if s.name.startswith(target + " "))
    obj.left = Inches(4)
    deck.save(str(path))


def test_sync_merges_disjoint_gui_and_office_changes(tmp_path: Path) -> None:
    from studio.delivery import deliver, sync

    project = tmp_path / "project"
    start(project, sample())
    dest = tmp_path / "out"
    deliver(project, dest)
    update(project, parse(active(project), "recolor receptor-3 red"))
    hand_edit(dest / "figure.pptx", "receptor-1")
    sync(project, dest / "figure.pptx")
    assert index(project).head == 3
    assert active(project).objects["receptor-3"].marks[0].fill == "CA432D"
    deck = Presentation(directory(project, 3) / "source.pptx")
    assert deck.slides[0].shapes[0].left == Inches(4)
    assert active(project).objects["edge-1"].source == "receptor-1"


def test_sync_rejects_conflicting_changes_and_keeps_previous_history(
    tmp_path: Path,
) -> None:
    from studio.delivery import deliver, sync

    project = tmp_path / "project"
    start(project, sample())
    dest = tmp_path / "out"
    deliver(project, dest)
    update(project, parse(active(project), "recolor receptor-1 blue"))
    hand_edit(dest / "figure.pptx", "receptor-1")
    with pytest.raises(ValueError, match="receptor-1"):
        sync(project, dest / "figure.pptx")
    assert index(project).head == 2


def test_extract_only_selected_art_and_never_overwrite(tmp_path: Path) -> None:
    from studio.delivery import deliver

    project = tmp_path / "project"
    start(project, sample())
    dest = tmp_path / "one"
    deliver(project, dest, only=("receptor-1",))
    deck = Presentation(dest / "figure.pptx")
    assert len(deck.slides[0].shapes) == 1
    assert deck.slides[0].shapes[0].name.startswith("receptor-1")
    assert deck.slide_width < deck.slide_height
    with pytest.raises(FileExistsError):
        deliver(project, dest)


def test_hidden_layers_can_return_after_sync(tmp_path: Path) -> None:
    from studio.delivery import deliver, sync
    from studio.native import import_slide

    project = tmp_path / "project"
    start(project, sample())
    update(project, parse(active(project), "hide receptor-2"))
    deliver(project, tmp_path / "out")
    deck = tmp_path / "out/figure.pptx"
    hand_edit(deck, "receptor-3")
    sync(project, deck)
    assert active(project).invisible == {"receptor-2", "edge-1"}
    update(project, parse(active(project), "show receptor-2"))
    native = import_slide(directory(project, 4) / "source.pptx")
    assert {"receptor-2", "edge-1"} <= native.objects.keys()


def test_layer_reordering_does_not_override_manual_order(tmp_path: Path) -> None:
    from studio.delivery import deliver, sync

    project = tmp_path / "order"
    start(project, sample())
    dest = tmp_path / "out"
    deliver(project, dest)
    update(project, parse(active(project), "把receptor-1置顶"))
    deck = Presentation(dest / "figure.pptx")
    first = deck.slides[0].shapes[0]._element
    parent = first.getparent()
    parent.remove(first)
    parent.append(first)
    deck.save(str(dest / "figure.pptx"))
    with pytest.raises(ValueError, match="Conflicting"):
        sync(project, dest / "figure.pptx")
