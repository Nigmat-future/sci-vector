import {sectionSeries} from './section-series.js';
import {S,el,heading,button,work,request,root,select,input,field,note} from './ui.js';

export function saveJSON(data,name){
  const a=el('a');a.download=name;
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
export function tick(text,checked=false){
  const check=input('checkbox','',{checked});
  const label=el('label','study-row');
  label.append(check,el('span','',text));
  return [label,check];
}
export function attachment(title,accept,onfile){
  const file=input('file','',{accept,className:'attachment'});
  file.onchange=()=>{const f=file.files[0];if(f)work('Opening file…',()=>onfile(f));file.value=''};
  return field(title,file);
}
export async function study(){
  const stamp=S.stamp;
  const panel=heading('Illustration','Cutaway studies');
  const source=root(),expected=S.doc.revision;
  const old=await request(source+'/study');
  if(stamp!==S.stamp)return;
  const pick=select([['vesicle','Vesicle'],['cell','Animal cell']],old?.recipe.subject);
  pick.setAttribute('aria-label','Subject');
  const form=el('div'),preview=el('div');
  const custom=el('div');
  sectionSeries(panel,custom,source,expected);
  custom.append(el('p','hint','Redraw the solids in a separate project. Shape and colour are schematic.'),field('Subject',pick),attachment('Open study JSON','.json',async file=>{
    if(file.size>32768)throw Error('Use a study under 32 KiB.');
    const data=JSON.parse(await file.text());
    const checked=await request('/api/study/validate',data);
    pick.value=checked.subject;await populate(checked);
  }),form,preview);
  let seq=0;
  async function populate(recipe){
    const ticket=++seq;
    const data=await request('/api/studies/'+pick.value);
    if(S.stamp!==stamp||seq!==ticket)return;
    const r=recipe||data.recipe;
    const az=input('number',r.azimuth,{min:-180,max:180}),elev=input('number',r.elevation,{min:5,max:80});
    const depth=input('number',r.section,{step:.05,min:-.55,max:.55});
    const light=select([['left','Left'],['right','Right']],r.light);
    const grid=el('div','form-duo');
    grid.append(field('Azimuth (°)',az),field('Elevation (°)',elev),field('Cut offset',depth),field('Light from',light));
    const [tint,useTint]=tick('Membrane',!!r.accent);
    const colour=input('color','#'+(r.accent||'76a19b'));
    colour.oninput=()=>{useTint.checked=true};tint.append(colour);
    const [mode,draft]=tick('Draft resolution',old?.draft??true);
    const [carry,transfer]=tick('Reapply compatible edits',true);
    carry.hidden=old?.recipe.subject!==pick.value;
    const list=el('details'),parts=el('div','study-list'),checks=[];
    for(const p of data.parts){
      const [label,control]=tick(p.label,!r.exclude.includes(p.id));
      checks.push([p.id,control]);parts.append(label);
    }
    list.append(el('summary','','Visible solids · '+data.parts.length),parts);
    const build=()=>({format:r.format,subject:pick.value,azimuth:az.valueAsNumber,elevation:elev.valueAsNumber,
      section:depth.valueAsNumber,light:light.value,accent:useTint.checked?colour.value.slice(1):null,
      exclude:checks.filter(([,check])=>!check.checked).map(([id])=>id)});
    const draw=button('Preview redraw',()=>work('Recomputing light…',async()=>{
      const recipe=build();preview.replaceChildren();
      const result=await request(source+'/study/draw',{recipe,expected,draft:draft.checked,transfer:transfer.checked&&!carry.hidden});
      if(stamp!==S.stamp||ticket!==seq)return;
      const img=el('img','study-preview');img.alt='Recalculated section';img.src='data:image/png;base64,'+result.png;
      preview.append(img,el('strong','',draft.checked?'Draft copy':'Full resolution'));
      for(const [id,ops] of Object.entries(result.applied))preview.append(el('p','hint',id+' · '+ops.join(', ')));
      const [label,confirm]=tick('Leave unresolved edits in the original');
      if(result.conflicts.length){
        preview.append(el('h3','study-alert','Unresolved edits'));
        for(const warning of result.conflicts)preview.append(el('p','hint',warning));
        preview.append(label);
      }
      const accept=button('Create editable copy',()=>work('Opening copy…',async()=>{
        const doc=await request(source+'/study/accept',{expected,token:result.token,confirm_conflicts:confirm.checked});
        await S.load(doc);note('Saved a new study. The original is unchanged.');
      }),'solid wide');
      accept.disabled=!!result.conflicts.length;
      confirm.onchange=()=>{accept.disabled=!confirm.checked};
      preview.append(accept);preview.scrollIntoView({block:'nearest'});
    }),'solid wide','adjust');
    form.replaceChildren(grid,el('p','hint','Offset −0.55 to +0.55 in model units.'),tint,mode,carry,list,draw,
      button('Save recipe',()=>work('Checking recipe…',async()=>saveJSON(await request('/api/study/validate',build()),'study.json')),'quiet wide','download'));
    form.oninput=()=>preview.replaceChildren();
    preview.replaceChildren();
  }
  pick.onchange=()=>work('Loading parts…',()=>populate(old?.recipe.subject===pick.value?old.recipe:null));
  await populate(old?.recipe);
}
export async function teaching(){
  const panel=heading('Teaching','Teaching plates','Schematic drafts for content review. Counts, spacing and colours are illustrative.');
  const language=select([['en','English'],['zh','Chinese'],['blank','Blank worksheet']]);
  const choices=[['muscle','Muscle fibre'],['nephron','Nephron'],['retina','Retina']];
  const packs=S.content('topic');
  const subject=select([...choices,...packs.map((p,i)=>['pack'+i,p.name])]);
  subject.setAttribute('aria-label','Study');
  language.setAttribute('aria-label','Labels');
  const preview=el('img','study-preview');preview.alt='Teaching plate';
  const data=()=>subject.value.startsWith('pack')?packs[Number(subject.value.slice(4))].data:{subject:subject.value,language:language.value};
  const update=()=>{const item=data();preview.src='/api/teaching/'+item.subject+'/'+item.language+'.png'};
  language.onchange=update;
  subject.onchange=()=>{language.disabled=subject.value.startsWith('pack');language.value=data().language;update()};
  const open=button('Open as a new project',()=>work('Opening illustration…',async()=>S.load(await request('/api/teaching',data()))),'solid wide');
  panel.append(field('Study',subject),field('Labels',language),preview,open);
  const chosen=packs.findIndex(p=>p.id===S.chosenPack?.id);
  if(chosen>=0){subject.value='pack'+chosen;subject.onchange();S.chosenPack=null}
  else update();
}
