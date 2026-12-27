import { structureControls } from './molecule.js';
import { $,S,el,sym,nodes,button,keyButton,field,input,select,row,current,step,heading,note,count,svg,request,work } from './ui.js';
import { atlas,selectObjects } from './stage.js';
import { gallery } from './gallery.js';

function show(keys){
  const obj=keys.map(k=>S.layers.get(k));
  const hidden=obj.every(o=>o.hidden);
  const b=keyButton(hidden?'Show layer':'Hide layer',hidden?'hidden':'eye',()=>step(hidden?'show':'hide',{},keys));
  b.disabled=obj.some(o=>o.locked);
  return b;
}
function toggleLock(ids) {
  const locked=ids.every(k=>S.layers.get(k).locked);
  return keyButton(locked?'Unlock':'Lock',locked?'lock':'open',()=>step(locked?'unlock':'lock',{},ids));
}
// Darkfield keeps one layer per subject and section. The server lights a whole subject.
const subjects=()=>{
  const parts=new Map();
  for(const o of S.doc.objects)if(o.role==='node'){
    const name=o.label.replace(/, section \d+$/,''),key=name===o.label?o.id:name;
    parts.set(key,{name:name||o.id,ids:[...parts.get(key)?.ids||[],o.id]});
  }
  return [...parts.values()];
};
const greyed=o=>S.doc.spotlight?.length>0&&o.role==='node'&&!S.doc.spotlight.includes(o.id);
const lightOff=()=>step('spotlight-off',{},S.doc.spotlight);
function spotlight(){
  const lit=S.doc.spotlight,parts=subjects();
  const on=parts.filter(p=>p.ids.some(k=>lit.includes(k)));
  const choices=[['','Off'],...parts.map((p,i)=>[i,p.name])];
  if(on.length>1)choices.splice(1,0,['several',count(on.length,'part')]);
  const pick=select(choices,on.length>1?'several':on.length?parts.indexOf(on[0]):'');
  pick.onchange=()=>{
    if(pick.value==='')return lightOff();
    if(pick.value!=='several')step('spotlight',{},parts[pick.value].ids.slice(0,1));
  };
  return field('Spotlight',pick,'field spotlight');
}
function spotlightButton(selected){
  const on=selected.every(o=>S.doc.spotlight.includes(o.id));
  const b=button('Spotlight',()=>on?lightOff():step('spotlight'),'quiet','spot');
  b.title=on?'Bring all colours back':'Keep the selection in colour and turn the rest grey';
  b.setAttribute('aria-pressed',on);
  return b;
}
function dictionary(){
  const box=el('div','keys');
  for(const {key,en,description,keys} of S.groups){
    const item=el('div','key');
    const b=button(en,()=>{selectObjects(keys,false)},'term');
    b.replaceChildren(el('em','',key));
    const text=el('div','term-name',en);
    text.append(el('small','',description));b.append(text);
    const selected=keys.some(k=>S.selected.includes(k));
    b.setAttribute('aria-pressed',selected);
    item.classList.toggle('on',selected);
    if(keys.length>1){
      const details=button('× '+keys.length,()=>{S.query='';S.scope=keys;S.open('layers')},'count');
      details.title='Select individual layers in '+en;
      item.append(b,details);
    }else item.append(b);
    item.append(show(keys));box.append(item);
  }
  return box;
}
function objectRow(o){
  const chosen=S.selected.includes(o.id);
  const swatch=el('i','chip');
  swatch.style.setProperty('--tone','#'+o.color);
  const pick=button(o.label||o.id,e=>{
    const multiple=e.shiftKey||e.ctrlKey||e.metaKey;
    const ids=new Set(multiple?S.selected:[]);
    if(ids.has(o.id))ids.delete(o.id);else ids.add(o.id);
    selectObjects([...ids]);
  },'layer-name');
  pick.title=[(o.label||o.id)+'  ['+o.id+']',...(o.aliases||[])].join(' · ');
  pick.setAttribute('aria-pressed',chosen);
  const line=el('div','layer-line');
  line.classList.toggle('selected',chosen);
  line.append(swatch,pick,toggleLock([o.id]),show([o.id]));
  return line;
}
function contents(panel){
  const search=input('search',S.query||'',{placeholder:'Find a name, alias, text or ID'});
  search.setAttribute('aria-label','Filter layers');
  const list=el('div','layer-list');
  const mode=el('div','pair');
  const clear=button(S.scope?'Show all':'Deselect',()=>{
    S.scope=null;S.query='';selectObjects([]);
  },'quiet');
  const all=button('Select matches',()=>{},'quiet');
  mode.append(all,clear);
  const present=()=>{
    const query=search.value.trim().toLowerCase();S.query=search.value;
    const objects=S.doc.objects.filter(o=>(!S.scope||S.scope.includes(o.id))&&
      [o.label,o.id,...(o.aliases||[]),...o.text.map(t=>t.value)].some(t=>t.toLowerCase().includes(query)));
    const groups=new Map();
    for(const o of [...objects].reverse()){
      if(!groups.has(o.group))groups.set(o.group,[]);
      groups.get(o.group).push(o);
    }
    list.replaceChildren();
    const ids=objects.filter(o=>!o.locked).map(o=>o.id);
    all.textContent='Select '+ids.length;all.disabled=!ids.length;
    all.onclick=()=>selectObjects(ids,true);
    for(const [name,items] of groups){
      if(items.length<4||S.scope){for(const o of items)list.append(objectRow(o));continue}
      const fold=el('details','fold');
      const label=el('summary','',name+' ('+items.length+')');
      const tray=el('div','pieces');
      fold.append(label,tray);
      function open(){
        if(!fold.open||tray.childNodes.length)return;
        const groupKeys=items.map(o=>o.id);
        tray.append(button('Select group',()=>selectObjects(groupKeys),'quiet'));
        for(const o of items)tray.append(objectRow(o));
      }
      fold.ontoggle=open;
      fold.open=items.length<24&&items.some(o=>S.selected.includes(o.id))||S.expanded===name;
      label.onclick=()=>{S.expanded=fold.open?null:name};
      list.append(fold);open();
    }
    if(!objects.length)list.append(el('p','hint','No layers match your search.'));
  };
  search.oninput=present;
  panel.append(search,mode,list);present();
}
export function layers(){
  const panel=heading('Figure','Layers');
  contents(panel);
}
export function figure(){
  const box=$('margin');
  const header=el('div','heading');
  header.append(el('em','',atlas()?'Plate '+atlas().number:'Figure'),
    button(count(S.doc.objects.length,'layer'),()=>{S.scope=null;S.query='';S.open('layers')},'quiet','stack'));
  box.replaceChildren(header);
  box.append(el('h1','',atlas()?.title||S.doc.name||S.doc.title||'Untitled figure'));
  if(S.doc.study)box.append(button('Recalculate section & light',()=>S.open('study'),'quiet','adjust'));
  if(S.welcome){
    const start=el('div','first-steps');
    const open=panel=>{S.welcome=false;S.open(panel)};
    start.append(button('Open your figure',()=>open('files'),'outlined wide','file'),
      button('Start with a description',()=>open('draft'),'solid wide','pen'),
      button('2.5D illustration',()=>work('Opening the gallery…',gallery),'outlined wide','stack'),
      button('Try this example',()=>{open('figure');$('request').value='Make the second receptor blue';$('request').focus()},'quiet wide','pen'));
    box.append(start);
  }
  if(S.doc.structure||S.doc.spotlight)structureControls(box);
  if(S.doc.lineage){
    const {parent,revision}=S.doc.lineage;
    box.append(button('Source project · v'+revision,()=>S.parentFigure(parent,revision),'quiet wide','back'));
  }
  if(atlas()){
    box.append(el('p','subtitle',atlas().view),dictionary());
    box.append(el('p','legend',atlas().caption),el('p','plate-note',atlas().note));
    if(S.selected.length&&current().some(o=>!o.hidden)){
      const page=button('Make a detail plate',()=>{
        S.open('export');
        const mode=$('delivery-mode');mode.value='detail';mode.onchange();
      },'turn-page','next');
      box.append(page);
    }
    const more=S.doc.objects.filter(o=>o.id!=='paper'&&!S.groups.some(g=>g.keys.includes(o.id)));
    if(more.length){
      box.append(el('h3','','Added objects'));
      for(const o of more)box.append(objectRow(o));
    }
  }else{
    const sub=S.doc.image?'Reconstructed illustration':S.doc.native?'PowerPoint / '+S.doc.native_slide:'Editable figure';
    box.append(el('p','subtitle',sub));
    if(S.doc.spotlight)box.append(spotlight());
    if(S.doc.objects.length===1&&S.layers.has('paper')){
      box.append(button('Add an illustration',()=>S.open('components'),'solid','plus'));
    }else contents(box);
  }
  if(S.doc.warnings.length||S.doc.reference||S.doc.objects.some(o=>o.needs_review)){
    const review=button(S.doc.image?'Check boundaries and text':S.doc.native?'Read import notes':'Check the source text',()=>S.open('review'),'wide link','next');
    box.append(review);
  }
}
export function strip(){
  const band=$('strip');band.replaceChildren();
  const selected=current();
  if(!selected.length){
    band.append(button('Add artwork',()=>S.open('components'),'quiet','plus'),button('Layers',()=>S.open('layers'),'quiet','stack'),el('span','spacer'));
    band.append(el('small','',S.doc.width+' × '+S.doc.height+' px'));
    return;
  }
  const one=selected[0];
  const group=S.groups.find(g=>g.keys.length===selected.length&&g.keys.every(k=>S.selected.includes(k)));
  const label=group?.en||(selected.length===1?one.label||one.id:count(selected.length,'object'));
  const description=button('Edit selection',()=>S.open('properties'),'selection');
  const family=S.groups.find(g=>g.keys.includes(one.id))?.en||one.group;
  const caption=selected.length===1&&family!==label?label+' · '+family:label;
  description.title=caption+'  ['+one.id+']';
  description.replaceChildren(el('em','',group?group.key:' '),el('strong','',label));
  if(caption!==label)description.append(el('small','',family));
  const palette=el('div','swatches');
  const locked=selected.some(o=>o.locked),grey=selected.some(greyed);
  if(grey)palette.title='Move the spotlight here to change this colour';
  const samples=[one.color.toUpperCase(),...['2459B6','197A67','9E3152','EB633D','C4891C'].filter(c=>c!==one.color.toUpperCase())];
  for(const color of samples){
    const b=button('#'+color,()=>step('recolor',{color}),'swatch');
    b.replaceChildren();
    b.style.setProperty('--tone','#'+color);b.setAttribute('aria-pressed',color===samples[0]);
    b.disabled=locked||grey||selected.every(o=>o.color.toUpperCase()===color);palette.append(b);
  }
  const custom=input('color','#'+one.color);custom.title='Custom color';custom.disabled=locked||grey;
  custom.setAttribute('aria-label','Custom color');
  custom.onchange=()=>step('recolor',{color:custom.value.slice(1)});
  const picker=el('label','pigment');picker.append(sym('plus'),custom);palette.append(picker);
  const controls=row(show(S.selected),toggleLock(S.selected),keyButton('Duplicate','duplicate',()=>step('duplicate')),
    keyButton('Delete','delete',()=>step('delete')),button('Properties',()=>S.open('properties'),'quiet','adjust'));
  if(locked){controls.children[2].disabled=true;controls.children[3].disabled=true}
  if(S.doc.spotlight&&selected.every(o=>o.role==='node'))controls.prepend(spotlightButton(selected));
  band.append(description,palette,el('span','spacer'),controls);
}
function targetTools(panel,chosen){
  const first=chosen[0];
  const group=S.groups.find(g=>g.keys.includes(first.id))?.en||first.group;
  const family=S.doc.objects.filter(o=>o.group===first.group&&o.role===first.role&&!o.hidden);
  const unlocked=family.filter(o=>!o.locked);
  const others=S.doc.objects.filter(o=>!o.locked&&!S.selected.includes(o.id));
  const box=el('div','target-tools');
  box.append(el('p','hint','Group · '+group));
  if(family.length>1){
    const positions=el('div','target-locations');
    positions.setAttribute('aria-label','Object positions');
    const {width,height}=S.doc;
    for(const item of family.slice(0,96)){
      const b=button(item.label+' · '+item.id,()=>selectObjects([item.id]),'target-pick');
      const [x,y,w,h]=item.bounds;
      const map=svg('svg',{viewBox:'0 0 '+width+' '+height,'aria-hidden':true});
      map.append(svg('rect',{x:0,y:0,width,height,fill:'var(--bed)'}),
        svg('rect',{x,y,width:w,height:h,fill:'#'+item.color,stroke:'var(--accent)','stroke-width':1,'vector-effect':'non-scaling-stroke'}));
      b.replaceChildren(map);
      b.setAttribute('aria-pressed',S.selected.includes(item.id));
      positions.append(b);
    }
    box.append(positions);
    if(family.length>96)box.append(el('p','hint','First 96 positions shown. Browse all in Layers.'));
  }
  const single=button('Only this object',()=>selectObjects([first.id]),'quiet');
  single.disabled=chosen.length===1;
  const all=button('Select similar ('+unlocked.length+')',()=>selectObjects(unlocked.map(o=>o.id)),'quiet');
  all.disabled=unlocked.length<2;
  all.title='Select unlocked, visible layers with the same role and group as '+first.id;
  const lock=button('Lock other layers',()=>step('lock',{},others.map(o=>o.id)),'quiet','lock');
  lock.disabled=!others.length;
  if(family.length>1||chosen.length>1)box.append(row(single,all));
  box.append(lock);panel.append(box);
}
function personalColors(panel,chosen){
  const box=el('details','settings');
  const colors=el('div','swatches personal-colors');
  const noteText=el('p','hint','Save up to 12 colors to reuse in this workspace.');
  const selected=[...new Set(chosen.map(o=>o.color.toUpperCase()))];
  const save=button('Save selection colors',()=>update(selected),'quiet');
  const clear=button('Clear palette',()=>update([]),'quiet');
  function show(result){
    colors.replaceChildren();
    for(const color of result.colors){
      const swatch=button('Apply #'+color,()=>step('recolor',{color}),'swatch');
      swatch.replaceChildren();
      swatch.style.setProperty('--tone','#'+color);
      swatch.disabled=chosen.some(greyed);
      colors.append(swatch);
    }
    clear.disabled=!result.colors.length;
  }
  async function update(next){
    await work('Saving workspace palette…',async()=>{
      const existing=await request('/api/palette');
      const values=next.length?[...new Set([...next,...existing.colors])].slice(0,12):[];
      show(await request('/api/palette',{colors:values}));
      noteText.textContent=values.length?'Saved locally. Select a color to apply it.':'Palette cleared.';
    });
  }
  box.ontoggle=async()=>{
    if(!box.open)return;
    try{show(await request('/api/palette'))}catch(error){noteText.textContent=error.message}
  };
  box.append(el('summary','','Personal palette'),colors,row(save,clear),noteText);
  panel.append(box);
}
function projectAliases(o){
  const box=el('details','settings'),aliases=o.aliases||[];
  const editor=el('textarea');
  editor.rows=3;
  editor.value=aliases.join('\n');
  editor.placeholder='East gate\nEast entrance';
  const expected=S.doc.revision;
  const names=()=>editor.value.split('\n').map(s=>s.trim()).filter(Boolean);
  const save=button('Save aliases',async()=>{
    const values=names();
    if(await S.change('/aliases',{id:o.id,expected,aliases:values},'properties')){
      note(values.length?'Aliases saved for this project.':'Aliases removed.');
    }
  },'outlined wide');
  editor.oninput=()=>{save.disabled=names().join('\n')===aliases.join('\n')};
  editor.oninput();
  box.append(el('summary','',aliases.length?'Project aliases · '+aliases.length:'Project aliases'),
    el('p','hint','Use up to eight names in English or Chinese. Quote an alias in a command for an exact match. Clear the list to remove all aliases.'),
    field('Aliases, one per line',editor),save);
  return box;
}
export function properties(){
  const chosen=current();
  const panel=heading('Object','Edit selection');
  if(!chosen.length){panel.append(el('p','hint','Select an object in the drawing.'));return}
  const o=chosen[0];
  panel.append(el('p','subtitle',chosen.length>1?chosen.length+' objects':o.id));
  targetTools(panel,chosen);
  if(S.doc.study)panel.append(el('p','hint','Moving projected layers keeps the old shadows. Hidden contours may be missing.'),button('Re-render the solids',()=>S.open('study'),'quiet','adjust'));
  if(chosen.some(i=>i.locked)){
    panel.append(el('p','hint','Your selection includes locked objects.'),button('Unlock selection',()=>step('unlock'),'solid'));return;
  }
  personalColors(panel,chosen);
  if(chosen.length===1){
    const rename=input('text',o.label,{maxLength:112});
    panel.append(field('Layer name',rename),button('Rename',()=>step('rename',{text:rename.value}),'quiet'));
    panel.append(projectAliases(o));
    const whole=o.text.length>1&&o.text.map(m=>m.value).join(' ')===o.label;
    for(const m of whole?[{value:o.label}]:o.text){
      const value=input('text',m.value,{maxLength:1024});
      panel.append(field('Text',value),button('Replace text',()=>step('text',{text:value.value,mark:m.mark}),'quiet'));
    }
  }
  if(chosen.length===1&&o.link&&!S.doc.native){
    const connect=(ids,link)=>step('connect',{link},ids),bar=o.link==='inhibition';
    const turn=button('Reverse direction',()=>connect([o.target,o.source],o.link),'quiet');
    turn.hidden=o.link==='line';
    panel.append(row(turn,button(bar||o.link==='line'?'Use an arrow':'Use an inhibition bar',
      ()=>connect([o.source,o.target],bar||o.link==='line'?'arrow':'inhibition'),'quiet')));
  }
  const x=input('number',0,{step:1}),y=input('number',0,{step:1});
  const size=input('number',100,{min:2,max:2500});
  const rotation=input('number',0,{step:1});
  const pigment=input('text','#'+o.color,{maxLength:7});
  const alpha=input('number',100,{min:0,max:100});
  panel.append(el('h3','','Transform'),row(field('Move right',x),field('Move down',y)),
               row(field('Scale (%)',size),field('Clockwise (°)',rotation)),row(field('Color (HEX)',pigment),field('Opacity (%)',alpha)));
  panel.append(button('Apply changes',()=>{
    const ids=S.selected,steps=[];
    if(+x.value||+y.value)steps.push({op:'move',ids,dx:+x.value,dy:+y.value});
    if(+size.value!==100)steps.push({op:'scale',ids,factor:+size.value/100});
    if(+rotation.value)steps.push({op:'rotate',ids,degrees:+rotation.value});
    if(pigment.value!=='#'+o.color)steps.push({op:'recolor',ids,color:pigment.value.replace('#','')});
    if(alpha.dataset.changed)steps.push({op:'opacity',ids,alpha:+alpha.value/100});
    if(!steps.length){note('Enter a value to change.');return}
    S.send({steps});
  },'solid wide'));
  alpha.oninput=()=>{alpha.dataset.changed=1};
  panel.append(row(button('Bring to front',()=>step('front'),'quiet','raise'),button('Send to back',()=>step('back'),'quiet','lower')));
}
