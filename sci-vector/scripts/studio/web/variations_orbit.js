import {button,el,field,input,note,row,select,work} from './ui.js';
import {check,details,hint,links} from './variations.js';

const num=(value,min,max,step=1)=>input('number',value,{min,max,step});
const round=value=>Math.round(value*1000)/1000;
const read=n=>n.valueAsNumber;

function chapters(recipe,keys,saved){
  const list=el('div','va-chapters'),entries=[];
  const buttonAdd=button('Add chapter',()=>add({}),'outlined wide');
  const block=details('Narrated sequence',hint('Add keyframes in reading order. Each chapter follows an object ID, zooms in and shows a caption. The ZIP includes a separate 2D timeline and static plates.'),list,buttonAdd);
  function add(data){
    const line=el('fieldset','va-chapter');
    const target=select(recipe.items.filter(o=>o.visible).map(o=>[o.id,o.label+' · '+o.id]),data.target);
    const key=num(data.key||Math.min(entries.length+1,read(keys)),1,read(keys));
    const zoom=num(data.zoom||1.8,1,6,0.1),seconds=num(data.seconds||3,1,30,0.1);
    const caption=input('text',data.caption||'',{maxLength:500,required:true});
    const entry={line,key,read:()=>({key:read(key),target:target.value,caption:caption.value,zoom:read(zoom),seconds:read(seconds)})};
    const remove=button('Remove chapter',()=>{
      entries.splice(entries.indexOf(entry),1);line.remove();buttonAdd.disabled=false;
      block.dispatchEvent(new Event('change',{bubbles:true}));
    },'quiet','delete');
    line.append(field('Target object',target),row(field('Key no.',key),field('Zoom ×',zoom),field('Seconds',seconds)),field('Caption',caption),remove);
    list.append(line);entries.push(entry);
    buttonAdd.disabled=entries.length>=12;
    block.dispatchEvent(new Event('change',{bubbles:true}));
  }
  if(Array.isArray(saved))for(const cue of saved.slice(0,12))add(cue);
  if(entries.length)block.open=true;
  return {block,value:()=>entries.map(o=>o.read()),resize:()=>{for(const o of entries)o.key.max=read(keys)}};
}

function viewer(data,show,close){
  const box=el('div','va-viewer');
  const frame=new Image();
  const caption=el('p','va-caption');
  const slider=input('range',1,{min:1,max:data.images.length});
  slider.setAttribute('aria-label','Orbit frame');
  const pause=button('Play',toggle,'quiet','play');
  let slot=0,timer=null;
  function stop(){
    clearInterval(timer);timer=null;
    pause.textContent='Play';pause.setAttribute('aria-label','Play');
  }
  function paint(){
    const i=data.order[slot],item=data.frames[i-1];
    frame.src=data.images[i-1];frame.alt='Preview frame '+i;slider.value=i;
    const detail=['Frame '+i+' / '+data.images.length,'Camera '+round(item.azimuth)+'°','Light '+round(item.light)+'°'];
    if(item.offset!==null)detail.push('Section '+round(item.offset));
    if(item.edge)detail.push('Check edges');
    if(Object.keys(item.issues).length)detail.push('Inspect '+Object.keys(item.issues).join(', '));
    caption.textContent=detail.join(' · ');
  }
  function toggle(){
    if(timer!==null)return stop();
    pause.textContent='Pause';pause.setAttribute('aria-label','Pause');
    timer=setInterval(()=>{slot=(slot+1)%data.order.length;paint()},1000/data.fps);
  }
  function seek(i){
    stop();slot=data.order.indexOf(i);paint();show(box);
  }
  slider.oninput=()=>seek(read(slider));
  box.append(frame,caption,row(pause,slider,button('Close preview',close,'quiet','close')));
  seek(1);
  return {seek,stop};
}

function checks(data,seek){
  const block=el('div','va-checks');
  const flags=data.frames.filter(f=>f.edge||Object.keys(f.issues).length||f.key_check?.changed_flags);
  block.append(el('h3','','Frame checks · '+flags.length+' / '+data.frames.length));
  if(data.always_hidden.length)block.append(el('p','va-risk','Hidden throughout · '+data.always_hidden.join(', ')));
  const tiny=data.never_clear.filter(k=>!data.always_hidden.includes(k));
  if(tiny.length)block.append(hint('Always small or hidden · '+tiny.join(', ')));
  const keys=el('div','va-jump');
  for(const i of data.keys)keys.append(button('Key '+i,()=>seek(i),'quiet'));
  block.append(keys);
  if(flags.length){
    const list=el('div','va-ids');
    for(const row of flags){
      const text=Object.entries(row.issues).map(([id,why])=>id+' '+why);
      if(row.edge)text.unshift('Check edges');
      if(row.key_check?.changed_flags)text.push('export differs');
      list.append(button('Frame '+row.frame+' · '+text.join(', '),()=>seek(row.frame),'va-flag'));
    }
    block.append(list);
  }else block.append(hint('No visibility or edge flags at this sampling quality.'));
  const keysReport=data.frames.filter(f=>f.key_check);
  if(keysReport.length){
    const rows=keysReport.map(f=>{
      const key=f.key_check;
      const issues=Object.entries(key.issues).map(([id,why])=>id+' '+why);
      const precision=' · '+key.preview_marks+' → '+key.export_marks+' marks';
      return button('Frame '+f.frame+precision+(key.edge?' · edge':'')+(issues.length?' · '+issues.join(', '):''),()=>seek(f.frame),'va-flag');
    });
    block.append(details('Playback and exported keys',hint('Playback → export marks. Flags on these rows describe exported keys. Inspect the native slides for the final contours.'),...rows));
  }
  return block;
}

export function orbit({panel,recipe,post,show,hide,active,replay}){
  const saved=replay?.plan||{};
  const moves=[['camera','Camera azimuth'],['light','Light azimuth'],
    ...recipe.cuts.map((_,i)=>['cut'+i,'Section '+(i+1)+' offset'])];
  const mode=select(moves,saved.cut_to!=null?'cut'+(saved.cut_plane-1):saved.light_turn?'light':'camera');
  const ends=el('div');
  const frames=num(saved.frames||12,3,96),keys=num(saved.keys||3,2,12),time=num(2,0.1,190,0.1);
  time.step='any';
  const duration=hint('');
  const size=num(saved.size||720,240,1200);
  const mp4=check('Also render a silent MP4 with ffmpeg',saved.mp4);
  const linear=check('Constant travel speed',saved.linear);
  const quality=select([['mixed','Draft playback · full keys'],['draft','Draft throughout'],['full','Full quality throughout']],saved.full?'full':saved.draft?'draft':'mixed');
  quality.setAttribute('aria-label','Quality');
  mode.setAttribute('aria-label','Movement');
  const story=chapters(recipe,keys,replay?.story);
  const form=el('div');
  const proof=el('div'),result=el('div');
  let from,to,version=0,player,latest;
  const clear=()=>{player?.stop();hide()};
  function reset(){
    version++;clear();latest=null;
    result.replaceChildren();proof.replaceChildren();
    keys.max=Math.min(12,read(frames));story.resize();
    const {fps,length}=timing();
    duration.textContent=Number.isFinite(fps)?length+' playback frames · '+fps+' fps · '+round(length/fps)+' s at the nearest available rate. Illustrative time only.':'Enter a duration.';
  }
  function limits(data={}){
    const cut=mode.value.startsWith('cut'),max=cut?10000:360;
    const start=cut?data.cut_from??recipe.cuts[Number(mode.value.slice(3))]?.offset??0:recipe[mode.value]?.azimuth??0;
    const end=cut?data.cut_to??start-0.8:start+(mode.value==='light'?data.light_turn??90:data.turn??90);
    from=num(start,-max,max,'any');to=num(end,cut?-max:-720,cut?max:720,'any');
    ends.replaceChildren(row(field('Start'+(cut?'':' (°)'),from),field('End'+(cut?'':' (°)'),to)));
  }
  function timing(){
    const turn=read(to)-read(from);
    const loop=!mode.value.startsWith('cut')&&Math.abs(turn)===360;
    const length=loop?read(frames):read(frames)*2-2;
    return {length,fps:Math.max(1,Math.min(30,Math.round(length/read(time))))};
  }
  function params(){
    const model=structuredClone(recipe),kind=mode.value;
    const plan={frames:read(frames),keys:read(keys),fps:timing().fps,size:read(size),draft:quality.value==='draft',
      full:quality.value==='full',mp4:mp4.querySelector('input').checked,linear:linear.querySelector('input').checked};
    if(kind.startsWith('cut'))Object.assign(plan,{cut_plane:Number(kind.slice(3))+1,cut_from:read(from),cut_to:read(to)});
    else{
      model[kind].azimuth=read(from);
      plan[kind==='camera'?'turn':'light_turn']=read(to)-read(from);
    }
    return {recipe:model,plan,story:story.value()};
  }
  function run(deliver){
    const now=version;
    if(Array.from(form.querySelectorAll('input')).some(i=>!i.reportValidity()))return;
    const body=params();
    if(!Number.isFinite(body.plan.fps))return;
    player?.stop();
    work('Checking the orbit…',async()=>{
      if(!latest){
        const data=await post('draw',body);
        if(!active()||now!==version)return;
        latest={...data,fps:body.plan.fps};
        player=viewer(latest,show,clear);
        proof.replaceChildren(checks(latest,player.seek));
      }else player.seek(1);
      if(!deliver)return;
      const output=await post('deliver',body);
      if(!active()||now!==version)return;
      proof.replaceChildren(checks(output.report,player.seek));
      links(result,output,'Orbit',[['index.html','HTML'],['orbit.gif','GIF'],['keyframes.pptx','PPTX'],['orbit.mp4','MP4'],['playback.json','Recipe']]);
      result.append(hint('The ZIP includes per-key static files and spatial recipes.'+(body.story.length?' Play story/animation.html to show the narrated sequence.':'')));
      note('Orbit saved. Review flagged frames before sharing.');
    });
  }
  limits(saved);
  if(saved.fps)time.value=timing().length/saved.fps;
  mode.onchange=()=>{limits();reset()};
  form.append(field('Movement',mode),ends,row(field('Samples',frames),field('Keys',keys),field('Seconds',time)),duration,
    row(field('Long edge (px)',size),field('Quality',quality)),linear,mp4,story.block);
  form.oninput=reset;form.onchange=reset;
  panel.append(form,button('Preview orbit',()=>run(false),'solid wide','play'),
    hint('Preview uses draft geometry. A full turn omits the repeated endpoint. Partial sweeps return through interior frames.'),
    proof,button('Prepare Orbit files',()=>run(true),'outlined wide','download'),result);
  reset();
  return clear;
}
