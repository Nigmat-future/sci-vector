import { S,el,input,select,field,button,heading,row,request } from './ui.js';

const categories={cells:'Cells',botany:'Botany',organelles:'Organelles',ultrastructure:'Ultrastructure',tissues:'Tissues',
  anatomy:'Anatomy',molecules:'Molecules',labware:'Labware',instruments:'Equipment',physics:'Physics'};
const styles=[['atlas','Atlas'],['flat','Flat'],['ink','Ink'],['wash','Wash'],['relief','Relief']];
const remembered={query:'',category:'',style:'atlas',detail:'2'};
const cache=new Map();
async function load(img,key,style,detail){
  const id=key+'-'+style+'-'+detail;
  if(!cache.has(id)){
    const blob=await request('/api/icons/'+key+'?style='+style+'&detail='+detail,undefined,'blob');
    if(!img.isConnected)return;
    cache.set(id,URL.createObjectURL(blob));
    if(cache.size>110){const first=cache.keys().next().value;URL.revokeObjectURL(cache.get(first));cache.delete(first)}
  }
  img.src=cache.get(id);
}
export function components(){
  const box=heading('Library','Illustrations');
  const search=input('search',remembered.query,{placeholder:'Search the collection'});
  search.setAttribute('aria-label','Search illustrations');
  const type=select([['','All subjects'],...Object.entries(categories)],remembered.category);
  const style=select(styles,remembered.style);
  const detail=select([['1','Low'],['2','Medium'],['3','High']],remembered.detail);
  const list=el('div','catalog');
  const text=input('text','',{placeholder:'Enter a label',maxLength:512});
  text.setAttribute('aria-label','New label');
  box.append(row(text,button('Add label',()=>{
    if(!text.value.trim()){text.focus();return}
    S.change('/add',{item:{key:'text',text:text.value}},'figure');
  },'outlined')),el('hr'),search,row(field('Subject',type),field('Style',style),field('Detail',detail)),list);
  const observer=new IntersectionObserver(entries=>{
    for(const e of entries)if(e.isIntersecting){
      const img=e.target;observer.unobserve(img);
      load(img,img.dataset.item,style.value,detail.value).catch(()=>{img.alt='Preview unavailable'});
    }
  },{rootMargin:'220px'});
  S.closePanel=()=>observer.disconnect();
  function refresh(){
    observer.disconnect();
    list.replaceChildren();
    Object.assign(remembered,{query:search.value,category:type.value,style:style.value,detail:detail.value});
    for(const motif of S.catalog.items){
      if(type.value&&type.value!==motif.category)continue;
      if(!(motif.id+motif.zh+motif.label).toLowerCase().includes(search.value.toLowerCase().trim()))continue;
      const b=button(motif.label,()=>S.change('/add',{item:{key:motif.id,style:style.value,detail:+detail.value}},'figure'),'motif');
      b.dataset.key=motif.id;
      b.title=motif.label;
      const img=new Image();img.dataset.item=motif.id;img.alt='';
      b.prepend(img);list.append(b);observer.observe(img);
    }
    if(!list.children.length)list.append(el('p','hint','No illustrations match your search.'));
  }
  search.oninput=refresh;type.onchange=refresh;style.onchange=refresh;detail.onchange=refresh;
  refresh();
}
