"""One loopback request, with the same evidence and geometry checks as a file."""

import json

import pytest
from harness.sources import extract
from narratives import apply_plan, audit, plan_task
from PIL import Image
from reconstruction.local_reader import read_local
from semantics.task import ModelError, ask


def server(monkeypatch, answer):
    calls = []

    def send(task, provider):
        assert provider == "local"
        calls.append(task)
        return json.dumps(answer)

    monkeypatch.setattr("semantics.providers.send", send)
    return calls


def test_normalized_boxes_on_the_original_canvas(monkeypatch):
    boxes = [
        ("Object", [100, 100, 300, 500]),
        ("Similar", [101, 100, 300, 500]),
        ("Reversed", [200, 150, 100, 300]),
        ("Empty", [200, 100, 200, 100]),
        ("Figure", [0, 0, 999, 999]),
        ("IMAGE.JPG", [450, 100, 990, 980]),
        ("Inside", [170, 180, 240, 300]),
    ]
    calls = server(
        monkeypatch, {"objects": [{"name": n, "bbox_2d": b} for n, b in boxes]}
    )
    reply = read_local(Image.new("RGB", (400, 250)), [1600, 1000])
    assert len(calls) == 1 and len(calls[0].pictures) == 1
    assert [item.name for item in reply.parts] == ["Object", "Inside"]
    assert [tuple(p) for p in reply.parts[0].outline] == [
        (160, 100),
        (480, 100),
        (480, 500),
        (160, 500),
    ]
    assert len(reply._skipped) == 5


def test_no_retry_or_clipping_out_of_range_boxes(monkeypatch):
    calls = server(
        monkeypatch, {"objects": [{"name": "A", "bbox_2d": [0, 0, 2000, 20]}]}
    )
    with pytest.raises(ModelError, match="bbox_2d"):
        read_local(Image.new("RGB", (64, 64)), [64, 64])
    assert len(calls) == 1


def test_local_citations_are_recovered_from_the_source(monkeypatch):
    source = extract(idea="AA activates BB. BB inhibits CC.")
    one = {"sentence": 1, "subject": "AA", "verb": "activates", "target": "BB"}
    two = {"sentence": 2, "subject": "BB", "verb": "inhibits", "target": "CC"}
    calls = server(monkeypatch, {"relations": [one, two, two]})
    spec, _ = apply_plan(source, ask(plan_task(source), "local"))
    assert len(calls) == 1 and calls[0].name == "narratives.relations"
    assert [e.quote for e in spec.relations] == ["AA activates BB.", "BB inhibits CC."]
    assert [e.ref for e in spec.relations] == ["idea", "idea"]
    assert spec.relations[0].target == spec.relations[1].source


@pytest.mark.parametrize(
    "override",
    [
        {"sentence": 3},
        {"subject": "ZZ"},
        {"verb": "inhibits"},
        {"subject": "BB", "target": "AA"},
    ],
)
def test_local_reader_cannot_bypass_review(monkeypatch, override):
    source = extract(idea="AA activates BB.")
    item = {"sentence": 1, "subject": "AA", "verb": "activates", "target": "BB"}
    calls = server(monkeypatch, {"relations": [item | override]})
    if "sentence" in override:
        with pytest.raises(ModelError, match="missing sentence"):
            ask(plan_task(source), "local")
    else:
        spec, _ = apply_plan(source, ask(plan_task(source), "local"))
        issues = audit(spec, source)["objects"]["edge-1"]["issues"]
        assert any(i["severity"] != "info" for i in issues)
    assert len(calls) == 1
