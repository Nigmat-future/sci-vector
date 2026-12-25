"""Development probes for the boundary between a label and a verified name."""

import numpy as np
import pytest
from reconstruction import correct, select
from reconstruction.model import Part, part_id
from reconstruction.scene import assemble
from reconstruction.source import attach_labels
from studio._evidence import weigh
from studio.language import Clarification, parse
from studio.state import EditError
from test_callout_ownership import _assemble, _drawing, _leader
from test_name_evidence import _sheet


@pytest.mark.parametrize("radius", [1, 2, 3])
def test_surrounding_paint_cannot_outvote_an_inset_at_the_tip(radius):
    state = _drawing()
    _leader(state, 74, "Detail")
    key = state.add(Part("paint"))
    inset = np.s_[110 - radius : 111 + radius, 74 - radius : 75 + radius]
    covered = state.under[inset] != 0
    state.index[inset][~covered] = key
    state.under[inset][covered] = key
    state.atoms[inset] = key
    state.rgb[inset] = [23, 140, 220]
    attach_labels(state)
    result = assemble(state)
    sheet, evidence = _sheet(result)
    word = result.report["labels"][0]
    assert select(result, point=(74, 110)) == [part_id(key)]
    if radius < 3:
        assert word["association"] == "standalone"
        with pytest.raises(EditError, match="Only the lettering"):
            parse(sheet, "Make the detail blue", evidence=evidence)
        result = correct(result, [{"op": "attach", "ids": [word["id"], part_id(key)]}])
        sheet, evidence = _sheet(result)
    assert result.report["labels"][0]["layer_id"] == part_id(key)
    assert parse(sheet, "Make the detail blue", evidence=evidence)[0].ids == (
        part_id(key),
    )


def test_inferred_repeat_requires_a_choice_but_its_source_does_not():
    state = _drawing(2)
    _leader(state, 70, "Nucleus")
    result = _assemble(state)
    copy = next(o for o in result.report["objects"] if o["name_basis"] == "repeat")
    sheet, evidence = _sheet(result)
    assert evidence.guessed == {copy["id"]}
    for prompt in ("Make the second nucleus blue", "把第二个细胞核改成蓝色"):
        with pytest.raises(Clarification) as caught:
            parse(sheet, prompt, evidence=evidence)
        query = caught.value
        assert query.guessed and query.candidates == (copy["id"],)
        steps = parse(
            sheet, prompt, clarifications={query.key: copy["id"]}, evidence=evidence
        )
        assert steps[0].ids == (copy["id"],)
    assert parse(sheet, "Make the first nucleus blue", evidence=evidence)[0].ids == (
        copy["name_source"],
    )
    confirmed = sheet.model_copy(update={"revised": frozenset([copy["id"]])})
    assert parse(confirmed, prompt, evidence=weigh(result.report, confirmed))[
        0
    ].ids == (copy["id"],)


@pytest.mark.parametrize("untraced", [True, False])
def test_weak_callout_evidence_needs_confirmation_unless_manually_attached(untraced):
    state = _drawing()
    _leader(state, 70, "Nucleus")
    if not untraced:
        state.labels[0]["confidence"] = 0.86
    result = _assemble(state)
    if untraced:
        # Fallback geometric pointers can carry a leader_id but no traced stroke.
        result.report["leaders"] = []
    sheet, evidence = _sheet(result)
    word = result.report["labels"][0]
    assert evidence.guessed == {word["layer_id"]}
    with pytest.raises(Clarification) as caught:
        parse(sheet, "Make the nucleus blue", evidence=evidence)
    assert caught.value.guessed
    corrected = correct(
        result, [{"op": "attach", "ids": [word["id"], word["layer_id"]]}]
    )
    assert not _sheet(corrected)[1].guessed
