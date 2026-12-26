/* A spatial recipe drives the comparison. Projected edits stay in their own revision. */
import {$,S,button,el,field,heading,input,request,root,select,work,download,note} from './ui.js';
import {study} from './variations_editions.js';
import {orbit} from './variations_orbit.js';

export const hint=text=>el('p','hint',text);
export const check=(label,checked=false)=>field(label,input('checkbox','',{checked}),'check');
export function details(title,...items){
  const box=el('details','settings');
  box.append(el('summary','',title),...items);
  return box;
}
export function links(container,result,title,files){
  const save=(url,name)=>work('Saving '+name+'…',()=>download(url,name));
  container.replaceChildren(button('Download '+title+' ZIP',()=>save(result.zip,title+'.zip'),'solid wide','download'));
  const pieces=el('div','va-downloads');
  for(const [key,label] of files){
    if(result.files[key])pieces.append(button(label,()=>save(result.files[key],key),'quiet','download'));
  }
  container.append(pieces);
}
export function history(section,info,base){
  const recent=info.exports.filter(r=>r.kind===section);
  if(!recent.length)return [];
  return [details('Saved exports · '+recent.length,...recent.map(r=>{
    const label='v'+r.revision+' · '+new Date(r.created).toLocaleString();
    if(r.available===false)return hint(label+' · Record only. Download was not transferred.');
    const url=base+'/download/'+r.key+'/Sci-Vector.zip';
    return button(label,()=>work('Opening saved export…',()=>download(url,section+'-'+r.key+'.zip')),'quiet wide','download');
  }))];
}
function explorer(panel,info,base){
  const {visible,hidden}=info.scope;
  const lane=select([['en','English'],['zh','Chinese']],'en');
  const output=el('div');
  const list=ids=>{
    const ul=el('ul','va-ids');
    for(const id of ids)ul.append(el('li','',id+' · '+S.layers.get(id)?.label));
    return ul;
  };
  const ready=button('Prepare offline page',()=>work('Compiling offline page…',async()=>{
    const result=await request(base+'/explorer/deliver',{expected:info.revision,language:lane.value});
    if(!output.isConnected)return;
    const name='explorer.html';
    output.replaceChildren(button('Download HTML',()=>work('Saving page…',()=>download(result.files[name],name)),'solid wide','download'));
    note('Single-page copy prepared. Open it locally in a browser.');
  }),'outlined wide','stack');
  ready.disabled=!visible.length;
  lane.onchange=()=>output.replaceChildren();
  panel.append(hint('Search layers, isolate a part or practise their names. Readers can switch between English and Chinese offline.'),
    field('Opening language',lane),el('h3','','Sharing preview · v'+info.revision),
    details('Shared layers · '+visible.length,list(visible)),
    ...(hidden.length?[details('Excluded hidden layers · '+hidden.length,list(hidden))]:[]),
    hint('Only visible projected paths, their text, IDs and names are included. Source files, history, original reference images and hidden layers stay private.'),
    hint('Readers can save a layer as SVG. Isolating a layer can reveal covered edges. Review labels and credits before sharing.'),
    ready,output,...history('explorer',info,base));
}

export async function variations(section){
  if(S.panel!==section)return;
  const panel=heading('Tools',({editions:'Editions',orbit:'Orbit',explorer:'Layer Explorer'})[section]);
  const base=root(),stamp=S.stamp;
  const pending=S.variationRecipe,wanted=S.variationExample;
  delete S.variationRecipe;delete S.variationExample;
  const [info,examples,current]=await Promise.all([
    request(base+'/variations'),
    section!=='explorer'?request('/api/spatial/examples'):null,
    S.doc.scene&&section!=='explorer'?request(base+'/scene?spatial=true'):null,
  ]);
  if(stamp!==S.stamp)return;
  if(info.revision!==S.doc.revision)throw Error('Reopen the latest project revision.');
  if(section==='explorer')return explorer(panel,info,base);
  const choices={...(pending?{draft:pending}:{}),...(current?{current}:{}),
    ...(info.original?{original:info.original}:{}),...examples};
  const descriptions={draft:'Camera draft',current:'Project recipe',original:'Before Editions',local:'Local recipe'};
  const source=select(Object.entries(choices).map(([k,r])=>[k,descriptions[k]||r.title]),
    wanted&&examples[wanted]?wanted:pending?'draft':current?'current':section==='orbit'?'planet':'chloroplast');
  const upload=input('file','',{hidden:true,accept:'.json,application/json'});
  const load=button('Open recipe',()=>upload.click(),'quiet','file');
  const tools=el('div','va-source');
  tools.append(field('Spatial scene',source),load,upload);
  const region=el('section','va-tools');
  const intro=section==='orbit'?'Animate a camera, light or section in a spatial recipe.':'Compare materials under one light, camera and section.';
  panel.append(hint(intro+' Changes to the flat projection remain in this project.'),tools,region,...history(section,info,base));
  let dispose=()=>{},generation=0;
  function start(replay){
    dispose();
    const turn=++generation;
    const active=()=>S.stamp===stamp&&generation===turn;
    const proof=$('proof');
    const hide=()=>{
      proof.hidden=true;proof.replaceChildren();proof.classList.remove('va-proof');
      S.preview=false;
    };
    const show=(...items)=>{
      proof.classList.add('va-proof');proof.replaceChildren(...items);proof.hidden=false;
      S.preview=true;
      if(matchMedia('(max-width:860px)').matches)$('viewport').scrollIntoView({block:'start'});
    };
    const body={expected:info.revision,recipe:choices[source.value]};
    const post=(action,value)=>request(base+'/'+section+'/'+action,{...body,...value});
    region.replaceChildren();
    const close=(section==='orbit'?orbit:study)({
      panel:region,recipe:body.recipe,info,post,show,hide,active,replay,
      keep:source.value==='current'?S.doc.lineage?.edition?.keep||[]:[],
    });
    dispose=()=>{close?.();hide()};
  }
  upload.onchange=()=>{
    const file=upload.files[0];upload.value='';
    if(!file)return;
    work('Reading spatial recipe…',async()=>{
      if(file.size>1600000)throw Error('Choose scene.json or playback.json under 1.6 MB.');
      const data=JSON.parse(await file.text());
      const recipe=section==='orbit'&&data.plan?data.recipe:data;
      if(recipe?.format!=='sci-vector.spatial/1'||!Array.isArray(recipe.items))
        throw Error('Choose a spatial scene.json. Flat artwork and executable themes cannot be opened here.');
      await request('/api/spatial/preview',new Blob([JSON.stringify(recipe)],{type:'application/octet-stream'}));
      if(stamp!==S.stamp)return;
      if(!choices.local)source.add(new Option(descriptions.local,'local'));
      choices.local=recipe;source.value='local';start(data.plan?data:undefined);
    });
  };
  source.onchange=()=>start();
  S.closePanel=()=>dispose();
  start();
}
