"""PowerPoint round trips: what is shared, what is recognised and what may change."""

import json
import re
from zipfile import ZipFile

import pytest
import test_play as play
from office_edits import Deck
from pptx import Presentation
from pptx.util import Pt
from test_play_revisions import offline_tabs as offline_tabs, paired, private

page = play.page
pytestmark = play.pytestmark
TOKEN = "0123456789abcdef"
CSV = "id,label,value,unit\nA,Control,4.2134567,mg/L\nB,Low dose,5.8,mg/L\nC,High dose,7.1,mg/L\nZ,Secret row,9.8765432,mg/L"

# One chart, one hidden row and ordinary artwork, built with the Studio's own modules.
FIGURE = """async ([recipe, hide]) => {
  const { plot } = await import('./plot.js');
  const { fit, extent, stateOf } = await import('./arrange.js');
  const { arrow } = await import('./geometry.js');
  const { packState } = await import('./project-state.js');
  const { outer } = await import('./drawing.js');
  const drawn = plot(recipe).graph;
  const layers = fit(drawn.layers, extent(drawn.layers.map(stateOf)), { x: 700, y: 120, w: 640, h: 380 });
  const study = { key: 'aaaaaaaa-1111-4111-8111-111111111111', recipe };
  const text = (id, label, words, x, y, size) => { const box = { x, y, w: words.length * size * .6, h: size * 1.34 };
    return { id, role: 'extra', label, frame: box, marks: [{ box, name: 'Label', text: words, size, family: 'sans', fill: '171E2E' }] }; };
  const disc = (id, label, x, y, r, fill) => { const k = r * .5523, box = { x: x - r, y: y - r, w: 2 * r, h: 2 * r };
    const ring = { box, name: 'Disc', fill, stroke: '203040', width: 3, opacity: 1, ops: [['M', [x + r, y]], ['C', [x + r, y + k], [x + k, y + r], [x, y + r]],
      ['C', [x - k, y + r], [x - r, y + k], [x - r, y]], ['C', [x - r, y - k], [x - k, y - r], [x, y - r]], ['C', [x + k, y - r], [x + r, y - k], [x + r, y]], ['Z']] };
    const shine = { ...ring, name: 'Shine', stroke: null, fill: 'FFFFFF', opacity: .5, box: { x: x - r / 2, y: y - r / 2, w: r / 2, h: r / 2 },
      ops: [['M', [x - r / 2, y - r / 2]], ['L', [x, y - r / 2]], ['L', [x, y]], ['L', [x - r / 2, y]], ['Z']] };
    return { id, role: 'node', label, frame: box, marks: [ring, shine] }; };
  const states = [
    stateOf(disc('cell', 'Private cell name', 200, 300, 90, '6CB7B0')),
    stateOf(disc('vesicle', 'Vesicle', 430, 300, 50, 'D36143')),
    stateOf({ ...arrow([300, 300], [370, 300], 0, 'point', 4, '1D42AB'), id: 'arrow', role: 'extra', label: 'Arrow' }),
    stateOf(text('caption', 'Private caption name', 'IC50 = 4.2 mg/L', 110, 440, 30)),
    stateOf(text('name', 'name', 'Uptake', 150, 150, 34)),
    { ...stateOf(text('draft', 'Draft', 'Unpublished note', 300, 520, 30)), hidden: true },
    ...layers.map((l) => ({ ...stateOf(l), study, ...(hide && l.label.startsWith('Z ·') && { hidden: true }) })),
  ];
  const page = { format: 'sci-vector.graph/1', w: 1400, h: 600, title: 'Private project title', layers: [] };
  const { graph, meta } = packState(page, states, 183);
  return { format: 'sci-vector.play-project/1', graph, meta };
}"""


def recipe(**changes):
    return {"kind": "plot", "style": "points", "heading": "Dose response", "csv": CSV,
            "digits": 2, "min": "", "max": "", **changes}  # fmt: skip


def opened(page, path):
    if not page.url.endswith("import.html"):
        page.goto(play.ORIGIN + "import.html")
    page.click("#projects")
    page.locator("#project-library input[type=file]").set_input_files(path)
    page.wait_for_selector("#art svg")
    page.wait_for_selector("#project-library", state="hidden")


def figure(page, tmp_path, hide=True, **changes):
    page.goto(play.ORIGIN + "import.html")
    data = page.evaluate(FIGURE, [recipe(**changes), hide])
    path = tmp_path / "figure.project.json"
    path.write_text(json.dumps(data), encoding="utf8")
    opened(page, path)
    return data


def trip(page):
    page.click("#export")
    page.click("#round-trip-open")
    page.wait_for_selector("#round-trip[open]")
    return page.locator("#round-trip")


def send(page, path):
    trip(page).get_by_role("button", name="Send", exact=True).click()
    with page.expect_download() as d:
        page.get_by_role("button", name="PPTX for edits").click()
    d.value.save_as(path)
    page.keyboard.press("Escape")
    return path


def back(page, *paths):
    """Drop returned files on the Studio, the way a user does."""
    page.evaluate(
        """files => {
          const data = new DataTransfer();
          for (const [name, text] of files) data.items.add(new File([Uint8Array.from(atob(text), c => c.charCodeAt(0))], name));
          window.dispatchEvent(new DragEvent('drop', { dataTransfer: data, cancelable: true }));
        }""",
        [[p.name, __import__("base64").b64encode(p.read_bytes()).decode()] for p in paths],
    )
    page.wait_for_selector(
        "#round-trip .trip-foot, #round-trip .review-message.error, #round-trip .trip-files ~ .review-notice"
    )
    return page.locator("#round-trip")


def chart(project):
    return next(s for s in project["meta"]["studies"] if s["recipe"]["kind"] == "plot")


def layer(project, key):
    return next(l for l in project["graph"]["layers"] if l["id"] == key)


def test_sent_deck_shares_only_the_visible_figure(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    project = private(page, tmp_path / "author.project.json")
    (deck,) = project["meta"]["review"]["decks"]
    assert chart(project)["key"] == deck["charts"][0]["key"]
    with ZipFile(file) as z:
        assert z.testzip() is None
        everything = b"\n".join(z.read(n) for n in z.namelist())
        tags = [z.read(n).decode() for n in z.namelist() if n.startswith("ppt/tags/")]
    shapes = sum(len(l["marks"]) for l in deck["graph"]["layers"])
    found = {re.search(r'val="([0-9a-f]{16})-(\d+)"', t).groups() for t in tags}
    assert found == {(deck["token"], str(n)) for n in range(shapes)}
    assert b"4.21" in everything and b"IC50" in everything
    for secret in ["4.2134567", "9.8765432", "9.88", "Secret row", "Unpublished", "Private", "id,label",
                   chart(project)["key"], deck["id"], "caption.project"]:  # fmt: skip
        assert secret.encode() not in everything, secret
    slide = Presentation(file).slides[0]
    assert len(slide.shapes) == len(deck["graph"]["layers"])
    # A submission file stays free of IDs, and exporting it adds no sent copy.
    page.click("#export")
    with page.expect_download() as d:
        page.click("[data-format=pptx]")
    with ZipFile(d.value.path()) as z:
        assert not any("tags" in n for n in z.namelist())
        assert b"custDataLst" not in z.read("ppt/slides/slide1.xml")
    # Opening a returned file needs the project it belongs to.
    page.goto(play.ORIGIN + "import.html")
    page.locator("#file").set_input_files(file)
    expect(page.locator("#notice")).to_contain_text("private project this file was sent from")


def test_story_of_a_supervisor(offline_tabs, tmp_path):
    """Linked distances, the author's structure, and a group meeting deck."""
    from playwright.sync_api import expect

    editor = paired(offline_tabs)
    file = send(editor, tmp_path / "sent.pptx")
    before = private(editor, tmp_path / "before.json")
    deck = Deck(file)
    names = deck.texts()
    parts = before["meta"]["review"]["decks"][0]["parts"]
    chart_parts = [i + 1 for i, p in enumerate(parts) if p.get("chart")]
    at = {(p["part"], p.get("row")): i + 1 for i, p in enumerate(parts) if p.get("chart")}
    group = deck.group(deck.top(chart_parts[0], chart_parts[-1]), k=0.9, dy=100000)
    deck.ungroup(group)
    deck.write(names["Distances · CCD CPT · ideal (Å)"], "Pt–ligand distances (Å)")
    for row in ("d0-8", "d0-7"):
        deck.fill(deck.part(at["mark", row]), "D66F2A")
    deck.move(deck.part(at["mark", "d0-2"]), dx=30 * 12700)
    deck.write(deck.part(at["value", "d0-2"]), "2.08")
    deck.note("Check N2?", 400000, 300000)
    returned = deck.insert(slides=2).save(tmp_path / "Prof Li.pptx")

    box = back(editor, returned)
    expect(box.locator(".trip-file")).to_contain_text("Slide 3")
    held = box.locator(".trip-data")
    expect(held).to_have_count(1)
    expect(held).to_contain_text("PT1–N2")
    expect(held.locator("dd").nth(1)).to_have_text("2.08")
    expect(held.locator("dd").nth(2)).to_contain_text("2.02117")
    assert float(held.locator("dd").nth(0).inner_text()) > 2.03
    expect(box.locator(".trip-foot")).to_contain_text("4 changes to merge")
    held.get_by_text("Ask about this in the reply").click()
    assert "2.021169" not in held.locator("textarea").input_value()
    box.locator(".trip-row select").first.select_option(label="Keep as a comment on PT1–N2 · Distances · CCD CPT · ideal")
    box.get_by_role("button", name="Merged", exact=True).click()
    assert "Pt–ligand distances (Å)" in box.locator(".trip-stage").inner_text()
    assert "2.08" not in box.locator(".trip-stage").inner_text()
    box.locator(".trip-foot .solid").click()
    expect(box.locator(".review-message")).to_contain_text("Merged 4 changes")
    reply = box.locator("textarea").input_value()
    assert "the reading says 2.08" in reply and "2.021169" not in reply
    editor.keyboard.press("Escape")

    after = private(editor, tmp_path / "after.json")
    old, new = chart(before)["recipe"], chart(after)["recipe"]
    assert new["heading"] == "Pt–ligand distances"
    assert dict(new["colors"]) == {"d0-8": "D66F2A", "d0-7": "D66F2A"}
    assert {k: v for k, v in new.items() if k not in ("heading", "colors")} == {
        k: v for k, v in old.items() if k not in ("heading", "colors")
    }
    assert [s["recipe"] for s in after["meta"]["studies"] if s["recipe"]["kind"] == "viewer"] == [
        s["recipe"] for s in before["meta"]["studies"] if s["recipe"]["kind"] == "viewer"
    ]
    # The chart still belongs to its source, and still accepts new measurements.
    expect(editor.locator("#research")).to_contain_text("match this chart")
    editor.click("#undo")
    undone = private(editor, tmp_path / "undone.json")
    assert undone["graph"] == before["graph"] and undone["meta"] == before["meta"]
    editor.click("#redo")
    assert private(editor, tmp_path / "redone.json") == after


def test_colours_follow_rows_and_both_titles_are_shown(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path, hide=False)
    file = send(page, tmp_path / "sent.pptx")
    deck = Deck(file)
    parts = private(page, tmp_path / "p.json")["meta"]["review"]["decks"][0]["parts"]
    mark = next(i + 1 for i, p in enumerate(parts) if p.get("row") == "B" and p["part"] == "mark")
    deck.write(deck.texts()["Dose response (mg/L)"], "Response by dose (mg/L)")
    deck.fill(deck.part(mark), "D66F2A")
    returned = deck.save(tmp_path / "back.pptx")

    # Meanwhile the author retitles the chart, changes a value and reverses the rows.
    page.locator("#art text", has_text="Dose response").click(force=True)
    panel = page.locator("#research")
    header, *rows = CSV.splitlines()
    panel.locator("textarea").fill("\n".join([header, *rows[::-1]]).replace("7.1", "7.4"))
    panel.locator("[name=heading]").fill("Dose and response")
    panel.locator(".plot-review input").check()
    panel.locator(".solid").click()
    mine = private(page, tmp_path / "mine.json")
    assert chart(mine)["recipe"]["heading"] == "Dose and response"

    box = back(page, returned)
    expect(box.locator(".trip-foot .solid")).to_be_disabled()
    expect(box.locator("fieldset")).to_contain_text("Keep yours: Dose and response")
    box.get_by_text("Cancel", exact=True).click()
    page.keyboard.press("Escape")
    assert private(page, tmp_path / "cancelled.json") == mine

    box = back(page, returned)
    box.locator("fieldset label", has_text="Response by dose").click()
    box.locator(".trip-foot .solid").click()
    expect(box.locator(".review-message")).to_contain_text("Merged 2 changes")
    page.keyboard.press("Escape")
    done = private(page, tmp_path / "done.json")
    assert chart(done)["recipe"]["heading"] == "Response by dose"
    assert chart(done)["recipe"]["colors"] == [["B", "D66F2A"]]
    assert chart(done)["recipe"]["csv"] == chart(mine)["recipe"]["csv"]
    painted = [l for l in done["graph"]["layers"] if any(m.get("fill") == "D66F2A" for m in l["marks"])]
    assert [l["label"][:3] for l in painted] == ["B ·"]
    moved = [l["id"] for l, m in zip(mine["graph"]["layers"], done["graph"]["layers"]) if l != m]
    assert len(moved) == 2, "only the title and one marker are redrawn"


CHECK = """async ([source, returned, token, picks]) => {
  const { unpackState } = await import('./project-state.js');
  const { prepareFigure } = await import('./review-figure.js');
  const { readDeck } = await import('./roundtrip-read.js');
  const { compareSlide } = await import('./roundtrip-diff.js');
  const bytes = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  const { states } = unpackState(source.graph, source.meta);
  const figure = prepareFigure({ graph: source.graph, states });
  const deck = { token, graph: figure.graph, width: source.meta.widthMM, parts: figure.parts, charts: [...figure.charts.values()].map((c) => c.shape) };
  const { slides } = await readDeck(new File([bytes(returned)], 'x.pptx'));
  const { picture, ...rest } = compareSlide(deck, slides[0], picks || {});
  return { ...rest, parts: figure.parts };
}"""
SEND = """async ([source, token]) => {
  const { unpackState } = await import('./project-state.js');
  const { prepareFigure } = await import('./review-figure.js');
  const { forDisplay } = await import('./import-graph.js');
  const { pptx } = await import('./pptx.js');
  const { states } = unpackState(source.graph, source.meta);
  const figure = prepareFigure({ graph: source.graph, states });
  if (figure.issues.length) throw Error(figure.issues.join());
  const file = await pptx(forDisplay(figure.graph), source.meta.widthMM, token);
  const data = new Uint8Array(await file.arrayBuffer());
  let text = '';
  for (let i = 0; i < data.length; i += 8192) text += String.fromCharCode(...data.subarray(i, i + 8192));
  return [btoa(text), figure.parts];
}"""
RANGES = "id,label,value,low,high,unit\nA,Control,-1.2,-1.9,-0.4,mV\nB,Low,2.4,1.6,3.1,mV\nC,High,5.1,4.2,6.6,mV"


@pytest.mark.parametrize("style", ["points", "bars", "lollipop", "profile"])
@pytest.mark.parametrize("csv", [CSV, RANGES], ids=["plain", "intervals"])
def test_no_false_alarm_and_no_missed_marker(page, tmp_path, style, csv):
    """Move, shrink, stretch, turn and insert: silent. Touch one marker: reported."""
    import base64

    page.goto(play.ORIGIN + "import.html")
    source = page.evaluate(FIGURE, [recipe(style=style, csv=csv), False])
    text, parts = page.evaluate(SEND, [source, TOKEN])
    file = tmp_path / "sent.pptx"
    file.write_bytes(base64.b64decode(text))
    span = [i + 1 for i, p in enumerate(parts) if p.get("chart")]
    marks = {p["row"]: i + 1 for i, p in enumerate(parts) if p.get("part") == "mark"}

    def check(deck):
        data = deck.save(tmp_path / "back.pptx").read_bytes()
        return page.evaluate(CHECK, [source, base64.b64encode(data).decode(), TOKEN, None])

    quiet = {
        "saved": lambda d: d,
        "saved in WPS": lambda d: d.wps(),
        "all at 70%": lambda d: d.group(d.top(), k=0.7, dx=50000) is not None and d.wps(),
        "panel": lambda d: d.group(d.top(span[0], span[-1]), k=0.8, dx=-152400, dy=279400) is not None and d,
        "panel in WPS": lambda d: d.ungroup(d.group(d.top(span[0], span[-1]), k=0.8, dx=-152400)) or d.wps(),
        "stretched": lambda d: d.group(d.top(span[0], span[-1]), k=0.85, ky=1.1) is not None and d,
        "turned": lambda d: d.group(d.top(span[0], span[-1]), rot=8) is not None and d,
        "inserted": lambda d: d.insert(),
        "inserted, panel moved": lambda d: d.group(d.top(span[0], span[-1]), k=0.9, dy=90000) is not None and d.insert().wps(),
    }  # fmt: skip
    for name, edit in quiet.items():
        result = check(edit(Deck(file)))
        assert result["held"] == [], name
        assert result["matched"] == result["total"], name
        kinds = {c["kind"] for c in result["changes"]}
        assert kinds == ({"place"} if "panel" in name else set()), name
        assert bool(result["loose"]) == (name in ("stretched", "turned")), name

    for row, n in marks.items():
        deck = Deck(file)
        count = len(parts[n - 1]["kinds"])
        # The last mark is the reading itself. Shift it by a quarter of a grid step.
        deck.move(deck.part(n, count - 1), dx=40000)
        result = check(deck.wps())
        assert [h["row"] for h in result["held"]] == [row]
        assert result["changes"] == [] and result["loose"] == []
    if csv == RANGES or style in ("bars", "lollipop"):
        deck = Deck(file)
        deck.size(deck.part(marks["C"], 0), kx=1.1)
        assert [h["row"] for h in check(deck)["held"]] == ["C"]
    # Two markers swapped between rows keep their x, but now tell a different story.
    deck = Deck(file)
    deck.move(deck.part(marks["B"], len(parts[marks["B"] - 1]["kinds"]) - 1), dy=250000)
    assert "another row" in " ".join(check(deck)["held"][0]["notes"])


def test_every_ordinary_edit_reads_back(page, tmp_path):
    """Text, type, colour, line, position and removal on layers without data."""
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    before = private(page, tmp_path / "before.json")
    deck = Deck(file)
    names = deck.texts()
    deck.write(names["Uptake"], "Uptake in cells")
    deck.run(names["Uptake"], sz=1200, b=1)
    deck.write(names["IC50 = 4.2 mg/L"], "IC50 = 4.8 mg/L")
    deck.fill(deck.part(1, 0), scheme="accent1", mods=[("lumMod", 75000)])
    deck.line(deck.part(1, 0), 2)
    # An arrow deleted in PowerPoint and a vesicle dragged and enlarged.
    group = next(e for e in deck.top(2, 2))
    deck.group([group], k=1.2, dx=36000 * 5, dy=36000 * 2)
    deck.remove(deck.top(3, 3)[0])
    box = back(page, deck.save(tmp_path / "back.pptx"))
    rows = box.locator("label.trip-row")
    expect(rows).to_have_count(7)
    unticked = box.locator("label.trip-row:has(input:not(:checked))")
    expect(unticked).to_have_count(2)  # A changed number and a missing shape need a decision.
    expect(unticked.nth(0)).to_contain_text("A number changed")
    expect(unticked.nth(1)).to_contain_text("its ID was lost")
    box.get_by_text("Select all").click()
    box.locator(".trip-foot .solid").click()
    expect(box.locator(".review-message")).to_contain_text("Merged 7 changes")
    expect(box.locator(".trip-list b", has_text="then changed")).to_have_count(0)
    page.keyboard.press("Escape")
    after = private(page, tmp_path / "after.json")
    name = layer(after, "name")["marks"][0]
    assert name["text"] == "Uptake in cells" and name["bold"]
    assert name["size"] == pytest.approx(12 * 1400 / (183 / 25.4 * 72), rel=0.01)
    assert layer(after, "caption")["marks"][0]["text"] == "IC50 = 4.8 mg/L"
    cell = layer(after, "cell")["marks"]
    assert cell[0]["width"] == pytest.approx(6, rel=0.02)
    assert cell[0]["fill"] not in ("6CB7B0", None) and cell[1] == layer(before, "cell")["marks"][1]
    old, new = (layer(p, "vesicle")["marks"][0]["box"] for p in (before, after))
    assert new["w"] / old["w"] == pytest.approx(1.2, rel=0.002)
    assert "arrow" in after["meta"]["hidden"] and "arrow" not in before["meta"]["hidden"]
    assert chart(after)["recipe"] == chart(before)["recipe"]


def test_copied_ids_wait_for_the_author(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    before = private(page, tmp_path / "before.json")
    deck = Deck(file)
    twin = deck.duplicate(deck.texts()["Uptake"])
    deck.write(twin, "Uptake (n = 3)")
    box = back(page, deck.save(tmp_path / "back.pptx"))
    expect(box.locator(".trip-foot")).to_contain_text("1 copied shape not compared")
    expect(box.locator(".trip-foot .solid")).to_have_text("Record without changes")
    box.get_by_label("Original of Uptake").select_option("0")
    expect(box.locator(".trip-changes")).to_contain_text("“Uptake (n = 3)”")
    box.get_by_label("Original of Uptake").select_option("1")
    expect(box.locator("label.trip-row", has_text="Uptake → Uptake (n = 3)")).to_have_count(1)
    box.get_by_text("Cancel", exact=True).click()
    page.keyboard.press("Escape")
    assert private(page, tmp_path / "same.json") == before

    # A copied slide is a choice. Two complete figures on one slide are not comparable.
    deck = Deck(file)
    other = deck.file.slides.add_slide(deck.file.slides[0].slide_layout)
    for shape in list(deck.slide.shapes._spTree)[2:]:
        copied = __import__("copy").deepcopy(shape)
        for tag in copied.iter("{*}tags"):
            key = next(k for k in tag.keys() if k.endswith("id"))
            tag.set(key, other.part.relate_to(deck.slide.part.related_part(tag.get(key)), __import__("office_edits").TAGS))
        other.shapes._spTree.append(copied)
    deck.slide = other
    deck.write(deck.texts()["Uptake"], "Edited on slide two")
    box = back(page, deck.save(tmp_path / "two.pptx"))
    expect(box).to_contain_text("The figure is on several slides")
    expect(box.locator(".trip-changes")).to_contain_text("No edits found")
    box.get_by_label("Slide in two.pptx").select_option(index=1)
    expect(box.locator("label.trip-row")).to_contain_text("Edited on slide two")
    page.keyboard.press("Escape")
    deck = Deck(file)
    for shape in deck.shapes():
        deck.duplicate(shape)
    expect(back(page, deck.save(tmp_path / "double.pptx"))).to_contain_text("more than one copy of the figure")
    page.keyboard.press("Escape")
    # Most shapes gone: refuse instead of listing hundreds of deletions.
    deck = Deck(file)
    for shape in deck.top(4):
        deck.remove(shape)
    expect(back(page, deck.save(tmp_path / "few.pptx"))).to_contain_text("shapes can be recognised")


def test_two_people_side_by_side_then_reply(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    li, wang = Deck(file), Deck(file)
    li.write(li.texts()["Uptake"], "Uptake in vitro")
    li.fill(li.part(1, 0), "D66F2A")
    wang.write(wang.texts()["Uptake"], "Cell uptake")
    wang.fill(wang.part(1, 0), "D66F2A")
    wang.fill(wang.part(2, 0), "2A6FD6")
    wang.write(wang.texts()["5.80"], "5.90")
    first, second = li.save(tmp_path / "li.pptx"), wang.insert().save(tmp_path / "wang.pptx")
    box = back(page, first, second)
    box.get_by_text("Ask about this in the reply").click()
    box.get_by_label("Question about High dose").or_(box.locator(".trip-data textarea")).first.fill("Is 5.90 a new measurement?")
    box.get_by_label("Who returned li.pptx").fill("Prof. Li")
    box.get_by_label("Who returned li.pptx").press("Tab")
    box.get_by_label("Who returned wang.pptx").fill("Dr. Wang")
    box.get_by_label("Who returned wang.pptx").press("Tab")
    expect(box.locator("fieldset label")).to_have_count(3)
    expect(box.locator("label.trip-row", has_text="Prof. Li and Dr. Wang")).to_have_count(1)
    # A choice without its heading would be meaningless. The site hides other legends.
    expect(box.locator("fieldset legend")).to_have_text("Text")
    expect(box.locator("fieldset legend")).to_have_css("clip-path", "none")
    expect(box.locator(".trip-foot .solid")).to_be_disabled()
    box.locator("fieldset label", has_text="Dr. Wang: Cell uptake").click()
    expect(box.locator(".trip-data textarea")).to_have_value("Is 5.90 a new measurement?")
    box.locator(".trip-foot .solid").click()
    expect(box.locator(".review-message")).to_contain_text("Merged 3 changes")
    page.keyboard.press("Escape")
    path = tmp_path / "merged.project.json"
    done = private(page, path)
    (deck,) = done["meta"]["review"]["decks"]
    assert [r["name"] for r in deck["returns"]] == ["Prof. Li", "Dr. Wang"]
    states = [{i["target"].split(":")[0] + i["target"].split(":")[1]: i["state"] for i in r["items"]} for r in deck["returns"]]
    assert "kept" in states[0].values() and "asked" in states[1].values()
    assert layer(done, "name")["marks"][0]["text"] == "Cell uptake"
    assert layer(done, "cell")["marks"][0]["fill"] == "D66F2A"

    # Reopen, import the same files again: nothing new to merge, one record each.
    page.reload()
    opened(page, path)
    box = back(page, first)
    expect(box.locator("fieldset")).to_contain_text("Keep yours, merged from Dr. Wang: Cell uptake")
    box.locator("fieldset label", has_text="Keep yours").click()
    page.once("dialog", lambda d: d.dismiss())
    box.locator(".trip-foot .solid").click()
    page.keyboard.press("Escape")
    assert private(page, tmp_path / "again.json") == done

    box = trip(page)
    box.get_by_role("button", name="Replies").click()
    picker = box.get_by_label("Returned file")
    names = picker.locator("option").all_inner_texts()
    picker.select_option(index=next(i for i, n in enumerate(names) if n.startswith("Prof. Li")))
    text = box.locator("textarea")
    reply = text.input_value()
    assert "Uptake → Uptake in vitro (Another version was chosen)" in reply.split("Kept as it was")[1]
    # Layer names are private. The reply says what the co-author can see.
    assert "Private" not in reply and "Colour · shape, middle left" not in reply and "Colour · shape, left" in reply
    expect(box.get_by_role("button", name="Reply · TXT")).to_be_disabled()
    box.get_by_text("I checked this reply against the figure").click()
    box.get_by_role("button", name="Save reply").click()
    with page.expect_download() as d:
        box.get_by_role("button", name="Reply · TXT").click()
    assert "Cell uptake" not in d.value.path().read_text(encoding="utf8").split("Kept as it was")[1]
    page.keyboard.press("Escape")
    assert private(page, tmp_path / "ok.json")["meta"]["review"]["decks"][0]["returns"][0]["confirmed"]
    # Any later change to the figure puts the reply back into review.
    page.select_option("#subject", index=0)
    page.locator("#name").fill("Renamed")
    page.locator("#name").press("Enter")
    assert not private(page, tmp_path / "late.json")["meta"]["review"]["decks"][0]["returns"][0]["confirmed"]


def test_figure_that_moved_on_since_sending(page, tmp_path):
    """New page size, locked, grouped and deleted layers."""
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    deck = Deck(file)
    parts = private(page, tmp_path / "p.json")["meta"]["review"]["decks"][0]["parts"]
    span = [i + 1 for i, p in enumerate(parts) if p.get("chart")]
    deck.ungroup(deck.group(deck.top(span[0], span[-1]), k=0.8, dx=36000 * 4))
    deck.fill(deck.part(1, 0), "D66F2A")
    deck.fill(deck.part(2, 0), "2A6FD6")
    deck.write(deck.texts()["Uptake"], "Uptake, 24 h")
    deck.write(deck.texts()["IC50 = 4.2 mg/L"], "Half-maximal dose")
    returned = deck.save(tmp_path / "back.pptx")
    sent = private(page, tmp_path / "sent.json")

    def act(label, operation):
        index = page.locator("#subject option").all_inner_texts().index(label)
        page.select_option("#subject", index=index)
        if operation == "lock":
            page.keyboard.press("Escape")
            page.locator("#layers [aria-label*='Lock " + label + "'], #layers button[title*='Lock']").first.click()
        else:
            page.select_option("#arrange", operation)

    page.click("#page-size")
    page.fill("#width", "700")
    page.fill("#height", "300")
    page.locator("#resize button[type=submit], #resize .solid").first.click()
    act("Vesicle", "remove")
    small = private(page, tmp_path / "small.json")
    assert small["graph"]["w"] == 700
    small["meta"]["locked"] = ["cell"]
    path = tmp_path / "locked.project.json"
    path.write_text(json.dumps(small), encoding="utf8")
    page.reload()
    opened(page, path)
    box = back(page, returned)
    stuck = box.locator(".trip-list li")
    expect(stuck.filter(has_text="Private cell name")).to_contain_text("Locked in your project")
    expect(stuck.filter(has_text="Vesicle")).to_contain_text("No longer in your project")
    expect(box.locator("fieldset")).to_have_count(0)
    # New numbers in the wording are offered, never ticked in advance.
    for words in ("Uptake, 24 h", "Half-maximal dose"):
        row = box.locator("label.trip-row", has_text=words)
        expect(row.locator("input")).not_to_be_checked()
        row.click()
    box.locator(".trip-foot .solid").click()
    expect(box.locator(".review-message")).to_contain_text("Merged 3 changes")
    page.keyboard.press("Escape")
    done = private(page, tmp_path / "done.json")
    assert layer(done, "cell") == layer(small, "cell")
    assert layer(done, "name")["marks"][0]["text"] == "Uptake, 24 h"

    def grids(project):
        rows = [l for l in project["graph"]["layers"] if l["label"].startswith("Grid ")]
        return [l["marks"][0]["box"]["x"] for l in rows]

    was, now = grids(sent), grids(done)
    assert (now[4] - now[0]) / (was[4] - was[0]) == pytest.approx(0.5 * 0.8, rel=0.002)


def test_layer_ids_are_never_recycled(page, tmp_path):
    figure(page, tmp_path)
    ids = page.evaluate("""async () => {
      const { insert, titleLayer, stateOf } = await import('./arrange.js');
      const first = insert({ w: 900, h: 600 }, [], [titleLayer(900, 600, 'One')], false).states;
      const second = insert({ w: 900, h: 600 }, [], [titleLayer(900, 600, 'Two')], false).states;
      return [first[0].layer.id, second[0].layer.id];
    }""")
    assert ids[0] != ids[1]


def test_grouped_layer_is_not_mistaken_for_the_original(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    deck = Deck(file)
    deck.write(deck.texts()["Uptake"], "Changed")
    returned = deck.save(tmp_path / "back.pptx")
    menu = page.locator("#subject option").all_inner_texts()
    page.select_option("#subject", index=menu.index("name"))
    page.click("#multi")
    page.select_option("#subject", index=menu.index("Vesicle"))
    page.click("#multi")
    page.select_option("#arrange", "merge")
    box = back(page, returned)
    expect(box.locator(".trip-list")).to_contain_text(re.compile("No longer in your project|Grouped or redrawn"))
    expect(box.locator(".trip-foot .solid")).to_have_text("Record without changes")


def test_files_that_cannot_be_used(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    file = send(page, tmp_path / "sent.pptx")
    before = private(page, tmp_path / "before.json")
    data = file.read_bytes()

    def bad(name, content, message):
        path = tmp_path / name
        path.write_bytes(content)
        expect(back(page, path)).to_contain_text(message)
        page.keyboard.press("Escape")

    bad("old.pptx", bytes.fromhex("d0cf11e0a1b11ae1") + b"\0" * 600, "password-protected or an old .ppt")
    bad("text.pptx", b"hello world, not a zip", "Choose a PowerPoint .pptx file")
    bad("cut.pptx", data[: len(data) // 2], "incomplete")
    # A directory that lies about sizes must not inflate without a limit.
    broken = bytearray(data)
    at = broken.index(b"ppt/slides/slide1.xml", broken.rindex(b"ppt/presentation.xml")) - 46 + 24
    broken[at : at + 4] = (64).to_bytes(4, "little")
    bad("lying.pptx", bytes(broken), "incomplete")
    plain = Presentation()
    plain.slides.add_slide(plain.slide_layouts[6])
    plain.save(tmp_path / "plain.pptx")
    bad("plain.pptx", (tmp_path / "plain.pptx").read_bytes(), "no Sci Vector shape IDs")
    other = tmp_path / "other.pptx"
    with ZipFile(file) as old, ZipFile(other, "w") as new:
        for n in old.namelist():
            text = old.read(n)
            new.writestr(n, re.sub(rb'val="[0-9a-f]{16}-', b'val="ffffffffffffffff-', text))
    bad("other.pptx", other.read_bytes(), "sent from another project")
    with ZipFile(file) as old, ZipFile(other, "w") as new:
        for n in old.namelist():
            text = old.read(n)
            if n == "ppt/slides/slide1.xml":
                text = b'<!DOCTYPE x [<!ENTITY a "b">]>' + text
            new.writestr(n, text)
    bad("entity.pptx", other.read_bytes(), "Unsupported XML")
    assert private(page, tmp_path / "after.json") == before


def test_project_files_reject_a_damaged_record(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    send(page, tmp_path / "sent.pptx")
    good = private(page, tmp_path / "good.json")

    def damaged(change):
        data = json.loads(json.dumps(good))
        change(data["meta"]["review"]["decks"][0])
        return page.evaluate(
            """async (data) => { const { validateReview } = await import('./review-state.js');
              try { validateReview(data); return ''; } catch (e) { return e.message; } }""",
            data["meta"]["review"],
        )

    assert damaged(lambda d: None) == ""
    cases = [
        lambda d: d["parts"].pop(),
        lambda d: d.update(token="x"),
        lambda d: d["parts"][0].update(n=-1),
        lambda d: d["charts"][0].update(end=d["charts"][0]["start"]),
        lambda d: d["charts"][0]["rows"].pop(0),
        lambda d: d["returns"].append({"id": "0" * 64, "name": "A", "time": 1, "reply": "", "confirmed": True, "items": []}),
        lambda d: d["returns"].append({"id": "0" * 64, "name": "A", "time": 1, "reply": "", "confirmed": False, "items": [{"kind": "ink", "target": "ink:0", "label": "", "before": "", "after": "", "note": "", "state": "applied", "parts": [0], "value": [{"mark": 99}]}]}),
    ]  # fmt: skip
    for case in cases:
        assert "round-trip record" in damaged(case)
    # The Studio refuses such a file and keeps the open figure.
    good["meta"]["review"]["decks"][0]["parts"].pop()
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(good), encoding="utf8")
    page.click("#projects")
    page.once("dialog", lambda d: d.accept())
    page.locator("#project-library input[type=file]").set_input_files(path)
    expect(page.locator("#project-library [role=status]")).to_contain_text("Could not restore this project")
    page.keyboard.press("Escape")
    assert len(private(page, tmp_path / "kept.json")["meta"]["review"]["decks"][0]["parts"]) > 10


def test_foundations_titles_and_linked_colours(offline_tabs, tmp_path):
    """A display title is not an identity, and a refresh keeps what the author chose."""
    editor = paired(offline_tabs)
    result = editor.evaluate("""async () => {
      const { prepareFigure, editionOf } = await import('./review-figure.js');
      const { matchField } = await import('./review-state.js');
      const { compareNote } = await import('./review-replies.js');
      const { pinTable } = await import('./distances.js');
      const { plot } = await import('./plot.js');
      const { stateOf } = await import('./arrange.js');
      const recipe = { kind: 'plot', style: 'points', heading: 'First title', digits: 2, min: '', max: '', csv: 'id,label,value\\nA,One,1.25\\nB,Two,2.5' };
      const chart = (heading, csv = recipe.csv) => { const study = { key: 'aaaaaaaa-1111-4111-8111-111111111111', recipe: { ...recipe, heading, csv } };
        return { graph: { format: 'sci-vector.graph/1', w: 1400, h: 400, title: 'x' }, states: plot(study.recipe).graph.layers.map((l) => ({ ...stateOf(l), study })) }; };
      const edition = editionOf(prepareFigure(chart('First title')), '', null);
      // An edition from v1.4.7 kept the title inside its origin.
      const old = structuredClone(edition);
      for (const f of old.fields) { delete f.heading; f.ref.origin = JSON.stringify([null, 'Author CSV', 'First title']); }
      const now = prepareFigure(chart('Second title')), other = prepareFigure(chart('First title', recipe.csv.replace('1.25', '1.75')));
      const review = { version: 1, caption: '', links: [], notes: [], editions: [old] };
      const note = { edition: old.id, field: 0 };
      return { now: old.fields.map((f) => matchField(now, f.ref).status), fresh: edition.fields.map((f) => matchField(now, f.ref).status),
        value: matchField(other, old.fields[0].ref).status, facts: compareNote(note, review, now, null).facts };
    }""")
    assert set(result["now"] + result["fresh"]) == {"Matched"}
    assert "Reading" in result["value"] and "Chart title changed" in result["facts"]
    data = private(editor, tmp_path / "linked.json")
    kept = editor.evaluate(
        """async ({ graph, meta }) => {
      const { unpackState } = await import('./project-state.js');
      const { pinTable, distanceStatus } = await import('./distances.js');
      const { states } = unpackState(graph, meta);
      const [model, chart] = [...new Set(states.map((s) => s.study))];
      const named = { ...chart.recipe, heading: 'My title', colors: [['d0-8', 'D66F2A'], ['d9-9', '000000']] };
      const fewer = { ...model, recipe: { ...model.recipe, edits: { ...model.recipe.edits, measures: model.recipe.edits.measures.slice(0, 3) } } };
      return [pinTable(fewer, named).recipe, pinTable(fewer, chart.recipe).recipe, distanceStatus(named, model).issue];
    }""",
        data,
    )
    assert kept[0]["heading"] == "My title" and kept[0]["colors"] == [["d0-8", "D66F2A"]]
    assert kept[1]["heading"].startswith("Distances · ") and "colors" not in kept[1]
    assert kept[2] == ""


def test_phone_layout_dark_theme_and_optional_ai_editor(page, tmp_path):
    from playwright.sync_api import expect

    figure(page, tmp_path)
    deck = Deck(send(page, tmp_path / "sent.pptx"))
    deck.write(deck.texts()["Uptake"], "A title that is much longer than the one the author sent, on a phone")
    deck.write(deck.texts()["5.80"], "5.90")
    deck.fill(deck.part(1, 0), scheme="accent2")
    returned = deck.save(tmp_path / "back.pptx")
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("document.documentElement.toggleAttribute('data-dark', true)")
    box = back(page, returned)
    expect(box.locator("label.trip-row", has_text="Colour")).to_contain_text("#D36143")
    clipped = """() => [...document.querySelectorAll('#round-trip *:not(svg *)')].filter((e) => { const r = e.getBoundingClientRect();
      return r.width && (r.right > innerWidth + 1 || r.left < -1 || getComputedStyle(e).overflowX === 'hidden' && e.scrollWidth > e.clientWidth + 1); })
      .map((e) => e.tagName + ' ' + e.textContent.slice(0, 40))"""
    assert page.evaluate(clipped) == []
    box.get_by_role("button", name="Send", exact=True).click()
    page.wait_for_selector("#round-trip label")
    assert page.evaluate(clipped) == []
    page.keyboard.press("Escape")

    # The optional AI editor shares this script. It keeps working and leaves merging to Browser Studio.
    page.goto(play.ORIGIN + "connected.html?new=1")
    page.wait_for_selector("#art svg")
    page.click("#export")
    expect(page.locator("#round-trip-open")).to_be_hidden()
    page.keyboard.press("Escape")
    page.locator("#file").set_input_files(returned)
    expect(page.locator("#status")).to_contain_text("Merge PowerPoint files in Browser Studio")
