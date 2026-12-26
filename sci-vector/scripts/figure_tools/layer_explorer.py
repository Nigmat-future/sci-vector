"""Build a standalone, offline, interactive teaching plate from a Sci Vector graph."""

from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

from harness.exports import svg_text
from harness.graph import Graph, load_graph


def render(graph: Graph, *, language: str = "en") -> str:
    """Only the validated graph is exported. No user-supplied HTML or SVG is read."""
    if language not in ("en", "zh"):
        raise ValueError("Expected en or zh.")
    if not any(layer.marks for layer in graph.layers):
        raise ValueError("At least one layer must contain a mark.")
    # Substitute authored content last. The SVG exporter XML-escapes text and
    # attributes. In particular, layer IDs are never used as document selectors.
    head, tail = _PAGE.split("<!-- ARTWORK -->")
    title = escape(graph.title.strip() or "Untitled")
    head = head.replace("@LANG@", "zh-CN" if language == "zh" else "en")
    head = head.replace("@TITLE@", title)
    return head + svg_text(graph.scene()) + tail


def build(source: Path, output: Path, *, language: str = "en") -> Path:
    if source.is_dir():
        source = source / "graph.json"
    if output.suffix.lower() != ".html":
        raise ValueError("Choose a new .html file.")
    page = render(load_graph(source), language=language)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    return output


def register(sub):
    configure(
        sub.add_parser(
            "layer-explorer", help="Export an interactive offline layer explorer"
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    return run(parser.parse_args(argv))


def configure(parser):
    parser.set_defaults(error=parser.error)
    parser.add_argument("source", type=Path, help="graph.json or its parent directory")
    parser.add_argument("-o", "--out", required=True, type=Path, help="New HTML file")
    parser.add_argument("--lang", choices=("zh", "en"), default="en")


def run(args):
    try:
        print(build(args.source, args.out, language=args.lang))
        return 0
    except (ValueError, OSError) as error:
        args.error(str(error))


_PAGE = r"""<!doctype html>
<html lang="@LANG@">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>@TITLE@ · Sci Vector</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f6f2;color:#182d31;font:14px/1.45 "Segoe UI","Microsoft YaHei",sans-serif}
:root{--line:#d5dcd8;--teal:#00675e;--muted:#586e71;--paper:#fff}
header,.bar,.tools,.details,.row,.heading,.actions,.quizbar{display:flex;align-items:center;gap:10px}
header{height:64px;border-bottom:1px solid var(--line);padding:0 3vw;background:white;gap:16px}
.logo{display:inline-grid;grid-template-columns:repeat(3,7px);transform:skewY(-29deg);gap:2px}
.logo b{background:#03685e;height:19px}.logo b:nth-child(2){background:#38a9a0}.logo b:last-child{background:#c66c3b}
.brand{font-size:19px;font-weight:650;letter-spacing:-.6px}.sep{height:18px;width:1px;background:var(--line)}
.small,small,.count,.index,.meta{font:12px/1.45 Consolas,"Courier New",monospace;color:var(--muted)}
.small{letter-spacing:1.6px;font-weight:700}.push{margin-left:auto}
button,input{font:inherit;color:inherit;border:1px solid #ccd6d3;background:#fff;border-radius:6px;padding:8px 13px}
button{cursor:pointer;font-weight:550;line-height:1.25}
button:hover:not(:disabled){border-color:var(--teal);background:#ecf6f1}
button:disabled{opacity:.43;cursor:default}
button.primary,button[aria-pressed=true]{background:var(--teal);color:white;border-color:var(--teal)}
button.primary:hover:not(:disabled),button[aria-pressed=true]:hover{background:#005249}
:focus-visible{outline:3px solid #e88837;outline-offset:2px}
[hidden]{display:none!important}
main{max-width:1780px;margin:auto;padding:0 3vw 24px}
.heading{justify-content:space-between;margin:22px 0 19px;gap:16px}
h1{font:normal clamp(26px,2.7vw,43px)/1.1 Georgia,serif;margin:0;letter-spacing:-.7px;overflow-wrap:anywhere}
.workspace{display:grid;grid-template-columns:minmax(0,1fr) clamp(300px,25vw,385px);gap:20px;height:clamp(540px,calc(100dvh - 220px),1080px)}
.viewer,aside{background:white;border:1px solid var(--line);display:flex;flex-direction:column;border-radius:10px;min-width:0;overflow:hidden}
.bar{min-height:54px;border-bottom:1px solid var(--line);padding:10px 17px;justify-content:space-between}
.tools button{min-width:34px;padding:6px 10px}.tools{gap:6px}
.stage{flex:auto;min-height:0;position:relative;background-color:#e9eeeb;
background-image:radial-gradient(#c4d2cd .8px,transparent 1px);background-size:15px 15px;overflow:hidden}
.art{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;touch-action:none;user-select:none}
.art>svg{width:100%;height:100%;display:block;overflow:hidden}
.art g{cursor:pointer}.art g[ph-role=ground]{cursor:default}
.art g.muted{opacity:.17}.art g.excluded{display:none}
.art g:hover:not([ph-role=ground]):not(.muted){filter:brightness(1.075)}
.art.dragging,.art.dragging g{cursor:grabbing}
.details{padding:14px 16px;min-height:84px;gap:16px;border-top:1px solid var(--line)}
.detail-text{flex:1;min-width:0}
.detail-text strong{display:block;font-size:17px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.meta{display:block;overflow-wrap:anywhere;margin-top:3px}
.actions{gap:7px;flex-wrap:wrap}.actions button{font-size:13px;padding:9px 12px}
aside .bar{border:0;padding:12px 17px 7px;min-height:48px}
h2{font-size:17px;margin:0;letter-spacing:-.25px}
.search{margin:2px 15px 13px}.search input{width:100%;background:#f6f8f6;padding:10px 12px}
.layers{overflow:auto;flex:1;min-height:0;border-top:1px solid var(--line);scrollbar-width:thin}
.row{width:100%;position:relative;text-align:left;border-radius:0;border:none;padding:11px 14px;border-bottom:1px solid #e8edea;gap:11px}
.row[aria-current=true]{background:#e3f3ed;box-shadow:inset 4px 0 var(--teal)}
.row:focus-visible{outline-offset:-3px}.row:hover{box-shadow:inset 3px 0 #7aa99d}
.row .swatch{flex:none;width:14px;height:14px;border-radius:50%;border:1px solid #0002}
.row span.name{min-width:0;flex:1}.row b,.row small{font-weight:500;display:block;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
.row b{font-weight:600}.row small{margin-top:3px}
.index{text-align:right;min-width:19px}.hint{border-top:1px solid var(--line);padding:13px 17px;font-size:13px;color:#4a6264}
.empty{padding:17px;color:var(--muted)}
.quiz{padding:19px;overflow:auto}.quiz h3{font:normal 24px/1.25 Georgia,serif;overflow-wrap:anywhere;margin:12px 0 23px}
.quiz button.answer{display:block;width:100%;margin:9px 0;text-align:left;padding:13px;overflow-wrap:anywhere}
.answer.correct{border-color:#00765a;background:#dff7ec;opacity:1}.answer.wrong{background:#fff0df;border-color:#cd5f2b;opacity:1}
.quizbar{margin-top:20px;flex-wrap:wrap}.quizbar button{margin-left:auto}.quiz p{color:#3c5a58}
footer{display:flex;gap:14px;justify-content:space-between;align-items:center;font-size:12px;color:var(--muted);margin-top:13px}
@media(max-width:950px){.workspace{grid-template-columns:minmax(0,1fr) 290px;gap:12px}.details{flex-wrap:wrap;gap:7px}.detail-text{flex-basis:100%}.details .actions{width:100%}.small{letter-spacing:1px}}
@media(max-width:740px){header{height:55px;gap:10px}.heading{margin:15px 0}.heading .count,.sep,.header-text{display:none}
.workspace{display:flex;flex-direction:column;height:auto}.viewer{height:clamp(430px,68dvh,680px)}aside{height:440px}
.actions button{font-size:12px;padding:8px 9px}.details{padding:12px}.bar{padding:7px 10px;min-height:46px}.tools{gap:4px}
footer{flex-direction:column;align-items:start;gap:4px}h1{font-size:26px}.quiz h3{margin-bottom:12px}.quiz{padding:13px 17px}}
@media print{header,aside,.bar,.actions,footer{display:none}.workspace{display:block;height:auto}.viewer{height:75vh}.stage{background:white}}
</style>
</head>
<body>
<header>
<span class="logo" aria-hidden="true"><b></b><b></b><b></b></span>
<span class="brand">Sci Vector</span><span class="sep"></span>
<span class="small header-text" data-t="LAYER EXPLORER|图层探索"></span>
<button class="push" data-c="lang"></button>
<button class="primary" data-c="quiz"></button>
</header>
<main>
<div class="heading"><h1>@TITLE@</h1><span class="count" data-c="dimensions"></span></div>
<div class="workspace">
<section class="viewer">
<div class="bar">
<span class="small" data-c="mode"></span>
<div class="tools"><button data-c="out" aria-label="Zoom out">−</button>
<button data-c="fit" data-t="Fit|适配"></button>
<button data-c="in" aria-label="Zoom in">+</button>
<button data-c="reset" data-t="Reset|重置"></button></div>
</div>
<div class="stage"><div class="art" data-c="art"><!-- ARTWORK --></div></div>
<div class="details">
<div class="detail-text" aria-live="polite"><strong data-c="selected"></strong><span class="meta" data-c="meta"></span></div>
<div class="actions"><button data-c="isolate" data-t="Isolate|隔离"></button>
<button data-c="focus" data-t="Zoom to layer|放大图层"></button>
<button data-c="save" data-t="Save SVG|导出 SVG"></button></div>
</div>
</section>
<aside>
<div class="bar"><h2 data-c="listTitle"></h2><span class="count" data-c="count"></span></div>
<div class="search"><input type="search" data-c="query" autocomplete="off" spellcheck="false"></div>
<div class="layers" data-c="list"><div class="empty" data-c="empty" data-t="No matching layers|没有匹配的图层" hidden></div></div>
<div class="hint" data-t="Press / to search, Enter to select, ↑ ↓ to step and I to isolate or restore. Drag to pan. Esc resets the view. Start quiz to practise names.|按 / 搜索，回车选择，上下键切换。按 I 隔离或恢复，拖动平移，Esc 重置视图。开始自测可练习辨认图层。"></div>
<div class="quiz" hidden><div class="small" data-t="NAME THE HIGHLIGHTED LAYER|辨认高亮图层"></div>
<h3 data-t="Which label matches the highlighted part?|高亮部分对应哪个标签？"></h3>
<div data-c="options"></div><div class="quizbar"><span role="status" data-c="result"></span>
<button class="primary" data-c="next" data-t="Next|下一题" disabled></button></div>
<p data-t="Questions use the labels supplied with this drawing. They test visual recognition only.|题目取自原图标签，仅供图形辨识练习。"></p></div>
</aside>
</div>
<footer><span data-t="This view preserves the projected paths. Isolating a layer may reveal hidden edges.|此图保留原始投影路径。隔离图层后可能露出被遮挡的边界。"></span>
<span class="count" data-c="total"></span></footer>
</main>
<script>
'use strict';
const ui = k => document.querySelector('[data-c="'+k+'"]');
const art=ui('art'), svg=art.querySelector('svg'), query=ui('query');
const nativeBox=svg.getAttribute('viewBox').split(/\s+/).map(Number);
const layers=Array.from(svg.querySelectorAll(':scope > g')).map((g,i)=>{
  const label=g.getAttribute('ph-label') || g.id,role=g.getAttribute('ph-role')||'';
  const marks=Array.from(g.children);
  const sample=marks[Math.floor(marks.length/2)];
  const color=sample && (sample.getAttribute('fill')!=='none'?sample.getAttribute('fill'):sample.getAttribute('stroke'));
  return {g,i,label,role,color,id:g.id,n:marks.length,search:[label,role,g.id,g.textContent].join(' ').toLowerCase()};
});
let zh=document.documentElement.lang==='zh-CN', current=null, solo=false, quiz=false;
let score=0,attempts=0,answered=false,right=false,question=0;
const t=(en,cn)=>zh?cn:en;
const groups=new Map();
for(const l of layers){
  if(!l.n || l.role==='ground' || l.id==='shadow' || l.role==='label')continue;
  if(!groups.has(l.label))groups.set(l.label,[]);
  groups.get(l.label).push(l);
}
const names=Array.from(groups.keys());
function make(tag,cls,text){
  const el=document.createElement(tag);el.className=cls;el.textContent=text;return el;
}
const frag=document.createDocumentFragment();
for(const l of layers){
  const row=make('button','row','');l.row=row;row.dataset.index=l.i;
  const name=make('span','name','');
  name.append(make('b','',l.label),make('small','',l.id));
  const dot=make('span','swatch','');dot.style.backgroundColor=l.color||'transparent';
  row.append(make('span','index',String(l.i+1).padStart(2,'0')),dot,name);
  row.title=l.label+' · '+l.id;row.onclick=()=>select(l);
  frag.append(row);
}
ui('list').append(frag);
function search(){
  const bits=query.value.trim().toLowerCase().split(/\s+/);let count=0;
  for(const l of layers){l.row.hidden=!bits.every(q=>l.search.includes(q));if(!l.row.hidden)count++}
  ui('empty').hidden=Boolean(count);
  ui('count').textContent=count+' / '+layers.length;
}
function status(){
  const selected=current&&!quiz;
  ui('quiz').textContent=quiz?t('End quiz','结束自测'):t('Start quiz','开始自测');
  ui('quiz').disabled=names.length<2;
  ui('quiz').title=names.length<2?t('Two distinct layer names required','至少需要两种图层名称'):'';
  ui('mode').textContent=quiz?t('QUIZ','自测'):solo?t('ISOLATED','隔离'):current?t('SELECTED','已选'):t('OVERVIEW','全图');
  ui('selected').textContent=quiz?(answered?current.label:t('Identify the highlighted layer','辨认高亮图层')):
    selected?current.label:t('Explore the drawing','探索图形');
  ui('meta').textContent=selected?[current.id,current.role,current.n+t(' marks',' 个图元')].join('  ·  '):
    quiz?t('Question ','第 ')+question+(zh?' 题':''):t('Click a shape to inspect its layer','点击任一图形查看图层');
  ui('isolate').disabled=ui('focus').disabled=!current||!current.n;
  ui('isolate').setAttribute('aria-pressed',String(solo));
  ui('save').hidden=quiz;
  ui('save').disabled=!!(current&&!current.n);
  ui('save').title=current?t('Download this single layer','下载选中图层'):t('Download the whole figure','下载整图');
  ui('listTitle').textContent=quiz?t('Recognition quiz','辨识自测'):t('Layer index','图层索引');
  if(quiz){
    ui('count').textContent=score+' / '+attempts+t(' correct',' 答对');
    ui('result').textContent=answered?(right?t('Correct','正确'):t('See the marked answer','请看标出的答案')):'';
  }else search();
}
function language(){
  document.documentElement.lang=zh?'zh-CN':'en';
  document.querySelectorAll('[data-t]').forEach(e=>e.textContent=e.dataset.t.split('|')[+zh]);
  ui('lang').textContent=t('中文','English');
  query.placeholder=t('Search by label, ID or role','搜索图层名称、ID 或类别');query.setAttribute('aria-label',query.placeholder);
  ui('dimensions').textContent=nativeBox[2]+' × '+nativeBox[3]+'  /  SVG';
  ui('total').textContent=layers.length+t(' layers',' 个图层')+'  ·  '+layers.reduce((a,l)=>a+l.n,0)+t(' marks',' 个图元');
  status();
}
function select(layer,reveal=false){
  current=layer;if(!layer||!layer.n)solo=false;
  for(const l of layers){
    l.g.classList.toggle('excluded',solo&&l!==layer);
    l.g.classList.toggle('muted',!!layer&&!solo&&l!==layer&&l.role!=='ground');
    l.row.setAttribute('aria-current',String(l===layer));
  }
  if(layer&&reveal&&!quiz){
    if(layer.row.hidden){query.value='';search()}
    const list=ui('list'),row=layer.row;
    list.scrollTop+=row.getBoundingClientRect().top-list.getBoundingClientRect().top-(list.clientHeight-row.offsetHeight)/2;
  }
  status();
}
function box(coords){svg.setAttribute('viewBox',coords.join(' '))}
function fit(){box(nativeBox)}
function bounds(l){
  const b=l.g.getBBox(),pad=Math.max(2,Math.max(b.width,b.height)*.075,
    ...Array.from(l.g.children,m=>Number(m.getAttribute('stroke-width')||0)));
  return [b.x-pad,b.y-pad,b.width+2*pad,b.height+2*pad];
}
function zoom(k){
  const {x,y,width:w,height:h}=svg.viewBox.baseVal;
  if(w*k>nativeBox[2]*5||w*k<nativeBox[2]/1000)return;
  box([x+w*(1-k)/2,y+h*(1-k)/2,w*k,h*k]);
}
ui('fit').onclick=fit;ui('out').onclick=()=>zoom(1.3);ui('in').onclick=()=>zoom(1/1.3);
ui('focus').onclick=()=>box(bounds(current));
ui('isolate').onclick=()=>{solo=!solo;select(current)};
ui('lang').onclick=()=>{zh=!zh;language()};
query.oninput=search;
query.onkeydown=e=>{
  if(e.key==='Enter'){const first=layers.find(l=>!l.row.hidden);if(first){select(first);first.row.focus()}}
};
function reset(){
  if(quiz){solo=false;select(current);fit();return}
  query.value='';solo=false;select(null);fit();
}
ui('reset').onclick=reset;
const byNode=new Map(layers.map(l=>[l.g,l]));
let drag;
art.onpointerdown=e=>{
  if(e.button!==0||!e.isPrimary)return;
  const b=svg.viewBox.baseVal;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,b:[b.x,b.y,b.width,b.height],scale:svg.getScreenCTM().a,
    layer:byNode.get(e.target.closest('g')),moved:false};
  art.setPointerCapture(e.pointerId);
};
art.onpointermove=e=>{
  if(!drag||e.pointerId!==drag.id)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(Math.hypot(dx,dy)>4)drag.moved=true;
  if(!drag.moved)return;
  art.classList.add('dragging');
  box([drag.b[0]-dx/drag.scale,drag.b[1]-dy/drag.scale,drag.b[2],drag.b[3]]);
};
art.onpointerup=e=>{
  if(!drag||e.pointerId!==drag.id)return;
  if(!drag.moved&&!quiz)select(drag.layer||null,true);
  drag=null;art.classList.remove('dragging');
};
art.onpointercancel=()=>{drag=null;art.classList.remove('dragging')};
ui('save').onclick=()=>{
  const copy=svg.cloneNode(false), title=svg.querySelector('title').cloneNode(true);
  title.textContent=current?current.label:title.textContent;copy.append(title);
  const region=current?bounds(current):nativeBox;
  copy.setAttribute('viewBox',region.join(' '));copy.setAttribute('width',region[2]);copy.setAttribute('height',region[3]);
  for(const l of current?[current]:layers){
    const g=l.g.cloneNode(true);g.removeAttribute('class');copy.append(g);
  }
  const blob=new Blob([new XMLSerializer().serializeToString(copy)],{type:'image/svg+xml'});
  const link=document.createElement('a');link.href=URL.createObjectURL(blob);
  link.download=(current?'layer-'+current.id:'figure')+'.svg';link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
};
function pick(values){return values[Math.floor(Math.random()*values.length)]}
function ask(){
  question++;answered=false;solo=false;fit();
  const name=pick(names.filter(n=>!current||n!==current.label));
  select(pick(groups.get(name)));
  const pool=names.filter(n=>n!==name), choices=[];
  while(pool.length&&choices.length<3)choices.push(pool.splice(Math.floor(Math.random()*pool.length),1)[0]);
  choices.splice(Math.floor(Math.random()*(choices.length+1)),0,name);
  const options=ui('options');options.replaceChildren();ui('next').disabled=true;
  for(const choice of choices){
    const btn=make('button','answer',choice);
    btn.onclick=()=>{
      if(answered)return;
      answered=true;attempts++;right=choice===name;if(right)score++;
      for(const option of options.children){
        option.disabled=true;
        if(option.textContent===name){option.classList.add('correct');option.textContent='✓  '+name}
      }
      if(!right){btn.classList.add('wrong');btn.textContent='×  '+choice}
      ui('next').disabled=false;status();ui('next').focus();
    };
    options.append(btn);
  }
}
function toggleQuiz(){
  quiz=!quiz;
  for(const node of document.querySelectorAll('.search,.layers,.hint'))node.hidden=quiz;
  document.querySelector('.quiz').hidden=!quiz;
  current=null;solo=false;
  if(quiz){score=attempts=question=0;ask()}else reset();
}
ui('quiz').onclick=toggleQuiz;ui('next').onclick=ask;
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){if(quiz)toggleQuiz();else reset()}
  if(quiz||e.target===query||e.altKey||e.metaKey||e.ctrlKey)return;
  if(e.key==='/'){e.preventDefault();query.focus();return}
  if(e.key.toLowerCase()==='i'&&current&&current.n){e.preventDefault();ui('isolate').click();return}
  if(!['ArrowUp','ArrowDown'].includes(e.key))return;
  e.preventDefault();const shown=layers.filter(l=>!l.row.hidden);
  if(!shown.length)return;
  const i=shown.indexOf(current),delta=e.key==='ArrowDown'?1:-1;
  select(shown[i<0?(delta===1?0:shown.length-1):(i+delta+shown.length)%shown.length],true);
});
language();select(null);
</script>
</body></html>
"""


if __name__ == "__main__":
    main()
