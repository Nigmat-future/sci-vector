/* The stage stays in the editor. A preview owns only its image and object URL. */
import { $,S,el,button,input,field,request,download,work } from './ui.js';

export const hint=text=>el('p','hint',text);
export function group(title,open=false){
  const block=el('details','settings');
  block.append(el('summary','',title));block.open=open;
  return block;
}
export function checked(label,value=false){
  const box=input('checkbox','',{checked:value});
  return [field(label,box,'check'),box];
}
export function action(label,task,fn,style='outlined wide',icon=''){
  return button(label,()=>work(task,fn),style,icon);
}
export function files(area,data,name,options=[]){
  const list=el('div','files');
  list.append(action('Download '+name+' ZIP','Preparing download…',
    ()=>download(data.zip,name+'.zip'),'solid wide','download'));
  for(const [file,label] of options){
    if(data.files[file])list.append(action(label,'Preparing download…',
      ()=>download(data.files[file],file),'download','download'));
  }
  area.append(list);
  return list;
}
export function preview(){
  const stage=$('proof'),stamp=S.stamp;
  let url='',sequence=0;
  function clear(){
    sequence++;
    if(url){
      URL.revokeObjectURL(url);url='';
      stage.replaceChildren();stage.hidden=true;
    }
  }
  S.closePanel=clear;
  function show(data,label){
    if(S.stamp!==stamp)return;
    clear();
    const img=el('img');
    url=URL.createObjectURL(data);
    img.src=url;img.alt=label;
    stage.replaceChildren(img);stage.hidden=false;
    if(matchMedia('(max-width:860px)').matches)$('viewport').scrollIntoView({block:'nearest'});
  }
  const svg=(data,label)=>show(new Blob([data],{type:'image/svg+xml'}),label);
  async function file(path,label){
    const next=++sequence;
    const data=await request(path,undefined,'blob');
    if(next===sequence)show(data,label);
  }
  return {clear,svg,file};
}
export function selectSources(list){
  return list.map(project=>[project.key,(project.title||'Untitled')+' · v'+project.revision+' · '+project.key.slice(0,4)]);
}
export function sourceRef(list,key){
  const project=list.find(item=>item.key===key);
  if(!project)throw new Error('Choose an available revision for each source.');
  return {key,revision:project.revision};
}
export function values(value){
  const result=value.trim().split(/[\s,，]+/u).filter(Boolean).map(Number);
  if(result.some(n=>!Number.isFinite(n)))throw new Error('Use numbers separated by spaces or commas.');
  return result;
}
