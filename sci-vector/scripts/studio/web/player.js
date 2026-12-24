import { $,S,el,input,row,button,sym } from './ui.js';
import { annotate,artLayer } from './stage.js';

const pose={x:0,y:0,opacity:1,scale:1,rotation:0};
function expand(keys){
  const last={...pose};
  const frames=keys[0].t>0?[{t:0,...last}]:[];
  for(const key of keys){
    for(const k of Object.keys(last))if(key[k]!=null)last[k]=key[k];
    frames.push({t:key.t,ease:key.ease,...last});
  }
  return frames;
}
function sample(frames,t){
  let i=0;
  while(i+1<frames.length&&t>=frames[i+1].t)i++;
  const a=frames[i],b=frames[i+1];
  if(!b||t===a.t)return a;
  let u=(t-a.t)/(b.t-a.t);
  if(b.ease==='ease-in')u=u*u;
  if(b.ease==='ease-out')u=u*(2-u);
  if(b.ease==='ease-in-out')u=u*u*(3-2*u);
  if(b.ease==='hold')u=0;
  return Object.fromEntries(Object.keys(pose).map(k=>[k,a[k]+(b[k]-a[k])*u]));
}
export function player(panel,timeline,proof){
  const tracks=Object.entries(timeline.tracks).flatMap(([id,keys])=>{
    const g=proof ? proof.get(id) : artLayer(id);
    if(!g)return [];
    const [x,y,w,h]=proof ? g.dataset.svFrame.split(' ').map(Number) : S.layers.get(id).bounds;
    const [cx,cy]=Object.hasOwn(timeline.pivots,id)?timeline.pivots[id]:[x+w/2,y+h/2];
    return [{g,cx,cy,frames:expand(keys)}];
  });
  const slider=input('range','0',{min:0,max:timeline.duration,step:.001});
  slider.id='scrub';slider.setAttribute('aria-label','Timeline');
  const clock=el('output','counter','0.0 / '+timeline.duration.toFixed(1)+' s');
  const play=button('Play',toggle,'outlined','play');play.id='play';
  const reset=button('Reset view',restore,'quiet');
  panel.append(row(play,clock,reset),slider);
  let running=false,raf=0,anchor=0;
  function paint(t){
    if(!proof&&!S.preview){S.preview=true;annotate()}
    slider.value=t;
    clock.textContent=t.toFixed(1)+' / '+timeline.duration.toFixed(1)+' s';
    for(const {g,frames,cx,cy} of tracks){
      const p=sample(frames,t);
      g.setAttribute('opacity',p.opacity);
      g.setAttribute('transform','translate('+(cx+p.x)+' '+(cy+p.y)+') rotate('+p.rotation+') scale('+p.scale+') translate('+(-cx)+' '+(-cy)+')');
    }
    const cue=timeline.captions.find(c=>c.start<=t&&(t<c.end||t===timeline.duration&&c.end===t));
    $('subtitle').textContent=cue?.text||'';$('subtitle').hidden=!cue;
  }
  function pause(){
    running=false;cancelAnimationFrame(raf);
    play.replaceChildren(sym('play'),'Play');play.setAttribute('aria-label','Play');play.title='Play';
  }
  function tick(now){
    const t=Math.max(0,Math.min(timeline.duration,(now-anchor)/1000));
    paint(t);
    if(t>=timeline.duration)pause();else raf=requestAnimationFrame(tick);
  }
  function toggle(){
    if(running){pause();return}
    running=true;
    play.replaceChildren(sym('pause'),'Pause');play.setAttribute('aria-label','Pause');play.title='Pause';
    anchor=performance.now()-(+slider.value>=timeline.duration?0:+slider.value)*1000;
    raf=requestAnimationFrame(tick);
    $('viewport').scrollIntoView({block:'nearest'});
  }
  function restore(){
    pause();
    for(const {g} of tracks){g.removeAttribute('transform');g.removeAttribute('opacity')}
    if(!proof)S.preview=false;
    slider.value=0;clock.textContent='0.0 / '+timeline.duration.toFixed(1)+' s';
    $('subtitle').hidden=true;
    if(!proof)annotate();
  }
  slider.oninput=()=>{pause();paint(+slider.value)};
  return {restore,paint,toggle};
}
