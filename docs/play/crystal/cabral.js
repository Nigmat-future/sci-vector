// Author-selected windows and camera settings for Cabral et al., Figs. 2–3,
// DOI 10.1021/acsami.6c00401. No archive coordinates are distributed here.
// Build everything from the opened CIF and check the graph before choosing these views.
import {copy,dimension,frac,modelView,neighbours,walk} from './network.js';

const ligand=e=>e.kind==='ligand';
const silver=e=>ligand(e)||e.kind==='Ag-O';
const framework=e=>silver(e)||(e.kind==='K-O'&&e.labels.some(a=>['O3','O4','O5'].includes(a)));
const display=e=>framework(e)||e.kind==='Ag-contact';
const carboxyl=e=>display(e)&&e.labels.every(a=>['Ag1','C1','O1','O2'].includes(a));
const sulfonate=e=>framework(e)&&e.labels.every(a=>['O3','O4','O5','S1','K1','K2'].includes(a));
function include(target,nodes){
  for(const [key,value] of nodes)target.set(key,value);
}
function ligandsAndMetals(units) {
  const nodes=new Map();
  for(const p of units)include(nodes,walk(p,ligand,16));
  for(const p of [...nodes.values()])for(const [n] of neighbours(p,display))nodes.set(n.key,n);
  return nodes;
}
function motif(c){
  const nodes=ligandsAndMetals([c.seeds.get('C1')]);
  for(const [p] of neighbours(c.seeds.get('Ag1'),carboxyl)){
    nodes.set(p.key,p);
    if(p.site.element==='O')include(nodes,walk(p,e=>ligand(e)&&carboxyl(e),2));
  }
  return nodes;
}
function patch(c,root,accept,lo,hi){
  return walk(c.seeds.get(root),accept,120,p=>frac(p).every((v,k)=>lo[k]<=v&&v<=hi[k]));
}
function tiled(c,lo,hi){
  const units=[];
  for(const site of c.vertices)if(site.label==='C1'){
    for(let x=Math.floor(lo[0]);x<hi[0];x++)
      for(let y=Math.floor(lo[1]);y<hi[1];y++)
        for(let z=Math.floor(lo[2]);z<hi[2];z++){
          const p=copy(site,[x,y,z]);
          if(frac(p).every((v,k)=>lo[k]<=v&&v<hi[k]))units.push(p);
        }
  }
  return ligandsAndMetals(units);
}
const rotations={
  cp1:[[-.53518884,.16482605,.8284958],[-.07423158,-.98616136,.14824115],[.84146455,.01783646,.54001785]],
  cp2:[[.51269552,-.04232408,-.85752666],[.81639423,-.28516282,.50217788],[-.26578894,-.95754417,-.11164857]],
  layer:[[0,1,0],[-.1905006,0,.98168708],[.98168708,0,.1905006]],
  stack:[[.98480775,-.17151028,.02716456],[0,.15643447,.98768834],[-.17364818,-.97268314,.15405787]],
  chain:[[.95105652,-.30521248,-.04834091],[0,.15643447,-.98768834],[.30901699,.93934743,.14877802]],
  potassium:[[0,-.97029573,.2419219],[.88294759,.11357545,.45552625],[-.46947156,.21360436,.85672028]],
  net:[[-.90253885,.40673664,-.14138223],[-.15476212,0,.98795176],[.40183618,.91354546,.06294742]]
};
export function cabralViews(c,code,doi){
  const first=code==='CCDC 2502323'&&doi==='10.5517/ccdc.csd.cc2pzw3p';
  const second=code==='CCDC 2502324'&&doi==='10.5517/ccdc.csd.cc2pzw4q';
  if(!first&&!second)return null;
  const ag=c.seeds.get('Ag1'),k=c.seeds.get('K1');
  if(!ag||!c.seeds.has('C1')||dimension(ag,framework).rank!==(first?2:3)||
     dimension(ag,silver).rank!==(first?2:1)||second&&(!k||dimension(k,sulfonate).rank!==2))return null;
  const view=(name,nodes,filter,camera)=>modelView(c,name,nodes,filter,rotations[camera]);
  const local=view('Motif',motif(c),display,first?'cp1':'cp2');
  if(first)return {title:'Silver carboxylate',note:'CP1 · Selected ligand and silver coordination. Includes Ag–O at 2.5692 Å.',
    views:[local,
      view('2D layer',patch(c,'Ag1',carboxyl,[-.05,-.54,-1.45],[1.1,1.55,1.45]),carboxyl,'layer'),
      view('Packing',tiled(c,[0,.01,-1.01],[2,.99,2.01]),display,'stack')]};
  return {title:'Silver & potassium',note:'CP2 · Selected K1 and K2 sites. O6 and O7 omitted.',
    views:[local,
      view('1D chain',patch(c,'Ag1',carboxyl,[-1.05,0,-.16],[3.04,.5,.16]),carboxyl,'chain'),
      view('2D layer',patch(c,'K1',sulfonate,[-1.53,-.54,.23],[2.53,.54,.77]),sulfonate,'potassium'),
      view('3D framework',tiled(c,[-2,0,-.2],[3,.5,1.2]),display,'net')]};
}
