import {add,crystal,copy,dimension,dot,cross,frac,norm,walk,modelView} from './network.js';
import {requireThat} from './cif.js';
import {cabralViews} from './cabral.js';
import {shape} from './thermal.js';

const all=()=>true;
const unit=v=>v.map(x=>x/norm(v));
function frame(x,z){
  const front=unit(z),up=unit(cross(front,x));
  return [cross(up,front),up,front];
}
function camera(c,axes){
  const [a,b]=axes.map(c.xyz);
  if(b)return frame(a,cross(a,b));
  const e=Math.abs(a[2]/norm(a))>.9?[0,1,0]:[0,0,1];
  return frame(a,cross(a,e));
}

// Prefer an unobstructed view. Score actual projected separations rather than
// perturbing any site to obtain a more attractive layout.
function clearView(atoms){
  if(atoms.length>90)return frame([1,0,0],[.32,.41,1]);
  const coords=atoms.map(p=>p.slice(2));
  let best,score=-Infinity;
  for(let k=0;k<90;k++){
    const a=k*2.39996323,z=(k+.5)/90,r=Math.sqrt(1-z*z);
    const axis=[r*Math.cos(a),r*Math.sin(a),z];
    const [right,up]=frame([1,0,0],axis);
    const x=coords.map(p=>dot(p,right)),y=coords.map(p=>dot(p,up));
    let cost=0;
    for(let i=0;i<x.length;i++)for(let j=0;j<i;j++){
      const d=(x[i]-x[j])**2+(y[i]-y[j])**2;
      if(d<1)cost+=(1-d)**2;
    }
    const w=Math.max(...x)-Math.min(...x),h=Math.max(...y)-Math.min(...y);
    const value=w+.15*h-6*cost;
    if(value>score){best=[right,up,axis];score=value;}
  }
  return best;
}
const heavies=group=>group.filter(n=>!/^[HD]$/.test(n.site.element));
// Choose one group to carry the drawing: seen face on, near the middle of the
// cell and not behind its neighbours. Solvent and small ions do not qualify.
// H atoms do not count, so that showing them leaves the choice alone.
function example(view,whole){
  const heavy=view.atoms.map(a=>a[1]!=='H'&&a[1]!=='D');
  const groups=whole.map(heavies),large=Math.max(...groups.map(g=>g.length));
  if(groups.filter(g=>g.length>1).length<2)return null;
  const flat=p=>view.rot.map(r=>dot(r,p)),span=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const points=view.atoms.map(a=>flat(a.slice(2))),corners=view.cell.map(flat);
  const middle=[0,1].map(k=>corners.reduce((s,p)=>s+p[k],0)/8),reach=Math.max(...corners.map(p=>span(p,middle)));
  let best=null,top=-Infinity;
  groups.forEach((group,i)=>{
    if(group.length<.6*large)return;
    const own=points.filter((_,n)=>heavy[n]&&view.member[n]===i);
    const open=own.reduce((s,p)=>s+Math.min(1.2,...own.filter(q=>q!==p).map(q=>span(p,q))),0)/own.length;
    const hidden=own.filter(p=>points.some((q,n)=>heavy[n]&&view.member[n]!==i&&q[2]>p[2]&&span(p,q)<.5)).length/own.length;
    const centre=[0,1].map(k=>own.reduce((s,p)=>s+p[k],0)/own.length);
    const score=open-3*hidden-.8*span(centre,middle)/reach+.5*group.length/large;
    if(score>top+1e-6){best=i;top=score;}
  });
  return best;
}
function unitCell(c){
  if(c.vertices.length>1600)return null;
  const axes=[[1,0,0],[0,1,0],[0,0,1]].map(c.xyz);
  // Look near the shortest axis, where the fewest molecules overlap.
  const [depth,down,across]=[0,1,2].sort((i,j)=>norm(axes[i])-norm(axes[j]));
  const placed=new Set(),units=[];
  let network=false;
  // Keep finite molecules whole, together with a closed group of hydrogen-bonded
  // partners. Wrapping their atoms individually would cut bonds at the boundary.
  for(const v of c.vertices){
    if(placed.has(v.id))continue;
    const root=copy(v);
    let part=dimension(root,all,true);
    if(part.rank)part=dimension(root,all);
    const group=[...part.ids].map(([i,t])=>copy(c.vertices[i],t));
    for(const n of group)placed.add(n.site.id);
    network||=part.rank>0;
    if(part.rank)units.push(...group.map(n=>[copy(n.site)]));
    else units.push(group);
  }
  // A centre on a face belongs to both sides of the cell. Along the line of
  // sight the second copy of a molecule would only hide the first.
  const place=closed=>units.flatMap(group=>{
    const centre=[0,1,2].map(k=>group.reduce((s,n)=>s+frac(n)[k],0)/group.length);
    const steps=centre.map((x,k)=>{
      const home=-Math.floor(x+1e-3);
      return closed&&x+home<1e-3&&(k!==depth||group.length===1)?[home,home+1]:[home];
    });
    return steps[0].flatMap(x=>steps[1].flatMap(y=>steps[2].map(z=>group.map(n=>copy(n.site,add(n.t,[x,y,z]))))));
  });
  let groups=place(true);
  if(groups.flat().length>1600)groups=place(false);
  const nodes=groups.flat();
  const [x,y,z]=[across,down,depth].map(k=>unit(axes[k]));
  const view=modelView(c,'Crystal packing',nodes,all,frame(x,[0,1,2].map(k=>z[k]+.16*x[k]+.23*y[k])),true);
  view.cell=[0,1,2,3,4,5,6,7].map(n=>c.xyz([n&1,n>>1&1,n>>2]));
  view.member=groups.flatMap((group,i)=>group.map(()=>i));
  // Rods suit molecules. Ions and extended networks keep their spheres.
  view.rods=!network&&groups.some(g=>heavies(g).length>1);
  view.hero=view.rods?example(view,groups):null;
  if(view.hero!==null)view.heroName=dimension(groups[view.hero][0],all).ids.size<groups[view.hero].length?'group':'molecule';
  if(view.edges.some(e=>e[2]==='H-bond'))
    view.note='Dashed lines show likely hydrogen bonds: N, O or F within 3.2 Å (Cl 3.5, Br 3.6), D–H···A at least 130°.';
  return view;
}
// Number the operations that place atoms outside the listed coordinates. Atoms
// moved by one operation share a number. An atom on a symmetry element fits
// several operations, so it takes one that its neighbours already use.
function symmetryMarks(c,nodes){
  const corners=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]],same=p=>p;
  const copies=new Map();
  for(const v of c.vertices)copies.set(v.label,(copies.get(v.label)||0)+1);
  const found=[same],marks=[];
  const near=(a,b)=>norm(add(a,b.map(x=>-x)))<1e-3;
  const order=nodes.map((_,i)=>i).sort((i,j)=>copies.get(nodes[j].site.label)-copies.get(nodes[i].site.label));
  for(const i of order){
    const {site,t}=nodes[i],here=frac(nodes[i]);
    marks[i]=found.findIndex(move=>near(move(site.source.f),here));
    if(marks[i]<0)marks[i]=found.push(p=>add(site.move(p),t))-1;
  }
  const fraction=x=>{
    const d=[1,2,3,4,6].find(n=>Math.abs(x*n-Math.round(x*n))<1e-3)||1000,n=Math.round(x*d);
    return n?(n<0?'−':'+')+Math.abs(n)+(d>1?'/'+d:''):'';
  };
  const codes=found.slice(1).map(move=>{
    const [o,...ends]=corners.map(move);
    return o.map((shift,k)=>{
      const axes=ends.map((e,j)=>[Math.round(e[k]-shift),'xyz'[j]]).filter(([n])=>n);
      return (axes.map(([n,a])=>(n<0?'−':'+')+a).join('')+fraction(shift)).replace(/^\+/,'');
    }).join(', ');
  });
  return {marks,codes};
}
// Draw the asymmetric unit with every molecule completed. An extended network
// keeps the local motif already chosen for its first view.
function ellipsoids(c,views,complete){
  if(!c.vertices.some(v=>v.adp?.u))return null;
  let [{nodes,edges,atoms,rot}]=views;
  if(complete){
    const found=new Map();
    for(const root of c.seeds.values())if(!found.has(root.key))
      for(const [key,n] of walk(root,all))found.set(key,n);
    if(found.size!==nodes.length&&found.size<=1600){
      ({nodes,edges,atoms}=modelView(c,'',found,all));
      rot=clearView(atoms);
    }
  }
  const shapes=nodes.map(n=>shape(n.site));
  if(!shapes.some(s=>s.axes))return null;
  const named=from=>{
    const labels=[...new Set(nodes.filter((_,i)=>shapes[i].from===from).map(n=>n.site.label))];
    return labels.slice(0,8).join(', ')+(labels.length>8?' and '+(labels.length-8)+' more':'');
  };
  const iso=named('iso'),none=named('none');
  const {marks,codes}=symmetryMarks(c,nodes);
  const labels=nodes.map((n,i)=>!marks[i]?n.site.label:nodes.length>74?'':n.site.label+'#'+marks[i]);
  return {name:'Thermal ellipsoids',nodes,edges,atoms,rot,shapes,labels,note:['Ellipsoids enclose 50% probability.',
    shapes.some(s=>s.from==='light')&&'H atoms without refined ellipsoids are small spheres of fixed size.',
    iso&&'Isotropic spheres at the same probability: '+iso+'.',
    none&&'No usable displacement values, drawn as dots: '+none+'.',
    codes.length&&nodes.length<=74&&'Symmetry: '+codes.map((s,i)=>'#'+(i+1)+' '+s).join('; ')+'.'].filter(Boolean).join(' ')};
}
function genericViews(c){
  const views=[],seen=new Set(),names=['Molecule','1D chain','2D layer','3D net'];
  const networks=[];
  for(const root of c.seeds.values()){
    if(seen.has(root.site.id)||!root.site.links.length)continue;
    const part=dimension(root,all);
    for(const id of part.ids.keys())seen.add(id);
    networks.push({root,...part});
  }
  networks.sort((a,b)=>b.rank-a.rank||b.ids.size-a.ids.size);
  for(const {root,rank,basis,ids} of networks.slice(0,6)){
    const tag=networks.length>1?' · '+root.site.label:'';
    if(rank){
      const p=modelView(c,'Motif'+tag,walk(root,all,3),all);
      p.rot=clearView(p.atoms);views.push(p);
      const limits=[0,9,6,4];
      const patch=walk(root,all,limits[rank]);
      views.push(modelView(c,names[rank]+tag,patch,all,rank===3?frame([1,0,0],[.33,.39,1]):camera(c,basis)));
    }else if(ids.size<=1600){
      const p=modelView(c,names[0]+tag,walk(root,all),all);
      p.rot=clearView(p.atoms);views.push(p);
    }
  }
  if(networks.length>6)c.notes.push('Showing the first six connected components and available cell view.');
  const extended=networks.some(n=>n.rank);
  if(extended)c.notes.push('Dimensionality follows selected geometry records. Verify coordination and contacts.');
  if(c.expanded){
    const cell=unitCell(c);
    if(cell)views.push(cell);
    else c.notes.push('Crystal packing exceeds the 1,600-site view limit.');
  }else if(c.seeds.size<=1600){
    views.push(modelView(c,'Sites',[...c.seeds.values()],all,frame([1,0,0],[.26,.36,1])));
  }
  if(c.vertices.some(v=>!v.links.length)&&networks.length)c.notes.push('Isolated sites are excluded from connected views.');
  // Reuse the component ranks for ellipsoids instead of walking the same
  // connected network from every atom in the asymmetric unit.
  return {views,extended};
}

export function projectBlock(block,hydrogens=false) {
  const c=crystal(block,hydrogens);
  const t=block.tags;
  const known=val=>val&&val!=='.'&&val!=='?'?val:'';
  const code=known(t._database_code_depnum_ccdc_archive);
  const source=code||(known(t._cod_database_code)?'COD '+t._cod_database_code:'data_'+block.name);
  const title=known(t._chemical_name_common)||known(t._chemical_formula_sum)||block.name||'Crystal';
  const doi=known(t._audit_block_doi)||known(t._journal_paper_doi);
  const plate=!hydrogens&&cabralViews(c,code,doi);
  const {views,extended}=plate||genericViews(c);
  requireThat(views.length,'No drawable coordinates in this block.');
  if(plate)c.notes.unshift(plate.note);
  // Add this last. Saved projects refer to the other views by position.
  const thermal=ellipsoids(c,views,!plate&&!extended);
  if(thermal)views.push(thermal);
  if(views.some(v=>v.edges.some(e=>e[2]==='Ag-contact')))c.notes.push('Dashed lines show Ag···Ag contacts.');
  return {name:(plate?.title||title).slice(0,88),source:source.slice(0,88),doi:doi.slice(0,128),views,
          note:c.notes.join(' '),hydrogen:c.hydrogen&&!plate,reviewed:!!plate};
}
