import { $,S,svg,nodes,current,note,request,root,step,cancelProposal } from './ui.js';

import { plate } from './plates.js';

export function atlas(){return plate(S.doc)}
export function legend(){
  return (atlas()?.keys||[]).flatMap(([key,en,description,ids,x,y,px,py])=>{
    const keys=ids.filter(k=>S.layers.has(k));
    return keys.length?[{key,en,description,keys,x,y,px,py}]:[];
  });
}

export function point(event){
  const s=$('art').firstElementChild, pt=s.createSVGPoint();
  pt.x=event.clientX;pt.y=event.clientY;
  const p=pt.matrixTransform(s.getScreenCTM().inverse());
  return [p.x,p.y];
}
export function artLayer(id) { return S.vectors.get(id) }
let resharpen;
function cacheFrame(){
  // Reuse the painted diagram while the viewport moves, then rasterize at
  // the final scale. The underlying SVG stays editable and hit-testable.
  if(!S.doc?.image)return;
  $('art').style.willChange='transform';
  clearTimeout(resharpen);
  resharpen=setTimeout(()=>$('art').style.removeProperty('will-change'),240);
}
export function frame(){
  const [x,y]=S.pan;
  $('art').style.transform='translate('+x+'px, '+y+'px) scale('+S.zoom+')';
  $('fit').textContent=Math.round(S.zoom*100)+'%';
}
export function fit(){S.zoom=1;S.pan=[0,0];frame()}
function zoom(factor){
  cacheFrame();
  S.zoom=Math.max(.5,Math.min(8,S.zoom*factor));
  if(S.zoom<=1)S.pan=[0,0];frame()
}
export function selectObjects(keys,focus=true) {
  cancelProposal();
  restoreView();
  S.selected=[...new Set(keys)].filter(k=>S.layers.has(k));
  S.focus=focus;
  S.selectedMark=null;
  S.refresh();
}
function ink(item,active){
  const {key,en,x,y,px,py,keys}=item;
  if(!keys.some(id=>!S.layers.get(id).hidden))return;
  const dx=x>700?-1:1;
  const color=active?'var(--accent)':'var(--ink)';
  const [sx,sy,sw,sh]=S.layers.get(keys.find(k=>!S.layers.get(k).hidden)).bounds;
  let ax=px,ay=py;
  if(ax<sx||ax>sx+sw||ay<sy||ay>sy+sh){ax=sx+sw/2;ay=sy+sh/2}
  const line='M'+(x+dx*31)+' '+y+'H'+(x+dx*111)+'L'+ax+' '+ay;
  const g=svg('g',{'data-ink':key,role:'button',tabindex:'0','aria-label':key+' '+en});
  g.append(svg('path',{d:line,stroke:'var(--sheet)','stroke-width':'5',fill:'none'}),
           svg('path',{d:line,stroke:color,'stroke-width':active?3:2,fill:'none'}),
           svg('circle',{cx:ax,cy:ay,r:6,fill:color,stroke:'var(--sheet)','stroke-width':2}),
           svg('circle',{cx:x,cy:y,r:45,fill:'transparent'}));
  const txt=svg('text',{x,y:y+15,fill:color,'font-family':'var(--serif)','font-size':51,
                'font-style':'italic','font-weight':590,'text-anchor':'middle'});
  txt.textContent=key;g.append(txt);
  if(active)g.append(svg('line',{x1:x-14,x2:x+14,y1:y+23,y2:y+23,stroke:color,'stroke-width':3}));
  function choose(){S.open('figure');selectObjects(keys,false)}
  g.onclick=choose;
  g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose()}};
  $('art').firstElementChild.append(g);
}
export function annotate(){
  const s=$('art').firstElementChild;
  if(!s)return;
  for(const child of nodes(':scope > [data-ink], :scope > [data-selection]',s))child.remove();
  const available=current().some(o=>!o.hidden);
  $('inspect').hidden=!available;
  $('inspect').disabled=S.preview||Boolean(S.split);
  if(S.preview||S.isolated)return;
  if(S.showKeys)for(const group of S.groups){
    ink(group,S.selected.some(k=>group.keys.includes(k)));
  }
  if(S.focus && S.selected.length && !S.split){
    const targets=current().filter(o=>!o.hidden);
    if(targets.length>20||!targets.length)return;
    const board=svg('g',{'data-selection':'true','pointer-events':'none'});
    for(const item of targets) {
      const [x,y,w,h]=item.bounds;
      const rect=svg('rect',{x:x-5,y:y-5,width:w+10,height:h+10,fill:'none',stroke:'var(--accent)',
        'stroke-width':1.25,'vector-effect':'non-scaling-stroke','stroke-dasharray':item.locked?'4 3':'none'});
      board.append(rect);
      const size=S.doc.width*0.008;
      for(const [cx,cy] of [[x-5,y-5],[x+w+5,y+h+5],[x+w+5,y-5],[x-5,y+h+5]]){
        board.append(svg('rect',{x:cx-size/2,y:cy-size/2,width:size,height:size,fill:'var(--sheet)',
                 stroke:'var(--accent)','stroke-width':1,'vector-effect':'non-scaling-stroke'}));
      }
    }
    s.append(board);
  }
}
export function parsed(text){
  // Only local exporter markup is accepted. No foreign objects, embedded links or event attributes.
  const xml=new DOMParser().parseFromString(text,'image/svg+xml');
  const art=xml.documentElement;
  if(art.localName!=='svg'||art.querySelector(':not(svg,g,title,text,path)'))throw Error('Unable to read the vector drawing.');
  return document.importNode(art,true);
}
function identify(g){
  const id=g.dataset.key||g.id, existing=document.getElementById(id);
  g.dataset.key=id;
  if(existing&&!$('art').contains(existing))g.removeAttribute('id');
  return id;
}
const compact=matchMedia('(max-width:445px)');
function setHint(){
  const example=atlas()?.example;
  $('request').placeholder=compact.matches?'Describe an edit':example?'Try “'+example+'”':'Describe a change to the selection';
}
compact.addEventListener('change',setHint);
// A paint or position change can leave every other layer attached. Structural
// edits still follow the server's full order, including hidden and new objects.
function swapLayers(surface,order,next){
  const current=nodes(':scope > g[data-key]',surface);
  if(current.length!==order.length||current.some((g,i)=>g.dataset.key!==order[i]))return null;
  const swaps=[];
  for(const [i,g] of current.entries()){
    if(g===next[i])continue;
    swaps.push([g,next[i]]);
    g.replaceWith(next[i]);
  }
  return ()=>{for(const [old,shown] of swaps)shown.replaceWith(old)};
}
export async function render(){
  restoreView();
  let art;
  if(S.doc.delta){
    const partial=parsed(S.doc.delta);
    delete S.doc.delta;
    const changes=new Map(Array.from(partial.children).filter(g=>g.localName==='g').map(g=>[identify(g),g]));
    const order=S.doc.objects.filter(o=>!o.hidden).map(o=>o.id);
    const next=order.map(id=>changes.get(id)||S.vectors.get(id));
    if(next.every(Boolean)){
      const surface=$('art').firstElementChild;
      if(surface?.getAttribute('viewBox')===partial.getAttribute('viewBox')&&
         surface.querySelector(':scope > title')?.textContent===partial.querySelector('title').textContent&&
         swapLayers(surface,order,next)){
        art=surface;
      }else{
        art=partial;
        art.replaceChildren(art.querySelector('title'),...next);
      }
    }
  }
  if(!art)art=parsed(await request(root()+'/art?revision='+S.doc.revision,undefined,'text'));
  S.vectors=new Map();
  for(const g of [...art.children]){
    if(g.localName!=='g')continue;
    const o=S.layers.get(g.dataset.key||g.id);
    if(!o)continue;
    const id=identify(g);
    if(o.locked)g.dataset.fixed='true';
    else delete g.dataset.fixed;
    const title=g.querySelector(':scope > title')||svg('title');
    const label=(o.label||o.id)+' · '+(S.groups.find(group=>group.keys.includes(id))?.en||o.group)+'  ['+id+']';
    if(title.textContent!==label)title.textContent=label;
    if(!title.parentNode)g.prepend(title);
    S.vectors.set(id,g);
  }
  if(art!==$('art').firstElementChild)$('art').replaceChildren(art);
  $('labels').hidden=!S.groups.length;
  $('labels').setAttribute('aria-pressed',S.showKeys);
  $('compare').disabled=!S.doc.image&&S.doc.revision===1;
  $('compare').title=S.doc.image?'Compare with the source image':'Compare with the first version';
  $('revision').replaceChildren('Fig. '+S.doc.revision);
  setHint();
  S.focus=false;
  frame();annotate();
}
// Reuse unmodified live nodes even on large slides. No journal write until the user accepts.
export function previewChanges(plan){
  const delta=parsed(plan.delta);
  const changed=new Map(Array.from(delta.children).filter(n=>n.localName==='g').map(g=>[identify(g),g]));
  const surface=$('art').firstElementChild;
  const next=plan.order.map(id=>changed.get(id)||S.vectors.get(id));
  if(next.some(n=>!n))throw Error('Preview out of date. Reload the figure.');
  S.preview=true;
  const stable=plan.steps.every(s=>['recolor','opacity','lock','unlock','rename'].includes(s.op));
  let revert=swapLayers(surface,plan.order,next);
  if(revert){
    for(const n of nodes(':scope > [data-selection]',surface))n.remove();
    if(!stable)for(const n of nodes(':scope > [data-ink]',surface))n.remove();
  }else{
    const saved=Array.from(surface.childNodes);
    const labels=stable?nodes(':scope > [data-ink]',surface):[];
    surface.replaceChildren(...next,...labels);
    revert=()=>surface.replaceChildren(...saved);
  }
  S.restorePreview=()=>{
    revert();
    S.preview=false;
    $('guide').hidden=true;
    annotate();
  };
}
export function stopComparison(){
  const wrap=$('compare-art');
  if(wrap.firstChild?.tagName==='IMG')URL.revokeObjectURL(wrap.firstChild.src);
  wrap.replaceChildren();wrap.hidden=true;
  $('compare').setAttribute('aria-pressed',false);
  $('compare').lastChild.nodeValue='Compare';
}
export async function compare(){
  if(!$('compare-art').hidden){stopComparison();return}
  restoreView();
  const wrap=$('compare-art');
  if(S.doc.image){
    const img=new Image();
    img.src=URL.createObjectURL(await request(root()+'/source',undefined,'blob'));
    img.alt='Original image';wrap.append(img);
  }else{
    const xml=parsed(await request(root()+'/art?revision=1',undefined,'text'));
    for(const child of nodes('[id]',xml))child.removeAttribute('id');
    wrap.append(xml);
  }
  wrap.hidden=false;$('compare').setAttribute('aria-pressed',true);
  $('compare').lastChild.nodeValue='Back to edit';
}
export function restoreView(){
  if(!S.isolated)return;
  const surface=$('art').firstElementChild;
  surface.setAttribute('viewBox',S.isolated.view);
  for(const g of S.vectors.values())g.style.removeProperty('display');
  S.zoom=S.isolated.zoom;S.pan=S.isolated.pan;
  S.isolated=null;
  $('inspect').setAttribute('aria-pressed','false');
  $('inspect').textContent='Isolate';
  $('labels').disabled=false;
  frame();annotate();
}
export function isolate(){
  if(S.busy||S.preview||S.split)return;
  if(S.isolated){restoreView();return}
  const targets=current().filter(o=>!o.hidden);
  if(!targets.length)return;
  stopComparison();
  const surface=$('art').firstElementChild;
  const box=targets.map(o=>o.bounds);
  const x=Math.min(...box.map(b=>b[0])),y=Math.min(...box.map(b=>b[1]));
  const w=Math.max(...box.map(b=>b[0]+b[2]))-x;
  const h=Math.max(...box.map(b=>b[1]+b[3]))-y;
  const pad=Math.max(6,Math.max(w,h)*.07);
  S.isolated={view:surface.getAttribute('viewBox'),pan:S.pan,zoom:S.zoom};
  const ids=new Set(S.selected);
  for(const [key,g] of S.vectors)if(!ids.has(key))g.style.display='none';
  surface.setAttribute('viewBox',[x-pad,y-pad,w+pad*2,h+pad*2].join(' '));
  $('inspect').setAttribute('aria-pressed','true');
  $('inspect').textContent='Full figure';
  $('labels').disabled=true;
  fit();annotate();
}
export function bindCanvas(){
  $('inspect').onclick=isolate;
  let drag=null;
  const art=$('art');
  $('zoom-in').onclick=()=>zoom(1.25);
  $('zoom-out').onclick=()=>zoom(.8);
  $('fit').onclick=fit;
  $('labels').onclick=()=>{S.showKeys=!S.showKeys;$('labels').setAttribute('aria-pressed',S.showKeys);annotate()};
  art.onpointerdown=e=>{
    if(S.answer&&!S.busy){
      const layer=e.target.closest('[data-key]');
      if(layer&&e.isPrimary&&e.button===0)S.answer(layer.dataset.key);
      return;
    }
    if(S.isolated){restoreView();return}
    if(S.busy||S.preview||e.target.closest('[data-ink]')||e.button>1)return;
    if(!art.firstElementChild)return;
    const [x,y]=point(e);
    if(S.split){S.split(x,y);return}
    const group=e.target.closest('[data-key]');
    const obj=group?S.layers.get(group.dataset.key):null;
    const pan=e.button===1||e.altKey||(!obj&&S.zoom>1);
    if(!pan){
      if(!obj||['ground','paper','ppt-background'].includes(obj.id)){
        selectObjects([]);return;
      }
      const ids=new Set(S.selected);
      if(e.shiftKey){
        if(ids.has(obj.id))ids.delete(obj.id);else ids.add(obj.id);
        selectObjects([...ids]);return;
      }
      if(ids.size!==1||!ids.has(obj.id))selectObjects([obj.id]);
      else {S.focus=true;annotate()}
      if(obj.locked){note('This layer is locked. Unlock it to edit.');return}
    }
    art.setPointerCapture(e.pointerId);
    drag={x,y,pan,px:e.clientX,py:e.clientY,sx:S.pan[0],sy:S.pan[1],dx:0,dy:0,group};
  };
  art.onpointermove=e=>{
    if(!drag)return;
    const d=drag;
    if(d.pan){cacheFrame();S.pan=[d.sx+e.clientX-d.px,d.sy+e.clientY-d.py];frame();return}
    const [x,y]=point(e);
    d.dx=Math.round((x-d.x)*100)/100;d.dy=Math.round((y-d.y)*100)/100;
    if(Math.hypot(e.clientX-d.px,e.clientY-d.py)<3){d.dx=0;d.dy=0}
    d.group.setAttribute('transform','translate('+d.dx+' '+d.dy+')');
    d.group.classList.add('arranging');
    if(!d.hidden&&(d.dx||d.dy)){
      nodes('[data-selection],[data-ink]',art).forEach(n=>n.style.visibility='hidden');
      d.hidden=true;
    }
  };
  function stop(e){
    if(!drag)return;
    const d=drag;drag=null;
    if(d.pan)return;
    d.group.classList.remove('arranging');
    d.group.removeAttribute('transform');
    annotate();
    if(e.type==='pointerup'&&(d.dx||d.dy))step('move',{dx:d.dx,dy:d.dy});
  }
  art.onpointerup=stop;art.onpointercancel=stop;art.onlostpointercapture=stop;
}
