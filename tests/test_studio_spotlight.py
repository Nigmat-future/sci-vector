"""The spotlight switch in Studio changes what is shown, never the saved colours."""

import re
from io import BytesIO
from zipfile import ZipFile

import pytest
import test_workbench
from structures.looks import LOOKS
from structures.poster import spot
from structures.spotlight import COLOR
from test_structures import cif, rod

local = test_workbench.local


def draw(app, look="cutout"):
    """A rod and its copy, drawn by Studio."""
    reply = app.post(f"/api/import?kind=cif&look={look}", content=cif(rod()).encode())
    assert reply.status_code == 200, reply.text[:300]
    return reply.json()


def nodes(doc):
    return [o["id"] for o in doc["objects"] if o["role"] == "node"]


def edit(app, doc, *steps, code=200, **more):
    body = {"expected": doc["revision"], "steps": steps, **more}
    reply = app.post(f"/api/projects/{doc['key']}/edit", json=body)
    assert reply.status_code == code, reply.text[:300]
    return reply.json()


def art(app, doc):
    return app.get(f"/api/projects/{doc['key']}/art").text


def paints(svg):
    """The colours of every layer, by layer ID."""
    layers = re.findall(r'<g id="([^"]+)".*?</g>', svg, re.DOTALL)
    bodies = re.findall(r'<g id="[^"]+".*?</g>', svg, re.DOTALL)
    return {
        k: re.findall(r"#[0-9A-Fa-f]{6}", v)
        for k, v in zip(layers, bodies, strict=True)
    }


def vivid(colors):
    return max(
        max(rgb) - min(rgb) for rgb in (bytes.fromhex(c.lstrip("#")) for c in colors)
    )


@pytest.mark.parametrize("look", LOOKS)
def test_switch_greys_the_rest_and_restores_every_colour(local, look):
    doc = draw(local, look)
    before = art(local, doc)
    first, *others = nodes(doc)
    assert doc["spotlight"] == []
    doc = edit(local, doc, {"op": "spotlight", "ids": [first]})
    shown = paints(art(local, doc))
    assert first in doc["spotlight"]
    dark = [k for k in others if k not in doc["spotlight"]]
    if look == "poster":
        # The page is saturated, so parts out of focus take its hue instead.
        out, lit = ({"#" + c for c in side} for side in zip(*spot("FF3B1D").values()))
        assert set(shown[first]) <= lit and all(set(shown[k]) <= out for k in dark)
    else:
        assert vivid(shown[first]) > 90 and all(vivid(shown[k]) < 40 for k in dark)
    # The picture on screen, the reported colours and the exports agree.
    colors = {o["id"]: "#" + o["color"] for o in doc["objects"]}
    assert all(colors[k] in v for k, v in shown.items() if k in nodes(doc))
    doc = edit(local, doc, {"op": "spotlight-off", "ids": doc["spotlight"]})
    assert doc["spotlight"] == [] and art(local, doc) == before


def test_darkfield_lights_a_subject_in_every_section(local):
    doc = draw(local, "darkfield")
    groups = {o["group"] for o in doc["objects"] if o["role"] == "node"}
    assert groups == {"Test rod, section"}
    doc = edit(local, doc, {"op": "spotlight", "ids": nodes(doc)[:1]})
    assert doc["spotlight"] == sorted(nodes(doc)) and len(nodes(doc)) > 2


def test_spotlight_moves_with_the_figure(local):
    doc = draw(local)
    a, b = nodes(doc)
    doc = edit(local, doc, {"op": "spotlight", "ids": [a]}, partial=True)
    assert set(doc["changed"]) == {a, b} == set(paints(doc["delta"]))
    # Only the shown colours of a moved part travel to the browser.
    doc = edit(local, doc, {"op": "move", "ids": [b], "dx": 9}, partial=True)
    assert list(paints(doc["delta"])) == [b] and vivid(paints(doc["delta"])[b]) < 40
    doc = edit(local, doc, {"op": "duplicate", "ids": [a]})
    assert doc["spotlight"] == [a, a + "-copy-1"]
    doc = edit(local, doc, {"op": "spotlight", "ids": [b]})
    shown = paints(art(local, doc))
    assert vivid(shown[b]) > 90 > vivid(shown[a])
    # Without its part the spotlight goes out.
    doc = edit(local, doc, {"op": "delete", "ids": [b]})
    assert doc["spotlight"] == [] and vivid(paints(art(local, doc))[a]) > 40


def test_a_chosen_colour_stays_in_the_spotlight(local):
    doc = draw(local)
    a, b = nodes(doc)
    doc = edit(local, doc, {"op": "spotlight", "ids": [a]})
    assert "#2459B6" not in paints(art(local, doc))[a]
    refused = edit(
        local, doc, {"op": "recolor", "ids": [b], "color": "2459B6"}, code=400
    )
    assert "Move the spotlight" in refused["detail"]
    doc = edit(local, doc, {"op": "recolor", "ids": [a], "color": "2459B6"})
    assert "#2459B6" in paints(art(local, doc))[a]
    doc = edit(local, doc, {"op": "spotlight", "ids": [b]})
    assert vivid(paints(art(local, doc))[a]) < 40
    doc = edit(local, doc, {"op": "spotlight-off", "ids": [b]})
    assert "#2459B6" in paints(art(local, doc))[a]


def test_artwork_from_the_library_joins_the_spotlight(local):
    doc = draw(local, "poster")
    home = f"/api/projects/{doc['key']}"
    doc = local.post(
        home + "/add", json={"expected": 1, "item": {"key": "neuron"}}
    ).json()
    plain = paints(art(local, doc))["neuron-1"]
    doc = edit(local, doc, {"op": "spotlight", "ids": nodes(doc)[:1]})
    assert vivid(paints(art(local, doc))["neuron-1"]) < vivid(plain)
    doc = edit(local, doc, {"op": "spotlight", "ids": ["neuron-1"]})
    assert paints(art(local, doc))["neuron-1"] == plain


def test_typed_commands_switch_it(local):
    doc = draw(local)
    a, b = nodes(doc)
    for on, off in (
        ("spotlight this", "turn off the spotlight"),
        ("聚焦它", "取消聚焦"),
    ):
        plan = edit(local, doc, prompt=on, selection=[a], preview=True)
        assert plan["steps"] == [{"op": "spotlight", "ids": [a]}]
        assert vivid(paints(plan["delta"])[b]) < 40
        doc = edit(local, doc, prompt=on, selection=[a])
        assert doc["spotlight"] == [a]
        doc = edit(local, doc, prompt=off)
        assert doc["spotlight"] == []
    assert "already off" in edit(local, doc, prompt="spotlight off", code=400)["detail"]


def test_only_structures_have_the_switch(local):
    doc = local.post("/api/new", json={"kind": "sample"}).json()
    assert doc["spotlight"] is None
    step = {"op": "spotlight", "ids": ["receptor-1"]}
    assert "structure file" in edit(local, doc, step, code=400)["detail"]
    doc = draw(local, "poster")
    page = next(o["id"] for o in doc["objects"] if o["role"] != "node")
    step = {"op": "spotlight", "ids": [page]}
    assert "parts of the molecule" in edit(local, doc, step, code=400)["detail"]


def test_export_and_powerpoint_keep_what_was_shown(local):
    from pptx import Presentation

    doc = draw(local)
    a, b = nodes(doc)
    home = f"/api/projects/{doc['key']}"
    doc = edit(local, doc, {"op": "spotlight", "ids": [a]})
    shown = paints(art(local, doc))

    def export(**options):
        body = {"expected": doc["revision"], "mode": "office", **options}
        reply = local.post(home + "/deliver", json=body)
        assert reply.status_code == 200, reply.text[:300]
        return ZipFile(BytesIO(local.get(reply.json()["zip"]).content))

    with export() as pack:
        assert paints(pack.read("figure.svg").decode()) == shown
        deck = Presentation(BytesIO(pack.read("figure.pptx")))
    with export(only=[a]) as pack:
        assert paints(pack.read("figure.svg").decode()) == {a: shown[a]}
    detail = {"expected": doc["revision"], "only": [a], "detail": {}}
    plate = paints(local.post(home + "/detail", json=detail).text)
    assert plate["detail-" + a] == shown[a] == plate[a]

    # A part moved in PowerPoint comes back. The others keep the shown colours.
    part = next(s for s in deck.slides[0].shapes if s.name.startswith(b + " "))
    part.left += 200000
    edited = BytesIO()
    deck.save(edited)
    off = edit(local, doc, {"op": "spotlight-off", "ids": [a]})
    late = local.post(
        f"{home}/sync?expected={off['revision']}", content=edited.getvalue()
    )
    assert late.status_code == 400 and "Export the figure again" in late.text
    doc = local.post(
        home + "/jump", json={"expected": off["revision"], "target": "undo"}
    ).json()
    merged = local.post(
        f"{home}/sync?expected={doc['revision']}", content=edited.getvalue()
    )
    assert merged.status_code == 200, merged.text[:300]
    merged = merged.json()
    assert merged["native"] and merged["spotlight"] is None
    assert merged["changed"] == [b]
    assert paints(art(local, merged)) == shown
    assert COLOR not in "".join(shown[b])
