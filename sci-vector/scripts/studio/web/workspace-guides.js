/* These guides live outside the drawing. Read the same transform used for
   hit-testing so isolation, zoom, panning and resized panels stay in register. */
import { $ } from './ui.js';

export function guides(settings){
  const art=$('art'),page=$('workspace-paper'),overlay=$('workspace-guides');
  const viewport=$('viewport');
  let queued=false;
  function update(){
    if(queued)return;
    queued=true;
    requestAnimationFrame(paint);
  }
  function paint(){
    queued=false;
    const svg=art.firstElementChild,m=svg?.getScreenCTM();
    if(!m?.a)return;
    const {x,y,width,height}=viewport.getBoundingClientRect();
    const box=svg.viewBox.baseVal;
    const left=m.e-x,top=m.f-y;
    Object.assign(page.style,{
      left:left+box.x*m.a+'px',top:top+box.y*m.d+'px',
      width:box.width*m.a+'px',height:box.height*m.d+'px'
    });
    overlay.hidden=!settings.grid&&!settings.rulers;
    if(overlay.hidden)return;
    const ratio=Math.min(2,window.devicePixelRatio);
    const w=Math.round(width*ratio),h=Math.round(height*ratio);
    if(w!==overlay.width||h!==overlay.height){overlay.width=w;overlay.height=h}
    const ctx=overlay.getContext('2d');
    ctx.setTransform(ratio,0,0,ratio,0,0);
    ctx.clearRect(0,0,width,height);
    const style=getComputedStyle(viewport);
    const colour=key=>style.getPropertyValue('--'+key);
    // Choose a 1, 2 or 5 interval with roughly one labelled tick per 70 px.
    const unit=10**Math.floor(Math.log10(58/m.a));
    const step=[1,2,5,10].find(n=>n*unit*m.a>=58)*unit;
    const pitch=step*m.a/5;
    function ticks(origin,extent,draw){
      for(let i=Math.ceil(-origin/pitch);origin+i*pitch<=extent;i++)
        draw(Math.round(origin+i*pitch),i);
    }
    if(settings.grid){
      ctx.fillStyle=colour('grid');
      ticks(left,width,x=>ctx.fillRect(x,0,1,height));
      ticks(top,height,y=>ctx.fillRect(0,y,width,1));
    }
    if(!settings.rulers)return;
    ctx.fillStyle=colour('sheet');
    ctx.fillRect(0,0,width,17);ctx.fillRect(0,0,17,height);
    ctx.fillStyle=colour('muted');
    ctx.font='11px Plex, sans-serif';
    function axis(origin,extent,vertical=false){
      ticks(origin,extent,(at,i)=>{
        if(at<17)return;
        const x=vertical?height-at:at;
        const major=i%5===0;
        ctx.fillRect(x,major?7:13,1,major?10:4);
        if(major)ctx.fillText(String(+(i*step/5).toFixed(4)),x+3,11);
      });
    }
    axis(left,width);
    ctx.save();
    ctx.translate(0,height);ctx.rotate(-Math.PI/2);
    axis(top,height,true);
    ctx.restore();
  }
  const frame=new MutationObserver(update);
  frame.observe(art,{attributes:true,attributeFilter:['style']});
  new MutationObserver(()=>{
    frame.disconnect();
    frame.observe(art,{attributes:true,attributeFilter:['style']});
    if(art.firstElementChild)frame.observe(art.firstElementChild,{attributes:true,attributeFilter:['viewBox']});
    update();
  }).observe(art,{childList:true});
  new ResizeObserver(update).observe(viewport);
  return update;
}
