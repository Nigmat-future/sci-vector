"""Only complete, newly created evidence bundles can become the output."""

import os

import pytest
from harness.delivery import new_output


def test_publish_to_a_new_sibling_and_keep_existing_bundle(tmp_path):
    target = tmp_path / "科研 插画" / "draft"
    with new_output(target) as stage:
        assert stage.parent == target.parent.resolve()
        assert not target.exists()
        (stage / "review.html").write_text("source", encoding="utf8")
    assert not stage.exists()
    with pytest.raises(FileExistsError), new_output(target):
        pytest.fail("An existing directory was accepted.")
    assert (target / "review.html").read_text(encoding="utf8") == "source"


def test_partial_bundle_is_removed_and_a_racing_target_is_preserved(tmp_path):
    target = tmp_path / "paper"
    with pytest.raises(ValueError, match="stop"), new_output(target) as stage:
        (stage / "partial").touch()
        raise ValueError("stop")
    assert not stage.exists() and not target.exists()
    with pytest.raises(FileExistsError), new_output(target) as stage:
        target.mkdir()
        (target / "existing").touch()
    assert not stage.exists() and (target / "existing").exists()


def test_another_directory_at_the_staging_path_is_left_alone(tmp_path):
    target = tmp_path / "review"
    with pytest.raises(OSError, match="changed"), new_output(target) as stage:
        stage.rename(tmp_path / "moved")
        stage.mkdir()
        (stage / "someone-else").touch()
    assert (stage / "someone-else").exists()
    assert not target.exists()


def _directory_link(link, source):
    try:
        link.symlink_to(source, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        # Windows without symlink creation rights still permits a real
        # directory junction. Use it to exercise reparse-point handling.
        import _winapi

        _winapi.CreateJunction(str(source), str(link))


def test_dangling_destination_is_preserved(tmp_path):
    target = tmp_path / "review"
    source = tmp_path / "original"
    source.mkdir()
    _directory_link(target, source)
    source.rename(tmp_path / "moved")
    assert not target.exists()
    with pytest.raises(FileExistsError), new_output(target):
        pytest.fail("A symlink was accepted.")
    assert os.path.lexists(target)


def test_substituted_link_cannot_publish_or_remove_another_folder(tmp_path):
    source = tmp_path / "existing"
    source.mkdir()
    (source / "paper.txt").touch()
    target = tmp_path / "review"
    with pytest.raises(OSError, match="changed"), new_output(target) as stage:
        stage.rename(tmp_path / "moved")
        _directory_link(stage, source)
    assert (source / "paper.txt").exists()
    assert os.path.lexists(stage) and not target.exists()
