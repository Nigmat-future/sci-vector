import { $,S,el,nodes,svg } from './ui.js';
import { align,background,bounds,clamp,inside,movable,round,transformAt,transformSteps } from './canvas-geometry.js';
import { guides,rubberBand } from './canvas-guides.js';

// Scratch nodes and transforms live for one gesture. The dropped position stays
// on screen until the saved version replaces it, or the edit fails.
export function preview(d){
  const {items,mode,from,unit,handle,copy}=d;
  const surface=$('art').firstElementChild,view=$('viewport');
  const layer=svg('g',{'data-guides':'true','pointer-events':'none','aria-hidden':'true'});
  const readout=el('output','canvas-readout');
  readout.setAttribute('aria-hidden','true');
  const board=surface.querySelector(':scope > [data-selection]');
  const region=view.getBoundingClientRect();
  const ids=new Set(items.map(o=>o.id)),box=items.length?bounds(items):null;
  const refs=[[0,0,S.doc.width,S.doc.height]];
  if(mode==='move'){
    for(const o of S.doc.objects){
      if(!o.hidden&&o.visible_count&&!background(o)&&(copy||!ids.has(o.id)))refs.push(o.bounds);
    }
  }
  const candidates=mode==='box'?S.doc.objects.filter(o=>movable(o,S.doc.native)):[];
  const targets=[],labels=[],copies=[];
  if(mode!=='box'){
    for(const o of items){
      let g=S.vectors.get(o.id);
      if(copy){
        g=g.cloneNode(true);
        g.removeAttribute('id');g.removeAttribute('data-key');
        for(const child of nodes('[id]',g))child.removeAttribute('id');
        g.dataset.copy='true';
        copies.push(g);
      }
      g.classList.add('arranging');
      targets.push(g);
      if(handle==='rotate'){
        for(const mark of nodes('text',g)){
          // Keep labels upright, using the baseline offset in harness.exports.
          const x=+mark.getAttribute('x'),y=+mark.getAttribute('y')-.348*mark.getAttribute('font-size');
          labels.push({mark,x,y});
        }
      }
    }
    if(board)targets.push(board);
  }
  surface.append(...copies,layer);
  view.append(readout);
  view.dataset.gesture=mode;
  let steps=[],selected=[],place=()=>{};
  function update(e,snap){
    const dx=(e.clientX-d.x)*unit,dy=(e.clientY-d.y)*unit;
    const to=[from[0]+dx,from[1]+dy];
    let caption,transform,upright=null;
    if(mode==='box'){
      const area=[Math.min(from[0],to[0]),Math.min(from[1],to[1]),Math.abs(dx),Math.abs(dy)];
      selected=candidates.filter(o=>inside(o.bounds,area));
      rubberBand(layer,area,selected);
      caption=selected.length+(selected.length===1?' object':' objects');
    }else if(mode==='move'){
      const axis=e.shiftKey?(Math.abs(dx)>Math.abs(dy)?1:0):null;
      const hit=align(box,axis===0?0:dx,axis===1?0:dy,snap&&!e.ctrlKey&&!e.metaKey?refs:[],5*unit,axis);
      const x=hit.dx,y=hit.dy;
      transform='translate('+x+' '+y+')';
      guides(layer,hit.guides,[box[0]+x,box[1]+y,box[2],box[3]],unit);
      caption=(copy?'Copy  ·  ':'')+'Δx '+x+'  ·  Δy '+y;
      steps=x||y?[{op:copy?'duplicate':'move',ids:[...ids],dx:x,dy:y}]:[];
    }else{
      const {factor,degrees,pivot}=transformAt(handle,box,from,to,e.shiftKey,e.altKey);
      const [x,y]=pivot;
      transform='translate('+x+' '+y+') rotate('+degrees+') scale('+factor+') translate('+(-x)+' '+(-y)+')';
      upright=degrees;
      caption=handle==='rotate'?degrees+'°':round(factor*100)+'%';
      steps=transformSteps(items,pivot,factor,degrees);
    }
    if(transform){
      place=()=>{
        for(const g of targets)g.setAttribute('transform',transform);
        if(upright!==null)for(const {mark,x,y} of labels)mark.setAttribute('transform','rotate('+(-upright)+' '+x+' '+y+')');
      };
      place();
    }
    readout.textContent=caption;
    readout.style.left=clamp(e.clientX-region.left+16,4,region.width-4)+'px';
    readout.style.top=clamp(e.clientY-region.top+17,4,region.height-34)+'px';
    readout.classList.toggle('before',e.clientX>region.right-190);
  }
  function reset(){
    for(const g of targets)g.removeAttribute('transform');
    for(const {mark} of labels)mark.removeAttribute('transform');
    for(const copy of copies)copy.remove();
  }
  function clear(){
    reset();
    for(const g of targets)g.classList.remove('arranging');
    layer.remove();readout.remove();
    delete view.dataset.gesture;
  }
  function commit(selectObjects){
    if(mode==='box'){
      const keys=selected.map(o=>o.id);
      selectObjects(d.add?[...S.selected,...keys]:keys);
    }else if(steps.length){
      surface.append(...copies);
      place();
      Promise.resolve(S.send({steps,expected:d.doc.revision})).finally(reset);
    }
  }
  return {update,clear,commit};
}
