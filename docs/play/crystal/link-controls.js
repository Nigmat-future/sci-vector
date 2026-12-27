import {instance,initialSite,known,linkedPlate,linkedViews,same} from './linked.js';
import {svg,vector} from './projection.js';

// The diagram and the control list are two ways to pick the same occurrence.
// A single select remains usable for coincident sites or a crowded projection.
export function linkControls($,redraw){
  const host=$('linkedArt'),button=$('linkSites'),menu=$('linkedSite');
  let model,views,selection,previous=[],future=[],hits=[],enabled=false;
  const history=(list,value)=>{
    if(list.length===64)list.shift();
    list.push(value);
  };
  function change(next,undo=false,redo=false){
    const state={...selection,...next};
    if(same(state.site,selection.site)&&['cell','scope','width'].every(k=>state[k]===selection[k]))return;
    if(undo)history(future,selection);
    else history(previous,selection);
    if(!undo&&!redo)future=[];
    selection=state;redraw();
  }
  function toggle(value){
    enabled=value;
    button.setAttribute('aria-pressed',String(enabled));
    $('stage').hidden=$('under').hidden=$('compare').hidden=$('styles').hidden=enabled;
    host.hidden=$('linkedTools').hidden=!enabled;
    if(!enabled){
      host.replaceChildren();
      menu.replaceChildren();
      hits=[];
    }
  }
  button.onclick=()=>{toggle(!enabled);redraw();};
  $('linkUndo').onclick=()=>{if(previous.length)change(previous.pop(),true);};
  $('linkRedo').onclick=()=>{if(future.length)change(future.pop(),false,true);};
  menu.onchange=()=>change({site:hits[Number(menu.value)].site});
  for(const el of $('linkedTools').querySelectorAll('button[data-setting]')){
    const {setting,value}=el.dataset;
    el.onclick=()=>change({[setting]:setting==='scope'?value:Number(value)});
  }

  function reset(next,view,saved){
    const old=views,available=linkedViews(next,view);
    if(saved&&(!available||!known(available,saved.site))){
      throw Error('The saved site is not in this CIF block. Check the coordinates before redrawing.');
    }
    views=available;
    if(model!==next||views?.local!==old?.local){
      previous=[];future=[];selection=views&&initialSite(views);
    }
    model=next;
    button.hidden=!views;
    if(saved)selection=saved;
    toggle(!!saved);
  }

  function paint(hydrogens){
    const plate=linkedPlate(model,views,selection,hydrogens);
    hits=plate.hits;
    const picture=vector(plate.graph);
    picture.setAttribute('aria-label','Linked crystal views. Select an atom here or use the site list.');
    const overlay=svg('g',{'aria-hidden':'true'});
    const choices=[],names=new Map(plate.panels.map(p=>[p.id,p.title]));
    let selected=-1,group;
    for(const [i,hit] of hits.entries()){
      const {panel,site,x,y,r,exact}=hit;
      const caption=site.label+'   ['+site.offset.join(', ')+']';
      const title=caption+'   ·   '+site.position.map((v,k)=>(v+site.offset[k]).toFixed(5)).join(', ');
      if(!group||group.label!==names.get(panel)){
        group=document.createElement('optgroup');group.label=names.get(panel);
        choices.push(group);
      }
      const option=new Option(title,String(i));
      group.append(option);
      if(exact&&selected<0)selected=i;
      const target=svg('circle',{cx:x,cy:y,r:Math.max(16,r),class:'pickSite',
        'data-view':panel,'data-site':site.label,'data-exact':String(exact)});
      const desc=svg('title');desc.textContent=title;target.append(desc);
      target.onclick=()=>change({site});
      overlay.append(target);
    }
    if(selected<0)choices.unshift(new Option(selection.site.label+' · outside these views','',true,true));
    menu.replaceChildren(...choices);
    menu.value=selected<0?'':String(selected);
    if(selected<0)menu.options[0].disabled=true;
    picture.append(overlay);host.replaceChildren(picture);
    $('linkUndo').disabled=!previous.length;$('linkRedo').disabled=!future.length;
    for(const el of $('linkedTools').querySelectorAll('button[data-setting]')){
      el.setAttribute('aria-pressed',String(String(selection[el.dataset.setting])===el.dataset.value));
    }
    const {site}=selection;
    $('linkName').textContent=site.label;
    $('linkLocation').textContent='Fractional position   ('+site.position.map((v,i)=>
      Number((v+site.offset[i]).toFixed(7))).join(', ')+')';
    const list=plate.panels.map(({title,exact,copies})=>{
      const row=document.createElement('div'),term=document.createElement('dt'),detail=document.createElement('dd');
      term.textContent=title;
      detail.textContent=(exact?'Selected':'Absent')+(copies?'  ·  '+copies+(copies===1?' copy':' copies'):'');
      if(exact)detail.className='present';
      row.append(term,detail);return row;
    });
    $('linkCounts').replaceChildren(...list);
    return plate.graph;
  }
  function note(){
    const thermal=views.thermal?.note||'No thermal view. This block lacks usable displacement tensors.';
    const label=selection.scope==='all'?'including related copies':'selected instance only';
    return [model.source,model.doi,model.note,thermal,'Linked views · '+selection.site.label+', '+label+
      '. '+(selection.cell?'Packing translated by +b.':'Original packing.')+' Contacts omitted.'].filter(Boolean).join(' ');
  }
  return {reset,paint,note,get value(){return enabled?selection:null;}};
}
