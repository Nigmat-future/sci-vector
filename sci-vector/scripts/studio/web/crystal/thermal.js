// Anisotropic displacement parameters. Read U or B from coreCIF, turn each
// tensor with its symmetry operation and return the principal axes in angstroms.
import {number} from './cif.js';

const parts=['11','22','33','12','13','23'];
const cross=([a,b,c],[x,y,z])=>[b*z-c*y,c*x-a*z,a*y-b*x];
const basis=[[1,0,0],[0,1,0],[0,0,1]];
const product=(a,b)=>a.map(r=>b[0].map((_,j)=>r.reduce((s,v,k)=>s+v*b[k][j],0)));
const transpose=a=>a[0].map((_,j)=>a.map(r=>r[j]));
const conjugate=(a,u)=>product(product(a,u),transpose(a));
// Scale one r.m.s. displacement to the surface that encloses half the
// probability of a trivariate normal distribution.
export const half=1.5381722545;

function value(token){
  // Refinements omit these with ? or a dot. Positions remain useful without them.
  if(token==null||token==='?'||token==='.')return NaN;
  try{return number(token,'displacement');}catch{return NaN;}
}
export function displacement(cols,xyz){
  const found=new Map();
  const b=8*Math.PI**2;
  const iso=(i)=>{
    const u=value(cols._atom_site_u_iso_or_equiv?.[i]);
    return Number.isFinite(u)?u:value(cols._atom_site_b_iso_or_equiv?.[i])/b;
  };
  for(const [i,label] of cols._atom_site_label.entries()){
    const u=iso(i);
    if(u>0&&u<4)found.set(label,{iso:u});
  }
  const [x,y,z]=basis.map(xyz);
  const volume=x.reduce((s,v,k)=>s+v*cross(y,z)[k],0);
  // CIF scales U(ij) by the reciprocal cell lengths.
  const star=[cross(y,z),cross(z,x),cross(x,y)].map(v=>Math.hypot(...v)/Math.abs(volume));
  const cell=transpose([x,y,z]);
  const kind=cols._atom_site_aniso_u_11?'u':'b';
  for(const [i,label] of (cols._atom_site_aniso_label||[]).entries()){
    const v=parts.map(k=>value(cols['_atom_site_aniso_'+kind+'_'+k]?.[i])/(kind==='u'?1:b));
    if(!v.every(Number.isFinite))continue;
    const u=[[v[0],v[3],v[4]],[v[3],v[1],v[5]],[v[4],v[5],v[2]]]
      .map((r,j)=>r.map((n,k)=>n*star[j]*star[k]));
    found.set(label,{...found.get(label),u,cell});
  }
  return found;
}

// Jacobi rotations are ample for one symmetric 3 x 3 matrix.
function eigen(matrix){
  const a=matrix.map(r=>[...r]),v=basis.map(r=>[...r]);
  for(let sweep=0;sweep<24;sweep++){
    if(Math.abs(a[0][1])+Math.abs(a[0][2])+Math.abs(a[1][2])<1e-14)break;
    for(const [p,q] of [[0,1],[0,2],[1,2]]){
      if(!a[p][q])continue;
      const angle=.5*Math.atan2(2*a[p][q],a[q][q]-a[p][p]),c=Math.cos(angle),s=Math.sin(angle);
      for(let k=0;k<3;k++)[a[k][p],a[k][q]]=[c*a[k][p]-s*a[k][q],s*a[k][p]+c*a[k][q]];
      for(let k=0;k<3;k++)[a[p][k],a[q][k]]=[c*a[p][k]-s*a[q][k],s*a[p][k]+c*a[q][k]];
      for(let k=0;k<3;k++)[v[k][p],v[k][q]]=[c*v[k][p]-s*v[k][q],s*v[k][p]+c*v[k][q]];
    }
  }
  return basis.map((_,k)=>[a[k][k],v.map(r=>r[k])]);
}
export function tensor(site){
  if(!site.adp?.u)return null;
  // The columns of the fractional operation, without its translation.
  const origin=site.move([0,0,0]);
  const turn=transpose(basis.map(e=>site.move(e).map((v,k)=>v-origin[k])));
  return conjugate(site.adp.cell,conjugate(turn,site.adp.u));
}
export function shape(site){
  const light=/^[HD]$/.test(site.element),u=tensor(site);
  if(u){
    const modes=eigen(u);
    if(modes.every(([size])=>size>1e-6&&size<4))
      return {axes:modes.map(([size,v])=>v.map(x=>x*half*Math.sqrt(size)))};
  }
  // Riding H atoms have no refined motion of their own. Use a neutral marker.
  if(!light&&site.adp?.iso&&!u)return {radius:half*Math.sqrt(site.adp.iso),from:'iso'};
  return {radius:light?.1:.07,from:light?'light':'none'};
}
