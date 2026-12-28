import { $,S,el,input,field,row,select,button,heading,root,request,work,note,current } from './ui.js';
import { player } from './player.js';
import { showSwarm } from './swarm.js';
import { showAgents } from './swarm-agents.js';
import { showLive, showRecording } from './live-swarm.js';
import { drawingCopy } from './swarm.js';
import { parsed,selectObjects } from './stage.js';
import { deliver } from './export.js';

// Many cursors on one canvas. Each is a separate session of the user's own client.
export function drawWithAgents(){
  const path=root(), expected=S.doc.revision;
  const { codex,claude }=S.catalog.swarm;
  return showLive({
    source:()=>drawingCopy($('art').firstElementChild),
    connections:{codex,claude},
    limit:{codex:32,claude:32},
    api:{
      current:()=>request(path+'/live'),
      begin:body=>request(path+'/live',{expected,...body}),
      events:(id,after)=>request('/api/live/'+id+'?after='+after),
      stop:id=>request('/api/live/'+id+'/stop',{}),
      discard:id=>request('/api/live/'+id+'/discard',{}),
      apply:id=>request('/api/live/'+id+'/apply',{}),
    },
    apply:async(doc)=>{
      if(root()!==path)return;
      await S.load(doc);
      selectObjects([]);  // Show the finished picture without hundreds of outlines.
    },
    quick:drawPanels,
  }).catch(error=>note(error.message,true));
}

function drawPanels(){
  const path=root(), expected=S.doc.revision;
  showAgents($('art').firstElementChild,{
    tools:S.catalog.items.map(o=>o.id),
    connections:S.catalog.swarm,
    ask:({data},signal,provider,instruction)=>request('/api/swarm/turn',{
      agent:data.agent,provider,instruction,draft:data.draft,
    },'json',signal),
    render:async(items,signal)=>({
      svg:parsed(await request(path+'/swarm',{expected,items,preview:true},'text',signal)),
    }),
    apply:async(results)=>{
      if(root()!==path||S.doc.revision!==expected)throw Error('Reopen the current figure first.');
      const items=results.flatMap(r=>r.items);
      const doc=await request(path+'/swarm',{expected,items,preview:false});
      await S.load(doc);
    },
  });
}

export async function motion(){
  const panel=heading('Motion','Sequence');
  const stamp=S.stamp;
  const saved=await request(root()+'/timeline');
  if(stamp!==S.stamp)return;
  const transport=el('div',''),summary=el('p','hint');
  const prompt=el('textarea');
  prompt.rows=2;prompt.maxLength=1600;
  prompt.placeholder='Highlight the first receptor, then highlight the second receptor';
  const accept=button('Save sequence',()=>save(timeline),'solid');
  const discard=button('Discard preview',()=>show(saved),'quiet');
  const decision=row(accept,discard);
  let timeline,preview;
  function show(value){
    preview?.restore();
    timeline=value;
    transport.replaceChildren();
    preview=player(transport,timeline);
    S.closePanel=preview.restore;
    const draft=timeline!==saved;
    decision.hidden=!draft;
    const n=Object.keys(timeline.tracks).length;
    summary.textContent=(draft?'Unsaved preview · ':'')+n+(n===1?' layer track.':' layer tracks.')+' Scrub to preview or press Play.';
    if(draft)preview.paint(0);
  }
  const generate=button('Preview sequence',()=>{
    if(!prompt.value.trim()){prompt.focus();return}
    return work('Planning the motion…',async()=>{
      const value=await request(root()+'/timeline/preview',{expected:S.doc.revision,prompt:prompt.value.trim()});
      if(stamp!==S.stamp)return;
      show(value);
      note('Check the preview before saving. Your saved sequence is unchanged.');
    });
  },'outlined wide');
  const live={label:'Draw with agents',open:()=>{
    if(S.preview)preview.restore();
    drawWithAgents();
  }};
  const agents=button(live.label,live.open,'outlined wide','pen');
  agents.setAttribute('aria-haspopup','dialog');
  const swarm=button('Cursor swarm',async()=>{
    if(S.preview)preview.restore();
    // A drawing made by live agents replays exactly as it was recorded.
    const recorded=await request(root()+'/recording').catch(()=>null);
    if(recorded){
      const before=recorded.session.base&&await request(root()+'/art?revision='+recorded.session.base,undefined,'text');
      return showRecording(recorded,before?drawingCopy(parsed(before)):undefined);
    }
    showSwarm($('art').firstElementChild,live);
  },'outlined wide','play');
  swarm.setAttribute('aria-haspopup','dialog');
  swarm.title='Replay the drawing with named cursors';
  panel.append(agents,swarm,transport,summary,field('Describe motion',prompt),generate,decision);
  show(saved);
  function save(value){
    return work('Saving the animation…',async()=>{
      await request(root()+'/timeline',{expected:S.doc.revision,timeline:value});
      if(S.stamp===stamp)S.open('motion');
      note('Motion saved with version '+S.doc.revision+'.');
    });
  }
  const choices=select([['reveal','Reveal layers in order'],['highlight','Highlight selection'],['move','Move and rotate selection']]);
  choices.id='sequence';
  const length=input('number',timeline.duration,{min:.5,max:3600,step:.1});
  const caption=input('text','',{placeholder:'Optional caption',maxLength:500});
  const x=input('number',Math.round(S.doc.width*.08)),y=input('number',0),rotation=input('number',0);
  const detail=el('div','');
  const targets=current().filter(o=>!o.hidden&&o.visible_count);
  function options(){
    detail.replaceChildren();
    if(choices.value!=='reveal'){
      length.value=4;
      detail.append(el('p','hint',targets.length?'Animate '+targets.length+' selected. Other layers stay still.':'Select the objects to animate.'));
      if(choices.value==='move')detail.append(row(field('Move right',x),field('Move down',y),field('Angle (°)',rotation)));
      detail.append(field('Caption',caption));
    }else length.value=timeline.duration;
  }
  choices.onchange=options;
  function apply(){
    const duration=+length.value;
    if(duration<.5||duration>3600){note('Use 0.5 to 3,600 seconds.',true);return}
    if(choices.value==='reveal'){
      return work('Adjusting timing…',async()=>{
        const template=await request(root()+'/timeline?reset=true');
        const ratio=duration/template.duration;
        for(const frames of Object.values(template.tracks))for(const k of frames)k.t=Math.min(duration,k.t*ratio);
        for(const cue of template.captions){cue.start*=ratio;cue.end=Math.min(duration,cue.end*ratio)}
        template.duration=duration;
        await request(root()+'/timeline',{expected:S.doc.revision,timeline:template});
        if(S.stamp===stamp)S.open('motion');
        note('Sequence saved with this version.');
      });
    }
    if(!targets.length){note('Select a visible layer.',true);return}
    const keys=choices.value==='move'?[{t:0},{t:duration,x:+x.value,y:+y.value,rotation:+rotation.value,ease:'ease-in-out'}]:
      [{t:0},{t:duration*.42,scale:1.18,ease:'ease-in-out'},{t:duration*.58},{t:duration,scale:1,ease:'ease-in-out'}];
    const tracks=Object.fromEntries(targets.map(o=>[o.id,keys]));
    const text=caption.value.trim();
    save({duration,tracks,captions:text?[{start:0,end:duration,text}]:[]});
  }
  panel.append(el('h3','','Edit sequence'),field('Action',choices),field('Duration (s)',length),detail,
    button('Replace sequence',apply,'outlined wide'),el('h3','','Export animation'));
  const formats=new Map();
  const grid=el('div','formats');
  for(const name of ['html','pptx','gif','mp4']){
    const check=input('checkbox','',{checked:name==='html'});
    formats.set(name,check);grid.append(field(name.toUpperCase(),check,'check'));
  }
  const width=input('number',960,{min:160,max:2560});
  const fps=input('number',24,{min:1,max:60});
  const more=el('details','settings');
  more.append(el('summary','','Video and GIF settings'),row(field('Width (px)',width),field('Frame rate (fps)',fps)),
    el('p','hint','MP4 requires FFmpeg. GIF supports up to 50 fps. Try HTML first for complex illustrations.'));
  const files=el('div','files');files.id='files';
  const submit=button('Export animation',()=>{
    const chosen=[...formats.keys()].filter(k=>formats.get(k).checked);
    if(!chosen.length){note('Choose an animation format.',true);return}
    deliver(files,{mode:'motion',timeline,formats:chosen,width:+width.value,fps:+fps.value});
  },'solid wide','download');
  submit.id='animate';
  panel.append(grid,more,submit,files);
}
