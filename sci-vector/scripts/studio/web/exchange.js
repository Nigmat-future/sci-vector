import {S,el,heading,button,work,request,root,input,select,field,note,row} from './ui.js';
import {saveJSON,attachment,tick} from './study.js';
import {loadContent} from './workshop.js';
import {selectObjects} from './stage.js';

const message=(s,alert=false)=>el('p','hint'+(alert?' study-alert':''),s);
export function transfer(){
  const panel=heading('Projects','Project transfer','Every import opens a new project. Other copies keep their own undo history.');
  // The panel loads lazily. Render notices with the restored document so
  // opening the tool again cannot erase an archive warning.
  if(S.doc.transferNotices){
    const notice=el('div','note-item');
    notice.append(el('strong','','Restored · v'+S.doc.revision));
    for(const warning of S.doc.transferNotices)notice.append(message(warning,true));
    panel.querySelector('h2').after(notice);
  }
  const choose=mode=>{
    S.open('export');
    const select=document.getElementById('delivery-mode');
    select.value=mode;select.onchange();
  };
  panel.append(el('h3','','Private archive'),
    message('Keep all revisions, hidden layers, source slides, recipes, notes and references. The archive can include unpublished material.'),
    button('Export private project',()=>choose('project'),'outlined wide','download'),
    el('h3','','Restore a project'),
    message('Use only a trusted Studio project ZIP. Up to 72 MB. For larger private archives follow REOPEN.txt.'),
    attachment('Choose private ZIP','.zip',async file=>{
      const result=await request('/api/restore',file);
      await S.load({...result.project,transferNotices:result.warnings},'transfer');
      note('Restored a separate copy. Check the transfer notes.');
    }),
    el('h3','','Share a proof'),
    message('Only visible pixels and approved credits are included. Check for sensitive text on the figure. A flattened proof cannot restore a project.'),
    button('Review visible copy',()=>choose('share'),'outlined wide'),
    button('Compare comments',()=>S.open('discussion'),'quiet wide','compare'));
}
function changeList(panel,changes){
  if(!changes.length)panel.append(message('No object changes in this comparison.'));
  for(const change of changes){
    const label=change.target+' · '+change.fields.join(', ');
    if(!S.layers.has(change.target)){panel.append(message(label));continue}
    panel.append(button(label,()=>selectObjects([change.target]),'quiet wide'));
  }
}
function notesList(panel,notes){
  for(const item of notes){
    const line=el('div','note-item');
    line.append(el('strong','',item.author+' · v'+item.revision+' · '+item.target),
      el('p','note-body',item.text));
    if(S.layers.has(item.target))line.append(button('Locate object',()=>selectObjects([item.target]),'quiet'));
    panel.append(line);
  }
}
export async function discussion(){
  const stamp=S.stamp,expected=S.doc.revision,url=root();
  const panel=heading('Review','Revision notes','Comments attach to a specific object and version. Choose a shared base to check two copies.');
  const current=S.doc.versions.find(v=>v.id===expected);
  const base=select(S.doc.versions.map(v=>[v.id,'Version '+v.id]),current.parent||expected);
  const target=select(S.doc.objects.map(o=>[o.id,o.label+' · '+o.id]),S.selected[0]||S.doc.objects[0]?.id);
  const author=input('text','',{maxLength:24,placeholder:'R1'});
  const text=el('textarea');text.maxLength=800;text.rows=3;
  const diff=el('div'),reply=el('div');
  let sequence=0;
  async function refresh(){
    const count=++sequence;
    const packet=await request(url+'/changes?base='+base.value+'&expected='+expected);
    if(stamp!==S.stamp||count!==sequence)return;
    diff.replaceChildren(el('h3','','Object changes · '+packet.changes.length));
    changeList(diff,packet.changes);
    diff.append(el('h3','','Comments on v'+expected));
    notesList(diff,packet.notes);
    const [label,consent]=tick('I reviewed all comments and object IDs for sharing.');
    const send=button('Save review JSON',()=>saveJSON(packet,'review-v'+expected+'.json'),'outlined wide','download');
    send.disabled=true;consent.onchange=()=>{send.disabled=!consent.checked};
    diff.append(message('Includes the notes above, object IDs, change types and fingerprints. Review any quoted text yourself.'),label,send);
  }
  base.onchange=()=>work('Comparing revisions…',refresh);
  const save=button('Add local note',()=>work('Saving note…',async()=>{
    await request(url+'/notes',{expected,target:target.value,author:author.value,text:text.value});
    text.value='';await refresh();
  }),'solid wide');
  panel.append(field('Base revision',base),field('Target object',target),field('Reviewer code',author),
    field('Comment',text),save,diff,el('h3','','Compare another copy'),
    attachment('Open review JSON','.json',async file=>{
      if(file.size>8000000)throw Error('Choose a review under 8 MB.');
      const packet=JSON.parse(await file.text());
      const result=await request(url+'/compare-notes',{expected,packet});
      base.value=packet.base;await refresh();
      reply.replaceChildren(message('Incoming comparison from v'+packet.base+'. Your drawing stays unchanged.'));
      if(result.conflicts.length)reply.append(message('Conflicting changes · '+result.conflicts.join(', '),true));
      else reply.append(message('No conflicting object edits.'));
      changeList(reply,result.changes);notesList(reply,result.notes);
      reply.scrollIntoView({block:'nearest'});
    }),reply);
  await refresh();
}
const samples={
  material:{finish:'halo',palette:'dusk'},profile:{width_mm:89,dpi:300,min_font_pt:7,min_line_pt:.25},
  topic:{subject:'retina',language:'blank'},assembly:{kind:'bearing',accent:'27587A'}
};
export function extensions(){
  const panel=heading('Library','Content packs','Local JSON presets only. Custom Python files run separately from the command line and require code review.');
  if(S.packError)panel.append(message('Could not read the local preset catalogue. '+S.packError,true));
  const sample=select(Object.keys(samples).map(k=>[k,k[0].toUpperCase()+k.slice(1)]));
  const pending=el('div');
  const refresh=async()=>{await loadContent();if(S.panel==='extensions')extensions()};
  panel.append(field('Example type',sample),button('Download example',()=>{
    const kind=sample.value;
    saveJSON({format:'sci-vector.content/1',compatibility:'1.4',revision:1,id:'example-'+kind,
      name:'Example '+kind,source:'Sci Vector Studio',kind,data:samples[kind]},kind+'.json');
  },'outlined wide','download'),attachment('Open a preset','.json',async file=>{
    if(file.size>32768)throw Error('Use a JSON preset under 32 KiB.');
    const data=JSON.parse(await file.text());
    pending.replaceChildren(el('p','note-body',JSON.stringify(data,null,2)),
      button('Validate & install',()=>work('Checking preset…',async()=>{
        await request('/api/content/install',data);
        await refresh();note('Preset installed in this library.');
      }),'solid wide'));
  }),pending,el('h3','','Installed · '+S.bundles.length));
  for(const p of S.bundles){
    const invoke=action=>work('Updating content…',async()=>{
      await request('/api/content/'+p.id+'/'+action,{expected:p.revision});await refresh();
    });
    const actions=row(button(p.enabled?'Disable':'Enable',()=>invoke(p.enabled?'disable':'enable'),'quiet'));
    if(p.rollback)actions.append(button('Roll back',()=>invoke('rollback'),'quiet','undo'));
    if(p.enabled)actions.append(button('Use',()=>{S.chosenPack=p;S.open(({profile:'proof',assembly:'atlas',material:'editions',topic:'teaching'})[p.kind])},'quiet','next'));
    panel.append(el('strong','',p.name+' · r'+p.revision),message(p.kind+' · '+p.source),actions);
  }
}
