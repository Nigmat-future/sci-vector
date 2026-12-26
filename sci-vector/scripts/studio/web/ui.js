/* Shared primitives for this offline client. Text from projects is always rendered as text. */
// Imported layer IDs can coincide with UI IDs. Resolve static controls before adding SVG.
const controls=new Map(Array.from(document.querySelectorAll('[id]'),n=>[n.id,n]));
export const $ = (id) => controls.get(id)||document.querySelector('#margin #'+id);
export const nodes = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const meta = document.querySelector('meta[name=sv-token]');
const token = meta.content;
meta.remove();
export const S = {
  doc:null, catalog:null, panel:'figure', selected:[], mode:'index', groups:[],
  layers:new Map(), zoom:1, pan:[0,0], note:null, pending:null, busy:false,
  review:null, showKeys:true, split:null, stamp:0, closePanel:null
};
export const count = (n,label,plural=label+'s') => n+' '+(n===1?label:plural);
export const root = () => '/api/projects/' + S.doc.key;
export const current = () => S.selected.map(id => S.layers.get(id)).filter(Boolean);
export function el(tag,cls='',text=''){
  const n=document.createElement(tag);
  if(cls)n.className=cls;
  if(text!=='')n.textContent=text;
  return n;
}
export function svg(tag,attrs={}){
  const n=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
  return n;
}
const symbols={
  undo:'M9 5 3 11l6 6M4 11h10q7 0 7 8',redo:'M15 5l6 6-6 6m5-6H10q-7 0-7 8',
  minus:'M5 12h14',plus:'M5 12h14m-7-7v14',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  compare:'M9 4H3v16h6M15 4h6v16h-6M12 2v20',
  pen:'M4 20l1-5L17 3l4 4L9 19Zm11-15 4 4',
  enter:'M20 5v10H4m5-5-5 5 5 5',
  eye:'M1.5 12C7 3 17 3 22.5 12 17 21 7 21 1.5 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  hidden:'M3 3l18 18M3 10l-1 2q5 8 14 6M8 6q9-3 14 6l-2 3',
  spot:'M12 2v3M5 5l2 2M19 5l-2 2M12 9a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',
  open:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8-1M12 14v3',
  duplicate:'M8 8h12v13H8ZM4 16H3V3h12v1',
  back:'M20 12H4m7-7-7 7 7 7',next:'M5 12h14m-6-6 6 6-6 6',
  close:'M5 5l14 14M19 5 5 19',delete:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  adjust:'M3 7h4m4 0h10M3 17h10m4 0h4M7 4h4v6H7ZM13 14h4v6h-4Z',
  stack:'M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
  check:'M3 12l6 6L21 5',file:'M6 2H15L20 7V22H6ZM14 2V8H20M9 12H16M9 16H14',
  play:'M7 4L20 12 7 20Z',pause:'M7 5v14M17 5v14',expand:'M7 10l5 5 5-5',
  raise:'M3 5h18M12 20V9m-4 4 4-4 4 4',lower:'M3 19h18M12 4v11m-4-4 4 4 4-4'
};
export function sym(name) {
  const icon=svg('svg',{viewBox:'0 0 24 24',class:'symbol','aria-hidden':true});
  icon.append(svg('path',{d:symbols[name]}));
  return icon;
}
export function button(label,fn,cls='',icon=''){
  const b=el('button',cls,cls==='icon'?'':label);
  b.type='button';
  if(icon)b.prepend(sym(icon));
  b.title=label;
  b.setAttribute('aria-label',label);
  b.addEventListener('click',fn);
  return b;
}
export const keyButton = (label,icon,fn) => button(label,fn,'icon',icon);
export function select(choices,value){
  const input=el('select');
  input.replaceChildren(...choices.map(([id,label])=>new Option(label,id)));
  if(value!==undefined)input.value=value;
  return input;
}
export function input(type,value='',attrs={}){
  const i=el('input'); i.type=type;
  if(value!=='')i.value=value;
  Object.assign(i,attrs);
  return i;
}
export function field(title,control,cls='field'){
  const label=el('label',cls);
  label.append(el('span','',title),control);
  return label;
}
export function row(...items){
  const r=el('div','row');r.append(...items);return r;
}
export function heading(english,title,description=''){
  const top=el('div','heading');
  top.append(el('em','',english),keyButton('Back to the figure','close',()=>S.open('figure')));
  const panel=$('margin');panel.replaceChildren(top,el('h2','',title));
  if(description)panel.append(el('p','hint',description));
  return panel;
}
export function note(text,failed=false){
  $('message').textContent=text;
  $('message').classList.toggle('error',failed);
  if(failed){
    $('message').setAttribute('role','alert');
    if(matchMedia('(max-width:860px)').matches)$('message').scrollIntoView({block:'nearest'});
  } else $('message').setAttribute('role','status');
}
export function failure(error){
  note(error.message||String(error),true);
}
export async function work(text,fn){
  if(S.busy)return;
  S.busy=true;
  $('spinner').hidden=false;
  $('spinner').textContent=text;
  document.documentElement.setAttribute('aria-busy','true');
  try{return await fn()}
  catch(error){failure(error)}
  finally{S.busy=false;$('spinner').hidden=true;document.documentElement.removeAttribute('aria-busy')}
}
export async function request(path,body,as='json',signal){
  const headers={'X-Sci-Vector':token};
  const options={headers,signal,cache:'no-store',credentials:'omit'};
  if(body!==undefined){
    options.method='POST';
    const raw=body instanceof Blob;
    headers['Content-Type']=raw?'application/octet-stream':'application/json';
    options.body=raw?body:JSON.stringify(body);
  }
  const job=S.busy&&body!==undefined&&(/\/(deliver|recommend|import|drafts|redraw|choose|fetch|explode|draw|repair|orbit|editions|explorer|proof|assemble|restore|preview|teaching)(\?|$)/.test(path));
  let timer,stop;
  if(job){
    const key=crypto.randomUUID().replaceAll('-','');
    const url='/api/jobs/'+key;
    headers['X-SV-Job']=key;
    const line=el('span','',$('spinner').textContent);
    stop=button('Cancel task',async()=>{
      stop.disabled=true;
      try{
        const result=await request(url+'/cancel',{});
        line.textContent=result.active?'Stopping after this stage…':'Finishing this step…';
      }catch(err){stop.disabled=false;failure(err)}
    },'quiet','close');
    $('spinner').replaceChildren(line,stop);
    timer=setInterval(async()=>{
      try{const info=await request(url);if(info.stage&&!stop.disabled)line.textContent=info.stage}catch{}
    },650);
  }
  let response;
  try{response=await fetch(path,options)}
  finally{if(job){clearInterval(timer);stop.remove()}}
  if(!response.ok){
    const info=await response.json().catch(()=>({}));
    throw new Error(info.detail||'Check your input or reopen the project.');
  }
  return response[as]();
}
export async function download(url,name){
  const body=await request(url,undefined,'blob');
  const a=el('a');
  a.href=URL.createObjectURL(body);a.download=name;
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
export function cancelProposal(){
  S.answer=null;
  $('apply').hidden=false;
  if(S.endPlan){const end=S.endPlan;S.endPlan=null;end()}
  if(S.restorePreview){S.restorePreview();S.restorePreview=null}
  S.pending=null;$('proposal').hidden=true;
}
export function proposal(summary,callback){
  S.pending=callback;
  $('proposal').querySelector('p').textContent=summary;
  $('proposal').hidden=false;
  $('apply').focus({preventScroll:true});
}
export function step(op,fields={},ids=S.selected){
  cancelProposal();
  const steps=[{op,ids,...fields}];
  if(op==='delete'){
    proposal('Delete '+count(ids.length,'object')+' and any connected arrows? You can undo this.',()=>S.send({steps}));
  }else return S.send({steps});
}
