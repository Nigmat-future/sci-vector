/* Show the visible artwork and final-size type before creating a delivery. */
import { $,S,button,el,request,root,work } from './ui.js';
import { hint,preview } from './plates-common.js';

export function measureDelivery(only=[]){
  return request(root()+'/delivery-preview',{expected:S.doc.revision,only});
}

export function printDefaults(data,fallback){
  const width=data.layout_width_mm;
  const profiles=[...S.catalog.profiles];
  const saved={...profiles[0],id:'custom',label:width?'Saved layout · '+width+' mm':'Custom width',width_mm:width??85};
  profiles.push(saved);
  const id=width===89?'nature-single':width===183?'nature-double':width?'custom':fallback;
  return {profiles,id};
}

const number=value=>String(+value.toFixed(2));
export function sizeNote(data,width=data.width_mm){
  if(!Number.isFinite(width)||width<=0)return 'Enter a positive print width.';
  const factor=width/data.width_mm;
  const range=(lo,hi)=>{
    const a=number(lo*factor),b=number(hi*factor);
    return (a===b?a:a+'–'+b)+' pt';
  };
  const details=[number(width)+' × '+number(data.height_mm*factor)+' mm'];
  if(data.min_letter_pt!=null)details.push('Panel letters '+range(data.min_letter_pt,data.max_letter_pt));
  details.push(data.min_font_pt==null?'No visible text':'Type '+range(data.min_font_pt,data.max_font_pt));
  return details.join(' · ');
}

export const printCopy=()=>'The print PPTX contains editable shapes and has no checkout. Use the full Editable figure to merge PowerPoint changes later.'+
  (S.doc.native?' Print files use the extracted drawing. Check for missing photos, charts and effects.':'');

export function exportPreview(area,data,options){
  const stage=preview(),size=hint(''),warning=hint(''),selection=!!options().only?.length;
  const printing=options().mode==='print';
  const kind=printing?'Print size':selection?'Cropped selection':S.doc.native?'Original slide':
    data.layout_width_mm?'Saved layout':data.poster?'Poster size':'Presentation size';
  const label='Preview export';
  let sequence=0;
  function clear(){
    sequence++;stage.clear();
    toggle.lastChild.nodeValue=label;
    toggle.title=label;toggle.setAttribute('aria-label',label);
  }
  function update(){
    clear();
    const width=printing?options().paper.width_mm:data.width_mm;
    size.textContent=sizeNote(data,width);
    const warnings=[];
    if(data.layout_width_mm&&Math.abs(width-data.layout_width_mm)>.001){
      warnings.push('Saved layout '+data.layout_width_mm+' mm. Type scales with the page.');
    }
    if(data.min_font_pt!=null&&data.min_font_pt*width/data.width_mm<1){
      warnings.push(printing?'Publication export requires at least 1 pt type.':'PowerPoint rounds type below 1 pt up to 1 pt.');
    }
    warning.hidden=!warnings.length;warning.textContent=warnings.join(' ');
  }
  const toggle=button(label,()=>{
    if(!$('proof').hidden){clear();return}
    const token=++sequence;
    work('Preparing the export preview…',async()=>{
      const body={expected:S.doc.revision,...options()};
      const svg=await request(root()+'/delivery-preview?artwork=true',body,'text');
      if(token!==sequence||!toggle.isConnected)return;
      stage.svg(svg,'Export preview · '+kind);
      const back='Back to drawing';
      toggle.lastChild.nodeValue=back;
      toggle.title=back;toggle.setAttribute('aria-label',back);
    });
  },'outlined wide','eye');
  size.setAttribute('aria-live','polite');
  S.closePanel=clear;
  area.append(el('h3','',kind),size,warning,toggle);
  update();
  return update;
}
