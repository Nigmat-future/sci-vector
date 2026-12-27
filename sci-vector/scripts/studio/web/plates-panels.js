import { S,button,count,el,field,heading,input,note,request,root,row,select } from './ui.js';
import { action,group,hint,preview,selectSources,sourceRef } from './plates-common.js';

function replacement(area,library,previous,stage,back){
  const path=root(),expected=S.doc.revision,letters='ABCDEF';
  const original=previous.sources;
  const projects=new Map(library.map(p=>[p.key,p]));
  const describe=src=>(projects.get(src.key)?.title||'Saved figure')+' · v'+src.revision+' · '+src.key.slice(0,4);
  const letter=select(original.map((src,i)=>[letters[i],letters[i]+' · '+describe(src)]));
  const source=select([]),kept=group('Kept source versions',true),versions=el('div');
  const result=el('div'),issue=el('p','plate-stale');
  issue.setAttribute('role','alert');
  kept.append(versions);
  let sequence=0;
  function invalidate(){
    sequence++;stage.clear();result.replaceChildren();issue.textContent='';
    run.disabled=!source.value;
  }
  function choose(){
    const i=letters.indexOf(letter.value),old=original[i];
    const choices=library.filter(p=>p.key!==S.doc.key&&(p.key!==old.key||p.revision!==old.revision));
    source.replaceChildren(new Option('Choose a saved figure',''),...selectSources(choices).map(([key,name])=>new Option(name,key)));
    versions.replaceChildren();
    original.forEach((src,j)=>{
      if(j===i)return;
      const latest=projects.get(src.key)?.revision;
      const extra=latest===src.revision?'':latest?' (library at v'+latest+')':' (source unavailable)';
      versions.append(hint(letters[j]+' · '+describe(src)+extra));
    });
    invalidate();
  }
  const run=action('Preview replacement','Checking panel ownership…',async()=>{
    invalidate();
    const current=sequence,body={expected,letter:letter.value,source:sourceRef(library,source.value)};
    const url=path+'/panels/replace';
    let answer;
    try{answer=await request(url,{...body,preview:true})}
    catch(error){if(current===sequence)issue.textContent=error.message;return}
    if(current!==sequence||!area.isConnected||area.hidden)return;
    const alt='Panel '+body.letter+' replacement';
    stage.svg(answer.svg,alt);
    const save=action('Save as new plate','Saving a separate editable plate…',async()=>{
      if(sequence!==current||save.disabled)return;
      area.inert=true;
      try{
        const doc=await request(url,{...body,preview:false});
        await S.load(doc);
        note('Panel '+body.letter+' replaced in a new plate. The previous plate is unchanged.');
      }catch(error){invalidate();issue.textContent=error.message}
      finally{area.inert=false}
    },'solid wide','check');
    const compare=button('Show current plate',()=>{
      save.disabled=!save.disabled;
      if(save.disabled)stage.clear();else stage.svg(answer.svg,alt);
      compare.textContent=save.disabled?'Show replacement':'Show current plate';
      compare.title=compare.textContent;compare.setAttribute('aria-label',compare.textContent);
    },'quiet wide');
    const old=original[letters.indexOf(body.letter)];
    result.replaceChildren(el('h3','','Panel '+body.letter+' · preview'),
      hint(describe(old)+' → '+describe(body.source)),
      hint(count(answer.before,'layer')+' → '+count(answer.after,'layer')+' · '+count(answer.report.issues.length,'print finding')));
    if(answer.edited.length)result.append(hint('Edits kept in '+answer.edited.join(', ')+'.'));
    result.append(compare,save,button('Cancel',invalidate,'quiet wide','close'));
    if(answer.report.issues.length){
      const findings=group('Print findings');
      findings.append(...answer.report.issues.slice(0,5).map(item=>hint(item.message)));
      result.append(findings);
    }
    result.scrollIntoView({block:'nearest'});
  },'outlined wide','eye');
  letter.onchange=choose;source.onchange=invalidate;
  S.closePanel=invalidate;
  area.replaceChildren(el('h3','','Replace one panel'),
    hint('Keep this '+previous.style.width_mm+' mm layout, letters, legend and edits outside the selected panel. Only the new source is fitted.'),
    field('Panel to replace',letter),field('Replacement source',source),run,issue,result,kept,
    action('Reload plate and sources','Reloading saved revisions…',async()=>S.load(await request(path),'panels'),'quiet wide'),
    button('Back to full layout',()=>{invalidate();back()},'link wide','back'));
  choose();
}

export async function draw(){
  const panel=heading('Print room','Multi-panel figure',
    'Arrange two to six drawings or replace a panel in a saved plate.');
  const stage=preview(),form=el('div','plate-form'),report=el('div');
  panel.append(form);
  const [library,previous,saved]=await Promise.all([request('/api/projects'),request(root()+'/panels'),request('/api/preferences/panels')]);
  if(!form.isConnected)return;
  const params=previous?.style||saved,options=selectSources(library);
  const total=select([2,3,4,5,6].map(n=>[n,n+' panels']),previous?.sources.length||2);
  const columns=select([1,2,3].map(n=>[n,n===1?'1 column':n+' columns']),params.columns);
  const width=input('number',params.width_mm,{min:65,max:320,step:.1});
  const margin=input('number',params.margin_mm,{min:1,max:10,step:.1});
  const font=input('number',params.font_pt,{min:5,max:18,step:.1});
  const labels=input('number',params.label_pt??'',{min:4,max:18,step:.1,placeholder:'As drawn'});
  const legend=input('text',params.legend,{maxLength:160,placeholder:'Shared key or caption'});
  const sources=el('div','plate-sources');
  const slots=[...'ABCDEF'].map((label,i)=>{
    const src=previous?.sources[i],value=src?.key??(i===0?S.doc.key:library[i]?.key||S.doc.key);
    const choice=select(options,value),slot=field(label,choice);
    const revision=library.find(p=>p.key===value)?.revision;
    if(src&&src.revision!==revision){
      const issue=hint(revision?'This source changed. Choose its new version explicitly.':'Source unavailable. Choose a replacement.');
      choice.value='';choice.onchange=()=>issue.remove();slot.append(issue);
    }
    sources.append(slot);return slot;
  });
  function showSlots(){slots.forEach((slot,i)=>{slot.hidden=i>=+total.value})}
  total.onchange=showSlots;showSlots();
  const colors=group('Category colours'),pairs=el('div');
  function add(name='',hex='234E83'){
    const label=input('text',name,{maxLength:200,placeholder:'Exact layer name'}),ink=input('color','#'+hex);
    const pair=row(label,ink,button('Remove category',()=>{pair.remove();invalidate()},'icon','close'));
    label.setAttribute('aria-label','Category name');ink.setAttribute('aria-label','Category colour');pairs.append(pair);
  }
  for(const [name,hex] of Object.entries(params.colors))add(name,hex);
  colors.append(hint('One dominant colour per matching layer. Inspect shading and the key before sharing.'),pairs,button('Add category',()=>add(),'quiet','plus'));
  function selected(){
    const colors={};
    for(const pair of pairs.children){
      const name=pair.children[0].value.trim();
      if(!name||Object.hasOwn(colors,name)||name==='__proto__')throw new Error('Give each category a different layer name.');
      colors[name]=pair.children[1].value.slice(1);
    }
    const sources=slots.slice(0,+total.value).map(slot=>sourceRef(library,slot.querySelector('select').value));
    return {sources,expected:S.doc.revision,style:{columns:+columns.value,width_mm:+width.value,margin_mm:+margin.value,
      font_pt:+font.value,label_pt:labels.value===''?null:+labels.value,legend:legend.value,colors}};
  }
  function invalidate(){stage.clear();report.replaceChildren()}
  form.oninput=invalidate;
  if(previous){
    const one=el('div','plate-form');
    one.hidden=true;panel.append(one);
    form.append(button('Replace one panel',()=>{
      invalidate();form.hidden=true;one.hidden=false;
      replacement(one,library,previous,stage,()=>{
        one.hidden=true;one.replaceChildren();form.hidden=false;S.closePanel=invalidate;
      });
    },'solid wide','compare'),el('h3','','Recompose all panels'),
      hint('The full layout starts from the selected source figures. Edits made on this plate stay in the original project.'));
  }
  form.append(row(field('Panels',total),field('Grid',columns)),sources,
    row(field('Width (mm)',width),field('Margins (mm)',margin)),row(field('Letters (pt)',font),field('Labels (pt)',labels)),
    field('Shared legend',legend),colors,hint('Saving a new plate reuses these style settings on your next page. It keeps the source projects unchanged.'),
    action('Preview layout','Checking panel bounds…',async()=>{
      const answer=await request(root()+'/panels/draw',{...selected(),preview:true});
      if(form.hidden||!form.isConnected)return;
      stage.svg(answer.svg,'Multi-panel proof');
      const r=answer.report;
      report.replaceChildren(hint('Print height '+r.dimensions.height_mm.toFixed(1)+' mm · '+r.issues.length+' findings.'),
        ...r.issues.slice(0,5).map(issue=>hint(issue.message)),button('Back to drawing',invalidate,'quiet wide','back'));
    },'outlined wide','eye'),report,
    action('Save new plate','Saving the editable plate…',async()=>{
      const doc=await request(root()+'/panels/draw',selected());
      await S.load(doc);
      note('The new plate is ready. Return to Multi-panel figure to replace any panel.');
    },'solid wide','check'),button('Publication proof',()=>S.open('proof'),'link wide','next'));
}
