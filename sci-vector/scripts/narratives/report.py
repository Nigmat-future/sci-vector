"""Self-contained, script-free review. All links stay inside this document."""

from __future__ import annotations

from html import escape
from xml.etree import ElementTree as ET

from harness.exports import SVG, svg_text

from .language import CHINESE

_CSS = """
*{box-sizing:border-box}
html{scroll-padding-top:1.4rem}
body{margin:auto;max-width:1700px;padding:2.6rem clamp(1rem,4vw,5rem);
font:16px/1.55 Arial,"Microsoft YaHei",sans-serif;color:#203831;background:#f9f8f2;
overflow-wrap:anywhere}
h1,h2,h3,p{margin:.36em 0}
h1,h2,h3,figcaption{font:normal 1.45rem/1.23 Georgia,"Microsoft YaHei",serif}
h1{font-size:clamp(2rem,4.7vw,4.15rem);margin:.2em 0}
h2{font-size:1.85rem;margin:0 0 .65em}
h3{margin-top:.18em}
header{border-bottom:1px solid #82928a;padding-bottom:1.4rem}
main{display:grid;grid-template-columns:minmax(0,1.9fr) minmax(21rem,1fr);
gap:clamp(1.5rem,3.6vw,3.6rem)}
small,code{display:block;font:600 .82rem/1.6 Arial,"Microsoft YaHei",sans-serif;
letter-spacing:.035em;color:#67543e}
header small{color:#8e452e;letter-spacing:.085em}
a{color:#205e50;text-underline-offset:.22em}
a:hover{color:#883820}
a:focus-visible{outline:2px solid #a74e24;outline-offset:.22rem}
figure{margin:2rem 0 3rem;overflow:auto}
figcaption{margin:0 0 .5em}
svg{display:block;width:100%;height:auto;border:1px solid #c9c9bb}
svg a:hover g,svg a:focus-visible g,svg g:target{filter:drop-shadow(0 0 5px #ce822f)}
section{padding-top:1.8rem}
article{border-top:1px solid #c5c9bc;padding:1.1rem 0}
article:target{background:#f6ebd4;box-shadow:-5px 0 #9f5031;padding-inline:1rem}
blockquote{margin:.55rem 0 .8rem;padding:.1rem .25rem .1rem 1rem;
border-left:2px solid #97a792;white-space:pre-wrap;font:normal 1.08rem/1.55 Georgia,"Microsoft YaHei",serif}
ul{padding-left:1.1em;margin:.55em 0}
.high{color:#952d17;font-weight:bold}.review{color:#82420f}.info,.none{color:#4b655e}
.links{display:flex;gap:.32rem 1.05rem;flex-wrap:wrap}
article .links{font-size:.9rem}#sources{border-top:1px solid #82928a}
#sources p{white-space:pre-wrap;max-width:80ch}
@media(max-width:960px){main{display:block}body{padding:1.25rem}figure{margin:1.5rem 0}}
@media(max-width:700px){svg{min-width:44rem}h2{font-size:1.45rem}}
@media print{body{padding:0;background:white}main{display:block}
figure,article{break-inside:avoid}figure{overflow:visible}svg{min-width:0}.links{display:none}}
"""


def _label(obj, objects, zh):
    """Keep the evidence title and the SVG link's accessible name in sync."""
    label = obj["label"]
    if obj["role"] == "edge":
        left, right = [objects[obj[k]]["label"] for k in ("source", "target")]
        join = f" – {label} – " if label else " → "
        label = left + join + right
        if obj["kind"] == "optional":
            label += "（可选）" if zh else " (optional)"
    elif obj["role"] == "point":
        label += " · " + obj["value"]
        if obj["low"] is not None:
            label += f" [{obj['low']}, {obj['high']}]"
    return label


def _inline(scene, key, objects, zh):
    """Link real paths and text, avoiding coordinate overlays or remote URLs."""
    root = ET.fromstring(svg_text(scene))
    for node in root.iter():
        node.tag = node.tag.removeprefix("{" + SVG + "}")
        if "id" in node.attrib:
            node.set("id", f"{key}-{node.get('id')}")
    root.set("xmlns", SVG)
    for i, layer in enumerate(list(root)):
        if layer.tag != "g":
            continue
        name = layer.attrib["id"].removeprefix(key + "-")
        if name not in objects:
            continue
        points = objects[name].get("points")
        if points:
            # Link each native observation (interval, estimate and row copy)
            # to its own quote. Axis marks still open the overall plot.
            row = 0
            for j, mark in enumerate(list(layer)):
                part = mark.get("data-sv-part", "")
                point_mark = part.startswith(
                    ("Estimate · ", "Interval", "Plot label", "Plot value")
                )
                dest = points[row] if point_mark and row < len(points) else name
                anchor = ET.Element(
                    "a",
                    {
                        "href": f"#review-{dest}",
                        "aria-label": _label(objects[dest], objects, zh),
                    },
                )
                layer.remove(mark)
                layer.insert(j, anchor)
                anchor.append(mark)
                if part == "Plot value":
                    row += 1
            continue
        title = name + " · " + _label(objects[name], objects, zh)
        link = ET.Element("a", {"href": f"#review-{name}", "aria-label": title})
        ET.SubElement(link, "title").text = title
        if objects[name]["role"] == "edge":
            route = layer.find("path[@data-sv-part='Route']")
            if route is not None:
                ET.SubElement(
                    link,
                    "path",
                    {
                        "d": route.attrib["d"],
                        "stroke": "transparent",
                        "fill": "none",
                        "stroke-width": "20",
                    },
                )
        root.remove(layer)
        root.insert(i, link)
        link.append(layer)
    return ET.tostring(root, encoding="unicode")


def review_html(spec, report, scenes, checks):
    """Write visible questions and exact local passages. No source HTML is trusted."""
    zh = bool(CHINESE.search(spec.title + spec.kicker))

    def tr(en, cn):
        return cn if zh else en

    title = escape(spec.title)
    names = {
        "flow": tr("Flow", "流程"),
        "focus": tr("Focus", "中心聚焦"),
        "panels": tr("Panels", "分面"),
        "landscape": tr("Landscape", "空间场景"),
    }
    counts = report["summary"]
    labels = {
        "high": tr("High risk", "高风险"),
        "review": tr("Questions", "需复核"),
        "info": tr("Notes", "提示"),
    }
    objects = report["objects"]
    parts = [
        '<!doctype html><html lang="'
        + tr("en", "zh-CN")
        + '"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
        f"<title>{title}</title><style>{_CSS}</style></head><body>",
        f'<header id="top"><small>SCI VECTOR &nbsp; / &nbsp; {tr("EVIDENCE REVIEW", "原文审校")}</small>',
        f"<h1>{title}</h1><p>{escape(report[tr('notice', 'notice_zh')])}</p>",
        "<p>"
        + " &nbsp; · &nbsp; ".join(
            f'<span class="{k if n else "none"}">{labels[k]} {n}</span>'
            for k, n in counts.items()
        )
        + "</p>",
    ]
    links = [
        f'<a href="#review-{k}">{escape(k)}</a>'
        for k, v in objects.items()
        if any(i["severity"] == "high" for i in v["issues"])
    ]
    if links:
        parts.append('<div class="links">' + "".join(links) + "</div>")
    if report.get("changes"):
        parts.append(f"<h3>{tr('Changed while drawing', '绘图时的改动')}</h3><ul>")
        parts += [f"<li>{escape(change)}</li>" for change in report["changes"]]
        parts.append("</ul>")
    parts.append("</header><main><section>")
    if scenes:
        parts.append(
            f"<h2>{tr('Figure views', '图形方案')}</h2>"
            f"<p>{tr('Select a subject, group or connector to read its source.', '点选对象、分组或连线查看原文。')}</p>"
        )
        parts.append(
            '<div class="links">'
            + "".join(f'<a href="#view-{k}">{names[k]}</a>' for k in scenes)
            + "</div>"
        )
    for key, scene in scenes.items():
        parts.append(f'<figure id="view-{key}"><figcaption>{names[key]}</figcaption>')
        parts.append(_inline(scene, key, objects, zh))
        for message in checks[key]["errors"] + checks[key]["warnings"]:
            parts.append(f'<p class="review">{escape(message)}</p>')
        parts.append("</figure>")
    if not scenes:
        parts.append(f"<h2>{tr('Plan index', '计划索引')}</h2><ul>")
        for k, obj in objects.items():
            parts.append(
                f'<li><a href="#review-{k}">{escape(_label(obj, objects, zh) or k)}</a></li>'
            )
        parts.append("</ul>")
    parts.append(
        f"</section><section><h2>{tr('Evidence by object', '按对象查看依据')}</h2>"
    )
    sources = {}
    for k, obj in objects.items():
        heading = _label(obj, objects, zh)
        parts.append(
            f'<article id="review-{k}"><code>{k}</code><h3>{escape(heading)}</h3>'
        )
        for field in ("kicker", "subtitle", "detail", "quote"):
            if obj.get(field):
                parts.append("<p>" + escape(obj[field]) + "</p>")
        if obj.get("owner"):
            parent = obj["owner"]
            parts.append(
                f'<a href="#review-{parent}">{escape(objects[parent]["label"])}</a>'
            )
        for point in obj.get("points", []):
            parts.append(
                f'<p><a href="#review-{point}">{escape(objects[point]["label"])}</a></p>'
            )
        if obj["issues"]:
            parts.append("<ul>")
            for issue in obj["issues"]:
                severity = issue["severity"]
                text = escape(issue[tr("message", "message_zh")])
                parts.append(f'<li class="{severity}">{labels[severity]} · {text}</li>')
            parts.append("</ul>")
        for p in obj["passages"]:
            sources[p["id"]] = p
            parts.append(
                f'<a href="{p["href"]}">{p["id"]} · {escape(p["location"])}</a>'
            )
            parts.append(f"<blockquote>{escape(p['text'])}</blockquote>")
        target = obj["owner"] if obj["role"] == "point" else k
        parts.append(
            '<div class="links">'
            + "".join(f'<a href="#{key}-{target}">{names[key]}</a>' for key in scenes)
            + f'<a href="#top">{tr("Top", "返回顶部")}</a></div></article>'
        )
    parts.append(
        f'</section></main><section id="sources"><h2>{tr("Cited passages", "引用段落")}</h2>'
    )
    if report["source"]["file"]:
        parts.append(f"<p>{escape(report['source']['file'])}</p>")
    if report["source"]["source_sha256"]:
        parts.append(
            f"<small>SHA-256 &nbsp; {escape(report['source']['source_sha256'])}</small>"
        )
    for key, p in sorted(sources.items()):
        parts.append(
            f'<article id="source-{key}"><h3>{key} · {escape(p["location"])}</h3>'
        )
        parts.append(f'<p>{escape(p["text"])}</p><div class="links">')
        for k, v in objects.items():
            if key in v["refs"]:
                parts.append(f'<a href="#review-{k}">{k}</a>')
        parts.append("</div></article>")
    parts.append("</section></body></html>")
    return "\n".join(parts)
