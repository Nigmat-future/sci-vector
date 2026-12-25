"""Boundary lookup is explicitly opt-in. Tests use no external data."""

import json
import sys
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))

from structures import domains
from structures.cif import StructureError


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SCIVECTOR_STRUCTURES", str(tmp_path))

    def unexpected(*args, **kwargs):
        raise AssertionError("Unexpected network access")

    monkeypatch.setattr(domains, "urlopen", unexpected)


def reply(entry="4F5S"):
    features = []
    for kind, spans in [
        ("ECOD", [(201, 380)]),
        ("ECOD", [(1, 200)]),
        ("ECOD", [(381, 583)]),
        ("CATH", [(1, 107)]),
        ("ECOD", [(624, 628)]),
    ]:
        features.append(
            {
                "type": kind,
                "name": "Ignore me",
                "feature_positions": [
                    {"beg_seq_id": a, "end_seq_id": b} for a, b in spans
                ],
            }
        )
    instance = {
        "rcsb_polymer_entity_instance_container_identifiers": {
            "asym_id": "E",
            "auth_asym_id": "F",
        },
        "rcsb_polymer_instance_feature": features,
    }
    return json.dumps(
        {
            "data": {
                "entries": [
                    {
                        "rcsb_id": entry,
                        "polymer_entities": [{"polymer_entity_instances": [instance]}],
                    }
                ]
            }
        }
    ).encode()


def test_opt_in_and_cache(monkeypatch, tmp_path):
    assert not domains.fetch_domains("4F5S", offline=True)
    with pytest.raises(StructureError):
        domains.fetch_domains("private.cif")
    calls = []

    def load(request, **kwargs):
        calls.append(request.full_url)
        assert request.full_url == "https://data.rcsb.org/graphql"
        query = json.loads(request.data)["query"]
        assert 'entry_ids:["4F5S"]' in query and "name" not in query
        return BytesIO(reply())

    monkeypatch.setattr(domains, "urlopen", load)
    found = domains.fetch_domains("pdb_00004f5s")
    assert found == {
        "E": {
            "author": "F",
            "source": "ECOD",
            "groups": [[[1, 200]], [[201, 380]], [[381, 583]]],
        }
    }
    assert domains.fetch_domains("4F5S") == found
    assert len(calls) == 1 and not list(tmp_path.glob("*.part"))


def test_fragments_overlaps_and_discontinuous_groups():
    assert domains._clean([[(624, 628)], [(624, 853)], [(700, 750)]]) == [[[624, 853]]]
    assert domains._clean([[(234, 342)], [(177, 237)]]) == [[[177, 235]], [[236, 342]]]
    assert domains._clean([[(100, 104), (1, 25)], [(26, 99)]]) == [
        [[1, 25], [100, 104]],
        [[26, 99]],
    ]
    assert domains._clean([[(None, 3)], [(1, 4)]]) == []


def test_cancellation_is_not_swallowed(monkeypatch, tmp_path):
    monkeypatch.setattr(domains, "urlopen", lambda *a, **kw: BytesIO(reply()))

    def cancel(stage):
        if stage.startswith("Matching"):
            raise ValueError("Cancelled")

    with pytest.raises(ValueError, match="Cancelled"):
        domains.fetch_domains("4F5S", checkpoint=cancel)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "payload", [b"{", b"null", b'{"errors":[{}]}', reply("6KZP"), None]
)
def test_failure_leaves_manual_input_available(payload, monkeypatch, tmp_path):
    def load(*args, **kwargs):
        if payload is None:
            raise OSError("Offline")
        return BytesIO(payload)

    monkeypatch.setattr(domains, "urlopen", load)
    assert domains.fetch_domains("4F5S") == {}
    assert domains.manual_ranges("A:12-14")[0]["spans"] == [[12, 14]]
    assert not list(tmp_path.iterdir())


def test_model_numbering_and_chain_selection():
    model = SimpleNamespace(
        chain=np.array(list("FFFFFG")),
        asym=np.array(list("EEEEEA")),
        position=np.array([1, 2, 4, 5, 6, 1]),
        seq=np.array([-1, 0, 7, 11, 12, 99]),
        polymer=np.ones(6, dtype=bool),
        assemblies={"1": [(["E"], None, None)]},
    )
    features = {"E": {"author": "F", "source": "ECOD", "groups": [[[1, 4]], [[5, 6]]]}}
    assert domains.regions(model, features) == [
        {
            "name": "Region 1",
            "chain": "F",
            "spans": [[-1, 0], [7, 7]],
            "positions": [[1, 2], [4, 4]],
        },
        {"name": "Region 2", "chain": "F", "spans": [[11, 12]], "positions": [[5, 6]]},
    ]
    assert not domains.regions(model, {})
    assert not domains.regions(model, {"E": {"author": "F", "groups": [[[1, 6]]]}})
    model.assemblies = {}
    assert not domains.regions(model, features)


def test_local_author_ranges_preserve_signed_numbers_and_case():
    assert domains.manual_ranges("x:-4--1,8–12; x:13\nY:1-7") == [
        {"chain": "x", "name": "Region 1", "spans": [[-4, -1], [8, 12]]},
        {"chain": "x", "name": "Region 2", "spans": [[13, 13]]},
        {"chain": "Y", "name": "Region 3", "spans": [[1, 7]]},
    ]
    for invalid in ("A:8-3", "A:1-8;A:8-10", "3-25", "a:1:3", "A: 1-"):
        with pytest.raises(StructureError):
            domains.manual_ranges(invalid)
