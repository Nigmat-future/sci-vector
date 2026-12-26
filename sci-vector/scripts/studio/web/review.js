import { $,S,el,svg,nodes,input,select,button,row,field,heading,root,request,note,current,count } from './ui.js';
import { selectObjects,annotate,stopComparison } from './stage.js';
import { suggestNames } from './plans.js';
import { pictureReader } from './reader.js';

function refButton(label,ids,extra=''){
  const b=button(label,e=>{
    const keys=e.shiftKey?new Set(S.selected):new Set();
    for(const id of ids)if(keys.has(id))keys.delete(id);else keys.add(id);
    selectObjects([...keys]);
    $('margin').scrollTop=0;
  },'project-link');
  b.disabled=!ids.length;
  b.replaceChildren(el('span','',label),el('small','',extra));
  b.setAttribute('aria-pressed',ids.some(id=>S.selected.includes(id)));
  return b;
}
function evidence(panel,data){
  const {objects,summary}=data;
  const entries=Object.values(objects);
  const idsFor=o=>S.layers.has(o.id)?[o.id]:o.role==='point'&&S.layers.has(o.owner)?[o.owner]:
    (o.members||[]).filter(id=>S.layers.has(id));
  const matches=entries.filter(item=>idsFor(item).some(id=>S.selected.includes(id)));
  panel.append(el('p','hint',summary.high+' high priority, '+summary.review+' to verify, '+count(summary.info,'note')+'. Excerpts refer to the original draft.'));
  if(!matches.length)panel.append(el('p','hint',S.selected.length?'No indexed passage for this selection.':'Select an object, an arrow or an entry below to read the source.'));
  for(const item of matches){
    const title=item.label||item.id;
    panel.append(el('h3','',title));
    for(const key of idsFor(item)){
      const layer=S.layers.get(key);
      if(layer.revised){
        const warning=el('div','amendment');
        warning.append(el('strong','','Changed since the draft'),el('p','',layer.label));
        for(const m of layer.text)if(m.value!==layer.label)warning.append(el('p','',m.value));
        warning.append(el('small','','Check this wording against the original passage.'));
        panel.append(warning);
      }
    }
    if(item.role==='edge'){
      const nodes=[item.source,item.target].map(x=>objects[x]?.label||x);
      panel.append(el('p','hint',nodes.join(' / ')+' · '+item.kind));
    }
    if(item.quote)panel.append(el('p','quote',item.quote));
    for(const issue of item.issues){
      const p=el('p','finding '+issue.severity,issue.message);
      p.title=issue.message;
      panel.append(p);
    }
    for(const passage of item.passages){
      const block=el('blockquote','passage',passage.text);
      block.append(el('cite','',passage.location+' · '+passage.id));
      panel.append(block);
    }
  }
  panel.append(el('h3','','Source index'));
  for(const item of entries){
    const ids=idsFor(item);
    const count=item.issues.length;
    const label=item.label||item.id;
    panel.append(refButton(label,ids,!ids.length?'Removed':count?count+' flagged':item.role));
  }
}
function startSplit(id){
  S.closePanel?.();
  stopComparison();
  const guide=$('guide');
  const surface=$('art').firstElementChild;
  const points=[];
  const clean=()=>{
    S.split=null;
    guide.hidden=true;
    nodes('[data-seed]',surface).forEach(n=>n.remove());
    annotate();
  };
  S.closePanel=clean;
  S.split=(x,y)=>{
    if(x<0||x>=S.doc.width||y<0||y>=S.doc.height)return;
    points.push([x,y]);
    if(points.length===2){
      clean();
      S.change('/correct',{change:{op:'split',ids:[id],points}},'review');return;
    }
    surface.append(svg('circle',{'data-seed':'true',cx:x,cy:y,r:S.doc.width*.01,
      fill:'var(--accent)',stroke:'var(--sheet)','stroke-width':2,'vector-effect':'non-scaling-stroke'}));
    guide.textContent='Mark the second part. Esc cancels.';
  };
  guide.textContent='Mark the first part. Esc cancels.';
  guide.hidden=false;
  annotate();
  $('viewport').scrollIntoView({block:'nearest'});
}
function outlineTool(panel){
  const outline=[],guide=$('guide');
  const name=input('text','',{placeholder:'e.g. Mitochondrion',maxLength:100});
  const begin=button('Outline an object',start,'outlined wide');
  const back=button('Undo point',()=>{outline.pop();paint()},'quiet');
  const cancel=button('Cancel',clean,'quiet');
  const finish=button('Gather shapes',async()=>{
    if(!name.value.trim()){name.focus();return}
    const change={op:'gather',outline:[...outline],name:name.value.trim()};
    await S.change('/correct',{change},'review');
  },'solid wide');
  const controls=el('div','');
  controls.append(field('Name for this object',name),row(back,cancel),finish);
  controls.hidden=true;
  panel.append(begin,controls);
  let polygon;
  function clean(){
    polygon?.remove();
    outline.length=0;
    S.split=S.closePanel=null;
    controls.hidden=guide.hidden=true;
    begin.hidden=false;
    annotate();
  }
  function paint(){
    polygon.setAttribute('points',outline.map(p=>p.join(',')).join(' '));
    back.disabled=!outline.length;
    finish.disabled=outline.length<3;
    guide.textContent=outline.length<3?'Click at least three points around one object. Esc cancels.':
      outline.length+' points. Name the object and choose Gather shapes.';
  }
  function start(){
    S.closePanel?.();
    stopComparison();
    S.closePanel=clean;
    begin.hidden=true;
    controls.hidden=guide.hidden=false;
    polygon=svg('polygon',{fill:'var(--accent)','fill-opacity':.12,stroke:'var(--accent)',
      'stroke-width':2,'vector-effect':'non-scaling-stroke','pointer-events':'none'});
    $('art').firstElementChild.append(polygon);
    S.split=(x,y)=>{
      if(x<0||y<0||x>=S.doc.width||y>=S.doc.height||outline.length>=96)return;
      outline.push([x,y]);
      paint();
    };
    paint();
    annotate();
    $('viewport').scrollIntoView({block:'nearest'});
  }
}
function simplifiedRegions(panel,items){
  if(!items?.length)return;
  panel.append(el('h3','','Simplified regions · '+items.length),
    el('p','hint','Compare these shapes with the source. Select a region to trace it again at higher detail.'));
  const picked=items.find(o=>S.selected.length===1&&S.selected[0]===o.id);
  if(picked){
    const layer=S.layers.get(picked.id);
    panel.append(el('p','finding',picked.reason));
    if(picked.id==='ground'){
      panel.append(el('p','hint','For a detailed background, crop the source and import that area separately.'));
    }else if(layer&&!layer.hidden&&!layer.locked){
      panel.append(button('Retrace this region',()=>S.change('/correct',
        {change:{op:'retrace',ids:[picked.id]}},'review'),'wide outlined','pen'));
    }else panel.append(el('p','hint','Unlock and show this layer before retracing.'));
  }
  const list=el('div','proposed-parts');
  for(const item of items){
    const layer=S.layers.get(item.id);
    const info=item.method==='flat'?'Flat shape':'Lighter contour';
    const link=refButton(layer?.label||item.name,layer?[item.id]:[],layer?info:'Removed');
    link.title=item.reason;
    list.append(link);
  }
  panel.append(list);
}
function correction(panel,data){
  const objects=data.objects.filter(o=>S.layers.has(o.id));
  const selected=objects.filter(o=>S.selected.includes(o.id));
  const ids=selected.map(o=>o.id);
  const parts=selected.filter(o=>o.role!=='label');
  const correct=(op,fields={})=>S.change('/correct',{change:{op,ids,...fields}},'review');
  panel.append(el('p','hint','Check the original first. Split or merge parts before moving or recoloring them. Shift-click to select more.'));
  simplifiedRegions(panel,data.simplified);
  outlineTool(panel);
  pictureReader(panel,data);
  if(data.healed_pixels)panel.append(el('p','finding','Estimated paint under label lines · '+data.healed_pixels+' source pixels. Check against the original.'));
  if(ids.length){
    const title=selected.length===1?selected[0].name:ids.length+' objects selected';
    panel.append(el('h3','',title));
    if(selected.length===1){
      const o=selected[0];
        const source={geometry:'Visible contour',label:'Associated text',manual:'Manual correction',repeat:'Similar to a labelled object',proximity:'Nearby caption, check the proposed target'}[o.name_basis];
      if(source)panel.append(el('p','hint','Name source · '+source));
      if(o.name_basis==='repeat'&&S.layers.has(o.name_source))
        panel.append(refButton('Check the labelled original',[o.name_source],o.name_source));
      if(S.layers.get(o.id).label!==o.name)panel.append(el('p','hint','Current layer · '+S.layers.get(o.id).label));
    }
    for(const reason of new Set(selected.flatMap(o=>o.reasons)))panel.append(el('p','finding',reason));
    if(S.selected.length!==ids.length||current().some(o=>o.locked||o.hidden)){
      panel.append(el('p','hint','Select unlocked, visible objects from the original drawing.'));
    }else{
      const name=input('text',ids.length===1?selected[0].name:'',{maxLength:100,placeholder:'Group name (optional)'});
      panel.append(field('Object name',name));
      if(ids.length>1){
        panel.append(button('Merge selection',()=>correct('merge',name.value?{name:name.value}:{}),'solid wide'));
      }else{
        const rename=button('Rename',()=>correct('rename',{name:name.value}),'outlined');
        const split=button('Split by points',()=>startSplit(ids[0]),'solid');split.id='split';
        panel.append(parts.length?row(rename,split):rename);
      }
      if(parts.length){
        suggestNames(panel,parts);
        const color=input('color',parts[0].color);
        const tolerance=input('number',24,{min:0,max:100});
        const extraction=el('details','settings');
        extraction.append(el('summary','','Separate by color'),row(field('Color',color),field('Tolerance',tolerance)),
          button('Extract color',()=>correct('color',{ids:parts.map(o=>o.id),color:color.value,tolerance:+tolerance.value}),'outlined wide'));
        panel.append(extraction);
      }
      for(const label of data.labels.filter(word=>ids.includes(word.layer_id))){
        if(label.association==='leader'&&S.layers.has(label.leader_id))
          panel.append(refButton('Inspect the label line',[label.leader_id],label.leader_id));
        const text=input('text',label.text,{maxLength:180});
        const target=select([['','Separate layer'],...objects.filter(o=>o.role!=='label').map(o=>[o.id,o.name])],label.layer_id===label.id?'':label.layer_id);
        panel.append(field('Correct text',text),button('Save text',()=>correct('text',{ids:[label.id],text:text.value}),'quiet'),
          field('Attach label to',target),button('Update attachment',()=>target.value?correct('attach',{ids:[label.id,target.value]}):
            correct('detach',{ids:[label.id]}),'quiet'));
      }
    }
  }
  const patterns=(data.patterns||[]).filter(p=>p.ids.every(id=>S.layers.has(id)));
  if(patterns.length){
    panel.append(el('h3','','Repeated arrangements'),el('p','hint','Select a set in spatial order. Check that the shapes belong together before editing.'));
    for(const p of patterns){
      const name=p.kind.replaceAll('_',' ');
      panel.append(refButton(name[0].toUpperCase()+name.slice(1)+' · '+p.geometry,p.ids,count(p.ids.length,'object')));
    }
  }
  const groups=(data.families||[]).map(f=>({...f,ids:f.ids.filter(id=>S.layers.has(id))})).filter(f=>f.ids.length>1);
  if(groups.length){
    panel.append(el('h3','','Similar shapes'));
    for(const group of groups){
      const link=refButton(group.geometry,group.ids,count(group.ids.length,'object'));
      const chip=el('i','chip');chip.style.setProperty('--tone',group.color);
      link.firstElementChild.prepend(chip);panel.append(link);
    }
  }
  if(data.occlusions?.length){
    panel.append(el('h3','','Possible overlaps'),el('p','hint','These fragments may continue behind another shape. Check against the original.'));
    for(const gap of data.occlusions){
      const ids=gap.fragments.filter(id=>S.layers.has(id));
      if(ids.length>1)panel.append(refButton(ids.join(' + '),ids,'Behind '+gap.between));
    }
  }
  panel.append(el('h3','','Recognized objects · '+objects.length));
  for(const item of [...objects].sort((a,b)=>Number(b.needs_review)-Number(a.needs_review))) {
    const b=refButton(item.name,[item.id],item.needs_review?'Check':item.role);
    b.title=item.id+' · '+item.reasons.join(' / ');panel.append(b);
  }
}
export async function review(){
  const panel=heading('Review',S.doc.image?'Trace and correct':'Source notes');
  const stamp=S.stamp;
  if(S.doc.warnings.length){
    const warnings=el('details','settings');
    warnings.open=!S.doc.image;
    warnings.append(el('summary','','Import notes · '+S.doc.warnings.length));
    for(const warning of S.doc.warnings)warnings.append(el('p','finding',warning));
    panel.append(warnings);
  }
  if(S.doc.reference){
    panel.append(S.doc.image
      ? button('Compare and verify regions',()=>S.open('reconstruct'),'outlined wide','compare')
      : button('Review decisions and captions',()=>S.open('evidence'),'outlined wide','check'));
    if(!S.review){
      const data=await request(root()+'/review');
      if(stamp!==S.stamp)return;
      S.review=data;
    }
    if(S.doc.image)correction(panel,S.review);
    else evidence(panel,S.review);
  }else{
    panel.append(el('p','hint','This figure has no linked manuscript. Use File to start a new figure from a source.'));
  }
  const manual=S.doc.objects.filter(o=>(o.revised||o.needs_review)&&(!S.doc.image||!S.review.objects.some(item=>item.id===o.id)));
  if(manual.length){
    panel.append(el('h3','','Check these layers'));
    for(const item of manual)panel.append(refButton(item.label||item.id,[item.id],item.id));
  }
  panel.append(button('Check at print size',()=>{S.open('export');const mode=$('delivery-mode');mode.value='print';mode.onchange()},'wide link','next'));
}
