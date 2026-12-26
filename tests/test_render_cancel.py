"""Exercise real render and export boundaries without timing assertions."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
import test_workbench
from editions.build import build
from harness import exports, slides
from harness.delivery import new_output
from harness.jobs import checked
from spatial import render
from spatial.examples import EXAMPLES
from studio.jobs import Job, current
from test_export_paths import figure

local = test_workbench.local


@pytest.fixture
def job():
    job = Job(stage="Rendering")
    token = current.set(job)
    try:
        yield job
    finally:
        current.reset(token)


def test_long_path_checks_and_unrelated_threads(job):
    steps = iter(checked(range(9000), 4096))
    assert next(steps) == 0
    job.cancelled = True
    with pytest.raises(ValueError, match="Cancelled"):
        list(steps)
    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(exports.svg_text, figure()).result().startswith("<svg")
    assert job.stage == "Rendering"


def test_parallel_projection_and_paint_share_job(tmp_path, monkeypatch, job):
    model = EXAMPLES["vesicle"]()
    projection = render.Projection(model, draft=True, reuse=True)
    job.cancelled = True
    with pytest.raises(ValueError, match="Cancelled"):
        render.paint_view(projection, model)
    job.cancelled = False
    paint = render.paint_view

    def cancel(*args):
        assert current.get() is job
        job.cancelled = True
        return paint(projection, model)

    monkeypatch.setattr(render, "paint_view", cancel)
    with pytest.raises(ValueError, match="Cancelled"):
        build(
            model,
            tmp_path / "out",
            ["halo", "paper"],
            ["original"],
            workers=2,
            draft=True,
        )
    assert not list(tmp_path.iterdir())


def test_abort_inside_shape_stream_discards_deck(tmp_path, monkeypatch, job):
    slide = tmp_path / "original.pptx"
    exports.write_powerpoint(figure(), slide)
    before = slide.read_bytes()
    copy = slides._copy_slide

    def cancel(*args):
        job.cancelled = True
        copy(*args)
        pytest.fail("The slide stream did not stop")

    monkeypatch.setattr(slides, "_copy_slide", cancel)
    with (
        pytest.raises(ValueError, match="Cancelled"),
        new_output(tmp_path / "out") as stage,
    ):
        slides.write_deck(stage / "book.pptx", "Title", [(slide, "One", "")])
    assert list(tmp_path.iterdir()) == [slide] and slide.read_bytes() == before


def test_cancel_export_during_rasterization(local, tmp_path, monkeypatch):
    import resvg_py

    base = test_workbench.create(local)
    project = tmp_path / base.rsplit("/", 1)[1]
    before = (project / "project.json").read_bytes()
    key = "c" * 32
    status = "/api/jobs/" + key
    ready, resume = Event(), Event()
    raster = resvg_py.svg_to_bytes

    def pause(**kwargs):
        png = raster(**kwargs)
        ready.set()
        assert resume.wait(15)
        return png

    monkeypatch.setattr(resvg_py, "svg_to_bytes", pause)
    monkeypatch.setattr(
        exports, "write_powerpoint", lambda *_: pytest.fail("Continued export")
    )
    body = {
        "expected": 1,
        "recipe": EXAMPLES["vesicle"]().model_dump(mode="json"),
        "finishes": ["halo"],
        "palettes": ["original"],
        "draft": True,
    }
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(
            local.post, base + "/editions/deliver", json=body, headers={"X-SV-Job": key}
        )
        try:
            assert ready.wait(15)
            assert local.get(status).json()["stage"].startswith("Writing original")
            assert local.post(status + "/cancel", json={}).json()["active"]
        finally:
            resume.set()
        result = task.result(timeout=15)
    assert result.status_code == 400 and "Cancelled" in result.text
    assert not local.post(status + "/cancel", json={}).json()["active"]
    assert (project / "project.json").read_bytes() == before
    assert not list((project / "exports").iterdir())
