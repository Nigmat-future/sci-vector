"""Offline publication matrix for one or more Sci Vector graphs.

Examples (from the repository root):
    python sci-vector/scripts/sci_vector.py journal-sheet figures/ -o proof
    python sci-vector/scripts/sci_vector.py journal-sheet a/graph.json b/ --widths-mm 85 114 180 -o proof
    python sci-vector/scripts/sci_vector.py journal-sheet a/ b/ --profiles nature-single nature-double --proof-pdf -o proof

A directory means its graph.json, or its immediate children's graph.json files.
Inputs are read only. Each invocation needs a new output directory.
"""

from __future__ import annotations

import argparse
import csv
import json
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path

from harness.delivery import new_output
from harness.exports import render_png, svg_text, write_pdf
from harness.graph import MAX_BYTES, Graph
from publication import Profile, preflight
from publication.profile import PRESETS


def discover(inputs):
    """Preserve explicit order, skipping hidden staging folders and duplicates."""
    files = {}
    for src in map(Path, inputs):
        if src.is_dir():
            local = src / "graph.json"
            matches = (
                [local]
                if local.is_file()
                else sorted(
                    p
                    for p in src.glob("*/graph.json")
                    if not p.parent.name.startswith(".") and p.is_file()
                )
            )
            if not matches:
                raise ValueError(f"No graph.json in {src} or its immediate children.")
        else:
            matches = [src]
        for path in matches:
            if not path.is_file():
                raise ValueError(f"Missing graph: {path}")
            files.setdefault(path.resolve(), path)
    if not files:
        raise ValueError("Select one or more input figures.")
    return list(files.values())


def settings(profiles=(), widths=()):
    """Named presets retain their own rules. Custom widths share generic defaults."""
    choices = [Profile(id=name) for name in profiles]
    choices.extend(
        Profile(width_mm=value, label=f"Custom · {value:g} mm") for value in widths
    )
    if not choices:
        return [Profile(id="single"), Profile(id="double")]
    if len({(p.id, p.width_mm) for p in choices}) != len(choices):
        raise ValueError("Duplicate profile or width.")
    return choices


def scan(path, profiles, writer, stage):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"Graph too large: {path.name}")
    data = path.read_bytes()
    scene = Graph.model_validate_json(data).scene()
    item = {
        "name": path.parent.name if path.name == "graph.json" else path.name,
        "sha256": sha256(data).hexdigest(),
        "title": scene.title,
        "checks": [],
    }
    # Always derive the proof from the validated graph, never an adjacent image.
    width = max(1, round(480 * scene.w / max(scene.w, scene.h)))
    preview = b64encode(render_png(svg_text(scene), width)).decode("ascii")
    for profile in profiles:
        report = preflight(scene, profile)
        check = {"report": report, "page": None}
        if writer is not None and report["status"] != "blocked":
            proof = stage / "current.pdf"
            write_pdf(scene, proof, width_mm=profile.width_mm)
            with proof.open("rb") as stream:
                writer.append(stream)
            proof.unlink()
            check["page"] = len(writer.pages)
        item["checks"].append(check)
    return item, preview


def safe_cell(value):
    # Do not let imported names turn into spreadsheet formulae.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def write_csv(sheet, path):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(
            [
                "figure",
                "name",
                "sha256",
                "profile",
                "width_mm",
                "height_mm",
                "dpi",
                "status",
                "smallest_font_pt",
                "smallest_line_pt",
                "minimum_cvd_delta_e",
                "warnings",
                "errors",
                "codes",
                "pdf_page",
            ]
        )
        for i, figure in enumerate(sheet["figures"], 1):
            for check in figure["checks"]:
                r = check["report"]
                d, m = r["dimensions"], r["metrics"]
                rows.writerow(
                    [
                        i,
                        safe_cell(figure["name"]),
                        figure["sha256"],
                        r["profile"]["id"],
                        d["width_mm"],
                        d["height_mm"],
                        d["dpi"],
                        r["status"],
                        m.get("smallest_font_pt"),
                        m.get("smallest_line_pt"),
                        m.get("minimum_cvd_delta_e"),
                        len(r["warnings"]),
                        len(r["errors"]),
                        " ".join(sorted({x["code"] for x in r["issues"]})),
                        check["page"],
                    ]
                )


def build(inputs, out, *, profiles=(), widths=(), proof_pdf=False):
    paths = discover(inputs)
    columns = settings(profiles, widths)
    sheet = {
        "format": "sci-vector.journal-sheet/1",
        "profiles": [p.model_dump(mode="json") for p in columns],
        "figures": [],
    }
    previews = []
    counts = Counter({"pass": 0, "review": 0, "blocked": 0})
    with new_output(Path(out)) as stage:
        writer = None
        if proof_pdf:
            from pypdf import PdfWriter

            writer = PdfWriter()
        for path in paths:
            try:
                row, preview = scan(path, columns, writer, stage)
            except (ValueError, OSError) as exc:
                raise ValueError(f"{path}: {exc}") from exc
            sheet["figures"].append(row)
            previews.append(preview)
            counts.update(check["report"]["status"] for check in row["checks"])
        sheet["summary"] = dict(counts)
        sheet["proof_pages"] = len(writer.pages) if writer is not None else 0
        if sheet["proof_pages"]:
            writer.write(str(stage / "proof.pdf"))
        (stage / "report.json").write_text(
            json.dumps(sheet, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf8",
        )
        write_csv(sheet, stage / "matrix.csv")
        (stage / "index.html").write_text(html(sheet, previews), encoding="utf8")
    return sheet


def register(sub):
    configure(
        sub.add_parser(
            "journal-sheet", help="Check figures at multiple publication sizes"
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    configure(parser)
    return run(parser.parse_args(argv))


def configure(parser):
    parser.set_defaults(error=parser.error)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument(
        "-o", "--out", required=True, type=Path, help="New output directory"
    )
    parser.add_argument(
        "--profiles",
        nargs="+",
        choices=list(PRESETS),
        default=[],
        help="Existing publication presets",
    )
    parser.add_argument(
        "--widths-mm",
        nargs="+",
        type=float,
        default=[],
        help="Extra widths using generic defaults",
    )
    parser.add_argument(
        "--proof-pdf",
        action="store_true",
        help="Add an actual-size vector proof of non-blocked cells",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return 3 for review findings as well as blocked cases",
    )


def run(args):
    try:
        sheet = build(
            args.inputs,
            args.out,
            profiles=args.profiles,
            widths=args.widths_mm,
            proof_pdf=args.proof_pdf,
        )
    except (ValueError, OSError) as exc:
        args.error(str(exc))
    summary = sheet["summary"]
    print(
        json.dumps(
            {
                "index": str(args.out / "index.html"),
                "figures": len(sheet["figures"]),
                "proof_pages": sheet["proof_pages"],
                **summary,
            },
            ensure_ascii=False,
        )
    )
    return 3 if summary["blocked"] or args.strict and summary["review"] else 0


STATUS = {"pass": "Pass", "review": "Review", "blocked": "Blocked"}


def reading(value):
    return "—" if value is None else f"{value:.2f}"


def detail(check):
    r = check["report"]
    dim, m, p = r["dimensions"], r["metrics"], r["profile"]
    page = check["page"]
    link = (
        f'<a class="dark" href="proof.pdf#page={page}">Proof page {page} ↗</a>'
        if page
        else ""
    )
    stats = ""
    for label, key, limit in (
        ("Smallest text · pt", "smallest_font_pt", "min_font_pt"),
        ("Largest text · pt", "largest_font_pt", "max_font_pt"),
        ("Finest stroke · pt", "smallest_line_pt", "min_line_pt"),
        ("Text contrast", "minimum_text_contrast", "min_contrast"),
        ("Minimum simulated ΔE76", "minimum_cvd_delta_e", "min_cvd_delta_e"),
    ):
        op = "≤" if limit.startswith("max_") else "≥"
        rule = f"{op} {p[limit]:g}" if p.get(limit) is not None else "—"
        stats += (
            f"<tr><td>{label}</td><td>{reading(m.get(key))}</td><td>{rule}</td></tr>"
        )
    findings = []
    for item in r["issues"]:
        target = item["layer"]
        if item["mark"] is not None:
            target += f"--{item['mark']}"
        findings.append(
            f"<li><b>{escape(item['code'])}</b> {escape(target)}<br>{escape(item['message'])}</li>"
        )
    colors = ""
    for key, pair in r["color_vision"].items():
        a, b = pair["first"], pair["second"]
        colors += f"""<div class="pair"><i style="background:#{a}"></i><i style="background:#{b}"></i>
        <span>{escape(key)}<small>#{a} / #{b}</small></span>
        <strong>{pair["normal_delta_e"]:.1f} → {pair["simulated_delta_e"]:.1f}</strong></div>"""
    notes = "".join(f"<li>{escape(text)}</li>" for text in r["notes"])
    sources = " ".join(
        f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">Source {i} ↗</a>'
        for i, url in enumerate(p["sources"], 1)
        if url.startswith("https://")
    )
    return f"""<p>{dim["width_mm"]:g} × {dim["height_mm"]:.2f} mm &nbsp;·&nbsp;
    {dim["width_px"]} × {dim["height_px"]} px at {dim["dpi"]} DPI</p>
    {link}<h3>Measurements</h3>
    <table><thead><tr><th>Metric</th><th>Observed</th><th>Rule</th></tr></thead><tbody>{stats}</tbody></table>
    <small>— indicates no measurement or no configured limit.</small>
    <h3>Findings · {len(findings)}</h3><ul>{"".join(findings) or "<li>No configured check raised an issue.</li>"}</ul>
    {("<h3>Closest colour pairs · ΔE76</h3>" + colors) if colors else ""}
    <details><summary>Scope and preset references</summary><ul>{notes}</ul>{sources}</details>"""


def html(sheet, previews):
    figures = sheet["figures"]
    cols = sheet["profiles"]
    max_width = max(p["width_mm"] for p in cols)
    ncols = len(cols)
    headers = "".join(
        f'<th scope="col">{p["width_mm"]:g} mm<small>{escape(p["label"])}</small></th>'
        for p in cols
    )
    rows = []
    for i, (f, preview) in enumerate(zip(figures, previews, strict=True), 1):
        name = escape(f["name"])
        title = escape(f["title"])
        cells = []
        states = set()
        for j, check in enumerate(f["checks"]):
            report = check["report"]
            state = report["status"]
            states.add(state)
            m = report["metrics"]
            dim = report["dimensions"]
            count = len(report["issues"])
            pct = 100 * dim["width_mm"] / max_width
            cells.append(f'''<td><button class="check {state}" aria-haspopup="dialog"
            aria-label="{name}, {escape(cols[j]["label"])}, {STATUS[state]}, {count} findings">
            <span>{STATUS[state]} <b>{count}</b> <em>↗</em></span>
            <small>Type {reading(m.get("smallest_font_pt"))} &nbsp; Line {reading(m.get("smallest_line_pt"))} pt</small>
            <small>Height {dim["height_mm"]:.1f} mm</small>
            <i class="bar" style="width:{pct:.3f}%"></i></button>
            <template>{detail(check)}</template></td>''')
        rows.append(f'''<tr data-state="{" ".join(sorted(states))}"><th scope="row"><div class="label">
            <img alt="" src="data:image/png;base64,{preview}"><div><small>FIG. {i:02}</small>
            <strong>{name}</strong><small>{title}</small></div></div></th>{"".join(cells)}</tr>''')
    link = (
        '<a class="dark" href="proof.pdf">Vector proof ↗</a>'
        if sheet["proof_pages"]
        else ""
    )
    stats = "".join(
        f'<option value="{key}">{label} · {sheet["summary"][key]}</option>'
        for key, label in STATUS.items()
    )
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
    <title>Print preflight · Sci Vector</title><style>{CSS}</style></head>
    <body><main><header><b>SCI VECTOR &nbsp; / &nbsp; PUBLICATION</b><nav>
    <a href="matrix.csv" download>CSV ↓</a><a href="report.json" download>JSON ↓</a>{link}</nav></header>
    <h1>Print preflight</h1><p class="sub">{len(figures)} figures &nbsp;·&nbsp; {ncols} print settings &nbsp;·&nbsp; {len(figures) * ncols} checks</p>
    <section><div><input type="search" placeholder="Find a figure" aria-label="Find a figure">
    <select aria-label="Filter by check status"><option value="">All checks</option>{stats}</select></div>
    <small id="total" aria-live="polite"></small></section>
    <div id="scroll"><table class="matrix"><thead><tr><th scope="col">Figure<small>Source graph</small></th>{headers}</tr></thead>
    <tbody>{"".join(rows)}</tbody></table></div>
    <p class="note">Select a result to inspect findings and layer IDs. Bars show relative print widths. A dash means no measurement.
    Status counts refer to checks. Filtering keeps complete rows for comparison.</p>
    <footer>Preset rules are local snapshots. Verify current journal requirements. A pass does not establish scientific accuracy or acceptance.
    {"Print proof pages at 100% without scaling. Blocked cases have no proof page." if sheet["proof_pages"] else ""}</footer>
    </main><dialog aria-labelledby="selection"><form method="dialog"><button aria-label="Close">×</button></form>
    <div id="view"></div></dialog><script>{JS}</script></body></html>"""


CSS = """
*{box-sizing:border-box}body{margin:0;color:#1b3035;background:#f6f6f2;font:15px/1.45 Arial,sans-serif;font-variant-numeric:tabular-nums}
main{width:94%;max-width:1600px;margin:auto;padding-bottom:28px}header,section,nav,.label,.pair{display:flex;align-items:center;gap:15px;flex-wrap:wrap}
header,section{justify-content:space-between;padding:19px 0}header{border-bottom:1px solid #b8c4bf;font-size:12px;letter-spacing:.09em}
a{color:#105950;text-underline-offset:3px;letter-spacing:0;font-size:14px}.dark{display:inline-block;padding:9px 14px;background:#163f40;color:white;text-decoration:none;border-radius:5px}
h1{margin:32px 0 0;font:normal clamp(40px,5vw,72px)/1.05 Georgia,serif;letter-spacing:-.045em}.sub{font-size:17px;margin:10px 0}
small{display:block;color:#516369;font-size:13px;font-weight:normal;margin-top:4px}.note,footer{color:#53646b;font-size:14px}
input,select,button{font:inherit;color:inherit;border:none;cursor:pointer}input,select{border:1px solid #bcc8c4;padding:9px 12px;border-radius:4px;background:#fff;margin:3px 6px 3px 0;max-width:100%}
input{cursor:text}#scroll{overflow:auto;max-height:68vh;border:1px solid #cfd8d5;background:white}
table{width:100%;border-collapse:separate;border-spacing:0;text-align:left}td,th{padding:12px;border-bottom:1px solid #dbe2e0}
.matrix th{min-width:180px}.matrix td{min-width:177px;padding:9px}.matrix thead th{position:sticky;top:0;background:#edf1ef;z-index:2}
.matrix th:first-child{min-width:292px;position:sticky;left:0;background:white;z-index:1}.matrix thead th:first-child{z-index:3;background:#edf1ef}
.label{flex-wrap:nowrap;gap:12px;overflow-wrap:anywhere}.label img{width:96px;height:78px;object-fit:contain}
.check{display:block;text-align:left;width:100%;padding:12px;background:var(--bg);color:var(--ink);border-radius:4px}
.check:hover,.check:focus-visible{outline:2px solid var(--ink)}.check span{font-weight:bold}.check b{font-weight:normal;margin-left:5px}em{float:right;font-style:normal}
.pass{--bg:#e7f5ec;--ink:#176043}.review{--bg:#fcf3e1;--ink:#875010}.blocked{--bg:#fbe8e7;--ink:#932e2d}
.bar{display:block;height:3px;background:currentColor;margin-top:12px}footer{border-top:1px solid #ced7d3;padding-top:15px;margin-top:22px}
dialog{border:none;max-width:min(610px,94vw);width:610px;max-height:90vh;padding:26px;color:inherit;overflow-wrap:anywhere}dialog::backdrop{background:#09252999}
dialog button{background:#e1eae6;float:right;font-size:24px;width:38px;height:38px;border-radius:50%}h2{font:normal 28px Georgia,serif;margin:10px 40px 0 0}h3{font-size:17px;margin:22px 0 8px}
dialog th,dialog td{padding:8px 5px}li{margin-bottom:10px}ul{padding-left:20px}
.pair{padding:6px 0;gap:5px}.pair i{display:block;width:27px;height:30px;border:1px solid #2332}.pair strong{margin-left:auto}
details{margin-top:16px}summary{cursor:pointer}
@media(max-width:740px){.matrix th:first-child{min-width:158px;max-width:158px}.label{display:block}.label img{width:84px;height:55px}.matrix td{min-width:166px}dialog{padding:16px}main{width:96%}}
@media print{nav,section,dialog{display:none}#scroll{overflow:visible;max-height:none}.matrix th,.matrix td,.matrix th:first-child{min-width:0;position:static}.label{display:block}.matrix tr{break-inside:avoid}.check{padding:2px}body,small{font-size:10px}}
"""

JS = """
const q=s=>document.querySelector(s);
const rows=[...document.querySelectorAll('.matrix tbody tr')];
function filter(){
  const query=q('input').value.toLowerCase().trim(),state=q('select').value;
  for(const row of rows) row.hidden=!row.dataset.state.includes(state)||!row.cells[0].textContent.toLowerCase().includes(query);
  q('#total').textContent=rows.filter(r=>!r.hidden).length+' / '+rows.length+' figures';
}
q('input').oninput=filter;q('select').onchange=filter;filter();
for(const btn of document.querySelectorAll('.check'))btn.onclick=()=>{
  const caption=document.createElement('h2');
  caption.id='selection';caption.textContent=btn.getAttribute('aria-label');
  q('#view').replaceChildren(caption,btn.nextElementSibling.content.cloneNode(true));
  q('dialog').showModal();q('dialog').scrollTop=0;
};
"""

if __name__ == "__main__":
    raise SystemExit(main())
