"""No participant data. Validate anonymisation, grading and offline form operation."""

import csv
import io
import json
import os
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import experience_benchmark as study


@pytest.fixture
def kit(tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    inputs = list(study.cases())
    assert len(inputs) == 20
    assert Counter(q["split"] for q in inputs) == {"fixed": 8, "holdout": 12}
    assert len({json.dumps(q["recipe"], sort_keys=True) for q in inputs}) == 20
    study.dump(private / "inputs.json", inputs)
    for side, colour in (("base", "white"), ("candidate", "green")):
        folder = private / side
        folder.mkdir()
        data = io.BytesIO()
        Image.new("RGB", (12, 12), colour).save(data, format="PNG")
        report = {}
        for q in inputs:
            image = data.getvalue()
            (folder / (q["case"] + ".png")).write_bytes(image)
            report[q["case"]] = {"sha256": study.sha(image)}
        study.dump(folder / "render.json", report)
    study.package(tmp_path)
    return tmp_path, json.loads((private / "key.json").read_bytes())


def test_public_data_and_zip_do_not_reveal_key(kit):
    path, key = kit
    assert key["identical_pairs"] == 0
    archive = path / "Blind-review.zip"
    assert key["archive_sha256"] == study.sha(archive.read_bytes())
    with ZipFile(archive) as package:
        assert len(package.namelist()) == 41
        assert len({item.date_time for item in package.infolist()}) == 1
        page = package.read("index.html").decode()
        assert all(
            s not in page
            for s in (
                "candidate",
                "base_sha",
                "__DATA__",
                "holdout",
                "v1.3.1",
                "private/",
            )
        )
        for q in key["items"]:
            assert q["prompt"] in page
            for s in "AB":
                img = package.read(f"images/{q['id']}-{s}.png")
                assert study.sha(img) == q[s]
                source = "candidate" if s == q["candidate"] else "base"
                assert (
                    img
                    == (path / "private" / source / (q["case"] + ".png")).read_bytes()
                )
    for split, n in (("fixed", 4), ("holdout", 6)):
        assert Counter(q["candidate"] for q in key["items"] if q["split"] == split) == {
            "A": n,
            "B": n,
        }


def test_ties_stay_in_denominator_and_incomplete_files_rejected(kit):
    _, key = kit
    ballot = {"study": key["id"], "reviewer": "TEST01", "answers": []}
    for i, q in enumerate(key["items"]):
        new = q["candidate"]
        old = "A" if new == "B" else "B"
        a = {
            "id": q["id"],
            "reason": "=synthetic",
            "faithfulness": new,
            "clarity": old,
            "adoption": new if i < 14 else "tie" if i < 19 else old,
            new: ["target"] if i == 0 else [],
            old: ["claim", "direction"] if i == 1 else [],
        }
        ballot["answers"].append(a)
    report, rows = study.score(key, [ballot])
    assert report["all"]["adoption"] == {
        "win": 14,
        "loss": 1,
        "tie": 5,
        "win_fraction": 0.7,
    }
    assert (
        report["all"]["faithfulness"]["win"] == report["all"]["clarity"]["loss"] == 20
    )
    assert report["all"]["candidate_flags"]["target"] == 1
    assert report["all"]["base_flags"]["direction"] == 1
    assert report["adoption_target_met"] is True
    assert rows[0]["reason"] == "'=synthetic"
    for invalid in (
        [],
        [ballot, ballot],
        [{**ballot, "study": "foreign"}],
        [{**ballot, "answers": []}],
    ):
        with pytest.raises(ValueError):
            study.score(key, invalid)
    for field, value in (
        ("id", "XX"),
        ("A", ["extra"]),
        ("clarity", ""),
        ("reason", " "),
    ):
        broken = deepcopy(ballot)
        broken["answers"][0][field] = value
        with pytest.raises(ValueError):
            study.score(key, [broken])


def test_first_use_eligibility_and_time(kit):
    path, _ = kit
    with (path / "trials.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    with pytest.raises(ValueError):
        study.trials(rows)
    for row in rows:
        row.update(dict.fromkeys(study.TRIAL[5:-1], "0"))
        row.update(
            machine="test",
            started="1",
            generated="1",
            opened="1",
            download_s="300",
            to_first_pptx_s="180" if row["path"] == "skill" else "240",
        )
    rows[0]["assisted"] = "1"
    rows[-1]["assisted"] = "1"
    rows[-2].update(opened="0", to_first_pptx_s="")
    result = study.trials(rows)
    assert result["skill"]["independent"] == 9
    assert result["skill"]["success_target_met"]
    assert result["skill"]["time_target_met"]
    assert result["skill"]["median_s_independent"] == 180
    assert result["skill"]["median_download_s"] == 300
    assert not result["studio"]["success_target_met"]
    assert not result["studio"]["time_target_met"]
    rows[2]["to_first_pptx_s"] = "NaN"
    with pytest.raises(ValueError):
        study.trials(rows)


@pytest.mark.skipif(
    not os.environ.get("SCI_VECTOR_BROWSER"), reason="Requires an installed browser"
)
def test_offline_ballot_browser(kit):
    from playwright.sync_api import sync_playwright

    path, key = kit
    with ZipFile(path / "Blind-review.zip") as z:
        z.extractall(path / "public")
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.environ["SCI_VECTOR_BROWSER"])
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((path / "public/index.html").as_uri())
        page.fill("#reviewer", "SYNTHETIC")
        page.click("#finish")
        assert page.inner_text("#notice")
        assert page.locator("#A").evaluate("img=>img.naturalWidth") > 0
        for n in range(20):
            page.evaluate(
                """i=>{
              const e=document.getElementById("pages");e.value=i;e.dispatchEvent(new Event('change'));
              document.querySelectorAll('input[value="tie"]').forEach(el=>el.click());
              const txt=document.getElementById("reason");txt.value="simulated";txt.dispatchEvent(new Event("input"));
            }""",
                n,
            )
        page.reload()
        assert "20 / 20" in page.inner_text("#progress")
        with page.expect_download() as event:
            page.click("#finish")
        record = json.loads(event.value.path().read_bytes())
        report, _ = study.score(key, [record])
        assert report["all"]["adoption"]["tie"] == 20
        assert not errors
        browser.close()
