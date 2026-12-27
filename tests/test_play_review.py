"""Offline review round trips, precision boundaries and same-value row identity."""

import json
from zipfile import ZipFile

import test_play as play
from test_play_revisions import offline_tabs as offline_tabs, paired, private

page = play.page
pytestmark = play.pytestmark


def download(page, label, path):
    with page.expect_download() as d:
        page.get_by_role("button", name=label, exact=True).click()
    d.value.save_as(path)
    return path


def open_review(page):
    page.click("#export")
    page.click("#interactive")
    page.wait_for_selector("#figure-review[open]")
    return page.locator("#figure-review")


def test_offline_return_and_comparison(offline_tabs, tmp_path):
    from playwright.sync_api import expect
    from pptx import Presentation

    editor = paired(offline_tabs)
    box = open_review(editor)
    box.locator("textarea").fill("Check PT1–N2 · ")
    box.locator("select").select_option(index=3)
    box.get_by_text("Insert reading", exact=True).click()
    expect(box.locator(".legend button")).to_have_text("2.021 Å")
    expect(box.locator("circle.trace")).to_have_count(2)
    expect(box.locator(".review-notice")).to_contain_text("share a plotted value")
    html = download(editor, "Review · HTML", tmp_path / "review.html")
    project = download(editor, "Download private project", tmp_path / "author.json")
    saved = json.loads(project.read_bytes())
    old = saved["meta"]["review"]["editions"][0]
    assert old["fields"][3]["ref"]["id"] == "d0-2"
    assert old["fields"][3]["ref"]["key"] == saved["meta"]["studies"][1]["key"]
    drawing = download(editor, "Paper · SVG", tmp_path / "paper.svg")
    deck = download(editor, "Paper · PPTX", tmp_path / "paper.pptx")
    explore = download(editor, "Explore · HTML", tmp_path / "explore.html")
    with ZipFile(deck) as z:
        files = [b"".join(z.read(n) for n in z.namelist())]
    files.extend(path.read_bytes() for path in (html, drawing, explore))
    for data in files:
        assert b"2.021" in data
        for secret in [
            b"2.021169",
            b"2.020745",
            b"d0-2",
            b"id,label,value",
            b"spatial",
            old["fields"][3]["ref"]["key"].encode(),
        ]:
            assert secret not in data
    assert b'id="comment-text"' not in explore.read_bytes()
    box.locator("input[type=checkbox]").check()
    full = download(editor, "Explore · HTML", tmp_path / "full.html")
    assert b"2.021169" in full.read_bytes()
    box.locator("input[type=checkbox]").uncheck()
    box.get_by_text("Locate in Studio", exact=True).click()
    expect(editor.locator("#art .distance-site")).to_have_count(2)

    # Use a file URL in a fresh browser context with the network disabled.
    browser = editor.context.browser
    reader = browser.new_page(offline=True, viewport={"width": 390, "height": 844})
    errors = []
    reader.on("pageerror", lambda error: errors.append(str(error)))
    reader.goto(html.as_uri())
    assert reader.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # A shared Pt site has four targets. A click cannot pick a row by value.
    reader.locator('g[data-targets="0,1,2,3"]').first.evaluate(
        "g => g.dispatchEvent(new MouseEvent('click', {bubbles:true}))"
    )
    expect(reader.locator(".detail-line button")).to_have_count(4)
    expect(reader.locator("#comment-text")).to_be_disabled()
    reader.locator(".legend button").press("Enter")
    expect(reader.locator("#comment-text")).to_be_enabled()
    expect(reader.locator("#comment-target")).to_contain_text("PT1–N2")
    expect(reader.locator("circle.trace")).to_have_count(2)
    reader.locator("#reviewer").fill("A")
    question = '</textarea><img src="x" onerror="alert(1)"> Why equal?'
    reader.fill("#comment-text", question)
    reader.locator(".readings button").nth(2).click()
    expect(reader.locator("#comment-target")).to_contain_text("PT1–N2")
    reader.click("#add-note")
    with reader.expect_download() as d:
        reader.click("#return")
    comments = tmp_path / "comments.json"
    d.value.save_as(comments)
    assert json.loads(comments.read_bytes())["comments"][0]["field"] == 3
    reader.close()
    assert not errors
    static = browser.new_page(offline=True, java_script_enabled=False)
    static.goto(html.as_uri())
    assert static.locator("svg text").count() > 10
    expect(static.locator(".legend")).to_contain_text("2.021 Å")
    static.close()

    editor.reload()
    editor.click("#projects")
    editor.locator("#project-library input").set_input_files(project)
    expect(editor.locator("#project-library")).to_be_hidden()
    editor.select_option("#arrange", "publication")
    editor.select_option("#layout-width", "89")
    editor.click("#apply-layout")
    box = open_review(editor)
    box.get_by_text("Comments & replies", exact=True).click()
    upload = box.locator("input[type=file]")
    upload.set_input_files(comments)
    expect(box.locator("li")).to_contain_text(question)
    assert not box.locator("img").count()
    box.get_by_text("Cancel import").click()
    expect(box.locator("li")).to_have_count(0)
    upload.set_input_files(comments)
    box.get_by_text("Import 1 new", exact=True).click()
    expect(box.locator(".review-facts")).to_contain_text("89 mm")
    editor.keyboard.press("Escape")
    editor.click("#undo")
    assert private(editor, tmp_path / "undone.json")["meta"]["review"]["notes"] == []
    editor.click("#redo")
    box = open_review(editor)
    box.get_by_text("Comments & replies", exact=True).click()
    upload.set_input_files(comments)
    expect(box.locator(".review-message")).to_contain_text("already imported")
    box.locator("textarea").fill("Both distances round to 2.021 Å.")
    box.get_by_text("Save reply").click()
    draft = download(editor, "Responses · TXT", tmp_path / "draft.txt")
    assert (
        b"Unresolved (1)" in draft.read_bytes()
        and b"Both distances" not in draft.read_bytes()
    )
    box.locator("input[type=checkbox]").check()
    box.get_by_text("Save reply").click()
    final = download(editor, "Responses · TXT", tmp_path / "response.txt")
    assert (
        b"Both distances" in final.read_bytes()
        and b"Unresolved (0)" in final.read_bytes()
    )
    slide = download(editor, "Comparison · PPTX", tmp_path / "comparison.pptx")
    assert len(Presentation(slide).slides) == 1
    with ZipFile(slide) as z:
        xml = z.read("ppt/slides/slide1.xml")
        assert b"Both distances" in xml and b"2.021169" not in xml
        assert b"<p:pic" not in xml
    editor.keyboard.press("Escape")
    with editor.expect_popup() as source:
        editor.click("#revise-source")
    viewer = source.value
    viewer.locator("#inspect summary").click()
    viewer.click("#undoPin")
    viewer.click("#studio")
    editor.get_by_text("Review changed distances").click()
    editor.locator("#research .plot-review input").check()
    editor.click("#research .solid")
    box = open_review(editor)
    expect(box.locator(".review-notice")).to_contain_text("Original reading removed")
    expect(box.get_by_text("Review · HTML")).to_be_disabled()
    box.get_by_text("Comments & replies", exact=True).click()
    expect(box.locator(".review-facts")).to_contain_text("Original reading removed")
    expect(box.get_by_text("Comparison · PPTX")).to_be_disabled()
    expect(box.locator(".review-pair section").first).to_contain_text("PT1–N2")
    assert not box.get_by_text("Locate in Studio").count()


def test_identity_matrix(offline_tabs, tmp_path):
    """Two sources × two real layouts × six mutations, including a tied value."""
    editor = paired(offline_tabs)
    checks = []
    for width in (183, 89):
        editor.select_option("#arrange", "publication")
        editor.select_option("#layout-width", str(width))
        editor.click("#apply-layout")
        data = private(editor, tmp_path / f"layout-{width}.json")
        assert data["meta"]["widthMM"] == width
        result = editor.evaluate(
            r"""async ({graph, meta}) => {
            const {unpackState} = await import('./project-state.js');
            const {prepareFigure} = await import('./review-figure.js');
            const {matchField} = await import('./review-state.js');
            const {pinTable} = await import('./distances.js');
            const {plot} = await import('./plot.js');
            const {stateOf,fit,extent} = await import('./arrange.js');
            const {states} = unpackState(graph,meta);
            const model = states.find(s => s.study?.recipe.app === 'chemistry').study;
            const chart = states.find(s => s.study?.recipe.distance).study;
            const region = extent(states.filter(s => s.study === chart));
            const cases = {};
            for (const chemistry of [true,false]) {
              const figure = (op) => {
                const source = structuredClone(model);
                const r = source.recipe;
                const csv = ['n1,First,2.020745,mg','n2,Second,2.021169,mg'];
                const unit = op === 'precision';
                if (op === 'reorder') { r.edits.measures.reverse(); csv.reverse(); }
                if (op === 'delete') { r.edits.measures.pop(); csv.pop(); }
                if (op === 'change') {
                  r.spatial.atoms[2][3] += .01;
                  csv[1] = 'n2,Second,2.021249,mg';
                }
                if (unit) r.edits.digits = 2;
                if (op === 'source') source.key = crypto.randomUUID();
                const recipe = chemistry ? pinTable(source).recipe : {
                  kind:'plot',heading:'Trial',min:'',max:'',style:'points',digits:3,
                  citation:op === 'source' ? 'Experiment 2' : 'Experiment 1',
                  csv:['id,label,value,unit',...csv].join('\n').replaceAll(',mg',unit ? ',g' : ',mg')
                };
                const chartStates = (key) => {
                  const study = {key,recipe};
                  const layers = plot(recipe).graph.layers;
                  return fit(layers,extent(layers.map(stateOf)),region).map(l => ({...stateOf(l),study}));
                };
                const parts = states.filter(s => s.study === model).map(s => ({...s, study:source}));
                if (op === 'copy') parts.push(...chartStates(crypto.randomUUID()));
                if (op !== 'onlyCopy') parts.push(...chartStates(chart.key));
                else parts.push(...chartStates(crypto.randomUUID()));
                const view = prepareFigure({graph,states:parts});
                if (view.issues.length) throw Error(view.issues[0]);
                return view;
              };
              const original = figure('original');
              const {ref,sites} = original.fields.at(-1);
              for (const op of ['reorder','copy','change','precision','delete','source']) {
                const {field,changed,status} = matchField(figure(op),ref);
                if (field && (field.ref.id !== ref.id || field.ref.key !== ref.key ||
                    JSON.stringify(field.sites) !== JSON.stringify(sites))) throw Error('Wrong target');
                const ok = op === 'reorder' ? field.row === 1 && !changed :
                  op === 'copy' ? !changed && field && !matchField(figure('onlyCopy'),ref).field :
                  op === 'delete' ? !field && status.includes('removed') :
                  op === 'source' ? !field && status.includes('Source changed') : changed;
                cases[(chemistry ? 'Chemistry' : 'CSV') + '/' + op] = !!ok;
              }
            }
            return cases;
            }""",
            data,
        )
        assert len(result) == 12 and all(result.values()), result
        checks.extend(result.values())
    assert len(checks) == 24


def test_sharing_guards(page, tmp_path):
    from playwright.sync_api import expect

    page.goto(play.ORIGIN + "import.html?new=1")
    page.click("#science")
    box = page.locator(".science-dialog")
    box.locator("[name=kind]").select_option("plot")
    box.locator("[name=digits]").select_option("3")
    box.locator("[name=citation]").fill("Checked <script>window.injected=true</script>")
    box.locator("textarea").fill(
        "id,label,value,low,high\n"
        "private-A,Group A,2.021146,2.014832,2.052599\n"
        "private-B,Group B,2.020799,2.008922,2.055234\n"
        "private-C,WITHHELD,3.879578,3.424234,3.998427"
    )
    box.locator(".solid").click()
    original = private(page, tmp_path / "hidden.json")
    original["meta"]["hidden"] = [original["graph"]["layers"][-2]["id"]]
    (tmp_path / "hidden.json").write_text(json.dumps(original), encoding="utf8")
    page.reload()
    page.click("#projects")
    page.locator("#project-library input").set_input_files(tmp_path / "hidden.json")
    panel = open_review(page)
    expect(panel.locator(".readings button")).to_have_count(6)
    panel.locator("select").select_option(index=1)
    panel.get_by_text("Insert reading", exact=True).click()
    expect(panel.locator(".legend")).to_have_text("2.015")
    xs = panel.locator(".reader svg g[data-targets] path:last-child").evaluate_all(
        "(paths) => paths.map(p => p.getBBox().x)"
    )
    assert len(xs) == 2 and xs[0] == xs[1]
    for full in [False, True]:
        panel.locator("input[type=checkbox]").set_checked(full)
        for label, suffix in [
            ("Review · HTML", "html"),
            ("Paper · SVG", "svg"),
            ("Paper · PPTX", "pptx"),
        ]:
            path = download(page, label, tmp_path / f"shared-{full}.{suffix}")
            if suffix == "pptx":
                with ZipFile(path) as z:
                    data = b"".join(z.read(n) for n in z.namelist())
            else:
                data = path.read_bytes()
            for marker in [
                b"WITHHELD",
                b"private-",
                b"3.879578",
                b"3.998427",
                b"<script>window.injected",
            ]:
                assert marker not in data
            assert (b"2.021146" in data) == full
            if not full:
                assert b"2.014832" not in data and b"2.052599" not in data
    panel.locator("input[type=checkbox]").uncheck()
    backup = download(page, "Download private project", tmp_path / "backup.json")
    review = json.loads(backup.read_bytes())["meta"]["review"]
    assert page.evaluate(
        r"""async review => {
          const {readComments,validateReview,matchField,captionParts} = await import('./review-state.js');
          const {prepareFigure} = await import('./review-figure.js');
          const {plot} = await import('./plot.js');
          const {stateOf} = await import('./arrange.js');
          const edition = review.editions[0];
          const a = {id:crypto.randomUUID(), field:1, text:'Why?', author:'A'};
          const b = {...a,id:crypto.randomUUID(),author:'B'};
          const file = {format:'sci-vector.comments/1',edition:edition.id,comments:[a,b]};
          const notes = readComments(review,file);
          const saved = {...review,notes};
          validateReview(saved);
          if (notes.length !== 2 || readComments(saved,file).length) return false;
          const rejected = (f) => {try { f(); return false; } catch {return true;}};
          if (![ {...file,edition:crypto.randomUUID()}, {...file,comments:[a,a]},
            {...file,comments:[{...a,field:99}]}, {...file,comments:[{...b,text:'Conflicting'}]},
            {...file,comments:[{...a,text:{}}]}, {...file,comments:[{...a,html:'<script>'}]}]
            .every(f => rejected(() => readComments(saved,f)))) return false;
          if (!rejected(() => validateReview({...saved,editions:[edition,edition]}))) return false;
          const recipe = {kind:'plot',style:'points',digits:3,heading:'Plot',min:'',max:'',
            csv:'id,label,value,low,high\nA,Tied,1,0,2\nB,Tied,1,0,2',interval:'SD'};
          const study = {key:crypto.randomUUID(),recipe};
          const make = () => {
            const graph = plot(recipe).graph;
            return prepareFigure({graph,states:graph.layers.map(l => ({...stateOf(l),study,locked:true}))});
          };
          const r = make().fields[0].ref;
          if (matchField(make(),r).status !== 'Locked') return false;
          recipe.interval = 'SE';
          if (!captionParts('value [[1]]',[r],make()).errors.length) return false;
          recipe.csv = 'label,value\nA,1\nB,1';
          if (make().fields.length || matchField(make(),r).field) return false;
          recipe.csv = 'id,label,value\nA,Tied,1\nA,Tied,1';
          return rejected(() => plot(recipe));
        }""",
        review,
    )
