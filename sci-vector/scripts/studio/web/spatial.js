/* Spatial edits rebuild from the recipe. A projected version remains independent. */
import { S,button,el,field,input,request,root,row,select,svg as shape } from './ui.js';
import { parsed } from './stage.js';

const finishes='gouache porcelain nacre paper etching cyanotype stipple gilt halo lacquer woodcut contour'.split(' ')
  .map(v=>[v,v[0].toUpperCase()+v.slice(1)]);
const payload=data=>new Blob([JSON.stringify(data)],{type:'application/octet-stream'});
const number=value=>Math.round(value*1000)/1000;

export async function spatial(starting){
  const projectUrl=root(),baseRevision=S.doc.revision,baseKey=S.doc.key;
  const [examples,recovery]=await Promise.all([request('/api/spatial/examples'),request(projectUrl+'/recovery')]);
  const simple=structuredClone(examples.cell);
  simple.title='New scene';
  simple.items=[{...simple.items[0],id:'part-1',label:'Ellipsoid',wall:0,radii:[2.7,2.3,2.7]}];
  simple.cuts=[];simple.light.ground=-2.7;
  examples.new=simple;
  if(S.doc.scene){
    const original=await request(root()+'/scene?spatial=true');
    if(original)examples.original=original;
  }
  const dialog=el('dialog','spatial');
  dialog.setAttribute('aria-label','2.5D scene editor');
  const header=el('header'),body=el('div','sp-body'),side=el('div','sp-controls');
  const view=el('div','sp-view'),canvas=el('div','sp-canvas'),status=el('p','sp-status');
  status.setAttribute('role','status');
  const menu=select(Object.entries(examples).map(([k,v])=>[k,k==='original'?'Original scene':v.title]),
                    Object.hasOwn(examples,starting)?starting:examples.original?'original':'cell');
  menu.setAttribute('aria-label','Starting scene');
  const close=button('Close',finish,'quiet','close');
  const save=button('Create new figure',()=>create(data),'solid');
  const download=button('Save recipe',()=>{
    const a=el('a');
    a.href=URL.createObjectURL(payload(data));a.download='scene.json';
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  },'quiet','download');
  const reset=button('Reset',()=>restore(examples[current]),'quiet');
  header.append(el('h2','','2.5D scene'),menu,reset,download,save,close);
  const undo=button('Undo spatial edit',()=>move(-1),'icon','undo');
  const redo=button('Redo spatial edit',()=>move(1),'icon','redo');
  const recover=button('Restore draft',restoreDraft,'quiet');
  const replace=button('Save instead',()=>{
    if(!confirm('Replace this scene’s saved draft with your current edits?'))return;
    track.recovered=true;recover.hidden=replace.hidden=true;track.unsaved=false;
    queueSave(JSON.stringify(data));flush();
  },'quiet');
  const compare=button('Compare',compareArt,'quiet','compare');
  const stop=button('Cancel preview',cancel,'quiet','close');
  const saved=el('small','sp-autosave');
  const toolbar=el('div','sp-toolbar');
  const guidance=el('p','sp-guidance');
  const targetName=el('span','sp-target');
  const before=el('div','sp-before'),pictures=el('div','sp-pictures');
  before.hidden=true;
  pictures.append(before,canvas);
  toolbar.append(undo,redo,compare,recover,replace,stop,saved,targetName);
  view.append(toolbar,pictures,status,guidance);
  body.append(view,side);dialog.append(header,body);
  let data,item,axes,layers=new Map(),localAxes=new Map(),tab='Camera',timer,stamp=0,running=false,queued=false,drag,creating=false;
  let draftTimer,serial=Promise.resolve(),writer,controller,quality=false,loading=false;
  let current=menu.value,track;
  const tracks=new Map(),tokens=new Map(Object.entries(recovery).map(([k,v])=>[k,v.token]));
  const controls=el('div','sp-fields'),tabs=el('div','sp-tabs');
  const choices=['Camera','Section','Light','Object'];
  for(const name of choices)tabs.append(button(name,()=>show(name)));
  const issues=el('section','sp-issues');
  issues.hidden=true;
  issues.setAttribute('aria-label','Visibility check');
  side.append(tabs,issues,controls);
  document.body.append(dialog);
  dialog.onclose=()=>{cancel();dialog.remove()};
  dialog.oncancel=e=>{e.preventDefault();finish()};
  dialog.onkeydown=e=>{
    if(creating||loading||!(e.ctrlKey||e.metaKey)||e.target.closest('textarea,input:not([type=range])'))return;
    const key=e.key.toLowerCase();
    if(key==='z'||key==='y'){
      e.preventDefault();move(key==='y'||e.shiftKey?1:-1);
    }
  };
  dialog.showModal();
  menu.onchange=()=>{flush();load(menu.value)};
  load(menu.value);

  async function studioTool(section){
    if(creating||loading)return;
    const recipe=structuredClone(data);
    await finish();
    if(dialog.open)return;
    S.variationRecipe=recipe;
    S.open(section);
  }
  async function finish(){
    if(creating||loading)return;
    flush();
    header.inert=body.inert=true;
    await serial;
    header.inert=body.inert=false;
    if([...tracks.values()].some(t=>t.error||t.unsaved)&&!confirm('There are unsaved changes. Close anyway? Choose Cancel to save your recipe first.'))return;
    dialog.close();
  }
  function flush(){
    clearTimeout(draftTimer);
    if(!writer)return;
    const {key,entry,recipe}=writer;
    writer=null;
    serial=serial.then(async()=>{
      try{
        const result=await request(projectUrl+'/recovery/'+key,payload({
          revision:baseRevision,token:tokens.get(key)||'',recipe:JSON.parse(recipe)
        }));
        tokens.set(key,result.token);
        entry.error='';
      }catch(err){entry.error=err.message}
      if(track===entry&&!writer){
        saved.textContent=entry.error?'Draft not saved':'Draft saved';
        saved.title=entry.error;
        if(entry.error)message(entry.error,true);
      }
    });
  }
  function load(key){
    current=key;
    if(!tracks.has(key))tracks.set(key,{frames:[JSON.stringify(examples[key])],cursor:0});
    track=tracks.get(key);
    data=JSON.parse(track.frames[track.cursor]);
    item=data.items[0];axes=null;layers.clear();canvas.replaceChildren();before.hidden=true;
    targetName.textContent='';compare.setAttribute('aria-pressed','false');
    saved.textContent=track.error?'Draft not saved':'';
    recover.hidden=!recovery[key]||track.recovered;
    replace.hidden=!track.unsaved;
    recover.title=recover.hidden?'':recovery[key].title+' · v'+recovery[key].revision;
    for(const opt of menu.options)if(recovery[opt.value]&&!opt.text.endsWith(' •'))opt.text+=' •';
    guidance.textContent=key==='original'&&baseRevision>1?
      'Rebuilding uses the original recipe. Changes to flat layers in v'+baseRevision+' stay in the current project. Compare before creating a copy.':
      'Drag a part to move it. New figures open separately. A dot marks a saved draft.';
    guidance.classList.toggle('sp-warning',key==='original'&&baseRevision>1);
    show('Camera');update(0);
  }
  async function restoreDraft(){
    const key=current;
    loading=true;header.inert=body.inert=true;
    try{
      const result=await request(projectUrl+'/recovery/'+key);
      tokens.set(key,result.token);
      track.recovered=true;recover.hidden=replace.hidden=true;track.unsaved=false;
      restore(result.recipe);
    }catch(err){message(err.message,true)}
    finally{loading=false;header.inert=body.inert=false}
  }
  function snapshot(coalesce){
    const recipe=JSON.stringify(data);
    if(recipe!==track.frames[track.cursor]){
      if(!coalesce||!track.merging)track.cursor++;
      track.frames.splice(track.cursor,Infinity,recipe);
      if(track.frames.length>40){track.frames.shift();track.cursor--}
      track.merging=coalesce;
      queueSave(recipe);
    }
    undo.disabled=track.cursor===0;
    redo.disabled=track.cursor===track.frames.length-1;
  }
  function queueSave(recipe){
    if(!recover.hidden){
      track.unsaved=true;replace.hidden=false;saved.textContent='Earlier draft kept';
      return;
    }
    writer={key:current,entry:track,recipe};
    saved.textContent='Saving…';
    clearTimeout(draftTimer);draftTimer=setTimeout(flush,340);
  }
  function move(by){
    const recipe=track.frames[track.cursor+by];
    if(recipe===undefined||creating||loading)return;
    track.merging=false;
    track.cursor+=by;
    queueSave(recipe);restore(JSON.parse(recipe));
  }
  function restore(recipe){
    data=structuredClone(recipe);
    item=data.items.find(o=>o.id===item?.id)||data.items[0];
    show(tab);update(0);
    if(!dialog.contains(document.activeElement))dialog.focus();
  }
  async function compareArt(){
    if(!before.hidden){before.hidden=true;compare.setAttribute('aria-pressed','false');return}
    const key=current;
    compare.disabled=true;
    try{
      const text=key==='original'?
        await request(projectUrl+'/art?revision='+baseRevision,undefined,'text'):
        (await request('/api/spatial/preview',payload(examples[key]))).svg;
      if(key!==current||!dialog.open)return;
      const svg=parsed(text);
      for(const n of svg.querySelectorAll('[id]'))n.removeAttribute('id');
      before.replaceChildren(svg,el('small','',key==='original'?'Current figure · v'+baseRevision:'Starting scene'));
      before.hidden=false;compare.setAttribute('aria-pressed','true');
    }catch(err){message(err.message,true)}
    finally{compare.disabled=false}
  }
  function message(text,failed=false){
    status.textContent=text;status.classList.toggle('error',failed);
  }
  function cancel(){
    stamp++;queued=false;clearTimeout(timer);controller?.abort();stop.hidden=true;
    message('Preview paused. Edit a value or choose Refresh to rebuild.');
    status.append(button('Refresh',()=>update(0),'quiet'));
  }
  function update(delay=145,full=false,coalesce=false){
    snapshot(coalesce);
    stamp++;quality=full;queued=false;
    clearTimeout(timer);
    save.disabled=true;stop.hidden=false;
    issues.hidden=true;
    canvas.querySelector('.sp-marker')?.remove();
    message('Updating the section…');
    timer=setTimeout(()=>preview(),delay);
  }
  async function preview(full=false){
    if(running){queued=true;return}
    const version=stamp;
    running=true;controller=new AbortController();
    try{
      const result=await request('/api/spatial/preview?draft='+!full,payload(data),'json',controller.signal);
      if(stamp!==version||!dialog.open||drag||creating)return;
      const svg=parsed(result.svg);
      layers.clear();
      localAxes=new Map(result.objects.map(p=>[p.item,p.drag]));
      for(const part of result.objects)for(const id of part.layers)layers.set(id,part.item);
      for(const g of svg.querySelectorAll('g')){
        const id=layers.get(g.id);
        if(id)g.dataset.object=id;
      }
      for(const node of svg.querySelectorAll('[id]'))node.removeAttribute('id');
      canvas.replaceChildren(svg);
      axes=result.axes;
      const warnings=result.visibility.issues;
      visibility(warnings);
      message((full?'Rendered · ':'Draft · ')+result.objects.length+(result.objects.length===1?' object':' objects')+
        (warnings.length?' · '+warnings.length+' hidden or too small':''));
      save.disabled=download.disabled=false;
    }catch(err){
      if(stamp===version)message(err.message,true);
    }finally{
      running=false;
      if(stamp===version){
        stop.hidden=true;
        if(!full&&quality&&!save.disabled&&dialog.open&&!drag&&!creating){
          timer=setTimeout(()=>{
            if(stamp!==version||!dialog.open||drag||creating)return;
            stop.hidden=false;message('Draft ready · refining light and shadows…');preview(true);
          },480);
        }
      }
      if(queued&&dialog.open){queued=false;clearTimeout(timer);preview()}
    }
  }
  function locate(issue){
    item=data.items.find(o=>o.id===issue.id);
    show('Object');
    canvas.querySelector('.sp-marker')?.remove();
    const [x,y]=issue.position,r=Math.min(data.w,data.h)*.025;
    const cx=Math.max(r,Math.min(data.w-r,x)),cy=Math.max(r,Math.min(data.h-r,y));
    const marker=shape('g',{class:'sp-marker','pointer-events':'none',fill:'none'});
    for(const [stroke,width] of [['white',5],['#A23219',2]]){
      marker.append(shape('circle',{cx,cy,r,stroke,'stroke-width':width,'vector-effect':'non-scaling-stroke'}));
    }
    canvas.firstElementChild.append(marker);
    message(issue.label+' · '+issue.id+((x<0||x>data.w||y<0||y>data.h)?' · outside the frame':
      issue.reason==='hidden'?' · hidden in this view':' · too small in this view'));
  }
  function visibility(warnings){
    issues.hidden=!warnings.length;
    issues.replaceChildren();
    if(!warnings.length)return;
    issues.append(el('strong','','Hidden or too small · '+warnings.length));
    for(const issue of warnings){
      const name=button(issue.label+' · '+issue.id,()=>locate(issue),'quiet','spot');
      const lift=button('Move to cut surface',()=>previewMove(issue),'quiet');
      lift.disabled=!data.cuts.length;
      if(lift.disabled)lift.title='Add a cut plane under Section first.';
      issues.append(row(name,lift));
    }
    if(!data.cuts.length)issues.append(el('p','hint','Add a plane under Section to move a part to it.'));
  }
  async function previewMove(issue){
    // Keep the preview separate from both the undo stack and the saved draft.
    clearTimeout(timer);stamp++;controller?.abort();stop.hidden=true;
    const review=el('dialog','sp-move');
    review.setAttribute('aria-label','Preview move to cut surface');
    const task=new AbortController(),message=el('p','','Finding space on the cut surface…');
    const actions=el('div','row'),pictures=el('div','sp-move-pair');
    const cancelMove=button('Cancel move',()=>review.close(),'quiet');
    actions.append(cancelMove);
    review.append(el('h2','',issue.label+' · '+issue.id),pictures,message,actions);
    document.body.append(review);
    review.onclose=()=>{task.abort();review.remove()};
    review.showModal();
    try{
      const result=await request('/api/spatial/surface?item='+encodeURIComponent(issue.id),payload(data),'json',task.signal);
      if(!review.open||!dialog.open)return;
      for(const [title,svg] of [['Current',canvas.firstElementChild.cloneNode(true)],['Proposed',parsed(result.svg)]]){
        const figure=el('figure');
        svg.querySelector('.sp-marker')?.remove();
        for(const node of svg.querySelectorAll('[id]'))node.removeAttribute('id');
        figure.append(svg,el('figcaption','',title));
        pictures.append(figure);
      }
      message.textContent='Move to plane '+result.plane+' in a new figure. Check this position before using it.'+
        (result.exempted?' This part will be exempt from cutting.':'')+
        (result.children?' Attached children will move with it.':'')+
        (result.visibility.message?' '+result.visibility.message:'');
      actions.append(button('Create moved copy',()=>{
        review.close();
        create(result.recipe);
      },'solid'));
    }catch(err){if(review.open)message.textContent=err.message}
  }
  async function create(recipe){
    creating=true;
    clearTimeout(timer);controller?.abort();stamp++;stop.hidden=true;
    dialog.setAttribute('aria-busy','true');
    header.inert=body.inert=true;
    message('Building editable curves…');
    try{
      flush();await serial;
      const parent=current==='original'?'&parent='+baseKey+'&revision='+baseRevision:'';
      const project=await request('/api/import?kind=json&name='+encodeURIComponent(recipe.title)+parent,payload(recipe));
      await S.load(project);
      dialog.close();
    }catch(err){message(err.message,true)}
    finally{header.inert=body.inert=false;creating=false;dialog.removeAttribute('aria-busy')}
  }
  function resettable(control,label,target,key){
    const start=examples[current],part=start.items.find(p=>p.id===item.id);
    const pairs=[[data,start],[data.camera,start.camera],[data.camera.target,start.camera.target],
                 [data.light,start.light],[item,part],[item.center,part?.center],[item.rotation,part?.rotation],[item.radii,part?.radii]];
    const source=data.cuts.includes(target)?start.cuts[data.cuts.indexOf(target)]:pairs.find(([o])=>o===target)?.[1];
    const value=source&&key in source?source[key]:target[key];
    const wrap=el('div','sp-resettable');
    const action=button('Reset '+label,()=>{
      target[key]=value;const top=controls.scrollTop;
      show(tab);controls.scrollTop=top;dialog.focus();update(0);
    },'icon','undo');
    action.removeAttribute('aria-label');
    action.append(el('span','sp-action-name','Reset '+label));
    action.title='Reset '+label+' to '+value;
    wrap.append(control,action);
    return wrap;
  }
  function range(label,target,key,min,max,step=1){
    const slider=input('range',target[key],{min:Math.min(min,target[key]),max:Math.max(max,target[key]),step});
    slider.value=target[key];
    const wrap=field(label,slider,'field sp-range');
    const output=el('output','',String(number(target[key])));
    slider.setAttribute('aria-label',label);
    let sliding=false;
    slider.onpointerdown=()=>{sliding=true};
    slider.oninput=()=>{target[key]=+slider.value;output.textContent=slider.value;update(100,false,sliding)};
    slider.onchange=()=>{track.merging=false;if(sliding)update(90,true);sliding=false};
    slider.onpointercancel=()=>{sliding=false;track.merging=false};
    wrap.append(output);
    return resettable(wrap,label,target,key);
  }
  function numeric(label,target,key,min=-10000){
    const v=input('number',number(target[key]),{min,max:10000,step:'any'});
    v.onchange=()=>{
      if(!v.value||!v.validity.valid){v.value=target[key];return}
      target[key]=+v.value;update();
    };
    return resettable(field(label,v),label,target,key);
  }
  function triple(label,p,min){
    return row(...['X','Y','Z'].map((axis,i)=>numeric(label+' '+axis,p,i,min)));
  }
  function check(label,value,action){
    const box=input('checkbox','',{checked:value});
    box.onchange=()=>{action(box.checked);show(tab);update()};
    return field(label,box,'check');
  }
  function color(label,o,key){
    const chip=input('color','#'+o[key]);
    chip.oninput=()=>{o[key]=chip.value.slice(1);update(145,false,true)};
    chip.onchange=()=>{track.merging=false};
    return resettable(field(label,chip),label,o,key);
  }
  function material(target,inherit=false){
    const list=select(inherit?[['','Scene finish'],...finishes]:finishes,target.finish||'');
    list.onchange=()=>{target.finish=list.value||null;update()};
    return resettable(field('Material',list),'Material',target,'finish');
  }
  function angles(target,low=-90){
    controls.append(range('Azimuth (°)',target,'azimuth',-180,180),
                    range('Elevation (°)',target,'elevation',low,90));
  }
  async function recommend(purpose){
    const version=++stamp;
    controller?.abort();clearTimeout(timer);queued=false;
    const task=new AbortController();
    controller=task;stop.hidden=false;save.disabled=true;issues.hidden=true;
    message('Comparing views and checking visibility…');
    try{
      const result=await request('/api/spatial/recommend?purpose='+purpose,payload(data),'json',task.signal);
      if(stamp!==version||!dialog.open)return;
      restore(result.recipe);
      targetName.textContent='Suggested view '+(result.selected+1)+' of '+result.views.length;
    }catch(err){
      if(stamp===version){message(err.message,true);stop.hidden=true;status.append(button('Refresh',()=>update(0),'quiet'))}
    }
  }
  function show(name){
    tab=name;
    canvas.querySelector('.sp-marker')?.remove();
    for(const b of tabs.children)b.setAttribute('aria-pressed',b.textContent===name);
    controls.replaceChildren();controls.scrollTop=0;
    const {camera,light,cuts,items}=data;
    if(tab==='Camera'){
      const purpose=select([['talk','Presentation'],['paper','Paper'],['cover','Cover']],track.purpose||'talk');
      purpose.setAttribute('aria-label','Intended use');
      purpose.onchange=()=>{track.purpose=purpose.value};
      controls.append(row(purpose,button('Suggest view',()=>recommend(purpose.value),'quiet','spot')));
      angles(camera);
      controls.append(range('Vertical span',camera,'span',1,30,0.1),triple('Aim',camera.target),
        material(data),check('Paper background',!!data.paper,v=>data.paper=v?'FCF8EF':null));
      if(data.paper)controls.append(color('Paper',data,'paper'));
      const overrides=items.filter(o=>o.finish).map(o=>o.id+' · '+o.finish);
      if(overrides.length)controls.append(el('p','hint','Object material overrides · '+overrides.join(', ')));
      controls.append(row(button('Editions',()=>studioTool('editions'),'outlined','compare'),
        button('Orbit',()=>studioTool('orbit'),'outlined','play')));
      const title=input('text',data.title,{maxLength:128});
      title.onchange=()=>{data.title=title.value.trim()||data.title;title.value=data.title;update()};
      controls.append(field('Figure title',title),
        el('p','hint','Schematic geometry in relative units. Saved recipes retain the camera and solids. Flat edits in other projects stay separate.'));
    }else if(tab==='Section'){
      controls.append(el('p','hint','A plane removes the side facing its normal. Add a second plane to open a wedge. Select Object to exempt a part.'));
      cuts.forEach((cut,i)=>{
        const remove=button('Remove plane',()=>{cuts.splice(i,1);show(tab);update()},'quiet');
        controls.append(row(el('h3','','Plane '+(i+1)),remove));
        angles(cut);
        controls.append(range('Offset',cut,'offset',-camera.span,camera.span,0.05));
      });
      if(cuts.length<3)controls.append(button('Add plane',()=>{
        cuts.push({azimuth:[0,90,-30][cuts.length],elevation:[30,0,75][cuts.length],offset:0});
        show(tab);controls.scrollTop=controls.scrollHeight;update();
      },'outlined wide'));
    }else if(tab==='Light'){
      angles(light,5);
      controls.append(range('Ambient light',light,'ambient',0,1,0.01),
        check('Cast shadows',light.shadows,v=>light.shadows=v));
      if(light.shadows){
        controls.append(check('Ground shadow',light.ground!==null,v=>light.ground=v?-camera.span*0.4:null));
        if(light.ground!==null)controls.append(numeric('Ground height',light,'ground'));
      }
      controls.append(el('p','hint','Light direction is fixed in world coordinates. The ground receives shadows when viewed from above.'));
    }else{
      targetName.textContent=item.label+' · '+(items.find(i=>i.id===item.parent)?.label||'World');
      const list=select(items.map(o=>[o.id,o.label+' · '+o.id]),item.id);
      list.onchange=()=>{item=items.find(o=>o.id===list.value);show('Object')};
      const label=input('text',item.label,{maxLength:128});
      label.onchange=()=>{item.label=label.value.trim()||item.label;show(tab);update()};
      controls.append(field('Object',list),field('Layer name',label),row(
        check('Visible',item.visible,v=>item.visible=v),check('Cut this part',item.cut,v=>item.cut=v)),
        triple('Position',item.center),triple('Rotate',item.rotation),
        range('Scale',item,'scale',0.05,3,0.01));
      if(item.radii)controls.append(triple('Radius',item.radii,0.001),numeric('Wall (0 for solid)',item,'wall',0),
        range('Lipid heads per rim',item,'heads',0,64));
      if(item.kind==='extrusion')controls.append(numeric('Thickness',item,'thickness',0.001));
      if(item.kind==='tube')controls.append(numeric('Tube radius',item,'radius',0.001));
      if(item.points||item.profile){
        const key=item.points?'points':'profile';
        const points=el('textarea');points.rows=4;points.value=JSON.stringify(item[key]);
        points.onchange=()=>{
          try{
            const value=JSON.parse(points.value);
            if(!Array.isArray(value))throw Error();
            item[key]=value;update();
          }catch{points.value=JSON.stringify(item[key]);message('Enter a JSON array of points.',true)}
        };
        controls.append(field(item.points?'Path [x, y, z]':'Profile [x, y]',points));
      }
      controls.append(material(item,true),range('Opacity',item,'opacity',0.05,1,0.01),color('Surface',item,'color'),
        check('Custom section colour',!!item.section,v=>item.section=v?item.color:null));
      if(item.section)controls.append(color('Section',item,'section'));
      const remove=button('Remove object',()=>{
        items.splice(items.indexOf(item),1);item=items[0];show(tab);update();
      },'quiet');
      const parent=select([['','World'],...items.slice(0,items.indexOf(item)).map(o=>[o.id,o.label+' · '+o.id])],item.parent||'');
      parent.onchange=()=>{item.parent=parent.value||null;show(tab);update()};
      controls.append(field('Coordinates relative to',parent));
      remove.disabled=items.length===1||items.some(o=>o.parent===item.id);
      if(items.some(o=>o.parent===item.id))controls.append(el('p','hint','Move this part to carry its children. Detach them before removal.'));
      const kind=select([['copy','Duplicate selection'],['ellipsoid','Ellipsoid'],['tube','Tube'],['extrusion','Extrusion']]);
      const add=button('Add object',()=>{
        if(!axes)return;
        let n=items.length+1;
        while(items.some(i=>i.id==='part-'+n))n++;
        const value=kind.value;
        const fresh={kind:value,id:'part-'+n,label:kind.selectedOptions[0].text,
          center:[...camera.target],rotation:[0,0,0],visible:true,cut:false,scale:1,section:null,
          finish:null,opacity:1,color:'DC7347'};
        if(value==='copy'){
          Object.assign(fresh,structuredClone(item),{id:'part-'+n});
          fresh.center[0]+=0.5;
        }else if(value==='ellipsoid')Object.assign(fresh,{radii:[1,1,1],wall:0,heads:0});
        else if(value==='tube')Object.assign(fresh,{points:[[-1,0,0],[0,0,0.4],[1,0,0]],radius:0.2});
        else Object.assign(fresh,{profile:[[-1,-1],[1,-1],[1,1],[-1,1]],thickness:1});
        if(value!=='copy')fresh.center=fresh.center.map((x,i)=>x+camera.span*0.3*(
          axes[0][(i+1)%3]*axes[1][(i+2)%3]-axes[0][(i+2)%3]*axes[1][(i+1)%3]));
        items.push(fresh);item=fresh;show(tab);update();
      },'outlined wide');
      add.disabled=items.length>=128;
      controls.append(remove,field('New part',kind),add);
    }
  }
  canvas.onpointerover=e=>{
    if(drag)return;
    const id=e.target.closest('[data-object]')?.dataset.object;
    const target=data.items.find(i=>i.id===id);
    if(target)targetName.textContent=target.label+' · '+(target.parent||target.id);
  };
  canvas.onpointerleave=()=>{targetName.textContent=tab==='Object'?item.label+' · '+(item.parent||item.id):''};
  canvas.onpointerdown=e=>{
    if(e.button!==0||!axes||save.disabled)return;
    const g=e.target.closest('g[data-object]');
    if(!g)return;
    clearTimeout(timer);controller?.abort();stamp++;stop.hidden=true;
    item=data.items.find(i=>i.id===g.dataset.object);
    show('Object');
    const svg=canvas.firstElementChild;
    const moving=new Set([item.id]);
    for(const part of data.items)if(moving.has(part.parent))moving.add(part.id);
    drag={x:e.clientX,y:e.clientY,base:[...item.center],id:e.pointerId,scale:svg.getScreenCTM().a,
          groups:Array.from(svg.children).filter(o=>moving.has(o.dataset.object))};
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove=e=>{
    if(!drag||e.pointerId!==drag.id)return;
    const dx=(e.clientX-drag.x)/drag.scale,dy=(e.clientY-drag.y)/drag.scale;
    for(const g of drag.groups)g.setAttribute('transform','translate('+dx+' '+dy+')');
    const frame=localAxes.get(item.id);
    item.center=drag.base.map((x,i)=>number(x+(frame[0][i]*dx-frame[1][i]*dy)*data.camera.span/data.h));
    drag.moved=true;
  };
  canvas.onlostpointercapture=()=>{
    if(drag?.moved){show('Object');update(0,true)}
    drag=null;
  };
}
