import { $,S } from './ui.js';
import { projectIndex } from './workspace-index.js';
import { guides } from './workspace-guides.js';

const storageKey='sci-vector.workspace';
const narrow=matchMedia('(max-width:1080px)');
const mobile=matchMedia('(max-width:860px)');
const clamp=(n,min,max)=>Math.min(max,Math.max(min,n));
const settings={dark:false,rulers:false,grid:false,left:0,right:0,hideLeft:false,hideRight:false};
try{
  const saved=JSON.parse(localStorage.getItem(storageKey));
  for(const key of Object.keys(settings)){
    if(typeof saved?.[key]===typeof settings[key])settings[key]=saved[key];
  }
}catch{/* The editor also works without browser storage. */}
function save(){
  try{localStorage.setItem(storageKey,JSON.stringify(settings))}catch{}
}

const sides=['left','right'];
const panel={left:$('navigator'),right:$('margin')};
const width={},max={},min={left:202,right:290};
let focus=false,compactIndex=false;
function layout(){
  const spread=$('spread');
  const available=spread.clientWidth;
  const left=!focus&&(narrow.matches?compactIndex:!settings.hideLeft);
  const right=!focus&&!settings.hideRight&&!(narrow.matches&&left&&!mobile.matches);
  panel.left.hidden=!left;
  panel.right.hidden=!right;
  $('focus-mode').setAttribute('aria-pressed',focus);
  $('workbench').classList.toggle('focused',focus);
  // Leave space for the plate, even when a saved layout came from a larger screen.
  const budget=available-420-(left+right)*10;
  const leftLimit=other=>clamp(budget-other,min.left,420);
  width.left=clamp(settings.left||Math.round(available*.18),min.left,
      leftLimit(right?min.right:0));
  max.right=clamp(budget-(left?width.left:0),min.right,560);
  width.right=clamp(settings.right||Math.round(available*.25),min.right,max.right);
  max.left=leftLimit(right?width.right:0);
  for(const side of sides){
    const visible=!panel[side].hidden;
    $('toggle-'+side).setAttribute('aria-expanded',visible);
    const grip=$('resize-'+side);
    grip.hidden=!visible||mobile.matches;
    grip.setAttribute('aria-valuemin',min[side]);
    grip.setAttribute('aria-valuemax',max[side]);
    grip.setAttribute('aria-valuenow',width[side]);
    grip.setAttribute('aria-valuetext',width[side]+' pixels');
    spread.style.setProperty('--'+side+'-width',visible?width[side]+'px':'0px');
  }
}
function toggle(side){
  const hide=!panel[side].hidden;
  focus=false;
  if(side==='left'&&narrow.matches)compactIndex=!hide;
  else settings[side==='left'?'hideLeft':'hideRight']=hide;
  if(side==='right'&&!hide)compactIndex=false;
  layout();save();
  if(!hide&&mobile.matches)panel[side].scrollIntoView({block:'start'});
}
export function revealTools(){
  if(panel.right.hidden||compactIndex){
    focus=false;
    compactIndex=false;
    settings.hideRight=false;
    layout();save();
  }
}
function resize(side){
  const grip=$('resize-'+side),sign=side==='left'?1:-1;
  grip.title='Drag or use arrow keys to resize. Double-click to reset.';
  function change(value){
    settings[side]=clamp(value,min[side],max[side]);
    layout();
  }
  let start=null;
  grip.onpointerdown=e=>{
    if(e.button||!e.isPrimary)return;
    start={x:e.clientX,value:width[side]};
    grip.setPointerCapture(e.pointerId);
  };
  grip.onpointermove=e=>{
    if(start&&grip.hasPointerCapture(e.pointerId))change(start.value+sign*(e.clientX-start.x));
  };
  grip.onlostpointercapture=()=>{start=null;save()};
  grip.ondblclick=()=>{settings[side]=0;layout();save()};
  grip.onkeydown=e=>{
    const step=sign*(e.shiftKey?48:12);
    const value={ArrowLeft:width[side]-step,ArrowRight:width[side]+step,Home:min[side],End:max[side]}[e.key];
    if(value!==undefined){e.preventDefault();change(value);save()}
    else if(e.key==='Enter'){e.preventDefault();grip.ondblclick()}
  };
}

export function bindWorkspace(){
  const sync=projectIndex();
  const paint=guides(settings);
  function appearance(){
    document.documentElement.dataset.theme=settings.dark?'dark':'light';
    $('theme-toggle').setAttribute('aria-pressed',settings.dark);
    $('grid-toggle').setAttribute('aria-pressed',settings.grid);
    $('rulers-toggle').setAttribute('aria-pressed',settings.rulers);
    paint();
  }
  for(const [id,key] of [['theme-toggle','dark'],['grid-toggle','grid'],['rulers-toggle','rulers']]){
    $(id).onclick=()=>{settings[key]=!settings[key];appearance();save()};
  }
  for(const side of sides){
    $('toggle-'+side).onclick=e=>{
      toggle(side);
      if(e.detail===0&&!panel[side].hidden)(side==='left'?$('index-query'):panel.right).focus();
    };
    resize(side);
  }
  $('focus-mode').onclick=()=>{focus=!focus;layout()};
  // The command editor can replace the tools with an ambiguity question
  // without going through S.open. Keep those choices reachable in focus mode.
  new MutationObserver(()=>{
    if(!panel.right.hidden||!panel.right.querySelector('.edit-plan'))return;
    revealTools();
    if(S.answer)panel.right.querySelector('.project-link')?.focus();
  }).observe(panel.right,{childList:true});
  narrow.onchange=()=>{compactIndex=false;layout()};
  // Keep zoom within reach of the drawing when the inspector stacks below it.
  function placeControls(){
    if(mobile.matches)$('command').after($('view-controls'));
    else $('message').before($('view-controls'));
    layout();
  }
  mobile.onchange=placeControls;
  new ResizeObserver(layout).observe($('spread'));
  appearance();placeControls();
  return sync;
}

export function workspaceShortcut(e){
  if(e.key==='Escape'&&focus&&!S.pending&&!S.endPlan&&!S.isolated&&
      $('compare-art').hidden&&$('proof').hidden&&$('contact').hidden){
    focus=false;layout();return true;
  }
  if(e.target.closest('input,textarea,select,[contenteditable]')||e.ctrlKey||e.metaKey||e.altKey)return false;
  if(e.key==='/'||e.shiftKey&&e.key.toLowerCase()==='f'){
    e.preventDefault();
    if(e.repeat)return true;
    if(e.key==='/'){
      if(panel.left.hidden)toggle('left');
      $('index-query').focus();$('index-query').select();
    }else $('focus-mode').click();
    return true;
  }
  return e.target.closest('#navigator,.resize-panel')&&
    ['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Delete'].includes(e.key);
}
