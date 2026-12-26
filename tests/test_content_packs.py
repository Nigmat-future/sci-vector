import pytest
import test_workbench

local = test_workbench.local


@pytest.mark.parametrize(
    "kind,data",
    [
        ("material", {"finish": "lacquer", "palette": "dusk"}),
        ("assembly", {"kind": "bearing", "names": ["A", "B", "C", "D"]}),
        ("profile", {"width_mm": 89, "dpi": 300}),
        ("topic", {"subject": "nephron", "language": "zh"}),
    ],
)
def test_content_controls(local, kind, data):
    pack = dict(
        format="sci-vector.content/1",
        compatibility="1.4",
        revision=1,
        id="study",
        name="Study",
        source="Local example",
        kind=kind,
        data=data,
    )
    post = lambda payload: local.post("/api/content/install", json=payload)
    assert post(pack | {"data": data | {"script": "other.py"}}).status_code in (
        400,
        422,
    )
    assert post(pack | {"compatibility": "2.0"}).status_code in (400, 422)
    assert post(pack).is_success
    assert not post(pack).is_success
    assert post(pack | {"revision": 2, "name": "Two"}).is_success
    for op, enabled, n in [
        ("disable", False, 2),
        ("enable", True, 2),
        ("rollback", True, 1),
    ]:
        response = local.post("/api/content/study/" + op, json={"expected": 2})
        assert response.is_success, response.text
        current = local.get("/api/content").json()[0]
        assert current["enabled"] == enabled and current["revision"] == n
    assert not local.post("/api/content/study/disable", json={"expected": 2}).is_success
