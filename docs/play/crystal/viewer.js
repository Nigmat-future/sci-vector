import {readBlocks,maxBytes,requireThat} from './cif.js';
import {projectBlock} from './views.js';
import {finishes,positions,render,extra} from './looks.js';
import {still,about,times,rotate,vector} from './projection.js';
import {linkControls} from './link-controls.js';
import {layout} from './layout.js';
import {aspirin} from './aspirin.js';
import {bindFinder,keys} from './finder.js';

export async function fileText(file){
  requireThat(file.size<=maxBytes,'Open a local CIF up to 16 MiB.');
  return new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
}

// The same isolated controls are mounted in the public page and in Studio's
// modal. The only difference is where the completed graph is delivered.
export function mount(host,{download,create,close,initial,settings,fetchCod,direct=!!create}={}){
  const root=host.attachShadow({mode:'open'});
  const css=document.createElement('link');
  css.rel='stylesheet';css.href=new URL('style.css',import.meta.url).href;
  root.innerHTML=layout;
  // The SVG has its native export dimensions until the shadow stylesheet arrives.
  if (css.tagName === 'LINK') {
    const desk = root.querySelector('.desk');
    desk.hidden = true;
    css.onload = () => { desk.hidden = false; };
    css.onerror = () => {
      desk.hidden = false;
      desk.replaceChildren('Could not load the drawing styles. Reload the page to try again.');
    };
  }
  root.prepend(css);
  const $=id=>root.getElementById(id);
  const brand=root.querySelector('.mark');
  brand.children[0].src=new URL('../sign.svg',import.meta.url).href;
  brand.children[1].src=new URL('../wordmark.svg',import.meta.url).href;
  if(!create)brand.href='./';
  let raw='',blocks=[],blockIndex=0,model,view;
  const hint=settings&&create?'Redrawing saves a separate project. The original and its manual edits stay intact.':'Select an element to spotlight it. Drag to rotate or use the arrow keys.';
  const warn=e=>{setMsg(e.message||String(e));$('message').classList.add('error');};
  function setMsg(m=hint){$('message').classList.remove('error');$('message').textContent=m;}
  const links=linkControls($,()=>{
    ref=null;
    held=null;
    refresh();
  });
  function openBlock(b,modelIndex,cfg={}){
    const next=projectBlock(b[modelIndex],!!cfg.hydrogens);
    const primary=next.views[cfg.view]||next.views[0];
    links.reset(next,primary,cfg.linked);
    model=next;blockIndex=modelIndex;
    $('specimen').value=String(blockIndex);
    $('hRow').hidden=!model.hydrogen;
    $('hydrogen').checked=!!cfg.hydrogens;
    useView(primary,cfg,true);
  }
  function openFile(text,cfg={},key=''){
    const choices=readBlocks(text);
    if(key){
      const block=choices.findIndex(b=>keys(b).includes(key));
      requireThat(block>=0,'The CIF does not contain '+key+'.');
      cfg={...cfg,block};
    }
    let index=cfg.block||0;
    // Files can contain unsupported blocks alongside usable ones.
    let problem;
    for(;index<choices.length;index++){
      try{openBlock(choices,index,cfg);problem=null;break;}
      catch(error){if(cfg.block!==undefined)throw error;problem??=error;}
    }
    if(problem)throw problem;
    requireThat(index<choices.length,'Missing selected data block.');
    raw=text;blocks=choices;
    $('specimen').replaceChildren(...choices.map((b,i)=>{
      const code=b.tags._database_code_depnum_ccdc_archive;
      return new Option((code?code+' · ':'')+(b.name||'Block '+(i+1)),String(i));
    }));
    $('specimen').value=String(index);
    $('specimen').parentElement.hidden=choices.length===1;
    if(index&&!cfg.block)setMsg('Showing the first supported block. Select another block to check its coordinates.');
  }
  function useView(v,cfg={},prepared=false){
    if(!prepared)links.reset(model,v);
    view=v;
    held=null;stage.classList.remove('held');
    turn=cfg.turn||still;chosen=cfg.focus||'';base=positions(v);
    $('contacts').checked=cfg.contacts??true;
    const contacts=[['Ag-contact','Ag···Ag contacts'],['H-bond','Hydrogen bonds']].filter(([kind])=>v.edges.some(e=>e[2]===kind));
    $('contactRow').hidden=!contacts.length;
    $('contactRow').lastChild.data=' '+contacts.map(c=>c[1]).join(' and ');
    $('accent').checked=cfg.accent??true;
    $('accentRow').hidden=(v.hero??null)===null;
    $('accentRow').lastChild.data=' Highlight one '+(v.heroName||'molecule');
    // The size of a displacement ellipsoid is measured, not a choice of style.
    $('fit').hidden=!!v.shapes;
    $('views').replaceChildren(...model.views.map(item=>{
      const b=button(item.name,()=>useView(item));press(b,item===v);return b;
    }));
    $('source').textContent=(model.reviewed?'Cabral et al.  ·  10.1021/acsami.6c00401   /   ':'')+(model.doi||model.source);
    $('code').textContent=model.source;
    $('subject').textContent=model.name;
    refresh();
  }
  function notes(){return links.value?links.note():[model.note,view.note].filter(Boolean).join(' ');}
  function recipe(){
    return {...(links.value?{linked:links.value}:{}),look:finishes[active].id,block:blockIndex,view:model.views.indexOf(view),
      contacts:$('contacts').checked,accent:$('accent').checked,hydrogens:$('hydrogen').checked,turn,focus:chosen,size:Number($('size').value)};
  }
const press=(el,v)=>el.setAttribute('aria-pressed',String(v));
function button(label,onClick,cls=''){
  const b=document.createElement('button'); b.type='button'; b.className=cls; b.textContent=label; b.onclick=onClick; return b;
}
const idx=i=>String(i+1).padStart(2,'0');
let turn=still,base=[],active=0,ref=null,chosen='',scaleFactor=1;
let current=null,frame=0,held=null,buttonToken=0;
const stages=[$('before'),$('after')];
function makeSwatches(){
  const symbols=Array.from(new Set(view.atoms.map(a=>a[1])));
  const order=['Ag','K','C','O','S','N','H'];
  const num=s=>order.includes(s)?order.indexOf(s):20;
  symbols.sort((a,b)=>num(a)-num(b));
  const f=finishes[active];
  const buttons=symbols.map(e=>{
    const b=button(e,()=>{chosen=chosen===e?'':e; refresh();},'swatch');
    const dot=document.createElement('i');dot.style.background='#'+(f.palette[e]||extra[e]||'6198A4');b.prepend(dot);
    b.title='Spotlight '+e;press(b,e===chosen);return b;
  });
  $('legend').replaceChildren(...buttons);
}
function chooseStyle(i){
  if(i===active)return;
  active=i;
  // The reference can stay in place unless an interaction is still pending.
  refresh(!!current);
}
function miniatures(){
  // An illustrative fragment for comparing materials, independent of the specimen.
  const sample={name:'Material',atoms:[['Ag','Ag',0,0,0],['O','O',1.44,-.60,.24],['C','C',-1.43,.52,.16]],
    edges:[[0,1,'Ag-O',2.2],[0,2,'ligand',1.4]]};
  const previews=finishes.map((f,i)=>{
    const btn=button('',()=>chooseStyle(i),'look');btn.title=f.name;
    const tile=document.createElement('div'),name=document.createElement('span');
    name.textContent=f.name;tile.style.backgroundColor='#'+f.page;
    const g=render(sample,f,{w:320,h:190,points:[[0,0,0],[1.23,-.63,.1],[-1.19,.62,-.1]],fit:1.03});
    const svg=vector(g);svg.querySelectorAll('[id]').forEach(el=>el.removeAttribute('id'));
    svg.setAttribute('aria-hidden','true');tile.append(svg);btn.append(tile,name);return btn;
  });
  $('looks').replaceChildren(...previews);
}
function refresh(activeOnly=false){
  $('note').textContent=notes();
  [...$('views').children].forEach((b,i)=>press(b,!links.value&&view===model.views[i]));
  if(links.value){
    setMsg('A linked plate uses fixed views. Select a view above the drawing to return to individual styles.');
    paintView(false);
    return;
  }
  const dual=ref!==null;
  $('before').hidden=!dual;$('stage').classList.toggle('dual',dual);
  if(!dual)$('before').querySelector('.art').replaceChildren();
  press($('compare'),dual);$('compare').lastChild.data=dual?'Close comparison':'Compare';
  $('count').textContent=idx(active)+'   /   '+finishes.length;
  [...$('looks').children].forEach((b,i)=>press(b,i===active));
  makeSwatches();
  $('scaleReset').textContent=$('size').value+'%';
  setMsg(dual?'Reference: '+finishes[ref].name+'. The current style is used for '+(create?'the new project.':'export.'):hint);
  for(let j=dual?0:1;j<2;j++){
    const pane=stages[j],id=j?active:ref,f=finishes[id];
    const name=pane.querySelector('.label');
    const num=document.createElement('b');num.textContent=idx(id);
    name.replaceChildren(num,document.createTextNode(f.name));
    pane.style.backgroundColor='#'+f.page;pane.style.color='#'+f.ink;
    if(!j||!dual)$('help').style.color='#'+f.ink;
    if(j)$('reset').style.color='#'+f.ink;
  }
  paintView(false,activeOnly);
}
function paintView(quick,activeOnly=false){
  if(frame)cancelAnimationFrame(frame);frame=0;
  if(links.value){
    current=null;
    try{current=links.paint($('hydrogen').checked);}
    catch(error){$('linkedArt').replaceChildren();warn(error);throw error;}
    return;
  }
  const points=rotate(base,turn,[0,0]);
  for(let j=ref!==null&&!activeOnly?0:1;j<2;j++){
    const pane=stages[j],f=finishes[j?active:ref];
    const graph=render(view,f,{points,mini:quick,scale:scaleFactor,focus:chosen,contacts:$('contacts').checked,accent:$('accent').checked,
      title:[model.name,model.source,view.name+(view.shapes?' (50%)':''),f.name,model.doi].filter(Boolean).join(' · ').slice(0,380),
      w:view.name.includes('chain')?1800:view.name.includes('framework')?920:1340,h:view.name.includes('chain')?645:1000,fit:.951});
    const art=pane.querySelector('.art');
    const svg=vector(graph,j?'':'ref-',quick&&art.firstElementChild);
    if(!quick){
      svg.setAttribute('aria-label',view.name+' / '+f.name);
      art.replaceChildren(svg);
    }
    if(j&&!quick)current=graph;
  }
}
function schedule(quick=true){
  // Keep the editable export in sync even if a save interrupts a pending frame.
  current=null;
  if(!frame)frame=requestAnimationFrame(()=>paintView(quick));
}
const stage=$('stage');
stage.addEventListener('pointerdown',e=>{
  if(e.button!==0||held||e.target.closest('button'))return;
  held={id:e.pointerId,x:e.clientX,y:e.clientY,dx:0,dy:0,initial:turn};
  stage.setPointerCapture(e.pointerId);stage.classList.add('held');
});
stage.addEventListener('pointermove',e=>{
  if(held?.id!==e.pointerId)return;
  const x=e.clientX-held.x,y=e.clientY-held.y;
  if(x===held.dx&&y===held.dy)return;
  held.dx=x;held.dy=y;
  if(x===0&&y===0)turn=held.initial;
  else turn=times(about([-y,x,0],Math.hypot(x,y)*.39),held.initial);
  schedule();
});
function endDrag(e){
  if(held?.id!==e.pointerId)return;
  held=null;stage.classList.remove('held');
  if(!current)paintView(false);
}
for(const name of ['pointerup','pointercancel','lostpointercapture'])stage.addEventListener(name,endDrag);
stage.addEventListener('keydown',e=>{
  const axis={ArrowLeft:[0,-1,0],ArrowRight:[0,1,0],ArrowUp:[1,0,0],ArrowDown:[-1,0,0]}[e.key];
  if(axis){
    e.preventDefault();turn=times(about(axis,e.shiftKey?1:5),turn);
    if(e.repeat)schedule(false);else paintView(false);
  }
});
$('reset').onclick=stage.ondblclick=()=>{if(turn!==still){turn=still;paintView(false);}};
$('contacts').onchange=$('accent').onchange=()=>paintView(false);
$('size').oninput=()=>{scaleFactor=Number($('size').value)/100;$('scaleReset').textContent=$('size').value+'%'; schedule();};
$('size').onchange=()=>paintView(false);
$('scaleReset').onclick=()=>{$('size').value=100;scaleFactor=1;refresh();};
$('compare').onclick=()=>{
  if(ref===null){ref=active;active=active===0?3:0;}else ref=null;
  refresh();
};
const menu=$('save');
root.addEventListener('click',e=>{if(!menu.contains(e.target))menu.open=false;});
root.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.open){e.preventDefault();menu.open=false;}});
$('specimen').onchange=()=>{
  cancelLookup?.();
  $('entry').value='';
  try{openBlock(blocks,Number($('specimen').value));}
  catch(e){$('specimen').value=String(blockIndex);warn(e);}
};
$('hydrogen').onchange=()=>{
  try{openBlock(blocks,blockIndex,{...recipe(),focus:''});}
  catch(e){$('hydrogen').checked=!$('hydrogen').checked;warn(e);}
};
if(create){
  for(const id of ['save','back'])$(id).hidden=true;
  $('sources').hidden=$('open').hidden=!!settings;
  $('commit').hidden=$('close').hidden=false;
  $('close').onclick=close;
  $('commit').onclick=async()=>{
    $('commit').disabled=true;
    setMsg('Creating a new editable project…');
    try{
      if(!current)paintView(false);
      await create({graph:current,settings:recipe(),cif:raw,note:notes()});
    } catch(e){warn(e);}
    finally{$('commit').disabled=false;}
  };
}else for(const el of $('formats').querySelectorAll('button'))el.onclick=async()=>{
  const token=++buttonToken,fmt=el.dataset.fmt;
  menu.open=false;setMsg('Preparing export…');
  try{
    if(!current)paintView(false);
    const name=['crystal',model.source,links.value?'linked-'+links.value.width+'mm':view.name,finishes[active].id].join('-').replace(/[^a-z0-9_-]+/gi,'-');
    const file=await download(current,fmt,name,links.value?.width);
    if(buttonToken===token)setMsg('Exported '+file);
  }catch(e){if(buttonToken===token)warn(e);}
};
miniatures();
if(settings){
  $('commit').textContent='Create new project';
  active=Math.max(0,finishes.findIndex(f=>f.id===settings.look));
  $('size').value=settings.size;scaleFactor=settings.size/100;
}
openFile(initial??aspirin,settings);
const cancelLookup=settings&&create?null:bindFinder($,{
  current:()=>({raw,blocks,blockIndex}),open:(text,key)=>openFile(text,{},key),
  fileText,fetchCod,desktop:!!create,direct,warn
});
if(create)host.closest('dialog')?.addEventListener('close',()=>cancelLookup?.(),{once:true});
return () => ({settings:recipe(),cif:raw});
}
