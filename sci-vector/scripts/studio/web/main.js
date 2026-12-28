import { $,S,nodes,sym,request,work,root,note,failure,cancelProposal,step,count } from './ui.js';
import { annotate,bindCanvas,compare,fit,legend,render,selectObjects,stopComparison,restoreView,isolate } from './stage.js';
import { submitEdit, modelPreview } from './plans.js';
import { figure,layers,properties,strip } from './figure.js';
import { components } from './components.js';
import { files,draft,help,history } from './intake.js';
import { output } from './export.js';
import { review } from './review.js';
import { drawWithAgents,motion } from './motion.js';
import { palette } from './palette.js';
import { tools,workshop,loadContent } from './workshop.js';
import { bindWorkspace,revealTools,workspaceShortcut } from './workspace.js';

const panels={figure,layers,properties,components,files,draft,help,history,export:output,review,motion,palette,tools,...workshop};
const mobile=()=>matchMedia('(max-width:860px)').matches;
const localKey='sci-vector.last';
const readLast=()=>{try{return localStorage.getItem(localKey)}catch{return null}};
// Keep writes in navigation order without delaying the newly rendered controls.
let recentWrite=Promise.resolve();
function remember(key){
  try{localStorage.setItem(localKey,key)}catch{/* Local storage may be disabled. */}
  recentWrite=recentWrite.then(()=>request('/api/projects/'+key+'/remember',{})).catch(()=>{});
}

function dispose(){
  S.stamp++;
  if(S.closePanel)S.closePanel();
  S.closePanel=null;
  S.preview=false;
  S.split=null;
  $('guide').hidden=true;
  $('subtitle').hidden=true;
}
function display(name,preserve=false){
  const panel=$('margin');
  const offset=preserve?panel.scrollTop:0;
  dispose();
  if(!['proof','atlas','editions','teaching'].includes(name))S.chosenPack=null;
  S.panel=name;
  if(!['figure','export','properties'].includes(name))restoreView();
  for(const b of nodes('[data-panel]')){
    const match=b.dataset.panel===name || (b.dataset.panel==='tools'&&name in workshop) || (b.dataset.panel==='figure'&&['properties','layers'].includes(name));
    b.setAttribute('aria-pressed',match);
  }
  Promise.resolve(panels[name]()).catch(failure);
  panel.scrollTop=offset;
  annotate();
}
S.open=(name)=>{
  if(!S.doc)return;
  cancelProposal();
  stopComparison();
  revealTools();
  display(name);
  if(mobile())$('margin').scrollIntoView({block:'start'});
};
S.refresh=()=>{
  const previous=$('delivery-mode')?.value;
  if(S.panel==='export'&&['detail','unfold'].includes(previous)){
    display('export',true);
    const mode=$('delivery-mode');mode.value=previous;mode.onchange();
  }
  else if(['figure','layers','properties','review','motion','export'].includes(S.panel))display(S.panel,true);
  else {
    if(S.panel==='palette')S.refreshPalette?.();
    annotate();
  }
  strip();
  syncIndex();
};
S.load=async(data,panel='figure')=>{
  const same=S.doc?.key===data.key;
  const previous=S.layers;
  dispose();
  cancelProposal();
  stopComparison();
  S.doc=data;
  S.review=null;
  S.layers=new Map(data.objects.map(o=>[o.id,o]));
  S.groups=legend();
  const added=data.objects.filter(o=>!previous.has(o.id)).map(o=>o.id);
  if(!same){
    if(previous.size)S.welcome=false;
    S.selected=S.groups[0]?.keys.slice()||[];
    S.showKeys=true;S.query='';S.scope=S.expanded=null;
    $('request').value='';
    fit();
  }else{
    S.selected=added.length?added:S.selected.filter(k=>S.layers.has(k));
  }
  $('undo').disabled=!data.undo;
  $('redo').disabled=!data.redo;
  document.title=(data.name||data.title||'Figure')+' · Sci Vector';
  await render();
  if(same&&added.length)S.focus=true;
  display(panel,same&&S.panel===panel);
  strip();
  syncIndex();
  if(!same)remember(data.key);
  const version='Version '+data.revision+'   ·   '+count(data.objects.length,'layer');
  const advice=data.warnings.length?'See import notes in Review.':
    data.image?'Check the drawing against the source image.':same?'Saved locally.':'Select a part of the figure or its name in the key.';
  note(version+'    ·    '+advice);
  if(!same&&mobile())$('workbench').scrollIntoView({block:'start'});
};
S.change=(suffix,body,panel=S.panel)=>work('Saving changes…',async()=>{
  cancelProposal();stopComparison();
  const data=await request(root()+suffix,{expected:S.doc.revision,...body});
  await S.load(data,panel);
  return true;
});
S.send=payload=>S.change('/edit',{...payload,partial:true});
function jump(target){
  if(!S.doc||$(target).disabled)return;
  return S.change('/jump',{target,partial:true},S.panel==='history'?'history':'figure');
}
S.showFigure=()=>display('figure');
function shortcut(e){
  if(e.target.closest('dialog'))return;
  if(!S.doc||e.isComposing||e.defaultPrevented||S.busy)return;
  if(workspaceShortcut(e))return;
  if(e.key==='Escape'){
    if(!$('proof').hidden){S.closePanel();return}
    if(S.pending||S.endPlan){cancelProposal();return}
    if(S.isolated){restoreView();return}
    if(!$('compare-art').hidden){stopComparison();return}
    if(S.panel!=='figure'){display('figure');return}
    selectObjects([]);return;
  }
  if(e.target.closest('input,textarea,select,[contenteditable]'))return;
  if(!$('proof').hidden)return;
  if(e.ctrlKey||e.metaKey){
    const key=e.key.toLowerCase();
    if(['y','z'].includes(key)){e.preventDefault();jump(key==='y'||e.shiftKey?'redo':'undo')}
    return;
  }
  if(!e.altKey&&e.key.toLowerCase()==='i'&&$('contact').hidden){isolate();return}
  if(!S.selected.length||S.pending||S.preview||S.split||!$('compare-art').hidden||!$('contact').hidden)return;
  const offset={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
  if(offset){
    e.preventDefault();
    const delta=e.shiftKey?10:1;
    step('move',{dx:offset[0]*delta,dy:offset[1]*delta});
  }else if(e.key==='Delete'){e.preventDefault();step('delete')}
}
for(const n of nodes('[data-symbol]'))n.append(sym(n.dataset.symbol));
for(const b of nodes('[data-panel]'))b.onclick=()=>S.open(b.dataset.panel);
$('undo').onclick=()=>jump('undo');
$('redo').onclick=()=>jump('redo');
$('compare').onclick=()=>{cancelProposal();work('Opening the original…',compare)};
$('command').onsubmit=e=>{e.preventDefault();submitEdit()};
$('assist').onclick=modelPreview;
$('request').oninput=cancelProposal;
$('cancel').onclick=cancelProposal;
$('apply').onclick=async()=>{
  if(S.busy||!S.pending)return;
  const fn=S.pending,restore=S.restorePreview;
  S.restorePreview=null;
  cancelProposal();
  if(!await fn()&&restore)restore();
};
document.addEventListener('keydown',shortcut);
const syncIndex=bindWorkspace();
$('agent-draw').onclick=()=>{
  if(S.busy||!S.doc)return;
  S.showFigure();
  drawWithAgents();
};
bindCanvas();
async function boot(){
  const content=loadContent().catch(error=>{
    S.bundles=[];S.content=()=>[];S.packError=error.message;
  });
  const [catalog,documents]=await Promise.all([request('/api/catalog'),request('/api/projects')]);
  S.catalog=catalog;
  $('assist').hidden=!catalog.assistance?.configured;
  const last=readLast()||catalog.last;
  const chosen=documents.find(item=>item.key===last)||documents[0];
  S.welcome=!chosen;
  const data=chosen?await request('/api/projects/'+chosen.key):await request('/api/new',{kind:'sample'});
  await content;
  await S.load(data);
  import('./updates.js').then(m=>m.announce()).catch(()=>{});
  if(new URLSearchParams(location.search).has('swarm')){
    window.history.replaceState(null,'',location.pathname);
    drawWithAgents();
  }
}
work('Opening the plate…',boot);
S.parentFigure=(key,revision)=>work('Opening source…',async()=>{
  const data=await request('/api/projects/'+key);
  await S.load(data,data.revision===revision?'figure':'history');
  if(data.revision!==revision)note('This project has changed. Select version '+revision+' to view the source.');
});
