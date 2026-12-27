// One CIF block, one selected symmetry image and a choice of packing window.
// Drawing coordinates and the transient numbering of expanded sites are not IDs.
import {add} from './network.js';
import {requireThat} from './cif.js';
import {ellipse,finishes,layer,lettering,polygon,render} from './looks.js';

export function instance(node,cell=0){
  return {label:node.site.label,position:node.site.frac,offset:add(node.t,[0,cell,0])};
}
const equal=(a,b)=>a.every((x,i)=>x===b[i]);
export function same(a,b){
  return a.label===b.label&&equal(a.position,b.position)&&equal(a.offset,b.offset);
}

export function linkedViews(model,active){
  const molecule=v=>v.nodes&&/^Molecule(?: · |$)/.test(v.name);
  const local=molecule(active)?active:model.views.find(molecule);
  const packing=model.views.find(v=>v.cell&&v.nodes&&v.name==='Crystal packing');
  if(!local||!packing)return null;
  const thermal=model.views.find(v=>v.shapes&&v.nodes);
  return {local,thermal,packing};
}

export function initialSite(views){
  const nodes=views.local.nodes;
  const first=nodes.find(n=>n.site.label==='O1')||nodes.find(n=>n.site.element==='O')||nodes[0];
  return {site:instance(first),scope:'all',cell:0,width:183};
}

// A translated window projects identically after centring both the cell
// corners and the atoms. Translate *every instance*, not the selection.
export function occurrences(views,cell){
  return [views.local,views.thermal,views.packing].map((v,i)=>
    v?.nodes.map(node=>instance(node,i===2?cell:0))||[]);
}
export function known(views,site){
  return [0,1].some(c=>occurrences(views,c).some(panel=>panel.some(s=>same(site,s))));
}

const paper='FBFAF4',ink='183746',muted='405965',blue='154E9A',rule='BDC8C7';
const mm=10,pt=25.4*mm/72;
const q=x=>Math.round(x*1000)/1000;
function label(draw,text,x,y,points,{align='left',bold=false,fill=ink,serif=false,max=Infinity}={}){
  const size=points*pt;
  // Full source fields remain available in the record and the viewer.
  const limit=Math.max(2,Math.floor((max*mm/size-.2)/.62));
  if(text.length>limit)text=text.slice(0,limit-1)+'…';
  const half=size*(text.length*.62+.2)/2;
  lettering(draw,'Caption',text,mm*x+(align==='left'?half:align==='right'?-half:0),
    mm*y,size,fill,serif?'serif':'sans',bold);
}
function ring(draw,x,y,r,exact){
  const circle=ellipse(x,y,r);
  draw('Halo',circle,null,paper,6);
  draw(exact?'Selected instance':'Related copy',circle,null,exact?blue:'416877',exact?3.8:2.7);
  if(exact)draw('Instance pin',ellipse(x+.8*r,y-.8*r,Math.min(9,.48*r)),blue,paper,1.5);
}
function bounds(group){
  const boxes=group.marks.map(m=>m.box);
  let x=Infinity,y=Infinity,right=-Infinity,bottom=-Infinity;
  for(const b of boxes){
    x=Math.min(x,b.x);y=Math.min(y,b.y);
    right=Math.max(right,b.x+b.w);bottom=Math.max(bottom,b.y+b.h);
  }
  group.frame={x,y,w:right-x,h:bottom-y};
}

// Keep each view and its selection marks in one native, independently movable
// group. The same projected centres are used by the SVG interaction surface.
function panel(graph,view,id,box,sites,selection,hits){
  const {left,top,width,heading,title}=box;
  const draw=layer(graph,id,'node',title),group=draw.group;
  const index=graph.layers.filter(g=>g.role==='node').length;
  label(draw,String.fromCharCode(64+index),left+1,heading,9,{fill:blue,bold:true});
  label(draw,title,left+6,heading,8,{bold:true});
  const k=mm*width/1100,dx=left*mm,dy=top*mm;
  const markers=[],packing=!!view.cell;
  const piece=render(view,{...finishes[0],page:paper,ink},{
    w:1100,h:780,fit:.88,accent:false,contacts:false,clear:true,labels:false,
    paint:{C:'315266',O:'DAD7C8',rod:'647D85',N:'375F96'},
    onSite(i,x,y,radius){
      const site=sites[i],exact=same(selection.site,site);
      const r=Math.max(packing?10.5:12,radius*k+4.5);
      const hit={panel:id,site,x:dx+x*k,y:dy+y*k,r,exact};
      hits.push(hit);
      if(exact||selection.scope==='all'&&site.label===selection.site.label)markers.push(hit);
    }
  });
  for(const g of piece.layers){
    for(const m of g.marks){
      const b=m.box;
      const box={x:q(dx+b.x*k),y:q(dy+b.y*k),w:q(b.w*k),h:q(b.h*k)};
      const ops=m.ops.map(([op,...points])=>[op,...points.map(([x,y])=>[q(dx+x*k),q(dy+y*k)])]);
      group.marks.push({...m,name:g.id+' · '+m.name,box,ops,width:q(m.width*k),
        ...(m.text?{size:q(m.size*k)}:{})});
    }
  }
  // Draw the selected pin last so that other rings cannot cover it.
  markers.sort((a,b)=>Number(a.exact)-Number(b.exact));
  for(const m of markers)ring(draw,m.x,m.y,m.r,m.exact);
  const exact=markers.some(p=>p.exact),copies=markers.length-Number(exact);
  const caption=exact?'Selected':'Absent';
  const suffix=copies?'  ·  '+copies+(copies===1?' copy':' copies'):'';
  label(draw,caption+suffix,left+1,heading+5.1,7,{fill:exact?blue:muted,max:width-1});
  bounds(group);
  return {id,title,exact,copies};
}

export function linkedPlate(model,views,selection,hydrogens){
  const {width,cell,site}=selection,wide=width===183;
  const {local,thermal,packing}=views;
  const height=wide?129:thermal?147:166;
  const title=model.name+' · '+site.label;
  const graph={format:'sci-vector.graph/1',title,w:width*mm,h:height*mm,layers:[]};
  const {w,h}=graph;
  layer(graph,'paper','ground','Paper')('Ground',polygon([[0,0],[w,0],[w,h],[0,h]]),paper);
  const head=layer(graph,'heading','label','Source and key');
  const inset=wide?5:3;
  label(head,model.name,inset,wide?7:6.4,wide?14:12,{serif:true,max:wide?53:47});
  label(head,model.source,width-inset,wide?7:6.4,7,{align:'right',bold:true,fill:muted,max:wide?47:34});
  const x=wide?61:3,y=wide?7:15;
  ring(head,(x+1.4)*mm,y*mm,11.6,true);
  label(head,'Selected '+site.label,x+4.5,y,7.5,{max:37});
  if(selection.scope==='all'){
    ring(head,(x+45)*mm,y*mm,11.6,false);
    label(head,'Related copy',x+48,y,7.5,{max:30});
  }
  const line=wide?13:20;
  head('Rule',[['M',[inset*mm,line*mm]],['L',[(width-inset)*mm,line*mm]]],null,rule,1.4);
  bounds(head.group);
  const hits=[],panels=[],sites=occurrences(views,cell);
  function put(v,i,id,title,left,heading,top,width){
    panels.push(panel(graph,v,id,{left,heading,top,width,title},sites[i],selection,hits));
  }
  if(wide){
    put(local,0,'molecule','Molecule',4,19,thermal?25:36,thermal?58:62);
    if(thermal)put(thermal,1,'thermal','Ellipsoids (50%)',4,70,76,58);
    put(packing,2,'packing',cell?'Packing (+b)':'Crystal packing',71,19,29,108);
  }else{
    put(local,0,'molecule','Molecule',2,26,32,thermal?41:68);
    if(thermal)put(thermal,1,'thermal','Ellipsoids (50%)',45,26,32,41);
    put(packing,2,'packing',cell?'Packing (+b)':'Crystal packing',2,thermal?66:85,thermal?73:92,85);
  }
  const foot=layer(graph,'source','label','Provenance');
  const hydrogen=model.hydrogen?(hydrogens?'H included':'H omitted'):'';
  const note=[hydrogen,thermal?'50% probability':'No thermal view'].filter(Boolean).join('  ·  ');
  foot('Rule',[['M',[inset*mm,h-120]],['L',[w-inset*mm,h-120]]],null,rule,1.4);
  label(foot,note,inset,height-(wide?6:8),7,{fill:muted,max:80});
  label(foot,model.doi?'DOI '+model.doi:model.source,wide?width-inset:inset,height-(wide?6:3.5),7,
    {align:wide?'right':'left',fill:muted,max:wide?88:83});
  bounds(foot.group);
  requireThat(graph.layers.reduce((sum,g)=>sum+g.marks.length,0)<=150000,
    'This plate exceeds the editable mark limit. Use individual views.');
  return {graph,hits,panels};
}
