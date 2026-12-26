"""Every installed content kind changes a real Studio control."""

import json
import os

import pytest
import test_desktop_flow

page = test_desktop_flow.page


@pytest.mark.skipif(not os.getenv("SCI_VECTOR_BROWSER"), reason="Requires Chrome")
def test_preset_handoffs(page):
    from playwright.sync_api import expect

    page.set_default_timeout(30000)
    cases = {
        "topic": dict(subject="nephron", language="blank"),
        "assembly": dict(
            kind="bearing",
            names=["Outer race A", "Spacer B", "Roller C", "Inner race D"],
        ),
        "profile": dict(width_mm=123, dpi=435),
        "material": dict(finish="woodcut", palette="dusk"),
    }
    panel = page.locator("#margin")
    for kind, data in cases.items():
        page.locator("[data-panel=tools]").click()
        page.locator("[data-tool=extensions]").click()
        manifest = dict(
            format="sci-vector.content/1",
            compatibility="1.4",
            source="Preset test",
            id=kind,
            name="My " + kind,
            kind=kind,
            revision=1,
            data=data,
        )
        panel.locator("input[type=file]").set_input_files(
            {
                "name": "pack.json",
                "mimeType": "application/json",
                "buffer": json.dumps(manifest).encode(),
            }
        )
        panel.get_by_role("button", name="Validate & install").click()
        expect(panel.get_by_text("My " + kind + " · r1", exact=True)).to_be_visible(
            timeout=20000
        )
        panel.get_by_role("button", name="Use", exact=True).last.click()
        if kind == "topic":
            expect(panel.locator("img.study-preview")).to_have_attribute(
                "src", "/api/teaching/nephron/blank.png"
            )
        elif kind == "assembly":
            expect(panel.locator("input[type=text]").first).to_have_value(
                "Outer race A", timeout=25000
            )
        elif kind == "profile":
            expect(panel.get_by_label("Width (mm)")).to_have_value("123", timeout=20000)
        else:
            expect(
                panel.get_by_role("checkbox", name="Woodcut", exact=True)
            ).to_be_checked(timeout=20000)
            expect(
                panel.get_by_role("checkbox", name="Dusk", exact=True)
            ).to_be_checked()
