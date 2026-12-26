import { S,button,el,field,heading,input,note,request,root,row,select,work } from './ui.js';
import { action,checked,files,group,hint,preview,values } from './plates-common.js';
import { separation } from './molecule.js';

const looks='ribbon cutout layered poster darkfield porcelain facets pattern embroidery atoms mesh bricks engraving'.split(' ');
export async function draw(){
  const panel=heading('Structure desk','Atlas & assemblies','Use local coordinates or choose a schematic assembly. Each new drawing gets a separate project.');
  const stage=preview(),body=el('div','plate-form');
  const source=S.doc.structure?.format==='sci-vector.crystal/1'?null:S.doc.structure,stamp=S.stamp;
  const [models,prior]=await Promise.all([request('/api/plates/axial'),request(root()+'/axial')]);
  if(stamp!==S.stamp||S.panel!=='atlas')return;
  const packs=S.content?.('assembly')||[];
  const selectedPack=packs.findIndex(p=>p.id===S.chosenPack?.id);
  if(S.chosenPack?.kind==='assembly')S.chosenPack=null;
  const kind=select([['atlas','Structure atlas'],['molecular','Explode molecular assembly'],
    ['bearing','Thrust ball bearing'],['optics','Imaging optics'],...packs.map((p,i)=>['pack'+i,p.name])],
    selectedPack>=0?'pack'+selectedPack:prior?.kind||'atlas');
  panel.append(field('Drawing',kind),body);
  async function change(){
    stage.clear();body.replaceChildren();
    const key=kind.value,part=el('section');
    body.append(part);
    if(key==='atlas'||key==='molecular'){
      if(!source){openSource(part);return}
      if(key==='molecular'){
        part.append(hint('Use the complete saved assembly. Layer names and separability are checked against the local coordinates.'));
        separation(part,source);return;
      }
      await atlas(part,stage,source);
      return;
    }
    const preset=key.startsWith('pack')?packs[+key.slice(4)].data:(prior?.kind===key?prior:{kind:key});
    engineering(part,stage,preset,models[preset.kind]);
  }
  kind.onchange=()=>change().catch(err=>note(err.message,true));await change();
}
function openSource(area){
  const file=input('file','',{accept:'.cif,.mmcif'});
  const pdb=input('text','',{maxLength:12,placeholder:'Cached PDB ID'});
  area.append(hint('Open a local mmCIF or reuse an entry already on this computer. Neither option contacts a server.'),
    field('Local coordinates',file),field('Local cache',pdb),
    action('Open cached structure','Reading the local cache…',async()=>{
      await S.load(await request('/api/plates/cache/draw',{pdb:pdb.value.trim()}),'atlas');
    },'outlined wide','open'));
  file.onchange=()=>{
    if(!file.files[0])return;
    work('Reading local coordinates…',async()=>{
      const name=file.files[0].name.replace(/\.[^.]+$/,'').slice(0,160);
      await S.load(await request('/api/import?'+new URLSearchParams({kind:'mmcif',name}),file.files[0]),'atlas');
    });
  };
}
async function atlas(area,stage,source){
  const key=root(),rev=S.doc.revision;
  const inventory=assembly=>request(key+'/atlas?'+new URLSearchParams({expected:rev,...(assembly?{assembly}:{})}));
  const data=await inventory();
  if(!area.isConnected)return;
  const saved=source.atlas?.settings,record=source.atlas?.record;
  const assembly=select(data.assemblies.length?data.assemblies.map(id=>[id,'Assembly '+id]):[['','File coordinates']],data.assembly||'');
  const chain=select([]),range=input('text','',{maxLength:30,placeholder:'e.g. 5-30'});
  function chains(info,selector=''){
    const options=[new Option('All polymer chains','')];
    for(const item of info.chains){
      const name=item.chain+'@'+item.copy;
      options.push(new Option(item.chain+' · copy '+item.copy+' · '+item.span.join('–'),name));
    }
    chain.replaceChildren(...options);
    if(selector){
      const [notation,copy]=selector.split('@'),parts=notation.split(':');
      chain.value=parts[1]+'@'+(copy||'1');range.value=parts[2]||'';
    }
    range.disabled=!chain.value;
  }
  chains(data,saved?.selector);
  chain.onchange=()=>{range.disabled=!chain.value;if(!chain.value)range.value=''};
  const axis=select([...('xyz')].map(v=>[v,v.toUpperCase()]),saved?.axis||'y');
  const angles=input('text',(saved?.angles||[0,90]).join(', '),{maxLength:90});
  const style=group('Drawing styles',true),grid=el('div','plate-checks'),summary=hint('');
  const enabled=looks.map(look=>{
    const [line,tick]=checked(look[0].toUpperCase()+look.slice(1),(saved?.looks||['ribbon','cutout']).includes(look));
    grid.append(line);return [look,tick];
  });
  style.append(grid,summary);
  const [linkedLabel,linked]=checked('Add overview, detail and exploded view',Boolean(saved?.linked));
  const status=el('div','plate-stale'),result=el('div');
  const details=group('Coordinate record');
  details.append(hint(data.entry+' · '+data.nonpolymer_sites+' nonpolymer sites omitted.'),
    hint(data.doi?'DOI · '+data.doi:'No DOI in the local file.'),hint('SHA-256 · '+data.sha256));
  if(record){
    for(const warning of record.warnings)details.append(hint(warning));
    details.append(hint('Replay · '+record.replay_args.join(' ')));
  }
  const inputs=el('div');
  inputs.append(field('Biological assembly',assembly),field('Author chain & copy',chain),field('Author range · optional',range),
    row(field('Axis',axis),field('Angles (°)',angles)),style,linkedLabel);
  const selected=()=>enabled.filter(([,item])=>item.checked).map(([look])=>look);
  let latest=record;
  function invalidate(){
    stage.clear();result.replaceChildren();
    if(latest)status.textContent='Refresh the atlas'+(latest.linked?' and all three linked views':'')+' after changing the selection. Saved drawings remain unchanged.';
    const count=angles.value.trim().split(/[\s,，]+/u).filter(Boolean).length;
    summary.textContent=selected().length+' styles × '+count+' angles · '+(selected().length*count)+' of 12 panels';
  }
  invalidate();status.textContent='';inputs.oninput=invalidate;
  assembly.onchange=()=>work('Checking assembly copies…',async()=>{
    chain.replaceChildren();range.value='';chains(await inventory(assembly.value));
  });
  area.append(details,inputs,hint('Choose 2–4 styles and 1–4 angles. Each row shares a rotation and all cells share scale. Only observed sites are drawn.'),status,
    action('Draw editable atlas','Building registered projections…',async()=>{
      const [id,copy]=chain.value.split('@'),span=range.value.trim();
      const selector=!id?'':(span?'range:'+id+':'+span:'chain:'+id)+'@'+copy;
      if(linked.checked&&!selector)throw new Error('Choose one chain or range for linked views.');
      const body={expected:rev,assembly:assembly.value||null,angles:values(angles.value),axis:axis.value,looks:selected(),linked:linked.checked,selector};
      const response=await request(key+'/atlas/draw',body);
      if(!area.isConnected)return;
      latest=response.project.structure.atlas.record;
      status.textContent='';
      result.replaceChildren(el('h3','',latest.panels.length+' registered views'));
      for(const item of latest.warnings)result.append(hint(item));
      result.append(action('Show atlas','Opening the atlas…',()=>stage.file(response.files['preview.png'],'Atlas')));
      if(latest.linked){
        const measure=latest.linked.distance;
        result.append(action('Show linked views','Opening the companion…',()=>stage.file(response.files['linked.svg'],'Linked views')),
          hint(measure?measure.atom+' '+measure.author_numbers.join(' to ')+' · '+measure.angstrom.toFixed(2)+' Å from assembly coordinates.':'No unambiguous backbone endpoints.'),
          action('Edit linked plate','Opening editable views…',async()=>{
            const data=await request(response.files['linked.json'],undefined,'blob');
            await S.load(await request('/api/import?kind=json',data));
          },'quiet wide','next'));
      }
      result.append(button('Open atlas project',()=>S.load(response.project),'outlined wide','next'));
      files(result,response,'structure-atlas',[['compare.html','Offline comparison'],['source.json','Source & replay'],['figure.pptx','Editable atlas'],['linked.pptx','Linked view deck']]);
      await stage.file(response.files['preview.png'],'Atlas');
      result.scrollIntoView({block:'nearest'});
    },'solid wide','stack'),result);
}
function engineering(area,stage,preset,model){
  const result=el('div'),form=el('div'),accent=input('color','#'+(preset.accent||model.accent));
  const names=model.layers.map((part,i)=>{
    const inputName=input('text',preset.names?.[i]||part.name,{maxLength:40});
    form.append(field('Part '+(i+1),inputName));return inputName;
  });
  const body=()=>({kind:preset.kind,names:names.map(i=>i.value.trim()),accent:accent.value.slice(1)});
  let preview=null;
  form.oninput=()=>{stage.clear();preview=null;result.replaceChildren()};
  form.append(field('Leader colour',accent));
  const view=(key,label)=>action(label,'Drawing the assembly…',async()=>{
    preview??=await request('/api/plates/axial/preview',body());
    if(form.isConnected)stage.svg(preview[key],label);
  },'outlined','eye');
  area.append(hint('Edit the names in assembly order. All dimensions and spacing are schematic.'),form,
    row(view('closed','Closed preview'),view('opened','Open preview')),
    button('Back to drawing',stage.clear,'quiet wide','back'),
    action('Create assembly','Creating the assembly and slides…',async()=>{
      const data=await request('/api/plates/axial/draw',body());
      if(!form.isConnected)return;
      result.replaceChildren(el('h3','',data.project.title),button('Open assembly project',()=>S.load(data.project),'outlined wide','next'));
      files(result,data,preset.kind,[['open-close.html','Offline slider'],['open-close.pptx','Open and closed slides'],['recipe.json','Replay recipe']]);
      await stage.file(data.files['figure.svg'],data.project.title);
      result.scrollIntoView({block:'nearest'});
    },'solid wide','stack'),result);
}
