/* Two synchronized crops of the oriented original and the actual current SVG. */
import { $,S,el,request,root,button,row } from './ui.js';
import { stopComparison } from './stage.js';

async function decoded(blob){
  const image=new Image();
  image.src=URL.createObjectURL(blob);
  try{await image.decode();return image}finally{URL.revokeObjectURL(image.src)}
}

function present(element){
  S.closePanel?.();
  stopComparison();
  const proof=$('proof');
  proof.replaceChildren(element);proof.hidden=false;
  S.closePanel=()=>{
    S.closePanel=null;
    proof.hidden=true;proof.replaceChildren();
  };
}

export async function previewLayout(svg,stamp){
  const img=await decoded(new Blob([svg],{type:'image/svg+xml'}));
  if(stamp!==S.stamp)return;
  img.alt='New layout preview';
  present(img);
}

function paint(image,box,label){
  const [x,y,w,h]=box,scale=Math.min(2,1200/Math.max(w,h));
  const holder=el('figure','r14-frame');
  const canvas=el('canvas');
  canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);
  ctx.drawImage(image,x,y,w,h,0,0,canvas.width,canvas.height);
  holder.append(el('figcaption','',label),canvas);
  return {holder,ctx,canvas};
}

function difference(left,right){
  const {ctx,canvas}=right;
  const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
  const original=left.ctx.getImageData(0,0,canvas.width,canvas.height).data;
  const data=pixels.data;
  for(let i=0;i<data.length;i+=4){
    const delta=Math.max(...[0,1,2].map(c=>Math.abs(data[i+c]-original[i+c])));
    data[i]=255-delta*.20;data[i+1]=255-delta;data[i+2]=255-delta*.78;
  }
  ctx.putImageData(pixels,0,0);
}

export async function compareRegions(stamp){
  const {width,height,revision}=S.doc;
  const [source,svg]=await Promise.all([
    request(root()+'/source',undefined,'blob').then(decoded),
    request(root()+'/art?revision='+revision,undefined,'blob').then(decoded)
  ]);
  if(stamp!==S.stamp)return;
  const wrap=el('div','r14-preview');
  let chosen,showDiff=false,full=false;
  function show(item){
    chosen=item;
    const [a,b,c,d]=item.bounds;
    const gutter=Math.max(14,Math.max(c-a,d-b)*.22);
    const x=Math.max(0,a-gutter),y=Math.max(0,b-gutter);
    const box=full?[0,0,width,height]:[x,y,Math.min(c+gutter,width)-x,Math.min(d+gutter,height)-y];
    const left=paint(source,box,'Original · '+item.id);
    const right=paint(svg,box,showDiff?'Absolute RGB difference':'Version '+revision);
    if(showDiff)difference(left,right);
    const pair=el('div','r14-pair');
    pair.append(left.holder,right.holder);
    const mode=button(showDiff?'Show drawing':'Show difference',()=>{showDiff=!showDiff;show(chosen)},'quiet');
    const scale=button(full?'Focus on layer':'Whole figure',()=>{full=!full;show(chosen)},'quiet');
    wrap.replaceChildren(pair,row(scale,mode),
      el('p','hint',showDiff?'Darker pink indicates larger differences. Font rendering and antialiasing also affect pixels.':
        'The same source rectangle is shown on both sides. A moved part can leave this area.'));
    if(!wrap.isConnected)present(wrap);
  }
  return show;
}
