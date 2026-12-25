/* Finished 2.5D illustrations. A picture stands for each one until it is drawn on this computer. */
import { S,button,el,note,request,work } from './ui.js';

export async function openIllustration(name,title){
  const result=await request('/api/illustrations/draw',{name});
  S.welcome=false;
  await S.load(result,'figure');
  note(title+'. Schematic illustration. Every part is a group you can move and recolor.');
}
export async function gallery(){
  const items=await request('/api/illustrations');
  const dialog=el('dialog','gallery');
  dialog.setAttribute('aria-label','2.5D illustrations');
  const header=el('header');
  header.append(el('h2','','2.5D illustrations'),button('Close',()=>dialog.close(),'quiet','close'));
  const grid=el('div','gallery-grid');
  for(const {name,title,note:line} of items){
    const card=button(title,()=>{
      dialog.close();
      work('Drawing '+title.toLowerCase()+'…',()=>openIllustration(name,title));
    },'gallery-card');
    const img=new Image();
    img.src='/assets/illustrations/'+name+'.webp';img.alt='';img.width=560;img.height=420;
    card.replaceChildren(img,el('strong','',title),el('small','',line));
    grid.append(card);
  }
  dialog.append(header,
    el('p','hint','Choose one to draw it on this computer. It takes a minute or two and opens as a new project. Shapes, colours and counts are schematic.'),grid);
  dialog.onclose=()=>dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
}
