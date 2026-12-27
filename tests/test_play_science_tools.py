"""Exercise scientific objects without mounting the surrounding editor."""

import math

import pytest
import test_play as demo
from harness.graph import Graph

page = demo.page
pytestmark = demo.pytestmark


@pytest.fixture
def studio(page):
    url = demo.ORIGIN + "science-fixture.html"
    page.route(
        url,
        lambda route: route.fulfill(
            content_type="text/html",
            body="""<!doctype html><html lang="en"><meta charset="utf-8">
            <meta http-equiv="Content-Security-Policy"
                  content="default-src 'self'; base-uri 'none'; form-action 'none'">
            <link rel="stylesheet" href="play.css">
            <link rel="stylesheet" href="import.css">
            <link rel="stylesheet" href="science.css">
            <button id="create">Scientific object</button><div id="panel"></div>""",
        ),
    )
    page.goto(url)
    page.evaluate("""async () => {
        const {scienceTools, validateRecipe} = await import('./science.js');
        const {validateGraph} = await import('./import-graph.js');
        window.check = validateRecipe;
        window.historyOfEdits = [];
        window.accept = true;
        const record = (graph, recipe, token) => {
            if (!accept) return false;
            historyOfEdits.push({graph: validateGraph(graph), recipe: check(recipe), token});
            return true;
        };
        window.tools = scienceTools({
            panel: document.querySelector('#panel'), insert: record, replace: record,
            notice: message => window.warning = message,
        });
        document.querySelector('#create').onclick = tools.open;
        window.selectObject = (edited, token) =>
            tools.update({recipe: historyOfEdits.at(-1).recipe, edited, token});
    }""")
    return page


def open_object(studio, kind):
    studio.locator("#create").press("Enter")
    dialog = studio.locator("dialog[open]")
    dialog.locator("[name=kind]").select_option(kind)
    return dialog


def inserted(studio):
    return Graph.model_validate_json(
        studio.evaluate("JSON.stringify(historyOfEdits.at(-1).graph)")
    )


def test_untrusted_recipes_and_lazy_loading(studio):
    assert studio.locator("#panel").is_hidden()
    assert studio.evaluate("""() => {
        const ok = {kind:'moire', angle: 2.3, spacing: 0.246, diameter:12.5};
        if (JSON.stringify(check(ok)) !== JSON.stringify(ok) || check(ok) === ok) return false;
        const bad = [null, [], {}, {kind:'constructor'}, {kind:['moire']},
          {...ok, angle: NaN}, {...ok, spacing: Infinity}, {...ok, angle: '2'},
          {...ok, angle: 1.01}, {...ok, diameter: 30}, {...ok, spacing: 0},
          {...ok, period: 3}, {kind:'moire', spacing:0.6, diameter:10, period:1},
          {...ok, extra: true}, {...ok, ['__proto__']: {}},
          {kind:'protein', pdb:'../x', chain:'A', style:'tube', yaw:0, pitch:0},
          {kind:'protein', pdb:'1A3N', chain:'Z', style:'tube', yaw:0, pitch:0},
          {kind:'vesicle', cut:44, cargo:200, material:'ink', membrane:8}];
        tools.update({recipe:bad[3], token:'invalid', edited:false});
        return bad.every(value => {
            try { check(value); return false; } catch { return true; }
        });
    }""")
    assert studio.evaluate("warning") == "Unknown scientific object."
    assert not studio.evaluate(r"""performance.getEntriesByType('resource').some(
        r => /science-graphs|science-structures|molecules\/|crystal\/|turn\.js/.test(r.name)
    )""")


def test_moire_geometry_and_explicit_replacement(studio):
    from playwright.sync_api import expect

    dialog = open_object(studio, "moire")
    angle = dialog.locator("[name=angle]")
    action = dialog.locator("button.solid")
    angle.fill("0")
    expect(dialog.locator(".science-result")).to_contain_text("No finite period")
    expect(dialog.locator("svg g")).to_have_count(2)
    paths = dialog.locator("svg g").evaluate_all(
        "groups => groups.map(g => [...g.children].map(p => p.getAttribute('d')))"
    )
    assert paths[0] == paths[1]
    angle.fill("0.1")
    expect(dialog.locator(".science-caption")).to_contain_text("beyond")
    expect(dialog.locator("svg g")).to_have_count(2)
    angle.fill("13")
    expect(action).to_be_disabled()
    expect(dialog.locator(".science-message")).to_contain_text("between")
    angle.fill("6")
    dialog.locator("[name=spacing]").fill("0.4")
    length = 0.4 / (2 * math.sin(math.radians(3)))
    expect(dialog.locator(".science-result")).to_contain_text(f"{length:.3f} nm")
    studio.evaluate("window.accept = false")
    action.click()
    expect(dialog).to_be_visible()
    studio.evaluate("window.accept = true")
    action.click()
    graph = inserted(studio)
    lower, upper, marker = graph.layers
    assert lower.id == "lower" and upper.id == "upper"
    assert len(lower.marks) == len(upper.marks)
    assert lower.marks[1].ops != upper.marks[1].ops
    start, end = [op[1] for op in marker.marks[0].ops[:2]]
    # Recover the drawn spacing independently from adjacent dots in one row.
    row = lower.marks[len(lower.marks) // 2].ops
    step = math.dist(row[0][1], row[6][1])
    assert math.dist(start, end) / step == pytest.approx(length / 0.4, abs=0.001)

    studio.evaluate("selectObject(true, 'selection-a')")
    panel = studio.locator("#panel")
    expect(panel.locator(".science-warning")).to_contain_text("undo")
    panel.locator("[name=angle]").fill("8")
    expect(panel.locator(".solid")).to_be_enabled()
    studio.evaluate("selectObject(true, 'selection-a')")
    expect(panel.locator("[name=angle]")).to_have_value("8")
    assert studio.evaluate("historyOfEdits.length") == 1
    studio.evaluate("selectObject(false, 'selection-b')")
    expect(panel.locator("[name=angle]")).to_have_value("6")
    expect(panel.locator(".solid")).to_be_disabled()
    panel.locator("input[type=range]").first.press("ArrowRight")
    expect(panel.locator("[name=angle]")).to_have_value("6.1")
    panel.locator(".solid").click()
    assert studio.evaluate("historyOfEdits.map(e => [e.recipe.angle, e.token])") == [
        [6, None],
        [6.1, "selection-b"],
    ]
    studio.evaluate("tools.update(null)")
    expect(panel).to_be_hidden()
    assert panel.inner_html() == ""


def test_period_drives_twist_without_overdetermining_the_recipe(studio):
    from playwright.sync_api import expect

    dialog = open_object(studio, "moire")
    dialog.locator("[name=driver]").select_option("period")
    period = dialog.locator("[name=period]")
    period.fill("1")
    expect(dialog.locator(".science-message")).to_contain_text("within 12°")
    expect(dialog.locator("button.solid")).to_be_disabled()
    period.fill("4")
    dialog.locator("[name=spacing]").fill("0.246")
    angle = math.degrees(2 * math.asin(0.246 / 8))
    expect(dialog.locator(".science-result")).to_contain_text(f"{angle:.3f}°")
    dialog.locator(".solid").click()
    assert studio.evaluate("historyOfEdits.at(-1).recipe") == {
        "kind": "moire",
        "spacing": 0.246,
        "period": 4,
        "diameter": 12,
    }
    studio.evaluate("selectObject(false, 'inverse')")
    panel = studio.locator("#panel")
    expect(panel.locator("[name=period]")).to_have_value("4")
    expect(panel.locator(".science-result")).to_contain_text(f"{angle:.3f}°")
    panel.locator("[name=driver]").select_option("angle")
    expect(panel.locator("[name=angle]")).to_have_value(f"{angle:.1f}")


def test_sections_round_trip_and_narrow_layout(studio):
    from playwright.sync_api import expect

    studio.set_viewport_size({"width": 320, "height": 650})
    dialog = open_object(studio, "vesicle")
    dialog.locator("[name=cargo]").fill("24")
    dialog.locator("[name=membrane]").fill("18")
    dialog.locator("[name=cut]").fill("38")
    expect(dialog.locator("button.solid")).to_be_enabled()
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    dialog.locator("button.solid").click()
    graph = inserted(studio)
    assert "schematic" in graph.title
    assert graph.layers[-1].id == "cargo"
    assert len(graph.layers[-1].marks) == 24 * 4
    studio.evaluate("selectObject(true, 'section')")
    panel = studio.locator("#panel")
    panel.locator("[name=material]").select_option("ink")
    panel.locator("[name=cargo]").fill("0")
    panel.locator("[name=cut]").fill("100")
    expect(panel.locator(".solid")).to_be_enabled()
    assert panel.evaluate("el => el.scrollWidth <= el.clientWidth")
    panel.locator(".solid").click()
    changed = inserted(studio)
    assert "cargo" not in {layer.id for layer in changed.layers}
    assert changed.layers[1].frame.w > graph.layers[1].frame.w
    assert len(changed.layers[0].marks) < len(graph.layers[0].marks)

    dialog = open_object(studio, "mitochondrion")
    dialog.locator("[name=folds]").fill("11")
    dialog.locator("[name=depth]").fill("78")
    dialog.locator(".solid").click()
    matrix = inserted(studio).layers[-1]
    assert "11 cristae" in matrix.label
    assert matrix.marks[0].ops[-1] == ("Z",)
    studio.evaluate("selectObject(false, 'folds')")
    panel.locator("[name=depth]").fill("20")
    panel.locator(".solid").click()
    assert matrix.marks[0].ops != inserted(studio).layers[-1].marks[0].ops


def test_protein_traces_and_source_switching(studio):
    from playwright.sync_api import expect

    requested = []
    studio.on("request", lambda r: requested.append(r.url))
    dialog = open_object(studio, "protein")
    expect(dialog.locator(".science-result")).to_contain_text("PDB 1A3N")
    dialog.locator("[name=pdb]").select_option("1BL8")
    dialog.locator("[name=chain]").select_option("B")
    dialog.locator("[name=style]").select_option("beads")
    dialog.locator(".solid").click()
    graph = inserted(studio)
    assert graph.title.startswith("PDB 1BL8")
    assert sum(len(l.marks[0].ops) // 2 for l in graph.layers) == 4 * 96
    assert {l.id.split("-")[1] for l in graph.layers} == set("ABCD")
    assert all(l.marks[-1].name == "Trace points" for l in graph.layers)
    studio.evaluate("selectObject(false, 'backbone')")
    panel = studio.locator("#panel")
    panel.locator("[name=yaw]").fill("90")
    panel.locator("[name=chain]").select_option("C")
    panel.locator(".solid").click()
    turned = inserted(studio)
    assert graph.layers[0].marks[0].ops != turned.layers[0].marks[0].ops
    assert sum("1bl8-ribbon.svz" in url for url in requested) == 1
    assert all(url.startswith(demo.ORIGIN) for url in requested)
    panel.locator("[name=residue]").fill("98")
    expect(panel.locator(".science-message")).to_contain_text("1 to 97")
    panel.locator("[name=residue]").fill("12")
    panel.locator(".solid").click()
    assert inserted(studio).layers[-1].label == "Chain C · observed residue 12"


def test_cod_geometry_and_no_stale_previews(studio):
    from playwright.sync_api import expect

    dialog = open_object(studio, "crystal")
    dialog.locator("[name=cod]").select_option("7050897")
    expect(dialog.locator(".science-result")).to_contain_text(
        "COD 7050897 · P 1 21/c 1"
    )
    expect(dialog.locator(".science-caption")).to_contain_text("11.233(3)")
    dialog.locator(".solid").click()
    graph = inserted(studio)
    assert sum(l.role == "cell" for l in graph.layers) == 12
    assert any("C1 / C6" in l.label and "Å" in l.label for l in graph.layers)
    studio.evaluate("selectObject(false, 'packing')")
    panel = studio.locator("#panel")
    panel.locator("[name=view]").select_option("thermal")
    panel.locator("[name=hydrogen]").select_option("show")
    panel.locator("[name=focus]").select_option("O")
    panel.locator("[name=pitch]").fill("30")
    expect(panel.locator(".science-caption")).to_contain_text("50%")
    panel.locator(".solid").click()
    thermal = inserted(studio)
    assert sum(l.role == "node" for l in thermal.layers) == 21
    studio.evaluate("""() => {
        selectObject(false,'thermal');
        tools.update(null);
        tools.open();
    }""")
    studio.keyboard.press("Escape")
    expect(studio.locator("dialog")).to_be_hidden()
    expect(panel).to_be_empty()
    assert studio.evaluate("historyOfEdits.length") == 2
