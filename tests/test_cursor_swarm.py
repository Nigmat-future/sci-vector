"""The local replay must leave artwork, selections and exported files alone."""

import test_desktop_flow as desktop
import test_play as web
from test_play_import import download

page = web.page
desktop_page = desktop.page


def test_shared_player_assets():
    studio = web.SITE.parents[1] / "sci-vector/scripts/studio/web"
    for name in ("swarm.js", "swarm.css", "swarm-agents.js", "live-board.js", "live-swarm.css"):
        assert (studio / name).read_text("utf8") == (web.SITE / name).read_text("utf8")
    player = (studio / "live-swarm.js").read_text("utf8")
    assert (web.SITE / "recording.js").read_text("utf8").rstrip() == player.split(
        "export async function showLive("
    )[0].rstrip()


@web.pytestmark
def test_recorded_teams(page):
    from playwright.sync_api import expect

    page.goto(web.ORIGIN + "swarm.html")
    for name, width in (("codex", 1366), ("claude", 360)):
        page.set_viewport_size({"width": width, "height": 780})
        assert page.evaluate("document.documentElement.scrollWidth") == width
        button = page.locator(f'[data-take="{name}"]')
        button.click()
        dialog = page.get_by_role("dialog", name="Cursor swarm")
        expect(dialog.locator(".live-roster li")).to_have_count(32, timeout=15000)
        expect(dialog.locator(".live-info")).to_contain_text("8×")
        rows = dialog.locator(".live-roster li")
        first = rows.first.bounding_box()
        following = rows.nth(2 if width < 860 else 1).bounding_box()
        assert following["y"] >= first["y"] + first["height"] - 0.5
        dialog.get_by_label("Replay speed").select_option("16")
        expect(dialog.locator(".live-pen:not([hidden]) span").first).to_be_visible(timeout=10000)
        dialog.get_by_role("button", name="Close").click()
        expect(dialog).to_have_count(0)
        expect(button).to_be_focused()


@web.pytestmark
def test_sample_seek_and_edit(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(web.ORIGIN + "import.html")
    page.get_by_role("button", name="Cursor swarm").click()
    dialog = page.get_by_role("dialog", name="Cursor swarm")
    play = dialog.locator(".swarm-play")
    # The web fixture requests reduced motion.
    expect(play).to_have_text("Play")
    expect(dialog.locator(".swarm-job b")).to_have_text(["Mira", "Kai", "Sol", "Iris"])
    expect(dialog.locator(".swarm-pen:not([hidden])")).to_have_count(4)
    stage = dialog.locator(".swarm-stage")
    seek = dialog.get_by_role("slider")

    def frame():
        return stage.evaluate("""root =>
            [...root.querySelectorAll('g, path, text, .swarm-pen')].map(el =>
                [el.style.cssText, el.getAttribute('class'), el.getAttribute('d')?.length])
        """)

    seek.fill("420")
    first = frame()
    seek.fill("1000")
    expect(play).to_have_text("Replay")
    expect(dialog.locator(".swarm-pen:not([hidden])")).to_have_count(0)
    assert stage.locator("path").count() == page.locator("#art path").count()
    assert stage.locator("path").evaluate_all("""paths => {
        const originals = document.querySelectorAll('#art path');
        return paths.every((path, i) => path.getAttribute('d') === originals[i].getAttribute('d'));
    }""")
    seek.fill("420")
    assert first == frame()
    play.click()
    expect(seek).not_to_have_value("420")
    play.click()
    expect(play).to_have_text("Play")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)

    page.press("#art", "ArrowRight")
    expect(page.locator("#undo")).to_be_enabled()
    page.click("#isolate")
    before = download(page, tmp_path / "before.svg").read_bytes()
    page.click("#swarm")
    expect(dialog.locator(".swarm-pen")).to_have_count(1)
    expect(stage.locator("svg > g")).to_have_count(1)
    expect(stage.locator("svg > g")).to_have_attribute("aria-label", "Small vesicle")
    dialog.get_by_role("button", name="Close").click()
    assert before == download(page, tmp_path / "after.svg").read_bytes()
    page.click("#undo")
    expect(page.locator("#undo")).to_be_disabled()


@web.pytestmark
def test_swarm_autoplay_and_small_screen(page):
    from playwright.sync_api import expect

    page.emulate_media(reduced_motion="no-preference")
    page.set_viewport_size({"width": 320, "height": 700})
    page.goto(web.ORIGIN + "import.html?new=1")
    expect(page.locator("#art text")).to_be_visible()
    page.click("#swarm")
    dialog = page.locator("dialog.swarm")
    expect(dialog.locator(".swarm-play")).to_have_text("Pause")
    expect(dialog.locator(".swarm-job b")).to_have_text("Iris")
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page.locator("#art text")).to_have_text("Figure title")
    expect(page.locator("#undo")).to_be_disabled()


@desktop.pytestmark
def test_desktop_swarm_omits_guides(desktop_page):
    from playwright.sync_api import expect

    page = desktop_page
    page.click("[data-panel=motion]")
    art = page.locator("#art > svg")
    before = art.inner_html()
    page.get_by_role("button", name="Cursor swarm").click()
    stage = page.locator("dialog.swarm .swarm-stage")
    expect(stage.locator(".swarm-pen")).to_have_count(3)
    expect(stage.locator("svg > g")).to_have_count(10)
    expect(stage.locator("[id], [data-selection], [data-ink]")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(stage).to_have_count(0)
    assert art.inner_html() == before
    expect(page.locator("#scrub")).to_have_value("0")
