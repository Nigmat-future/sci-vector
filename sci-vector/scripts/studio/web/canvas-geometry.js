// Positions are always in document units. Tolerances and hit areas start in CSS pixels.
export const round=n=>Math.round(n*100)/100;
export const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
export const centre=([x,y,w,h])=>[x+w/2,y+h/2];
export const background=o=>!o||['ground','background'].includes(o.role)||
  ['paper','ground','ppt-background'].includes(o.id);
export function bounds(objects){
  let x=Infinity,y=Infinity,right=-Infinity,bottom=-Infinity;
  for(const {bounds:[u,v,w,h]} of objects){
    x=Math.min(x,u);y=Math.min(y,v);right=Math.max(right,u+w);bottom=Math.max(bottom,v+h);
  }
  return [x,y,right-x,bottom-y];
}

export function movable(o,native){
  return !background(o)&&!o.hidden&&!o.locked&&o.visible_count&&!(native&&(o.source||o.target));
}

export function inside([x,y,w,h],[a,b,width,height]){
  return x>=a&&y>=b&&x+w<=a+width&&y+h<=b+height;
}

// Consider both edges and the centre. Gap candidates use the nearest two
// neighbours on either side of the moving box, never every pair in the scene.
function axisSnap(axis,box,references,tolerance){
  const other=1-axis,start=box[axis],size=box[axis+2],end=start+size;
  const cross=box[other],far=cross+box[other+2];
  let best=tolerance,match=null,left=null,right=null,prev=null,next=null;
  for(const ref of references){
    const a=ref[axis],b=a+ref[axis+2],low=ref[other],high=low+ref[other+2];
    if(a<=end+best&&b>=start-best){
      for(let i=0;i<3;i++){
        const at=i===0?a:i===1?(a+b)/2:b;
        const from=i===1?(start+end)/2:Math.abs(at-start)<=Math.abs(at-end)?start:end;
        const shift=at-from;
        if(Math.abs(shift)>best)continue;
        best=Math.abs(shift);
        match={shift,at,low:Math.min(cross,low),high:Math.max(far,high)};
      }
    }
    if(low>=far||high<=cross)continue;
    if(b<=start){
      if(!left||b>left[1]){prev=left;left=[a,b]}
      else if(!prev||b>prev[1])prev=[a,b];
    }else if(a>=end){
      if(!right||a<right[0]){next=right;right=[a,b]}
      else if(!next||a<next[0])next=[a,b];
    }
  }
  function spacing(gap,shift,first,second){
    if(gap<=0||Math.abs(shift)>best)return;
    best=Math.abs(shift);
    match={shift,gap,first,second};
  }
  if(left&&prev){
    const gap=left[0]-prev[1];
    spacing(gap,left[1]+gap-start,prev[1],left[1]);
  }
  if(right&&next){
    const gap=next[0]-right[1];
    spacing(gap,right[0]-gap-end,right[0]-gap,right[1]);
  }
  if(left&&right){
    const gap=(right[0]-left[1]-size)/2;
    spacing(gap,left[1]+gap-start,left[1],right[0]-gap);
  }
  return match;
}
export function align([x,y,w,h],dx,dy,refs,tolerance,axis){
  const box=[x+dx,y+dy,w,h];
  const guides=[0,1].map(i=>i===axis?null:axisSnap(i,box,refs,tolerance));
  return {dx:round(dx+(guides[0]?.shift||0)),dy:round(dy+(guides[1]?.shift||0)),guides};
}

// The server turns and scales each object around its own centre. Move those
// centres about the shared pivot in the SAME edit, so undo restores the group.
export function transformSteps(items,pivot,factor,degrees){
  if(factor===1&&!degrees)return [];
  const ids=items.map(o=>o.id),angle=degrees*Math.PI/180;
  const cos=Math.cos(angle)*factor,sin=Math.sin(angle)*factor;
  const steps=[degrees?{op:'rotate',ids,degrees}:{op:'scale',ids,factor}];
  for(const item of items){
    const [x,y]=centre(item.bounds),u=x-pivot[0],v=y-pivot[1];
    const dx=round(u*(cos-1)-v*sin),dy=round(v*(cos-1)+u*sin);
    if(dx||dy)steps.push({op:'move',ids:[item.id],dx,dy});
  }
  return steps;
}

export function transformAt(handle,box,from,to,shift,alt){
  const [x,y,w,h]=box;
  let pivot=centre(box),factor=1,degrees=0;
  if(handle==='rotate'){
    const angle=([u,v])=>Math.atan2(v-pivot[1],u-pivot[0]);
    const delta=(angle(to)-angle(from))*180/Math.PI;
    degrees=round((delta+540)%360-180);
    if(shift)degrees=Math.round(degrees/15)*15;
  }else{
    if(!alt)pivot=[handle.endsWith('e')?x:x+w,handle.startsWith('s')?y:y+h];
    const u=from[0]-pivot[0],v=from[1]-pivot[1];
    const dot=u*(to[0]-pivot[0])+v*(to[1]-pivot[1]);
    factor=dot/Math.max(1e-9,u*u+v*v);
    factor=clamp(shift?Math.round(factor*10)/10:Math.round(factor*10000)/10000,.02,25);
  }
  return {pivot,factor,degrees};
}
