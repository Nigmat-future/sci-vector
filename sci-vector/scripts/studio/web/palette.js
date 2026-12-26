/* Work on the Studio layer pigment, never on individual SVG swatches. */
import { $,S,el,sym,button,field,input,heading,count,root,request,work,note,cancelProposal,proposal } from './ui.js';
import { previewChanges,restoreView,stopComparison } from './stage.js';

// Six hue anchors per palette, from red through magenta. Interpolate adjacent
// anchors so neighbouring shades of the same part do not jump to unrelated hues.
const palettes={
  Lagoon:['098B84','D29B32','4B983F','187298','28408C','A74785'],
  Orchard:['C64C68','E4A516','438650','A86251','732E46','AA2879'],
  Mineral:['ED5427','CA9816','758840','0D9D84','09637E','934636'],
  Nocturne:['8751D7','FA815C','1F8093','6656A9','4D296B','A54166'],
};
const valid=color=>/^[0-9A-F]{6}$/.test(color);
const rgb=color=>color.match(/../g).map(v=>parseInt(v,16));
function pigment(source,anchors){
  const [r,g,b]=rgb(source),hi=Math.max(r,g,b),lo=Math.min(r,g,b),span=hi-lo;
  if(span<16)return source;
  const hue=((hi===r?(g-b)/span:hi===g?(b-r)/span+2:(r-g)/span+4)+6)%6;
  const i=Math.floor(hue),a=rgb(anchors[i]),bNext=rgb(anchors[(i+1)%6]);
  const light=(hi+lo)/510;
  return a.map((v,k)=>{
    const value=v+(bNext[k]-v)*(hue-i);
    const tone=light<.5?value*light*2:value+(255-value)*(light*2-1);
    return Math.round(tone).toString(16).padStart(2,'0');
  }).join('').toUpperCase();
}

function artwork(o){
  if(o.locked||o.hidden||o.visible_count<=o.text.length)return false;
  if(['paper','ppt-background','ground'].includes(o.id)||['ground','background'].includes(o.role))return false;
  return !S.doc.spotlight?.length||o.role!=='node'||S.doc.spotlight.includes(o.id);
}

function multiplePaints(o){
  const tones=new Set();
  const layer=S.vectors.get(o.id);
  if(!layer)return false;
  for(const mark of layer.children){
    if(mark.localName==='text')continue;
    for(const channel of ['fill','stroke']){
      const value=mark.getAttribute(channel);
      if(value&&value!=='none')tones.add(value.toUpperCase());
    }
    if(tones.size>1)return true;
  }
  return false;
}

function legendReview(groups,tones){
  const changed=new Map();
  for(const g of groups)if(g.target!==g.source)for(const o of g.items)changed.set(o.id,g.target);
  const classes=new Map();
  for(const o of S.doc.objects){
    if(o.hidden||o.visible_count<=o.text.length||['ground','background'].includes(o.role))continue;
    const target=changed.get(o.id)||o.color.toUpperCase();
    if(!classes.has(target))classes.set(target,[]);
    classes.get(target).push(o);
  }
  const messages=[];
  const merged=[];
  for(const [color,items] of classes){
    if(!items.some(o=>changed.has(o.id))||new Set(items.map(o=>o.color.toUpperCase())).size<2)continue;
    merged.push('#'+color+' · '+items.map(o=>o.id).join(', '));
  }
  if(merged.length)messages.push('Merged categories — '+merged.join(' / '));
  const whole=Array.from(changed.keys()).filter(k=>tones.has(k));
  if(whole.length)messages.push('Multiple paints change together — '+whole.join(', '));
  return messages;
}

// Resolve by original source colour once, including for swaps and many-to-one maps.
function changes(groups){
  const byTarget=new Map();
  for(const {source,target,items} of groups){
    if(source===target)continue;
    if(!byTarget.has(target))byTarget.set(target,[]);
    const ids=byTarget.get(target);
    for(const item of items)ids.push(item.id);
  }
  return Array.from(byTarget,([color,ids])=>({op:'recolor',color,ids}));
}

const format='sci-vector.palette/1';
function save(groups){
  const colors=Object.fromEntries(groups.filter(g=>g.source!==g.target).map(g=>[g.source,g.target]));
  const file=new Blob([JSON.stringify({format,colors},null,2)],{type:'application/json'});
  const link=el('a');
  link.href=URL.createObjectURL(file);
  link.download='colour-map.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
async function read(file){
  if(file.size>1048576)throw Error('Choose a colour map under 1 MB.');
  let data;
  try{data=JSON.parse(await file.text())}catch{throw Error('Choose a valid JSON colour map.')}
  const colors=data?.colors;
  if(data?.format!==format||!colors||Array.isArray(colors)||typeof colors!=='object'||
     !Object.entries(colors).every(([k,v])=>valid(k)&&typeof v==='string'&&valid(v))){
    throw Error('Choose a colour map saved by Studio.');
  }
  return new Map(Object.entries(colors));
}

export function palette(){
  const panel=heading('Figure','Colour map');
  const stamp=S.stamp,expected=S.doc.revision;
  const usable=S.doc.objects.filter(artwork);
  const tones=new Set(usable.filter(multiplePaints).map(o=>o.id));
  const edition=S.doc.lineage?.edition;
  const protectedIds=new Set(edition?.protected_layers||[]);
  const keep=input('checkbox','',{checked:true});
  const box=el('div','colour-map'),scope=el('div','map-scope');
  const presets=el('div','map-presets'),list=el('div','map-list');
  const status=el('p','map-status'),warning=el('p','map-warning');
  const risks=el('details','settings');
  status.setAttribute('role','status');
  const proof=input('checkbox');
  proof.onchange=()=>$('viewport').classList.toggle('map-proof',proof.checked);
  const sheet=button('Whole figure',()=>{if(limited)switchTo(false)});
  const selection=button('Selection',()=>{if(!limited)switchTo(true)});
  scope.append(sheet,selection);
  let limited=false,groups=[],choice='',version=0,shown=12;
  const reset=button('Reset',()=>setTargets(g=>g.source),'quiet','undo');
  const preview=button('Preview colours',inspect,'solid wide','eye');
  const more=button('Show more colours',()=>{shown+=24;draw()},'quiet wide');
  const file=input('file','',{accept:'.json,application/json',hidden:true});
  const load=button('Open map',()=>file.click(),'quiet','file');
  const download=button('Save map',()=>save(groups),'quiet','download');
  file.onchange=()=>{
    const [source]=file.files;
    file.value='';
    if(!source)return;
    const generation=version;
    work('Reading colour map…',async()=>{
      const mapped=await read(source);
      if(stamp!==S.stamp||generation!==version)return;
      const n=groups.filter(g=>mapped.has(g.source)).length;
      if(!n)throw Error('No source colours match this scope. Your draft is unchanged.');
      setTargets(g=>mapped.get(g.source)??g.source);
      note(n+' of '+mapped.size+' saved colours matched. Review the result before applying.');
    });
  };
  for(const [name,tones] of Object.entries(palettes)){
    const preset=button(name,()=>{
      if(S.busy)return;
      setTargets(g=>pigment(g.source,tones),name);
      if(!preview.disabled)inspect();
    });
    const samples=el('span');
    for(const tone of tones){
      const swatch=el('i');
      swatch.style.backgroundColor='#'+tone;
      samples.append(swatch);
    }
    preset.prepend(samples);
    presets.append(preset);
  }

  function switchTo(value){
    limited=value;
    cancelProposal();
    const selected=new Set(S.selected);
    selection.disabled=!selected.size;
    if(!selected.size)limited=false;
    sheet.setAttribute('aria-pressed',!limited);
    selection.setAttribute('aria-pressed',limited);
    const matches=new Map();
    for(const o of usable){
      if(limited&&!selected.has(o.id))continue;
      if(keep.checked&&protectedIds.has(o.id))continue;
      const source=o.color.toUpperCase();
      if(!matches.has(source))matches.set(source,{source,target:source,items:[]});
      matches.get(source).items.push(o);
    }
    groups=Array.from(matches.values()).sort((a,b)=>b.items.length-a.items.length);
    shown=12;
    setTargets(g=>g.source);
  }
  function setTargets(fn,name=''){
    cancelProposal();
    choice=name;
    for(const g of groups)g.target=fn(g);
    draw();
  }
  function update(){
    version++;
    const steps=changes(groups),invalid=steps.some(s=>!valid(s.color));
    const affected=steps.reduce((n,s)=>n+s.ids.length,0);
    const total=groups.reduce((n,g)=>n+g.items.length,0);
    status.textContent=total?count(groups.length,'colour')+' · '+affected+' of '+count(total,'layer')+' to change':
      'No editable artwork in this scope.';
    const review=invalid?[]:legendReview(groups,tones);
    warning.textContent=invalid?'Use six hexadecimal digits.':
      steps.length>64?'Use at most 64 target colours per edit. Choose a smaller selection.':
      review.length?'Check the affected layers and legend before applying.':'';
    warning.hidden=!warning.textContent;
    risks.hidden=!review.length;
    risks.replaceChildren(el('summary','','Review affected layers'),...review.map(t=>el('p','hint',t)));
    preview.disabled=invalid||!steps.length||steps.length>64;
    download.disabled=invalid||!steps.length;
    reset.disabled=!steps.length;
    load.disabled=!groups.length;
    for(const preset of presets.children){
      preset.disabled=!groups.length;
      preset.setAttribute('aria-pressed',preset.title===choice);
    }
  }
  let matches=[];
  function clearMatches(){
    for(const layer of matches)layer.classList.remove('map-match');
    matches=[];
  }
  function line(g){
    const item=el('div','map-colour');
    const original=button('Restore #'+g.source,()=>{
      edit(g.source);
      hex.value=g.source;
    });
    const source=el('i');
    source.style.backgroundColor='#'+g.source;
    const title=el('span','',g.items[0].label||g.items[0].id);
    const caption=el('small','','#'+g.source+(g.items.length>1?' × '+g.items.length:''));
    original.replaceChildren(source,title,caption);
    original.setAttribute('aria-description',title.textContent+' · '+count(g.items.length,'layer'));
    original.onpointerenter=original.onfocus=()=>{
      clearMatches();
      const ids=new Set(g.items.map(o=>o.id));
      for(const layer of $('art').firstElementChild.children){
        if(!ids.has(layer.dataset.key))continue;
        layer.classList.add('map-match');
        matches.push(layer);
      }
    };
    original.onpointerleave=original.onblur=clearMatches;
    original.title=g.items.slice(0,8).map(o=>o.label||o.id).join(', ')+(g.items.length>8?' …':'')+' · Click to restore';
    const chip=input('color','#'+(valid(g.target)?g.target:g.source));
    chip.setAttribute('aria-label','Pick replacement for #'+g.source);
    const hex=input('text',g.target,{maxLength:7,spellcheck:false,autocomplete:'off'});
    hex.setAttribute('aria-label','Replacement for #'+g.source);
    const paint=()=>{
      hex.setAttribute('aria-invalid',!valid(g.target));
      item.classList.toggle('changed',g.source!==g.target);
      if(valid(g.target))chip.value='#'+g.target;
    };
    function edit(value){
      cancelProposal();
      choice='';
      g.target=value;
      paint();update();
    }
    chip.oninput=()=>{edit(chip.value.slice(1).toUpperCase());hex.value=g.target};
    hex.oninput=()=>edit(hex.value.trim().replace(/^#/,'').toUpperCase());
    hex.onblur=()=>{hex.value=g.target};
    paint();
    item.append(original,sym('next'),chip,hex);
    return item;
  }
  function draw(){
    clearMatches();
    list.replaceChildren(...groups.slice(0,shown).map(line));
    more.hidden=shown>=groups.length;
    update();
  }
  function inspect(){
    if(S.busy||preview.disabled)return;
    cancelProposal();stopComparison();restoreView();
    const steps=changes(groups),generation=version;
    work('Preparing colour proof…',async()=>{
      const plan=await request(root()+'/edit',{expected,steps,preview:true});
      if(S.stamp!==stamp||generation!==version)return;
      clearMatches();
      previewChanges(plan);
      preview.disabled=true;
      S.endPlan=()=>{clearMatches();preview.disabled=false};
      proposal('Colour preview · '+count(plan.changed.length,'layer')+' · one revision'+
        (risks.hidden?'':' · check legend'),
        ()=>S.send({expected,steps:plan.steps}));
      $('proposal').scrollIntoView({block:'nearest'});
    });
  }

  const bar=el('div','pair');
  bar.append(status,reset);
  const tools=el('div','pair');
  tools.append(load,download,file);
  if(edition){
    box.append(el('p','hint','Edition · '+edition.palette+' / '+edition.finish+
      '. Colour maps use the projected layer pigment. The spatial recipe keeps its original base colours.'));
    if(protectedIds.size){
      keep.onchange=()=>switchTo(limited);
      box.append(field('Protect '+Array.from(protectedIds).join(', '),keep,'check'));
    }
    if(edition.colour_review?.affected.length)box.append(el('p','map-warning',
      'Shared base colours · '+edition.colour_review.affected.join(', ')));
  }
  box.append(scope,presets,bar,list,more,warning,risks,preview,
    field('Greyscale proof · view only',proof,'check'),tools,
    el('p','hint','Hover or focus a source to find matching layers. Click it to restore its colour. Locked, hidden, background and text-only layers stay unchanged.'));
  if(S.doc.spotlight?.length)box.append(el('p','hint','Parts outside the spotlight keep their colours.'));
  panel.append(box);
  S.refreshPalette=()=>{
    if(limited)switchTo(true);
    else selection.disabled=!S.selected.length;
  };
  S.closePanel=()=>{
    clearMatches();
    $('viewport').classList.remove('map-proof');
    S.refreshPalette=null;
  };
  switchTo(false);
}
