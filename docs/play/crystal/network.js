import {matrix,number,requireThat,symmetry} from './cif.js';
import {displacement} from './thermal.js';

const metal=/^(Li|Na|K|Rb|Cs|Fr|Be|Mg|Ca|Sr|Ba|Ra|Al|Ga|In|Tl|Sn|Pb|Bi|Sc|Ti|V|Cr|Mn|Fe|Co|Ni|Cu|Zn|Y|Zr|Nb|Mo|Tc|Ru|Rh|Pd|Ag|Cd|Hf|Ta|W|Re|Os|Ir|Pt|Au|Hg|La|Ce|Pr|Nd|Pm|Sm|Eu|Gd|Tb|Dy|Ho|Er|Tm|Yb|Lu|U|Th)$/;
export const add=(x,y)=>x.map((v,i)=>v+y[i]);
export const sub=(x,y)=>x.map((v,i)=>v-y[i]);
export const norm=x=>Math.hypot(...x);
const zero=[0,0,0];
const cmp=(x,y)=>x[0]-y[0]||x[1]-y[1]||x[2]-y[2];
const atom=(site,t)=>({site,t,key:site.id+':'+t});
const same=p=>p;
const hydrogen=e=>/^[HD]$/.test(e);
export const frac=n=>add(n.site.frac,n.t);
export const copy=(site,t=zero)=>atom(site,t);

function readSites(cols){
  const sites=new Map();
  for(const [i,label] of cols._atom_site_label.entries()){
    requireThat(label&&label.length<=64&&!sites.has(label)&&!/[\n\r]/.test(label),'Duplicate or invalid atom label.');
    const raw=cols._atom_site_type_symbol?.[i]??label;
    const symbol=/^[a-z]{1,2}/i.exec(raw)?.[0];
    requireThat(symbol,'Missing element at '+label);
    const element=symbol[0].toUpperCase()+symbol.slice(1).toLowerCase();
    const f=[...'xyz'].map(a=>number(cols['_atom_site_fract_'+a]?.[i],'fractional '+a+' at '+label));
    requireThat(f.every(n=>Math.abs(n)<100),'Out-of-range coordinate at '+label);
    const occ=number(cols._atom_site_occupancy?.[i]??'1','occupancy at '+label);
    requireThat(occ>=0&&occ<=1,'Invalid occupancy at '+label);
    const group=cols._atom_site_disorder_group?.[i]??'.';
    const assembly=cols._atom_site_disorder_assembly?.[i]??'.';
    sites.set(label,{label,element,f,occ,metal:metal.test(element),group,assembly});
  }
  return sites;
}

export function crystal(block,hydrogens=false){
  const xyz=matrix(block.tags), {operations,image}=symmetry(block);
  const c=block.cols, sites=readSites(c), vertices=[], known=new Map(), seeds=new Map();
  const tensors=displacement(c,xyz);
  const allRows=c._geom_bond_atom_site_label_1||[];
  const notes=[];
  // A vertex represents one site in the conventional cell. Keep the integer
  // translation on each edge, even for loops from a site to its own image.
  // Keep the operation as well: displacement tensors turn with their atom.
  function intern(source,move=same){
    const unwrapped=move(source.f).map(x=>Math.round(x*1e7)/1e7);
    const t=unwrapped.map(Math.floor), f=sub(unwrapped,t).map(x=>Math.round(x*1e7)/1e7);
    const key=source.label+'\t'+f;
    let site=known.get(key);
    if(!site){
      requireThat(vertices.length<8192,'Too many expanded positions. Use a smaller CIF block.');
      site={...source,source,id:vertices.length,frac:f,links:[],hbonds:[],
        adp:tensors.get(source.label),move:p=>sub(move(p),t)};
      known.set(key,site);vertices.push(site);
    }
    return atom(site,t);
  }
  const omitted=new Set(),disordered=new Set(),groups=new Map();
  for(const s of sites.values()){
    if(s.occ<1){omitted.add(s.label);continue;}
    if(!hydrogens&&/^[HD]$/.test(s.element))continue;
    if(s.group!=='.'||s.assembly!=='.'){
      disordered.add(s.label);
      if(s.group!=='.'){
        const prev=groups.get(s.assembly);
        requireThat(!prev||prev===s.group,'Choose a single disorder configuration before drawing.');
        groups.set(s.assembly,s.group);
      }
    }
    seeds.set(s.label,intern(s));
  }
  requireThat(seeds.size,'No full-occupancy sites in this selection.');
  const ops=operations.length?operations:[p=>p];
  requireThat(ops.length*seeds.size<=32000 && ops.length*allRows.length<=96000,'Symmetry expansion is too large.');
  for(const op of ops)for(const id of seeds.keys())intern(sites.get(id),op);
  const edges=new Set();
  // Repeat one connection with every operation. An end is a source site and
  // its placement, or an expanded node.
  function connect(list,edge,...ends){
    for(const op of ops){
      const [u,v]=ends.map(([source,place=same,node])=>intern(source,node?
        p=>op(add(node.site.move(p),node.t)):p=>op(place(p))));
      const offset=sub(v.t,u.t),rev=sub(zero,offset);
      const edgeKey=list+((u.site.id-v.site.id||cmp(offset,zero))<=0?
        [u.site.id,v.site.id,...offset].join():[v.site.id,u.site.id,...rev].join());
      if(edges.has(edgeKey))continue;
      requireThat(edges.size<24000,'Too many symmetry-related connections.');
      edges.add(edgeKey);
      u.site[list].push({site:v.site,t:offset,edge});
      v.site[list].push({site:u.site,t:rev,edge});
    }
  }
  // Find D-H...A from the hydrogen positions, whether or not H is drawn.
  // Halides count as acceptors only without a listed bond to carbon.
  function* hydrogenBonds(){
    const basis=[[1,0,0],[0,1,0],[0,0,1]].map(xyz);
    const volume=Math.abs(dot(cross(basis[0],basis[1]),basis[2]));
    const spacing=[0,1,2].map(k=>volume/norm(cross(basis[(k+1)%3],basis[(k+2)%3])));
    const polar=vertices.filter(v=>/^[NOF]$/.test(v.element)||
      /^(Cl|Br)$/.test(v.element)&&!v.links.some(l=>l.site.element==='C'));
    function* near(f,reach){
      for(const site of polar){
        const gap=sub(site.frac,f),range=gap.map((x,k)=>[Math.ceil(-reach/spacing[k]-x),Math.floor(reach/spacing[k]-x)]);
        for(let i=range[0][0];i<=range[0][1];i++)for(let j=range[1][0];j<=range[1][1];j++)
          for(let l=range[2][0];l<=range[2][1];l++){
            const t=[i,j,l],vec=xyz(add(gap,t)),d=norm(vec);
            if(d<=reach)yield {node:atom(site,t),vec,d};
          }
      }
    }
    for(const h of sites.values()){
      if(!hydrogen(h.element)||h.occ<1)continue;
      const around=[...near(h.f,2.9)].sort((a,b)=>a.d-b.d),D=around[0];
      if(!D||D.d>1.3||!/^[NOF]$/.test(D.node.site.element))continue;
      for(const A of around.slice(1)){
        const reach={Cl:3.5,Br:3.6}[A.node.site.element]||3.2;
        const distance=norm(sub(A.vec,D.vec));
        if(A.d<1.3||A.d>reach-.7||distance>reach||dot(A.vec,D.vec)>Math.cos(130*Math.PI/180)*A.d*D.d)continue;
        yield {h,donor:D.node,acceptor:A.node,distance,d:A.d};
      }
    }
  }
  let skipped=0, maxError=0;
  for(const [i,a] of allRows.entries()){
    const b=c._geom_bond_atom_site_label_2?.[i];
    requireThat(sites.has(a)&&sites.has(b),'Unknown atom in geometry row '+(i+1));
    if(!(seeds.has(a)&&seeds.has(b)))continue;
    const left=sites.get(a),right=sites.get(b);
    const [f,g]=[1,2].map(k=>p=>image(p,c['_geom_bond_site_symmetry_'+k]?.[i]));
    const d=norm(xyz(sub(g(right.f),f(left.f))));
    const error=Math.abs(d-number(c._geom_bond_distance?.[i],'bond distance'));
    requireThat(error<=.03&&d>.25,'Check symmetry or distance for '+a+' – '+b+'.');
    maxError=Math.max(maxError,error);
    const pair=[left.element,right.element].sort().join('-');
    if((d<1.05&&![left,right].some(s=>/^[HD]$/.test(s.element)))|| (pair==='K-S'&&d>3.4)){skipped++;continue;}
    const kind=pair==='Ag-Ag'?'Ag-contact':left.metal||right.metal?pair:'ligand';
    connect('links',{kind,d,labels:[a,b]},[left,f],[right,g]);
  }
  if(operations.length)for(const {donor,acceptor,h,distance,d} of hydrogenBonds()){
    const from=hydrogens?[h]:[donor.site.source,same,donor];
    connect('hbonds',{kind:'H-bond',d:hydrogens?d:distance,labels:[(hydrogens?h:donor.site).label,acceptor.site.label]},
      from,[acceptor.site.source,same,acceptor]);
  }
  if(!allRows.length)notes.push('No geometry table. Showing positions only.');
  if(!operations.length)notes.push('No explicit symmetry list. Only the supplied positions are shown.');
  if(omitted.size)notes.push('Partial occupancy omitted: '+[...omitted].slice(0,8).join(', ')+'.');
  if(disordered.size)notes.push('Check disorder at '+[...disordered].slice(0,8).join(', ')+'.');
  if(skipped)notes.push('Omitted '+skipped+' records for short heavy-atom distances or long K–S contacts.');
  if(!hydrogens&&[...sites.values()].some(s=>/^[HD]$/.test(s.element)))notes.push('Hydrogens hidden.');
  if(hydrogens&&[...seeds.values()].some(n=>/^[HD]$/.test(n.site.element)&&!n.site.links.length))
    notes.push('Some H sites have no listed connections.');
  return {xyz,seeds,vertices,notes,expanded:!!operations.length,maxError,
    hydrogen:[...sites.values()].some(s=>/^[HD]$/.test(s.element))};
}

export function* neighbours(node,accept,contacts=false){
  for(const link of contacts?[...node.site.links,...node.site.hbonds]:node.site.links){
    if(accept(link.edge))yield [atom(link.site,add(node.t,link.t)),link.edge];
  }
}

export function walk(seed,accept,steps=Infinity,inside=()=>true){
  const nodes=new Map([[seed.key,seed]]),queue=[[seed,0]];
  for(const [p,depth] of queue){
    if(depth>=steps)continue;
    for(const [v] of neighbours(p,accept))if(!nodes.has(v.key)&&inside(v)){
      requireThat(nodes.size<1600,'This selection exceeds 1,600 sites. Choose a smaller block.');
      nodes.set(v.key,v);queue.push([v,depth+1]);
    }
  }
  return nodes;
}

export const cross=([a,b,c],[x,y,z])=>[b*z-c*y,c*x-a*z,a*y-b*x];
export const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
export function dimension(root,accept,contacts=false){
  const offsets=new Map([[root.site.id,root.t]]),queue=[root],basis=[];
  for(const p of queue)for(const [v] of neighbours(p,accept,contacts)){
    const first=offsets.get(v.site.id);
    if(!first){offsets.set(v.site.id,v.t);queue.push(v);continue;}
    const vec=sub(v.t,first);
    if(!basis.length?norm(vec):basis.length===1?norm(cross(basis[0],vec)):
       basis.length===2&&dot(cross(...basis),vec))basis.push(vec);
  }
  return {rank:basis.length,ids:offsets,basis};
}

export function modelView(c,name,nodes,accept,rot,contacts=false){
  const list=[...nodes.values()];
  requireThat(list.length>0&&list.length<=1600,'Choose a view with 1 to 1,600 sites.');
  const index=new Map(list.map((s,i)=>[s.key,i]));
  const atoms=list.map(p=>[p.site.label+' · '+(p.site.id+1)+' ['+p.t+']',p.site.element,...c.xyz(frac(p))]);
  const edges=[];
  for(const [i,p] of list.entries())for(const [v,e] of neighbours(p,accept,contacts)){
    const j=index.get(v.key);
    if(j>i)edges.push([i,j,e.kind,e.d]);
  }
  requireThat(edges.length<=4800,'Too many links. Choose a smaller view.');
  return {name,atoms,edges,rot,nodes:list};
}
