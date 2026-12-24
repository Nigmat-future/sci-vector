import { $,S,el,sym,input,select,field,button,root,current,note,request,work } from './ui.js';
import { atlas,parsed } from './stage.js';
import { player } from './player.js';

export function unfold(area,submit,files,deliver){
  const groups=current().filter(o=>!o.hidden&&o.id!=='ppt-background'&&
    !['ground','background'].includes(o.role)&&o.visible_count>=2&&o.visible_count<=1024&&!o.text.length);
  if(!groups.length){
    area.append(el('p','hint','Select a visible group of 2 to 1,024 vector shapes without text. Each shape will get its own place on the plate.'));
    submit.disabled=true;
    return;
  }
  const group=select(groups.map(o=>[o.id,(o.label||o.id)+' · '+o.visible_count+' shapes']));
  const title=input('text','',{maxLength:120});
  const folio=input('text','',{maxLength:42,placeholder:'Optional'});
  const controls=el('div','plate-controls');
  const proof=$('proof');
  const formats=el('div','formats');
  const choices=new Map();
  let playback=null,version=0;
  function values(){
    return {only:[group.value],detail:{title:title.value,folio:folio.value}};
  }
  function close(){
    version++;
    playback?.restore();
    playback=null;
    controls.replaceChildren();
    controls.remove();
    proof.replaceChildren();
    proof.hidden=true;
    check.replaceChildren(sym('play'),'Preview animation');
    check.setAttribute('aria-label','Preview animation');
    check.title='Preview animation';
  }
  function invalidate(){
    close();
    files.replaceChildren();
  }
  function choose(){
    invalidate();
    const layer=S.layers.get(group.value);
    const receptor=atlas()?.number==='I'&&/^receptor-\d+$/.test(layer.id)&&/^Receptor \d+$/.test(layer.label);
    title.value=receptor?'A membrane receptor':(layer.label||layer.id).slice(0,120);
    folio.value=receptor?'Plate II':'';
  }
  const check=button('Preview animation',()=>{
    if(!proof.hidden){close();return}
    const currentVersion=++version;
    work('Arranging the individual shapes…',async()=>{
      const data=await request(root()+'/unfold',{expected:S.doc.revision,...values()});
      if(version!==currentVersion||!area.isConnected)return;
      const svg=parsed(data.svg);
      const layers=new Map(Array.from(svg.querySelectorAll(':scope > g'),g=>[g.id,g]));
      for(const node of svg.querySelectorAll('[id]'))node.removeAttribute('id');
      svg.setAttribute('aria-label',title.value||'Unfolded group');
      proof.replaceChildren(svg);
      proof.hidden=false;
      check.replaceChildren(sym('back'),'Back to the drawing');
      check.title='Back to the drawing';
      check.setAttribute('aria-label',check.title);
      $('viewport').after(controls);
      playback=player(controls,data.timeline,layers);
      if(matchMedia('(prefers-reduced-motion: reduce)').matches)playback.paint(4);
      else playback.toggle();
      controls.parentElement.scrollIntoView({block:'nearest'});
    });
  },'outlined wide','play');
  group.onchange=choose;
  title.oninput=folio.oninput=invalidate;
  choose();
  S.closePanel=close;
  for(const name of ['html','pptx','gif','mp4']){
    const enabled=input('checkbox','',{checked:name==='html'||name==='pptx'});
    enabled.onchange=()=>files.replaceChildren();
    choices.set(name,enabled);
    formats.append(field(name.toUpperCase(),enabled,'check'));
  }
  area.append(el('p','hint','Open a group into its individual shapes, then bring them back together. The original drawing stays intact.'),
    field('Group',group),field('Plate title',title),field('Plate number',folio),check,
    el('h3','','Animation files'),formats,
    el('p','hint','Both views are also saved as PNG and SVG. MP4 needs FFmpeg. Check imported details against the original artwork.'));
  submit.onclick=()=>{
    const formats=[...choices].filter(([,enabled])=>enabled.checked).map(([name])=>name);
    if(!formats.length){note('Choose an animation format.',true);return}
    return deliver({mode:'unfold',...values(),formats,width:1080,fps:30});
  };
}
