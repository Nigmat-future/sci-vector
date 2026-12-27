import { $,S,current,svg } from './ui.js';
import { bounds,movable,round } from './canvas-geometry.js';

const touch=matchMedia('(pointer:coarse)');
const rect=([x,y,width,height],cls,pad=0)=>svg('rect',{
  x:x-pad,y:y-pad,width:width+2*pad,height:height+2*pad,class:cls
});
const line=(x1,y1,x2,y2,cls)=>svg('line',{x1,y1,x2,y2,class:cls});
export function canTransform(items){
  // One shared transform plus at most one move per layer (64 steps per edit).
  return items.length>0&&items.length<=63&&items.every(o=>movable(o,S.doc.native));
}
export const canRotate=items=>items.length>1||items[0].text.length!==items[0].visible_count;

function handle(board,name,x,y,unit){
  const turn=name==='rotate',tab=turn||name==='se';
  const label=turn?'Rotate selection':'Scale selection';
  const grip=svg('g',{'data-handle':name,transform:'translate('+x+' '+y+') scale('+unit+')',
    role:'button',tabindex:tab?0:-1,'aria-label':label});
  const title=svg('title');
  title.textContent=label+(turn?' · Shift snaps to 15°':' · Alt scales from centre')+
    ' · Arrow keys adjust · Enter opens Properties';
  grip.append(title,svg('circle',{r:touch.matches?17:10,class:'canvas-hit'}),
    turn?svg('circle',{r:5,class:'canvas-grip'}):rect([-4,-4,8,8],'canvas-grip'));
  board.append(grip);
}

export function selection(){
  const surface=$('art').firstElementChild;
  if(!surface)return;
  surface.querySelector(':scope > [data-selection]')?.remove();
  if(!S.focus||!S.selected.length||S.split||S.preview||S.isolated||S.answer)return;
  const items=current().filter(o=>!o.hidden);
  if(!items.length)return;
  const m=surface.getScreenCTM();
  if(!m?.a)return;
  const unit=1/m.a,box=bounds(items),[x,y,w,h]=box;
  const board=svg('g',{'data-selection':'true','pointer-events':'none'});
  const padding=(touch.matches?16:10)*unit;
  const px=Math.max(4*unit,padding-w/2+4*unit),py=Math.max(4*unit,padding-h/2+4*unit);
  if(items.length>1&&items.length<=80){
    for(const item of items)board.append(rect(item.bounds,'canvas-member',unit));
  }
  const frame=rect([x-px,y-py,w+2*px,h+2*py],'canvas-frame');
  if(items.some(o=>o.locked))frame.setAttribute('stroke-dasharray','4 3');
  board.append(frame);
  if(items.length===S.selected.length&&canTransform(items)){
    for(const corner of ['nw','ne','sw','se']){
      handle(board,corner,corner.endsWith('e')?x+w+px:x-px,corner.startsWith('s')?y+h+py:y-py,unit);
    }
    if(canRotate(items)){
      const gap=(touch.matches?38:26)*unit;
      const below=(y-py-gap)*m.a+m.f<$('viewport').getBoundingClientRect().top+8;
      const stem=below?y+h+py:y-py,tip=stem+(below?gap:-gap);
      board.append(line(x+w/2,stem,x+w/2,tip,'canvas-frame'));
      handle(board,'rotate',x+w/2,tip,unit);
    }
  }
  surface.append(board);
}

export function rubberBand(layer,box,items){
  const shape=rect(box,'canvas-marquee');
  layer.replaceChildren(shape);
  if(items.length<=80)for(const item of items)layer.append(rect(item.bounds,'canvas-member'));
}

export function guides(layer,matches,box,unit){
  layer.replaceChildren();
  matches.forEach((match,i)=>{
    if(!match)return;
    const {at,low,high,first,second,gap}=match;
    if(at!=null){
      layer.append(i?line(low,at,high,at,'canvas-align'):line(at,low,at,high,'canvas-align'));
      return;
    }
    const cross=box[1-i]+box[3-i]/2;
    for(const start of [first,second]){
      const dimension=svg('g',{'data-gap':round(gap),
        transform:'translate('+(i?cross:start)+' '+(i?start:cross)+') scale('+unit+')'});
      const size=gap/unit,mark=(a,b,c,d)=>i?line(b,a,d,c,'canvas-gap'):line(a,b,c,d,'canvas-gap');
      dimension.append(mark(0,0,size,0),mark(0,-4,0,4),mark(size,-4,size,4));
      const label=svg('text',{x:i?7:size/2,y:i?size/2+4:-6,'text-anchor':i?'start':'middle'});
      label.textContent=String(round(gap));
      dimension.append(label);
      layer.append(dimension);
    }
  });
}
