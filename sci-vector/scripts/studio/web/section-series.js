/* A fixed vesicle preset. Returning to the form preserves its draft and any pending copy. */
import {$,S,button,download,el,field,note,request,row,select,work} from './ui.js';

const cuts=[['shallow','Shallow'],['middle','Middle'],['deep','Deep']];
const styles=[['focused','Two-tone focus'],['original','Full colour'],['etched','Hatched detail']];
const hint=text=>el('p','hint',text);

export function sectionSeries(panel,custom,source,expected){
  const stamp=S.stamp,proof=$('proof'),base=source+'/study/sections/';
  const active=()=>stamp===S.stamp&&S.doc.revision===expected;
  const launch=button('Compare three vesicle cuts',()=>work('Rendering the vesicle…',open),'outlined wide','stack');
  const region=el('section'),files=new Map();
  region.hidden=true;
  panel.append(launch,region,custom);

  async function open(){
    const finish=select(styles),image=el('img'),board=el('div','va-viewer');
    const status=el('p','va-caption'),frames=new Map();
    const step=el('p','hint','Preparing the deep cut first…');
    const formats=row(...['PDF','SVG'].map(type=>button(type,()=>save(type.toLowerCase()),'outlined','download')));
    const slides=button('Three slides · PPTX',()=>save('pptx'),'solid wide','download');
    const back=button('Back to custom study',close,'quiet wide','back');
    const tabs=cuts.map(([key,label])=>button(label,()=>show(key),'outlined'));
    const strip=row(...tabs);
    let selected='deep',style='focused';
    strip.style.justifyContent='center';
    strip.style.paddingBottom='8px';
    strip.setAttribute('role','group');
    strip.setAttribute('aria-label','Cut offset');
    status.setAttribute('aria-live','polite');
    step.setAttribute('role','status');
    board.append(image,status,strip);
    region.replaceChildren(el('h3','','Vesicle in section'),
      hint('A fixed schematic with one camera and light. The offsets describe cut depth in model units. They do not indicate time.'),
      field('Rendering style',finish),step,el('h3','','Current cut · 183 mm'),formats,slides,
      hint('The slides include editable shapes, labels and speaker notes.'),back);

    function close(){
      proof.hidden=true;proof.classList.remove('va-proof');proof.replaceChildren();
      region.hidden=true;region.replaceChildren();launch.hidden=custom.hidden=false;
      S.preview=false;S.closePanel=null;
      if(active())launch.focus({preventScroll:true});
    }
    function lock(value){
      for(const control of [finish,...formats.children,slides,back])control.disabled=value;
    }
    function show(key){
      const frame=frames.get(key);
      if(!frame)return;
      selected=key;
      const label=cuts.find(([id])=>id===key)[1];
      const offset=frame.offset>0?'+'+frame.offset:String(frame.offset).replace('-','−');
      image.alt=label+' vesicle cut with 3× detail. '+frame.status+'.';
      image.src=frame.preview;
      status.textContent=label+' cut · '+offset+' · '+frame.status;
      tabs.forEach((tab,i)=>{
        const id=cuts[i][0],pressed=key===id;
        tab.disabled=!frames.has(id);
        tab.className=pressed?'solid':'outlined';
        tab.setAttribute('aria-pressed',String(pressed));
      });
      step.textContent=frames.size<3?'Preparing cuts · '+frames.size+' of 3 ready':
        frame.marker_source_xy?'The dot marks the exposed part of cargo 06 in the 3× detail.':
        frame.visible_pixels?'The dot needs a clear area inside the observation field.':
        'The circle keeps the same field. Cargo 06 is hidden, so the detail has no dot.';
    }
    function save(type){
      const asset=type==='pptx'?'deck':selected;
      const key=style+'/'+asset;
      const name=asset==='deck'?'vesicle-sections.pptx':'vesicle-'+asset+'.'+type;
      work('Preparing '+name+'…',async()=>{
        lock(true);
        try{
          if(!files.has(key))files.set(key,(await request(base+'deliver',{expected,asset,finish:style})).files);
          if(active())await download(files.get(key)[name],name);
        }catch(error){files.delete(key);throw error}
        finally{lock(false)}
      });
    }
    finish.onchange=()=>work('Applying the new style…',async()=>{
      lock(true);
      try{
        const result=await request(base+'draw',{expected,finish:finish.value});
        if(!active())return;
        style=result.finish;
        for(const frame of result.frames)frames.set(frame.name,frame);
        show(selected);
      }finally{finish.value=style;lock(false)}
    });

    lock(true);
    launch.hidden=custom.hidden=true;region.hidden=false;
    S.closePanel=close;
    try{
      // Show the first completed view while the worker calculates the remaining cuts.
      for(const cut of ['deep','shallow','middle']){
        const result=await request(base+'draw',{expected,finish:style,cut});
        if(!active())return;
        frames.set(cut,result.frames[0]);
        show(selected);
        if(cut==='deep'){
          S.preview=true;
          proof.classList.add('va-proof');proof.replaceChildren(board);proof.hidden=false;
          if(matchMedia('(max-width:860px)').matches)$('viewport').scrollIntoView({block:'start'});
          else tabs[2].focus({preventScroll:true});
        }
      }
      lock(false);
      note('All three sections are ready. The project drawing is unchanged.');
    }catch(error){
      if(active())close();
      throw error;
    }
  }
}
