import {S,button,el,note,request,root,work} from './ui.js';

// A real modal isolates rotation and the keyboard from edits on the source slide.
async function openCrystal(options={}){
  const {mount}=await import('./crystal/viewer.js');
  const frame=el('dialog');
  frame.setAttribute('aria-label','Crystal drawing');
  frame.style.cssText='padding:0;border:0;max-width:none;max-height:none;width:100%;height:100%;background:#fcfcf8;overscroll-behavior:contain';
  const host=el('div');
  frame.append(host);
  const close=()=>{frame.close();frame.remove();};
  let saving=false;
  frame.addEventListener('keydown',e=>e.stopPropagation());
  frame.addEventListener('cancel',e=>{if(saving)e.preventDefault();});
  frame.addEventListener('close',()=>frame.remove());
  mount(host,{...options,fetchCod:(id,signal)=>request('/api/crystals/cod/'+id,undefined,'text',signal),close:()=>{if(!saving)close();},create:async record=>{
    if(saving)return;
    saving=true;
    try{
      const saved=await request('/api/crystals/draw',{...record,...options.lineage});
      close();
      await S.load(saved,'figure');
      note('New crystal project saved. Change the style and angle from Crystal settings.');
    }finally{saving=false;}
  }});
  document.body.append(frame);
  frame.showModal();
}

export function crystalInput(){
  return button('Crystal structure · CIF',()=>work('Opening the crystal viewer…',()=>openCrystal()),'outlined wide','stack');
}

export async function localCore(file){
  // Do not send PDBx coordinates through the crystal reader. Some databases use
  // the same .cif suffix for both formats. The dedicated picker also handles
  // files whose first coordinates appear beyond this short probe.
  const first=await file.slice(0,1024*1024).text();
  if(!/^\s*_atom_site_(label|fract_[xyz])(?:\s|$)/im.test(first))return false;
  const {fileText}=await import('./crystal/viewer.js');
  await openCrystal({initial:await fileText(file)});
  return true;
}

export function crystalControls(panel){
  const box=el('details','settings');
  box.open=true;
  box.append(el('summary','','Crystal settings'),
    el('p','hint','Rebuild from the saved CIF. Manual edits stay in this project.'),
    button('Change crystal style or view',()=>work('Reading saved crystal coordinates…',async()=>{
      const lineage={parent:S.doc.key,expected:S.doc.revision};
      const data=await request(root()+'/crystal?expected='+lineage.expected);
      await openCrystal({initial:data.cif,settings:data.settings,lineage});
    }),'wide outlined','next'));
  for(const item of S.doc.warnings)box.append(el('p','hint',item));
  panel.append(box);
}
