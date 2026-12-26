/* The only network action here is an explicit request for a public PDB ID. */
import { S,button,el,field,input,note,request,root,row,select,work } from './ui.js';
import { localCore,crystalControls } from './crystals.js';

const looks='ribbon cutout poster layered porcelain facets pattern embroidery atoms mesh bricks engraving darkfield'.split(' ');
function style(value='auto'){
  return select([['auto','Automatic'],...looks.map(k=>[k,k[0].toUpperCase()+k.slice(1)])],value);
}
export function structureInput(chooser,prefill=''){
  const section=el('details','settings'),look=style();
  const pdb=input('text',prefill,{maxLength:12,placeholder:'6X18 or pdb_00006X18',spellcheck:false,autocomplete:'off'});
  const fetch=button('Fetch structure',()=>{
    const id=pdb.value.trim();
    if(!/^(?:[0-9][a-z0-9]{3}|pdb_[a-z0-9]{8})$/i.test(id)){
      note('Enter a PDB ID such as 6X18 or pdb_00006X18, or open an mmCIF file.',true);
      pdb.focus();return;
    }
    work('Looking for cached coordinates…',async()=>S.load(await request('/api/structures/fetch',{pdb:id,look:look.value})));
  },'wide solid','download');
  section.append(el('summary','','Draw a molecular structure'),field('PDB ID',pdb),
    field('Drawing style',look),fetch,
    el('p','hint','Fetch sends only this ID to RCSB for coordinates and region boundaries. Saved files are reused.'),
    chooser('Open mmCIF','.cif,.mmcif',file=>work('Drawing the structure…',async()=>{
      if(await localCore(file))return true;
      const params=new URLSearchParams({kind:'mmcif',look:look.value,name:file.name.replace(/\.[^.]+$/,'').slice(0,160)});
      await S.load(await request('/api/import?'+params,file));
    })),el('p','hint','Local mmCIF files stay offline. Check the assembly and cite the original structure.'));
  return section;
}
function chainControls(form,source){
  const list=el('details','settings'),available=source.chains;
  const summary=el('summary');
  const check=available.map(({id,name})=>{
    const tick=input('checkbox','',{checked:!source.settings.chains||source.settings.chains.includes(id)});
    tick.onchange=update;
    return {tick,id,name};
  });
  function update(){summary.textContent='Chains · '+check.filter(c=>c.tick.checked).length+' of '+check.length}
  function all(value){for(const c of check)c.tick.checked=value;update()}
  list.append(summary,row(button('Select all',()=>all(true),'quiet'),button('Clear',()=>all(false),'quiet')));
  const items=el('div','proposed-parts');
  for(const {tick,id,name} of check)items.append(field(id+' · '+name,tick,'check'));
  update();list.append(items);form.append(list);
  return ()=>{
    const active=check.filter(c=>c.tick.checked).map(c=>c.id);
    if(!active.length){list.open=true;throw new Error('Select at least one chain.')}
    return active.length===available.length?null:active;
  };
}
function subjectControls(form,source){
  const config=source.settings;
  const mode=select([['auto','Find a clear angle'],['fixed','Use the starting angle']],config.angle);
  form.append(field('Starting view',mode));
  const domains=el('details','settings');
  const manual=input('text',config.ranges,{placeholder:'A:1-200,300-320; A:201-299',maxLength:4000});
  const use=input('checkbox','',{checked:config.use_domains});
  const providers=[...new Set(Object.values(source.features||{}).map(o=>o.source))];
  domains.append(el('summary','','Residue regions'),el('p','hint',providers.length?
    'RCSB · '+providers.join(' / ')+' boundaries. Verify author numbering before use.':
    'No saved boundaries. Use author residue numbers and chain IDs from the file.'));
  if(providers.length)domains.append(field('Use saved region boundaries',use,'check'));
  for(const region of source.regions||[]){
    domains.append(el('p','hint',region.name+' · '+region.chain+' '+region.spans.map(s=>s.join('–')).join(', ')));
  }
  domains.append(field('Manual ranges',manual),
    el('p','hint','Use a comma for separate spans in one region and a semicolon between regions. Manual ranges override saved boundaries.'));
  form.append(domains);
  const items=source.ligands||[];
  const ticks=[];
  let changed=false;
  if(items.length){
    const box=el('details','settings'),list=el('div','proposed-parts');
    box.append(el('summary','','Ligands and other components · '+items.length));
    for(const item of items){
      const on=input('checkbox','',{checked:item.selected});
      on.onchange=()=>{changed=true};
      ticks.push({id:item.id,on});
      const name=item.id+' · '+(item.name||item.category)+(item.selected&&!item.visible?' · Check visibility':'');
      list.append(field(name,on,'check'));
    }
    box.append(list);form.append(box);
  }
  const pocket=select([['','Full structure'],...(source.pockets||[]).map(o=>[o.selector,o.label])],config.pocket);
  if(source.pockets?.length){
    form.append(field('Ligand pocket',pocket),
      el('p','hint','A close-up shows nearby residues and distances in Å. Distances alone do not establish binding strength.'));
  }
  return ()=>({use_domains:use.checked,ranges:manual.value.trim(),angle:mode.value,pocket:pocket.value,
    ligands:changed?ticks.filter(t=>t.on.checked).map(t=>t.id):config.ligands});
}
function projection(panel,source){
  const form=el('details','settings'),options=source.settings,look=style(options.look);
  const grouping=select([['chain','By chain'],['entity','By molecule']],options.grouping);
  const turns=options.turn.map(v=>input('number',v,{min:-360,max:360,step:'any'}));
  form.append(el('summary','','Structure settings'),field('Drawing style',look),
    field('Group parts',grouping),row(...turns.map((v,i)=>field('XYZ'[i]+' (°)',v))));
  const chains=chainControls(form,source),subjects=subjectControls(form,source);
  const save=button('Redraw as new project',()=>{
    for(const t of turns)if(!Number.isFinite(t.valueAsNumber)||!t.checkValidity()){t.focus();return}
    work('Rebuilding from saved coordinates…',async()=>{
      const settings={...options,...subjects(),look:look.value,grouping:grouping.value,chains:chains(),turn:turns.map(i=>i.valueAsNumber)};
      await S.load(await request(root()+'/structure/redraw',{expected:S.doc.revision,settings}));
    });
  },'wide outlined','next');
  form.append(el('p','hint','Angles rotate the starting view. Redrawing keeps manual edits in this project.'),save);
  panel.append(form);
}
let lastCheck;
export function separation(panel,source){
  const status=el('p','hint','Checking the assembly for separable layers…');
  const controls=el('div','');
  controls.hidden=true;
  const open=button('Explode',()=>{
    controls.hidden=!controls.hidden;
    open.setAttribute('aria-expanded',String(!controls.hidden));
  },'wide outlined','stack');
  open.disabled=true;
  open.setAttribute('aria-expanded','false');
  panel.append(open,status,controls);
  const key=root();
  if(key!==lastCheck?.key)lastCheck={key,task:request(key+'/structure/layers')};
  lastCheck.task.then(info=>{
    if(!open.isConnected||key!==root())return;
    open.disabled=!info.available;
    status.textContent=info.available?'Separate '+info.layers.length+' layers of the full assembly. Spacing is schematic.':info.reason;
    if(!info.available)return;
    const names=info.layers.map((layer,i)=>{
      const name=input('text',source.exploded?.names[i]||layer.name,{maxLength:100});
      const members=layer.members||[];
      controls.append(field('Layer '+(i+1),name),el('p','hint',members.join(' · ')||layer.detail));
      return name;
    });
    const make=draft=>work(draft?'Drawing an exploded draft…':'Rendering the full exploded view…',async()=>{
      await S.load(await request(key+'/structure/explode',{expected:S.doc.revision,draft,names:names.map(n=>n.value.trim())}));
    });
    controls.append(el('p','hint','The layout uses the original assembly. Water and ligands are omitted. Each result opens in its own project.'),
      button('Preview exploded view',()=>make(true),'wide outlined','next'));
    if(source.exploded){
      controls.hidden=false;open.setAttribute('aria-expanded','true');
      controls.append(button('Render full view',()=>make(false),'wide solid','next'));
    }
  }).catch(err=>{
    if(lastCheck?.key===key)lastCheck=null;
    status.textContent='Cannot check layers. '+err.message;
  });
}
export function structureControls(panel){
  const source=S.doc.structure;
  if(source?.format==='sci-vector.crystal/1')return crystalControls(panel);
  if(!source){
    const redraw=button('Redraw as new project',()=>{},'wide outlined');
    redraw.disabled=true;
    panel.append(redraw,el('p','hint','This older drawing has no saved coordinates. Open the original mmCIF to redraw it.'));
    return;
  }
  if(S.doc.warnings.length){
    const checks=el('details','settings');
    checks.append(el('summary','','Structure notes · '+S.doc.warnings.length));
    for(const item of S.doc.warnings)checks.append(el('p','hint',item));
    panel.append(checks);
  }
  panel.append(button('Atlas & assemblies',()=>S.open('atlas'),'outlined wide','stack'));
  projection(panel,source);
  separation(panel,source);
}
