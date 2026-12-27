/* A teaching plate independent of the open project. Distances are in units of a. */
import {S,button,download,el,input,request,svg} from './ui.js';
import {moirePlate} from './moire-plate.js';

const css=el('link');
css.rel='stylesheet';
css.href=new URL('./moire.css',import.meta.url);
document.head.append(css);

export async function moire(){
  const stamp=S.stamp;
  const model=await request('/api/teaching/moire');
  if(stamp!==S.stamp||S.panel!=='tools')return;
  const dialog=el('dialog','moire');
  dialog.setAttribute('aria-label','Moiré patterns');
  const header=el('header');
  header.append(el('h2','','Moiré patterns'),button('Close',()=>dialog.close(),'quiet','close'));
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
  for(const [id,name] of [['lower','Lower'],['upper','Upper'],['both','Both']]){
    const option=el('button','',name);
    option.type='button';
    option.value=id;
    layers.append(option);
  }
  controls.append(label,slider,layers);
  const reading=el('div','moire-reading'),number=el('p'),explanation=el('p');
  reading.setAttribute('role','status');
  const formula=el('p','moire-formula','L / a = 1 / [2 sin(θ / 2)]');
  reading.append(number,explanation,formula);

  const plate=moirePlate(model,svg,{slider,layers,value,number,explanation,formula});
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
  document.body.append(dialog);
  dialog.onclose=()=>dialog.remove();
  dialog.showModal();
}
