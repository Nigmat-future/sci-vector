/* Spatial edits rebuild from the recipe. A projected version remains independent. */
import { S,button,el,field,input,request,root,row,select } from './ui.js';
import { parsed } from './stage.js';

const finishes='gouache porcelain nacre paper etching cyanotype stipple gilt'.split(' ')
  .map(v=>[v,v[0].toUpperCase()+v.slice(1)]);
const payload=data=>new Blob([JSON.stringify(data)],{type:'application/octet-stream'});
const number=value=>Math.round(value*1000)/1000;

export async function spatial(){
  const examples=await request('/api/spatial/examples');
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
                    examples.original?'original':'cell');
  menu.setAttribute('aria-label','Starting scene');
  const close=button('Close',()=>dialog.close(),'quiet','close');
  const save=button('Create new figure',create,'solid');
  const download=button('Save recipe',()=>{
    const a=el('a');
    a.href=URL.createObjectURL(payload(data));a.download='scene.json';
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  },'quiet','download');
  const reset=button('Reset',()=>load(menu.value),'quiet');
  header.append(el('h2','','2.5D scene'),menu,reset,download,save,close);
  const guidance=el('p','hint','Drag a part to move it in the view plane. Use Object for depth and size. The projected figure opens as a new project.');
  view.append(canvas,status,guidance);
  body.append(view,side);dialog.append(header,body);
  let data,item,axes,layers=new Map(),localAxes=new Map(),tab='Camera',timer,stamp=0,running=false,queued=false,drag,creating=false;
  const controls=el('div','sp-fields'),tabs=el('div','sp-tabs');
  const choices=['Camera','Section','Light','Object'];
  for(const name of choices)tabs.append(button(name,()=>show(name)));
  side.append(tabs,controls);
  document.body.append(dialog);
  dialog.onclose=()=>{clearTimeout(timer);stamp++;dialog.remove()};
  dialog.oncancel=e=>{if(creating)e.preventDefault()};
  dialog.showModal();
  const drafts=new Map();
  let current=menu.value;
  menu.onchange=()=>{
    drafts.set(current,data);current=menu.value;
    load(current,drafts.get(current));
  };
  load(menu.value);

  function message(text,failed=false){
    status.textContent=text;status.classList.toggle('error',failed);
  }
  function load(key,previous){
    data=previous||structuredClone(examples[key]);
    item=data.items[0];axes=null;layers.clear();canvas.replaceChildren();
    show('Camera');update(0);
  }
  function update(delay=145){
    stamp++;
    clearTimeout(timer);
    save.disabled=download.disabled=true;
    message('Updating the section…');
    timer=setTimeout(preview,delay);
  }
  async function preview(){
    if(running){queued=true;return}
    const version=stamp;
    running=true;
    try{
      const result=await request('/api/spatial/preview',payload(data));
      if(stamp!==version||!dialog.open)return;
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
      const hidden=result.objects.filter(part=>!part.layers.length).length;
      message('Draft · '+result.objects.length+(result.objects.length===1?' object':' objects')+(hidden?' · '+hidden+' without a separate visible layer':''));
      save.disabled=download.disabled=false;
    }catch(err){
      if(stamp===version)message(err.message,true);
    }finally{
      running=false;
      if(queued&&dialog.open){queued=false;clearTimeout(timer);preview()}
    }
  }
  async function create(){
    creating=true;
    dialog.setAttribute('aria-busy','true');
    header.inert=body.inert=true;
    message('Building editable curves…');
    try{
      const project=await request('/api/import?kind=json&name='+encodeURIComponent(data.title),payload(data));
      await S.load(project);
      dialog.close();
    }catch(err){message(err.message,true)}
    finally{header.inert=body.inert=false;creating=false;dialog.removeAttribute('aria-busy')}
  }
  function range(label,target,key,min,max,step=1){
    const slider=input('range',target[key],{min:Math.min(min,target[key]),max:Math.max(max,target[key]),step});
    slider.value=target[key];
    const wrap=field(label,slider,'field sp-range');
    const output=el('output','',String(number(target[key])));
    slider.setAttribute('aria-label',label);
    slider.oninput=()=>{target[key]=+slider.value;output.textContent=slider.value;update()};
    wrap.append(output);
    return wrap;
  }
  function numeric(label,target,key,min=-10000){
    const v=input('number',number(target[key]),{min,max:10000,step:'any'});
    v.onchange=()=>{
      if(!v.value||!v.validity.valid){v.value=target[key];return}
      target[key]=+v.value;update();
    };
    return field(label,v);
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
    chip.oninput=()=>{o[key]=chip.value.slice(1);update()};
    return field(label,chip);
  }
  function material(target,inherit=false){
    const list=select(inherit?[['','Scene finish'],...finishes]:finishes,target.finish||'');
    list.onchange=()=>{target.finish=list.value||null;update()};
    return field('Material',list);
  }
  function angles(target,low=-90){
    controls.append(range('Azimuth (°)',target,'azimuth',-180,180),
                    range('Elevation (°)',target,'elevation',low,90));
  }
  function show(name){
    tab=name;
    for(const b of tabs.children)b.setAttribute('aria-pressed',b.textContent===name);
    controls.replaceChildren();controls.scrollTop=0;
    const {camera,light,cuts,items}=data;
    if(tab==='Camera'){
      angles(camera);
      controls.append(range('Vertical span',camera,'span',1,30,0.1),triple('Aim',camera.target),
        material(data),check('Paper background',!!data.paper,v=>data.paper=v?'FCF8EF':null));
      if(data.paper)controls.append(color('Paper',data,'paper'));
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
  canvas.onpointerdown=e=>{
    if(e.button!==0||!axes||save.disabled)return;
    const g=e.target.closest('g[data-object]');
    if(!g)return;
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
    if(drag?.moved){show('Object');update(0)}
    drag=null;
  };
}
