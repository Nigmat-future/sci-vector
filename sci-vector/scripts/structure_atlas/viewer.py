"""Self-contained comparison of two drawings registered to the same view."""

import json
from html import escape


def viewer(svg, record):
    # Reuse the exact exported paths. No duplicate raster render, server or file fetch.
    body = svg.split(">", 1)[1].rsplit("</svg>", 1)[0]
    looks = record["looks"]
    rows = [
        [p["box"] for p in record["panels"] if p["angle"] == angle]
        for angle in record["angles"]
    ]
    title = escape(record["title"])
    entry = ("PDB " if record["pdb"] else "") + escape(record["entry_id"])
    credit = escape(record["doi"])
    note = escape(record["note"])

    def options(items, active):
        return "".join(
            f'<option value="{i}"{" selected" if i == active else ""}>{escape(name)}</option>'
            for i, name in enumerate(items)
        )

    styles = [look.capitalize() for look in looks]
    angles = [f"{record['axis'].upper()} · {a:g}°" for a in record["angles"]]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>{title} · {entry}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#fcfbf7;color:#172b38;font:16px system-ui,sans-serif}}
main{{width:min(96vw,780px);margin:0 auto;padding:24px 12px}}
header,.controls{{display:flex;align-items:center;justify-content:space-between;gap:8px}}
header{{border-bottom:1px solid #213440;padding-bottom:14px}}
h1{{font:normal clamp(23px,5vw,42px) Georgia,serif;margin:0}}strong{{color:#a63822}}
.controls{{margin:14px 0;flex-wrap:wrap}}label{{display:grid;gap:5px;color:#526572;font-size:13px}}
select{{font:600 15px system-ui,sans-serif;color:#162f41;background:white;border:1px solid #adbac2;
border-radius:4px;padding:7px 6px;max-width:29vw}}
#stage{{position:relative;aspect-ratio:1;width:min(100%,62vh);margin:auto;touch-action:none;
cursor:ew-resize;--split:50%;overflow:hidden;border:1px solid #dbe0e2}}
#stage svg{{position:absolute;inset:0;width:100%;height:100%;overflow:hidden}}
#leftArt{{clip-path:inset(0 calc(100% - var(--split)) 0 0)}}
#stage:after{{content:"";position:absolute;left:var(--split);top:0;height:100%;width:1px;
background:white;box-shadow:0 0 0 1px #182c3970}}
input{{width:min(100%,62vh);display:block;margin:14px auto;accent-color:#b43a21;cursor:ew-resize}}
footer{{border-top:1px solid #ced2d5;line-height:1.55;padding-top:12px;color:#455865;font-size:14px}}
footer p{{margin:0 0 4px;overflow-wrap:anywhere}}
</style></head><body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true">
<defs><g id="atlas-drawing">{body}</g></defs></svg>
<main><header><h1>{title}</h1><strong>{entry}</strong></header>
<div class="controls">
<label>Left<select id="left">{options(styles, 0)}</select></label>
<label>Rotation<select id="angle">{options(angles, 0)}</select></label>
<label>Right<select id="right">{options(styles, 1)}</select></label>
</div>
<div id="stage">
<svg id="rightArt" role="img" aria-label="Right drawing"><use href="#atlas-drawing"/></svg>
<svg id="leftArt" role="img" aria-label="Left drawing"><use href="#atlas-drawing"/></svg>
</div>
<input type="range" min="0" max="100" value="50" id="split" aria-label="Comparison divider">
<footer><p>Drag to compare styles at the same rotation and scale. Schematic renderings.</p>
<p>{note}</p><p>{credit}</p></footer></main>
<script>
const rows={json.dumps(rows, allow_nan=False)};
const byId=id=>document.getElementById(id), stage=byId("stage"), split=byId("split");
function update(){{
  const row=rows[byId("angle").selectedIndex];
  for(const key of ["left","right"]){{
    byId(key+"Art").setAttribute("viewBox",row[byId(key).selectedIndex].join(" "));
  }}
}}
function slide(){{stage.style.setProperty("--split",split.value+"%")}}
function drag(e){{
  const box=stage.getBoundingClientRect();
  split.value=100*(e.clientX-box.left)/box.width;
  slide();
}}
stage.onpointerdown=e=>{{stage.setPointerCapture(e.pointerId);drag(e)}};
stage.onpointermove=e=>{{if(stage.hasPointerCapture(e.pointerId))drag(e)}};
document.querySelectorAll("select").forEach(el=>el.onchange=update);
split.oninput=slide;
update();slide();
</script></body></html>"""
