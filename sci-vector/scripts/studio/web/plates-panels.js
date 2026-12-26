import { S,button,el,field,heading,input,note,request,root,row,select } from './ui.js';
import { action,group,hint,preview,selectSources,sourceRef } from './plates-common.js';

export async function draw(){
  const panel=heading('Print room','Multi-panel figure',
    'Lay out two to six visible drawings. Each letter keeps its object IDs when a neighbour changes.');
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
  function count(){slots.forEach((slot,i)=>{slot.hidden=i>=+total.value})}
  total.onchange=count;count();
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
  form.append(row(field('Panels',total),field('Grid',columns)),sources,
    row(field('Width (mm)',width),field('Margins (mm)',margin)),row(field('Letters (pt)',font),field('Labels (pt)',labels)),
    field('Shared legend',legend),colors,hint('Saving a new plate reuses these style settings on your next page. It keeps the source projects unchanged.'),
    action('Preview layout','Checking panel bounds…',async()=>{
      const answer=await request(root()+'/panels/draw',{...selected(),preview:true});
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
