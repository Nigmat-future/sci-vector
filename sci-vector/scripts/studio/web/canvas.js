import { $,S,current,note } from './ui.js';
import { actions,editable,uncovered } from './canvas-actions.js';
import { background,centre,clamp,movable } from './canvas-geometry.js';
import { selection } from './canvas-guides.js';
import { preview } from './canvas-drag.js';

const coords=e=>[e.clientX,e.clientY];
const objectAt=target=>S.layers.get(target?.closest('[data-key]')?.dataset.key);
const middle=([x,y],[a,b])=>[(x+a)/2,(y+b)/2];
const length=([x,y],[a,b])=>Math.max(1,Math.hypot(x-a,y-b));
const typing='dialog,input,textarea,select,[contenteditable],button,[data-ink],[data-handle]';

export function canvas({annotate,cacheFrame,fit,frame,point,restoreView,selectObjects}){
  const view=$('viewport'),art=$('art');
  let drag=null,space=false,raf=0;
  const tools=actions({view,fit,zoom,zoomTo,selectObjects});
  view.setAttribute('aria-label','Figure canvas. Drag to select, Shift-click to add, Space-drag to pan. '+
    'Wheel to zoom. Alt-drag to duplicate. Hold Ctrl while dragging to ignore guides. '+
    'Double-click text or press F2 to edit. Shift+F10 opens canvas actions.');
  const onCanvas=e=>e.target===view||art.contains(e.target);
  const ready=()=>S.doc&&art.firstElementChild&&!S.busy&&uncovered()&&!tools.open;

  function origin(){
    const r=view.getBoundingClientRect();
    return [r.left+r.width/2,r.top+r.height/2];
  }
  function show(zoom,pan){
    cacheFrame();
    const resized=S.zoom!==zoom;
    S.zoom=zoom;S.pan=pan;
    frame();
    if(resized&&S.focus)selection();
  }
  // A point underneath the cursor (or pinch midpoint) must stay underneath
  // it even when the canvas has already been panned away from the centre.
  function zoom(ratio,anchor=origin(),end=anchor,base=S){
    const z=clamp(base.zoom*ratio,.5,8),c=origin();
    show(z,c.map((v,i)=>end[i]-v-(anchor[i]-v-base.pan[i])*z/base.zoom));
  }
  function zoomTo(box){
    const m=art.firstElementChild.getScreenCTM(),c=origin();
    const r=view.getBoundingClientRect(),p=new DOMPoint(...centre(box)).matrixTransform(m);
    const factor=.82*Math.min(r.width/Math.max(1,box[2]*m.a),r.height/Math.max(1,box[3]*m.a));
    zoom(factor,[p.x,p.y],c);
  }
  $('zoom-in').onclick=()=>zoom(1.25);
  $('zoom-out').onclick=()=>zoom(.8);
  view.addEventListener('wheel',e=>{
    if(!ready()||!onCanvas(e)||!e.deltaY)return;
    e.preventDefault();
    if(drag)return;
    const unit=e.deltaMode===1?16:e.deltaMode===2?view.clientHeight:1;
    zoom(Math.exp(clamp(-e.deltaY*unit*.002,-.5,.5)),coords(e));
  },{passive:false});

  function capture(e,mode,options={}){
    view.setPointerCapture(e.pointerId);
    const [x,y]=coords(e);
    drag={mode,x,y,id:e.pointerId,type:e.pointerType,doc:S.doc,ids:S.selected,stamp:S.stamp,
      pan:S.pan,zoom:S.zoom,from:point(e),unit:1/art.firstElementChild.getScreenCTM().a,...options};
    if(mode==='pan')view.dataset.gesture='pan';
  }
  function release(d){
    cancelAnimationFrame(raf);raf=0;
    drag=null;
    d.preview?.clear();
    delete view.dataset.gesture;
    for(const id of [d.id,d.second])if(id!=null&&view.hasPointerCapture(id))view.releasePointerCapture(id);
  }
  function cancel(){
    const d=drag;
    if(!d)return;
    release(d);
    if(d.doc===S.doc&&(d.mode==='pan'||d.mode==='pinch'))show(d.zoom,d.pan);
  }
  function pinch(e){
    const d=drag;
    if(d.type!=='touch'||e.pointerType!=='touch'||d.second!=null)return;
    d.preview?.clear();
    cancelAnimationFrame(raf);raf=0;
    const a=d.last?coords(d.last):[d.x,d.y],b=coords(e);
    view.setPointerCapture(e.pointerId);
    drag={...d,mode:'pinch',second:e.pointerId,a,b,preview:null,
      anchor:middle(a,b),size:length(a,b),pan:S.pan,zoom:S.zoom};
    view.dataset.gesture='pan';
  }
  function down(e){
    if(!onCanvas(e)||!ready()||e.button>1)return;
    if(drag){pinch(e);return}
    if(!e.isPrimary)return;
    const obj=objectAt(e.target),handle=e.target.closest('[data-handle]')?.dataset.handle;
    if(e.button===1||space){
      e.preventDefault();
      capture(e,'pan');return;
    }
    if(e.target.closest('[data-ink]'))return;
    if(S.answer){if(obj)S.answer(obj.id);return}
    if(S.split){S.split(...point(e));return}
    if(S.isolated){restoreView();return}
    if(!editable())return;
    e.preventDefault();
    view.focus({preventScroll:true});
    if(handle){
      capture(e,'transform',{items:current(),handle});return;
    }
    const add=e.shiftKey||e.ctrlKey||e.metaKey;
    if(background(obj)){
      if(e.altKey||(!add&&S.zoom>1&&(!obj||e.pointerType==='touch'))){
        capture(e,'pan');return;
      }
      capture(e,'box',{items:[],add});return;
    }
    if(add){
      const keys=new Set(S.selected);
      if(!keys.delete(obj.id))keys.add(obj.id);
      selectObjects([...keys]);return;
    }
    if(!S.selected.includes(obj.id)||(!S.focus&&S.selected.length>1))selectObjects([obj.id]);
    else if(!S.focus){S.focus=true;annotate()}
    const items=current();
    if(items.some(o=>!movable(o,S.doc.native))){
      if(items.some(o=>o.locked))note('Unlock the selection before moving it.');
      else if(S.doc.native&&items.some(o=>o.source||o.target))note('Move the endpoints of attached PowerPoint connectors.');
      else note('Select visible artwork to move it.');
      if(e.pointerType==='touch')capture(e,'pan');
      return;
    }
    capture(e,'move',{items,key:obj.id,copy:e.altKey});
  }
  function valid(d){
    return d.doc===S.doc&&d.stamp===S.stamp&&d.ids===S.selected&&ready()&&
      (d.mode==='pan'||d.mode==='pinch'||editable());
  }
  function update(d,e){
    if(!valid(d)){cancel();return}
    if(d.mode==='pinch'){
      zoom(length(d.a,d.b)/d.size,d.anchor,middle(d.a,d.b),d);return;
    }
    const dx=e.clientX-d.x,dy=e.clientY-d.y;
    if(d.mode==='pan'){show(d.zoom,[d.pan[0]+dx,d.pan[1]+dy]);return}
    if(!d.preview&&Math.hypot(dx,dy)<(d.type==='touch'?6:3))return;
    d.preview??=preview(d);
    d.preview.update(e,tools.snap);
  }
  function owns(e){return drag&&(drag.id===e.pointerId||drag.second===e.pointerId)}
  function move(e){
    if(!owns(e))return;
    drag.last=e;
    if(drag.mode==='pinch')drag[e.pointerId===drag.id?'a':'b']=coords(e);
    if(!raf)raf=requestAnimationFrame(()=>{raf=0;if(drag)update(drag,drag.last)});
  }
  function stop(e){
    if(!owns(e))return;
    if(e.type!=='pointerup'){cancel();return}
    const d=drag;
    if(d.mode==='pinch')d[e.pointerId===d.id?'a':'b']=coords(e);
    update(d,e);
    if(d!==drag)return;
    release(d);
    if(d.preview)d.preview.commit(selectObjects);
    else if(d.mode==='pan'||d.mode==='pinch')selection();
    else if(d.mode==='box'&&!d.add)selectObjects([]);
    else if(d.mode==='move'&&d.items.length>1&&!d.copy)selectObjects([d.key]);
  }
  view.addEventListener('pointerdown',down);
  view.addEventListener('pointermove',move);
  for(const type of ['pointerup','pointercancel','lostpointercapture'])view.addEventListener(type,stop);
  view.addEventListener('dblclick',e=>{
    if(!editable()||!onCanvas(e)||e.button||space||tools.open)return;
    // Pointer capture retargets the click to the viewport.
    const text=document.elementFromPoint(e.clientX,e.clientY)?.closest('text');
    if(text&&art.contains(text))tools.editText(objectAt(text),text);
  });
  view.addEventListener('contextmenu',e=>{
    if(!editable()||!onCanvas(e)||tools.open||e.target.closest('[data-ink]'))return;
    e.preventDefault();
    cancel();
    const obj=objectAt(e.target);
    if(!background(obj)&&(!S.focus||!S.selected.includes(obj.id)))selectObjects([obj.id]);
    else if(background(obj)&&!e.target.closest('[data-handle]')&&e.target!==view)selectObjects([]);
    tools.showMenu(e.clientX,e.clientY);
  });

  function hand(active){space=active;view.classList.toggle('canvas-hand',space)}
  document.addEventListener('keydown',e=>{
    if(e.isComposing||e.defaultPrevented||tools.open)return;
    if(drag){
      if(e.key==='Escape')cancel();
      e.preventDefault();return;
    }
    const zoomButton=e.target.closest('.zoom button')&&!e.target.matches(':focus-visible')&&view.matches(':hover');
    if(e.code==='Space'&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&ready()&&
      (!e.target.closest(typing)||zoomButton)){
      e.preventDefault();hand(true);return;
    }
    tools.keydown(e);
  },true);
  document.addEventListener('keyup',e=>{if(e.code==='Space')hand(false)},true);
  window.addEventListener('blur',()=>{hand(false);cancel()});
  new ResizeObserver(()=>{
    if(drag)cancel();
    selection();
  }).observe(view);
  return ()=>{cancel();tools.close(false);hand(false)};
}
