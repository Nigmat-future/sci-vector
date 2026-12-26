/* All imports, revisions and exports use the same local, token-checked API. */
import { S,button,count,download,el,field,input,note,request,root,row,select,work } from './ui.js';
import { selectObjects } from './stage.js';
import { previewLayout } from './readers140-view.js';

export const hint=text=>el('p','hint',text);
export function details(label,...children){
  const d=el('details','settings');
  d.append(el('summary','',label),...children);
  return d;
}

export function importStudy(panel){
  const image=input('file','',{accept:'.png,.jpg,.jpeg'});
  const result=el('div','r14-region');
  const fileField=field('Inspect a local schematic',image);
  image.onchange=()=>work('Checking regional complexity…',async()=>{
    result.replaceChildren();
    const file=image.files[0];
    if(!file)return;
    if(file.size>33554432)throw new Error('Choose a single PNG or JPEG up to 32 MiB.');
    const data=await request('/api/readers/inspect',file);
    if(!fileField.isConnected||image.files[0]!==file)return;
    result.append(hint(data.message));
    const reference=new Image();
    reference.src=URL.createObjectURL(file);
    try{await reference.decode()}finally{URL.revokeObjectURL(reference.src)}
    if(!fileField.isConnected||image.files[0]!==file)return;
    if(data.reference_only){
      reference.alt='Source for visual reference only';
      reference.className='r14-source';
      result.append(reference,hint('Local preview only. No layers, numerical estimates or saved copy.'));
      return;
    }
    const map=el('div','r14-grid');
    const crop=el('canvas','r14-source'),caption=hint('');
    function focus(region){
      const [x,y,r,b]=region.bounds;
      const scale=Math.min(1,720/(r-x),480/(b-y));
      crop.width=Math.max(1,Math.round((r-x)*scale));
      crop.height=Math.max(1,Math.round((b-y)*scale));
      crop.getContext('2d').drawImage(reference,x,y,r-x,b-y,0,0,crop.width,crop.height);
      caption.textContent=region.id+' · '+region.edge_fragments+' edge fragments · '+region.bounds.join(', ')+' px';
      for(const tile of map.children)tile.setAttribute('aria-pressed',tile.dataset.region===region.id);
    }
    for(const region of data.regions){
      const tile=button(region.id+' · '+(region.high?'busy':'light'),()=>focus(region),region.high?'r14-busy':'');
      tile.dataset.region=region.id;
      tile.title='Source pixels '+region.bounds.join(', ')+' · '+region.edge_fragments+' edge fragments';
      map.append(tile);
    }
    focus(data.regions.find(r=>r.high)||data.regions[0]);
    const key=el('p','hint');
    key.textContent='Rows A–C run top to bottom. Columns 1–3 run left to right. Density is a guide.';
    const ocr=input('checkbox','',{checked:true});
    const open=button('Create coarse draft',()=>work('Reading the schematic…',async()=>{
      const type=file.name.toLowerCase().endsWith('.png')?'png':'jpg';
      const doc=await request('/api/import?kind='+type+'&detail=false&ocr='+ocr.checked,file);
      await S.load(doc,'reconstruct');
    }),'solid wide');
    result.append(map,crop,caption,key,field('Read text locally',ocr,'check'),open);
  });
  const section=details('Inspect before tracing',fileField,result);
  section.open=!S.doc.image;
  panel.append(section);
}

export function repairRoute(item,base){
  const section=details('Edit endpoints and terminal');
  const {tail,tip,kind}=item.adjusted||item.route;
  const mode=select([['arrow','Arrow'],['inhibition','Inhibition bar'],['line','Neutral line']],
    item.adjusted?.kind||item.terminal|| (kind==='arrow'?'arrow':'inhibition'));
  const boxes=[...tail,...tip].map(v=>input('number',v,{min:0,step:0.1}));
  const fields=['Tail x','Tail y','Tip x','Tip y'].map((name,i)=>field(name,boxes[i]));
  const reverse=button('Swap endpoints',()=>{
    const values=boxes.map(box=>box.value);
    boxes.forEach((box,i)=>box.value=values[(i+2)%4]);
  },'quiet');
  section.append(hint('Source pixels, measured from the upper left. Replaces only this stroke with a straight route. Large changes detach links.'),
    row(fields[0],fields[1]),row(fields[2],fields[3]),field('Terminal',mode),reverse,
    button('Replace connector',()=>{
      if(boxes.some(box=>!box.value||!box.checkValidity()))return note('Use four valid coordinates.',true);
      const [x,y,u,v]=boxes.map(box=>Number(box.value));
      S.change('/readers/route',{...base,id:item.id,kind:mode.value,tail:[x,y],tip:[u,v]});
    },'outlined wide'));
  return section;
}

export function imageDetail(box,item,base){
  box.append(hint([item.complexity,item.shapes!==undefined?count(item.shapes,'mark')+' · '+count(item.commands,'command'):'',
    'Source '+item.bounds.join(', ')].filter(Boolean).join(' · ')));
  for(const reason of item.evidence)box.append(hint(reason));
  if(item.guidance)box.append(hint(item.guidance));
  if(item.complexity==='simplified'){
    box.append(button('Retrace this layer',()=>S.change('/correct',{change:{op:'retrace',ids:[item.id]}}),'outlined wide'));
  }
  if(item.route){
    box.append(hint('Detected '+item.route.kind+' · '+item.route.tail.join(', ')+' → '+item.route.tip.join(', ')));
    if(item.adjusted)box.append(hint('Corrected '+item.adjusted.kind+' · '+item.adjusted.tail.join(', ')+' → '+item.adjusted.tip.join(', ')));
    box.append(repairRoute(item,base));
  }
  for(const word of item.words){
    const text=input('text',word.text,{maxLength:180});
    box.append(field('Transcription · '+word.id,text),
      button('Save transcription',()=>S.change('/correct',{change:{op:'text',ids:[word.id],text:text.value}}),'quiet'));
  }
  if(item.basis==='rejected'){
    const text=input('text','',{maxLength:180});
    box.append(field('Transcribe missed text',text),
      button('Add text at this location',()=>S.change('/correct',{change:{op:'text',box:item.bounds,text:text.value}}),'quiet'));
  }else if(S.layers.has(item.id)){
    box.append(button('Split, rename or attach',()=>{
      S.closePanel?.();selectObjects([item.id]);S.open('review');
    },'quiet','pen'));
  }
}

export function paperDetail(box,item){
  box.append(el('p','r14-claim',item.left+' · '+item.verb+' · '+item.right),
    el('blockquote','passage',item.quote||'No verbatim quote attached.'));
  for(const p of item.passages)box.append(details(p.id+' · '+p.location,el('blockquote','passage',p.text)));
  box.append(hint([item.strength,item.negated?'negated':'',item.kind].filter(Boolean).join(' · ')),
    hint('Condition · '+(item.conditions.join(' / ')||'Check manually')),
    hint('Sample · '+(item.sample.join(' / ')||'Not identified')),
    hint('Units · '+(item.units.map(x=>x.value+' '+x.unit).join(' / ')||'None detected')));
  if(item.stable!==item.id)box.append(hint('Original relation · '+item.stable));
}

export function layoutTools(panel,data,base,stamp){
  const menu=select([['flow','Flow'],['focus','Focus'],['panels','Panels'],['landscape','Landscape']],data.layout);
  const apply=button('Use layout',()=>S.change('/readers/layout',{...base,layout:menu.value}),'solid');
  const close=button('Close preview',()=>{S.closePanel?.();apply.disabled=true;close.hidden=true},'quiet');
  menu.onchange=()=>{close.click();apply.disabled=true};
  apply.disabled=true;close.hidden=true;
  const preview=button('Preview',()=>work('Drawing this layout…',async()=>{
    const layout=menu.value;
    const response=await request(root()+'/readers/layout',{...base,layout,preview:true});
    if(menu.value!==layout||stamp!==S.stamp)return;
    await previewLayout(response.svg,stamp);
    apply.disabled=false;close.hidden=false;
  }),'outlined');
  panel.append(details('Reflow with decisions',field('Layout',menu),row(preview,apply),close,
    hint('Creates a new revision using the cited plan. Restore the pre-edit version first if you edited the canvas.')));
}

export function handoff(data,base){
  const other=select([['','Current figure only']]);
  const include=input('checkbox');
  const result=el('div','r14-export');
  const url=()=>root()+'/readers/packet?expected='+base.expected+(other.value?'&other='+other.value:'')+'&include_quotes='+include.checked;
  const section=details('Review handoff',hint('Only explicitly confirmed items enter draft captions or the glossary. Unresolved items and changes stay in the report.'),
    field('Check names against another linked project',other),
    field('Include source quotes, notes and revision titles',include,'check'),
    button('Check terminology',()=>work('Comparing labels…',async()=>{
      const packet=await request(url());
      result.replaceChildren(hint(packet.terms.length+' terms · '+packet.pending.length+' pending · '+packet.conflicts.length+' conflicts'));
      for(const conflict of packet.conflicts)result.append(el('p','finding',conflict.label+' / '+conflict.other.join(', ')));
    }),'outlined wide'),
    result,
    button('Download review JSON',()=>work('Exporting decisions…',()=>download(url(),'review-v'+data.revision+'.json')),'outlined wide','download'));
  section.ontoggle=()=>{
    if(!section.open||other.options.length>1)return;
    work('Listing local figures…',async()=>{
      for(const doc of await request('/api/projects'))if(doc.key!==S.doc.key)other.add(new Option(doc.title,doc.key));
    });
  };
  return section;
}
