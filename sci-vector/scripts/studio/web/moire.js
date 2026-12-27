/* A teaching plate independent of the open project. Distances are in units of a. */
import {S,button,download,el,input,request,svg} from './ui.js';

const css=el('link');
css.rel='stylesheet';
css.href=new URL('./moire.css',import.meta.url);
document.head.append(css);

function diagram(model){
  const r=model.dot, paths=[];
  for(const [y,half] of model.rows){
    for(let x=-half;x<=half;x++){
      paths.push(`M${x-r} ${y}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0Z`);
    }
  }
  const plate=svg('svg',{viewBox:'-25 -25 78 50',role:'img','class':'moire-plate'});
  // Project SVGs may already have IDs in this document.
  const key='moire-'+crypto.randomUUID();
  const defs=svg('defs'),pile=svg('g',{id:key});
  const lower=svg('use',{href:'#'+key+'-dots',fill:'#'+model.lower});
  const upper=svg('use',{href:'#'+key+'-dots',fill:'#'+model.upper,opacity:model.opacity});
  pile.append(lower,upper);
  const clip=svg('clipPath',{id:key+'-clip'});
  clip.append(svg('circle',{r:12}));
  defs.append(svg('path',{id:key+'-dots',d:paths.join('')}),pile,clip);
  // Reuse the very same transformed layers inside the magnifier.
  const detail=svg('g',{transform:'translate(38 -2)'});
  const zoom=svg('g',{'clip-path':'url(#'+key+'-clip)'});
  zoom.append(svg('use',{href:'#'+key,transform:'scale(4)'}));
  const caption=svg('text',{y:16,class:'moire-detail'});
  caption.textContent='4× detail';
  detail.append(zoom,svg('circle',{r:12,class:'moire-ring'}),caption);
  const guide=svg('path',{class:'moire-guide',d:'M3 0H23L26 -2M3 0a3 3 0 1 0 -6 0a3 3 0 1 0 6 0Z'});
  const halo=guide.cloneNode();
  halo.setAttribute('class','moire-halo');
  const ruler=svg('g',{class:'moire-ruler'});
  const line=svg('line'),edge=svg('line',{class:'moire-halo'});
  const start=svg('circle',{r:.56}),end=svg('circle',{r:.56});
  const label=svg('g'),letter=svg('text',{y:.83});
  letter.textContent='L';
  label.append(svg('circle',{r:1.46}),letter);
  ruler.append(edge,line,start,end,label);
  plate.append(defs,svg('use',{href:'#'+key}),ruler,halo,guide,detail);

  function draw(layer,degrees,length){
    lower.setAttribute('display',layer==='upper'?'none':'inline');
    upper.setAttribute('display',layer==='lower'?'none':'inline');
    upper.setAttribute('transform','rotate('+degrees+')');
    const description=layer==='both'?'Both triangular lattices':layer==='upper'?'Upper lattice':'Fixed lower lattice';
    plate.setAttribute('aria-label',description+(layer==='lower'?'':' at '+degrees+'° twist')+', with a 4× view of the centre');
    // The two left envelope maxima have directions 150° + θ/2 and 210° + θ/2.
    const fits=length!==null&&length+.75<model.radius;
    ruler.setAttribute('display',fits?'inline':'none');
    if(!fits)return false;
    const direction=Math.PI+degrees*Math.PI/360;
    const x=length*Math.cos(direction)*Math.sqrt(3)/2;
    const y=length*Math.sin(direction)*Math.sqrt(3)/2;
    for(const [i,dot] of [start,end].entries()){
      const angle=direction+(i-.5)*Math.PI/3;
      const px=length*Math.cos(angle),py=length*Math.sin(angle);
      dot.setAttribute('cx',px);
      dot.setAttribute('cy',py);
      for(const stroke of [edge,line]){
        stroke.setAttribute('x'+(i+1),px);
        stroke.setAttribute('y'+(i+1),py);
      }
    }
    label.setAttribute('transform',`translate(${x-2} ${y})`);
    return true;
  }
  return {plate,draw};
}

export async function moire(){
  const stamp=S.stamp;
  const model=await request('/api/teaching/moire');
  if(stamp!==S.stamp||S.panel!=='tools')return;
  const dialog=el('dialog','moire');
  dialog.setAttribute('aria-label','Moiré patterns');
  const header=el('header');
  header.append(el('h2','','Moiré patterns'),button('Close',()=>dialog.close(),'quiet','close'));
  const {plate,draw}=diagram(model);
  const body=el('div','moire-body'),panel=el('div','moire-panel');
  const controls=el('div'),label=el('label','pair','Upper twist θ');
  const slider=input('range',5,{id:'moire-angle-'+crypto.randomUUID(),min:0,max:model.maxAngle,step:.1});
  label.htmlFor=slider.id;
  const value=el('output');
  value.htmlFor.add(slider.id);
  label.append(value);
  const layers=el('div','moire-layers');
  layers.setAttribute('role','group');
  layers.setAttribute('aria-label','Visible lattices');
  let layer='both';
  for(const [id,name] of [['lower','Lower'],['upper','Upper'],['both','Both']]){
    const option=button(name,()=>{layer=id;update()});
    option.value=id;
    layers.append(option);
  }
  controls.append(label,slider,layers);
  const reading=el('div','moire-reading'),number=el('p'),explanation=el('p');
  reading.setAttribute('role','status');
  const formula=el('p','moire-formula','L / a = 1 / [2 sin(θ / 2)]');
  reading.append(number,explanation,formula);

  function update(){
    const degrees=slider.valueAsNumber;
    const length=layer==='both'&&degrees>0?1/(2*Math.sin(degrees*Math.PI/360)):null;
    const shown=draw(layer,degrees,length);
    value.value=degrees.toFixed(1)+'°';
    slider.setAttribute('aria-valuetext',value.value);
    slider.disabled=layer==='lower';
    for(const option of layers.children)option.setAttribute('aria-pressed',option.value===layer);
    formula.hidden=length===null;
    if(layer!=='both'){
      number.textContent=layer==='lower'?'Lower lattice':'Upper lattice';
      explanation.textContent=(layer==='lower'?'The blue lattice stays at 0°.':'The orange lattice turns about its centre.')+
        ' Choose Both to see the moiré pattern.';
    }else if(!degrees){
      number.textContent='Aligned lattices';
      explanation.textContent='The dots coincide. There is no finite moiré length.';
    }else{
      number.textContent='L / a ≈ '+length.toFixed(2);
      const position=shown?'L is the spacing between bright centres.':
        length>2*model.radius?'The envelope length exceeds the field diameter.':
        'This view is too small for the full marker.';
      explanation.replaceChildren(position+' The dot spacing is ',el('i','','a'),'.');
    }
  }

  const delivery=el('div'),status=el('p','moire-status');
  status.setAttribute('role','status');
  const save=button('Download PowerPoint',async()=>{
    const twist=slider.valueAsNumber.toFixed(1);
    save.disabled=true;
    status.classList.remove('error');
    status.textContent='Preparing both layers at '+twist+'°…';
    try{
      await download('/api/teaching/moire.pptx?angle='+twist,'moire-'+twist+'deg.pptx');
      status.textContent='';
    }catch(error){status.classList.add('error');status.textContent=error.message}
    finally{save.disabled=false}
  },'solid wide','download');
  delivery.append(save,el('p','','The slide includes both layers at this twist. The text stays fixed when you rotate a layer.'),status);
  panel.append(controls,reading,delivery);
  body.append(plate,panel);
  dialog.append(header,body,el('p','moire-note','Two rigid triangular lattices with equal spacing. The geometric envelope does not imply an exact atomic supercell.'));
  slider.oninput=update;
  update();
  document.body.append(dialog);
  dialog.onclose=()=>dialog.remove();
  dialog.showModal();
}
