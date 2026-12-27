// Crystal appearances. All paths are native Graph marks. Lengths in the input are in angstroms.
// Swatches are listed in the order C / O / Ag / K / S / H / N / P, then the rod ink.
function finish(id,name,zh,page,ink,colors,radius,width){
  const keys=['C','O','Ag','K','S','H','N','P','rod'];
  const values=colors.split(' ');
  const palette=Object.fromEntries(keys.map((e,i)=>[e,values[i]]));
  return {id,name,zh,page,ink,palette,radius,width};
}
export const finishes=[
 finish('porcelain','Porcelain','瓷釉','F5F3ED','233B49','445778 E35741 079C9F 9361BA E9AF2B E4EDF1 497FC8 EC893C 8797A1',1.17,.175),
 finish('facet','Facets','宝石切面','F1EFF6','302C5E','4E5397 E35674 008E9C 8862D3 F8A52D A8C6DB 337AE2 EC7B4B 747299',1.2,.174),
 finish('engrave','Engraving','铜版雕刻','F7F1DF','182539','192C40 AE4738 BB462D 59466D 93652D 637080 2F568E 976644 283646',1.07,.132),
 finish('halo','Darkfield','暗场','0B1329','DAF5FF','94ABF8 FF8F78 43F6DD DCA2FF FFDB6C ECF5FF 65BFFF F3A05C 8498C2',1.04,.099),
 finish('poster','Poster','丝网海报','FFE9AC','211F35','3153B7 F44F32 129B80 9154CC FFAD05 FFFBE0 0764BF FB782E 26243A',1.23,.215),
 finish('ink','Notation','元素标记','FCFCFA','173752','244360 C54229 007E7B 86509E A36C03 B1BCC3 225BAC D36521 405871',1.0,.073),
 finish('enamel','Enamel','金边珐琅','0C3331','FFE09B','215B76 D5453D 00AE87 8F5FB3 F29A28 D8CBA5 1F6FC5 DE803D D9AE59',1.22,.158),
 finish('wire','Blueprint','工程蓝图','163E91','F2F9FF','A8D6FF FFF0B8 75F2F7 FFD0E9 FFE08F D5E6F6 82CCFF FBD5A3 C4DFFF',1.12,.098),
 finish('press','Halftone','半调印刷','FDEDEB','282544','303E81 E64465 247B9F 984EB0 E09618 B8B8C2 2349C0 DC6621 353961',1.21,.15),
 finish('paper','Cut paper','叠色剪纸','F0EFDE','183C43','295A61 E67257 21A388 8172AB F4B533 CBD5C3 3467AC F37634 55888A',1.23,.186),
 finish('chrome','Chrome','镜面金属','E7EEF4','263650','4C6996 E35548 4FABB7 9A79D6 E7AF41 AFBDC8 2865BF D68440 8096AE',1.18,.17),
 finish('satin','Soft clay','柔光陶土','F5EAE2','39263F','68576E E27667 4CA9AD 8274BE F6BD55 EBDCD8 6888CF E6A068 A1919C',1.54,.228)
];
const elementR={Ag:.555,C:.31,O:.305,S:.398,K:.516,H:.192,D:.192,N:.31,F:.298,Cl:.375,Br:.405,I:.44,P:.39};
export const extra={D:'D2DADF',F:'56B471',Cl:'39A36B',Br:'913843',I:'624396'};
const hexCache=new Map();
function rgb(h){
  if(hexCache.size>2048)hexCache.clear();
  if(!hexCache.has(h))hexCache.set(h,[0,2,4].map(i=>parseInt(h.slice(i,i+2),16)));
  return hexCache.get(h);
}
const clamp=t=>Math.max(0,Math.min(1,t));
export function mix(a,b,t){
  const x=rgb(a),y=rgb(b); t=clamp(t);
  return x.map((s,i)=>Math.round(s+(y[i]-s)*t).toString(16).padStart(2,'0')).join('').toUpperCase();
}
const hi=(color,t)=>mix(color,'FFFEFB',t);
const lo=(color,t)=>mix(color,'0C172C',t);
const q=v=>Math.round(v*1000)/1000;
const pt=(x,y)=>[q(x),q(y)];
function bounds(ops){
  let l=Infinity,t=Infinity,r=-Infinity,b=-Infinity;
  for(const op of ops)for(let i=1;i<op.length;i++){
    const [x,y]=op[i];l=Math.min(l,x);t=Math.min(t,y);r=Math.max(r,x);b=Math.max(b,y);
  }
  return {x:l,y:t,w:q(r-l),h:q(b-t)};
}
export function layer(graph,id,role,label){
  const group={id,role,label,marks:[],frame:null};
  graph.layers.push(group);
  const add=(name,ops,fill,stroke=null,width=1,opacity=1)=>{
    const box=bounds(ops);
    group.marks.push({name,ops,box,fill,stroke,width:q(width),opacity:q(opacity)});
    const old=group.frame;
    if(!old)group.frame=box;
    else{
      const x=Math.min(old.x,box.x),y=Math.min(old.y,box.y);
      group.frame={x,y,w:q(Math.max(old.x+old.w,box.x+box.w)-x),h:q(Math.max(old.y+old.h,box.y+box.h)-y)};
    }
  };
  add.group=group;
  return add;
}
export function polygon(arr) {return arr.map((p,i)=>[i?'L':'M',p]).concat([['Z']]);}
export function ellipse(x,y,rx,ry=rx,a=0) {
  const c=Math.cos(a),s=Math.sin(a),k=.55228475;
  const f=(u,v)=>pt(x+rx*u*c-ry*v*s,y+rx*u*s+ry*v*c);
  return [['M',f(1,0)],['C',f(1,k),f(k,1),f(0,1)],['C',f(-k,1),f(-1,k),f(-1,0)],
          ['C',f(-1,-k),f(-k,-1),f(0,-1)],['C',f(k,-1),f(1,-k),f(1,0)],['Z']];
}
// Map a drawing made on a circle to the outline of its ellipsoid. The symmetric
// root keeps highlights on the lit side while the silhouette stays exact.
function stretched(draw,p){
  const [a,b,d]=p.stretch;
  const f=([x,y])=>pt(p.x+a*(x-p.x)+b*(y-p.y),p.y+b*(x-p.x)+d*(y-p.y));
  const add=(name,ops,...paint)=>draw(name,ops.map(([op,...points])=>[op,...points.map(f)]),...paint);
  add.group=draw.group;
  return add;
}
const lined=new Set(['engrave','ink','wire','halo']);
// Principal ellipses and the open octant of an ORTEP drawing.
function principal(draw,p,style,dense,mini){
  const {id,ink,page}=style,{axes,x,y,r,color:c}=p,flat=lined.has(id);
  const line=id==='enamel'?'FDD486':id==='poster'?ink:id==='halo'?hi(c,.45):flat?c:lo(c,.68);
  const width=Math.max(dense?.8:1,(flat?.034:.042)*r);
  const v=axes.map(a=>a[2]<0?a.map(n=>-n):a);
  const at=(i,j,s,t)=>pt(x+v[i][0]*s+v[j][0]*t,y+v[i][1]*s+v[j][1]*t);
  const arc=(i,j,from)=>{
    const [s,t]=[Math.cos(from),Math.sin(from)],k=.55228475;
    return ['C',at(i,j,s-k*t,t+k*s),at(i,j,-t+k*s,s+k*t),at(i,j,-t,s)];
  };
  const pairs=[[0,1],[1,2],[2,0]],tiny=r<7;
  if(p.elem!=='H'&&p.elem!=='D'){
    pairs.forEach(([i,j],n)=>{
      // Light inner faces keep the axes legible on dark atoms.
      const fill=flat?mix(page,c,[.19,.34,.48][n]):id==='press'?lo(c,.14*n):hi(c,[.74,.55,.34][n]);
      draw('Octant '+(n+1),[['M',pt(x,y)],['L',at(i,j,1,0)],arc(i,j,0),['Z']],fill,line,width*.8);
      if(tiny||mini||dense||!(id==='engrave'||id==='ink'))return;
      const ops=[];
      for(let m=1;m<6;m++){
        const t=m/6,s=Math.sqrt(1-t*t);
        ops.push(['M',at(i,j,0,t)],['L',at(i,j,s,t)]);
      }
      draw('Section lines '+(n+1),ops,null,c,width*.5);
    });
  }
  const size=v.map(a=>a.reduce((s,n)=>s+n*n,0));
  const ops=[];
  for(const [i,j] of pairs){
    // The half that faces the reader is centred on the steepest normal.
    const from=Math.atan2(v[j][2]/size[j],v[i][2]/size[i])-Math.PI/2;
    ops.push(['M',at(i,j,Math.cos(from),Math.sin(from))],arc(i,j,from),arc(i,j,from+Math.PI/2));
  }
  draw('Principal ellipses',ops,null,line,width);
}
function atom(draw,p,style,dense,mini){
  const {x,y,r,color:c,elem:e}=p,{page,ink,id}=style;
  const at=(u,v)=>pt(x+r*u,y+r*v);
  const disc=(name,paint,z=1,u=0,v=0,ry=z,a=0,edge=null,w=.03,opacity=1)=>{
    draw(name,ellipse(x+r*u,y+r*v,r*z,r*ry,a),paint,edge,Math.max(w*r,dense?1.17:.8),opacity)
  };
  const ring=(name,color,z,t=.025,u=0,v=0,ry=z,a=0)=>disc(name,null,z,u,v,ry,a,color,t);
  const strip=(name,color,arr,w=1)=>draw(name,polygon(arr.map(([u,v])=>at(u,v))),color,null,1,w);
  const shine=(a=-.62)=>{
    disc('Window','FFFDF7',.20,-.355,-.463,.091,a,null,0,.92);
    disc('Specular','FFFFFF',.063,-.10,-.60,.058,0,null,0,.88);
  };
  const tiny=mini||r<7;
  const fine=!tiny&&(!dense||r>14);
  const accent=e==='Ag'||e==='K';
  if(id==='glass'){
    const bright=hi(c,.73);
    disc('Glass shell',mix(c,page,.55),.986,0,0,.986,0,lo(c,.39),.028,.86);
    for(let i=0;i<(tiny?3:10);i++){
      const t=i/(tiny?3:10);
      disc('Refracted light',mix(c,bright,t*.94),.955-.55*t,-.04*t,-.42*t,.955-.6*t,-.17,null,0,.62);
    }
    draw('Caustic',[['M',at(-.85,.15)],['C',at(-.63,.91),at(.55,1.24),at(.92,-.04)],
      ['C',at(.7,.63),at(-.38,.64),at(-.85,.15)],['Z']],bright,null,1,.83);
    if(!tiny){
      ring('Cut edge',bright,.921,.024);
      draw('Glint',[['M',at(-.8,-.27)],['C',at(-.7,-.76),at(-.15,-.94),at(.25,-.8)],
        ['C',at(-.1,-.79),at(-.56,-.53),at(-.8,-.27)],['Z']],'FFFFFF',null,1,.82);
      disc('Window','FFFFFF',.18,-.28,-.48,.076,-.51,null,0,.93);
      disc('Flare','FFFFFF',.056,.49,.55);
    }
  }else if(id==='porcelain'||id==='satin'){
    const satin=id==='satin';
    const steps=tiny?3:fine?(satin?24:17):6;
    disc('Contour',lo(c,satin?.32:.53));
    for(let i=1;i<=steps;i++){
      const t=i/(steps+1),w=1-.77*t;
      const f=1-Math.pow(1-t,3.2);
      const tone=t<.45?mix(lo(c,satin?.32:.54),c,Math.min(1,f*1.12)):hi(c,(satin?.47:.49)*Math.pow((t-.45)/.55,1.12));
      disc('Light '+i,tone,w,-.34*t,-.46*t);
    }
    if(satin) {
      if(fine) disc('Diffuse light',hi(c,.58),.285,-.29,-.438,.231,-.55,null,0,.17);
    }else{
      if(fine) {
        draw('Reflected light',[['M',at(-.42,.75)],['C',at(.11,1.055),at(.84,.68),at(.86,-.04)],['C',at(.79,.62),at(.15,.848),at(-.42,.75)],['Z']],hi(c,.41),null,1,.63);
        draw('Glaze',[['M',at(-.78,-.15)],['C',at(-.55,-.97),at(.34,-1),at(.61,-.49)],['C',at(.43,-.32),at(.21,-.25),at(.02,-.245)],['C',at(-.28,-.25),at(-.64,.03),at(-.78,-.15)],['Z']],'FFFFFF',null,1,.14);
      }
      if(!tiny)shine();else disc('Highlight',hi(c,.81),.18,-.3,-.4);
    }
  }else if(id==='facet'){
    const n=tiny?6:10;
    const rim=[],belt=[],crown=[];
    const off=(e==='Ag'?.07:.31);
    for(let i=0;i<n;i++){
      const a=i*2*Math.PI/n+off;
      rim.push([Math.cos(a),Math.sin(a)]);
      belt.push([.68*Math.cos(a+Math.PI/n)-.083,.68*Math.sin(a+Math.PI/n)-.113]);
      crown.push([.39*Math.cos(a)-.17,.39*Math.sin(a)-.22]);
    }
    const face=(arr,v,name='Facet')=>{
      const tone=v>0?hi(c,v):lo(c,-v);
      draw(name,polygon(arr.map(([u,v])=>at(u,v))),tone,tone,.27);
    };
    const shade=(i,a)=>-Math.cos((i+a)*2*Math.PI/n+off-.93);
    for(let i=0;i<n;i++){
      const j=(i+1)%n;
      if(tiny||!fine){face([rim[i],rim[j],[-.24,-.26]],.49*shade(i,.5)+(i%2?.08:-.14));continue;}
      face([rim[i],rim[j],belt[i]],.40*shade(i,.5)+(i%3===0?-.28:.01));
      face([belt[i],rim[j],belt[j]],.51*shade(j,0)+(i%2?.17:-.15));
      face([belt[i],crown[i],crown[j]],.39*shade(i,.7)+.05);
      face([belt[i],belt[j],crown[j]],.45*shade(j,0)+(i%3===0?.36:-.04));
    }
    if(fine)face(crown,.28,'Table');
  }else if(id==='engrave'){
    disc('Paper',page,1,0,0,1,0,c,.047);
    const paths=[],k=fine?10:5;
    for(let i=-k;i<=k;i++){
      const off=i/(k+1),u=Math.sqrt(1-off*off)*.92;
      const ang=-.54;
      const v=(a,b)=>at(a*Math.cos(ang)-b*Math.sin(ang),a*Math.sin(ang)+b*Math.cos(ang));
      const lift=.31*(1-off*off);
      const t=(.016+.059*clamp(off+.4))*(fine?1:1.7);
      paths.push(['M',v(-u,off*.92)],['C',v(-.57*u,off*.92+lift+t),v(.36*u,off*.92+lift+t*1.1),v(u,off*.92)],
        ['C',v(.40*u,off*.92+lift),v(-.58*u,off*.92+lift),v(-u,off*.92)],['Z']);
    }
    draw('Hatched curvature',paths,c);
    if(!tiny){
      draw('Polished edge',[['M',at(-.32,.9)],['C',at(.61,1.14),at(1.31,.02),at(.68,-.66)],['C',at(1.03,.03),at(.63,.88),at(-.32,.9)],['Z']],c);
      disc('Gleam',page,.235,-.34,-.47,.11,-.53);
    }
  }else if(id==='halo'){
    if(!tiny)for(let i=4;i>=1;i--)disc('Aura',c,1+.085*i,0,0,1+.085*i,0,null,0,.052);
    disc('Glass',mix(page,c,.69));
    const n=fine?9:3;
    for(let i=0;i<n;i++){
      const t=i/n;
      disc('Emission',mix(page,c,.047+.44*Math.pow(1-t,4)),.944-.53*t,-.068*t,-.074*t);
    }
    ring('Luminous edge',hi(c,.4),.94,.024);
    if(!tiny){
      draw('Upper light',[['M',at(-.83,.08)],['C',at(-.91,-.54),at(-.27,-1.04),at(.36,-.76)],['C',at(-.23,-.88),at(-.68,-.44),at(-.83,.08)],['Z']],hi(c,.53));
      disc('Gleam',hi(c,.55),.126,-.38,-.51,.044,-.56);
    }
    disc('Centre',c,.108);
  }else if(id==='poster'){
    disc('Print shadow',ink,1.017,.123,.142);
    disc('Ink',c,.969,0,0,.969,0,ink,.06);
    if(!tiny){
      disc('Highlight',page,.194,-.34,-.41,.109,-.60);
      if(accent)ring('Ink ring',ink,.788,.031);
    }
  }else if(id==='ink'&&p.stretch){
    disc('Symbol',mix(page,c,.13),1,0,0,1,0,c,.05);
  }else if(id==='ink'){
    const solid=accent||e==='C';
    const stroke=solid?c:mix(c,ink,.11);
    disc('Symbol',solid?c:page,.961,0,0,.961,0,stroke,.071);
    if(r>9&&!mini){
      const size=r*(e.length>1?.87:1.08);
      const h=size*1.13,w=size*(e.length>1?1.34:.77);
      draw.group.marks.push({name:'Element',text:e,size:q(size),family:'sans',bold:true,fill:solid?page:stroke,box:{x:q(x-w/2),y:q(y-h/2),w:q(w),h:q(h)},width:1,opacity:1,ops:[]});
    }else if(!solid)disc('Centre',c,.46);
  }
  else if(id==='enamel'){
    const gold='FDD486',rim='A6702F';
    disc('Bezel',rim);
    disc('Gold leaf',gold,.983,-.006,-.01);
    disc('Burnish','90531D',.894);
    disc('Well',lo(c,.58),.859);
    disc('Enamel',c,.77,-.027,-.032);
    disc('Cloisonné',hi(c,.18),.632,-.114,-.113);
    if(!tiny){
      const ops=[['M',at(-.6,.07)],['C',at(-.52,-.67),at(.3,-.92),at(.59,-.23)],
      ['C',at(.16,-.42),at(-.28,.31),at(-.6,.07)],['Z']];
      draw('Reflection',ops,'FFF5D3',null,1,.33);
      disc('Gilded light','FFF4D7',.155,-.285,-.4,.072,-.54);
      draw('Edge light',[['M',at(-.7,.39)],['C',at(-.34,.99),at(.76,.78),at(.79,-.04)]],null,gold,Math.max(.69,.033*r));
      if(accent&&fine){
        for(let j=0;j<12;j++){
          const angle=j*Math.PI/6;
          disc('Inlay',j%3===0?'FFFDDF':'AD763E',.033,.944*Math.cos(angle),.944*Math.sin(angle));
        }
      }
    }
  }else if(id==='wire'){
    disc('Blueprint',page,.986,0,0,.986,0,c,.038);
    const paths=[],s=p.stretch?0:fine?3:2;
    const ca=.92718,sa=.3746,ct=.9285,st=.3714;
    const grid=(i,j,k)=>at(i*ca-(ct*j-st*k)*sa,i*sa+(ct*j-st*k)*ca);
    for(let l=1-s;l<s;l++){
      const off=l/s, rr=Math.sqrt(1-off*off)*.957;
      for(let d=0;d<=16;d++){
        const a=Math.PI*d/16;
        paths.push([d?'L':'M',grid(rr*Math.cos(a),off*.957,rr*Math.sin(a))]);
      }
      const b=off*1.36;
      for(let d=0;d<=16;d++) {
        const a=Math.PI*d/16;
        paths.push([d?'L':'M',grid(.963*Math.sin(a)*Math.sin(b),.963*Math.cos(a),.963*Math.sin(a)*Math.cos(b))]);
      }
    }
    if(s)draw('Meridians',paths,null,c,Math.max(dense?1.04:.75,.024*r),.87);
    if(accent&&!tiny)ring('Rim',c,1.097,.013);
  }else if(id==='press'){
    const tint=hi(c,.80);
    disc('Registration',lo(c,.11),.997,.061,.055);
    disc('Base',tint,.99,0,0,.99,0,c,.04);
    const dots=[];
    const steps=fine?7:dense?3:4;
    for(let i=-steps;i<=steps;i++)for(let j=-steps;j<=steps;j++){
      const a=(i+.5*(j%2))/steps,b=j/steps;
      const shade=clamp(.55+.57*b+.28*a);
      const radius=(.038+.518*shade)/steps;
      if(Math.hypot(a,b)+radius>.99||shade<.07)continue;
      dots.push(...ellipse(x+a*r,y+b*r,r*radius));
    }
    draw('Dot screen',dots,c);
    if(!tiny)disc('Paper',page,.203,-.295,-.462,.127,-.71);
  }else if(id==='paper'){
    disc('Shadow',mix(c,page,.71),1.01,.164,.215);
    disc('Stock',lo(c,.27));
    disc('Pigment',c,.93,-.036,-.064);
    draw('Fold',[['M',at(-.96,-.21)],['C',at(-.82,-1.04),at(.22,-1.22),at(.70,-.63)],['L',at(-.52,.67)],['C',at(-.853,.52),at(-1.04,.22),at(-.96,-.21)],['Z']],hi(c,.33));
    draw('Crease',[['M',at(-.75,.425)],['L',at(.46,-.846)],['C',at(.55,-.795),at(.615,-.737),at(.70,-.63)],['L',at(-.52,.67)],['L',at(-.75,.425)],['Z']],hi(c,.52));
    if(accent)draw('Fold back',[['M',at(-.87,.125)],['L',at(.19,-.97)],['C',at(-.45,-1.1),at(-1.09,-.52),at(-.87,.125)],['Z']],hi(c,.68));
  }else if(id==='chrome'){
    disc('Outline',lo(c,.79));
    disc('Reflection',hi(c,.32),.972);
    const steps=fine?20:6;
    for(let i=0;i<steps;i++){
      const t=i/steps;
      const shade=t<.23?mix(hi(c,.54),lo(c,.32),t/.23):t<.53?mix(lo(c,.32),hi(c,.92),(t-.23)/.3):mix(hi(c,.92),c,(t-.53)/.47);
      disc('Dome',shade,.929-.63*t,.055*t,-.302*t);
    }
    // The horizon divides the reflected floor and sky. All curves remain inside the silhouette.
    const band=(name,col,h,base,op=1)=>draw(name,[['M',at(-.915,.1)],['C',at(-.444,h),at(.358,h-.4),at(.919,-.108)],
      ['C',at(.502,base-.17),at(-.432,base+.14),at(-.915,.1)],['Z']],col,null,1,op);
    band('Dark band',lo(c,.65),-.17,.89);
    band('Reflected plane',c,.14,.80);
    band('Highlight',hi(c,.81),.24,.5,.85);
    disc('Edge light',hi(c,.89),.147,-.39,-.508,.052,-.65);
    if(fine)ring('Bevel',hi(c,.69),.907,.018);
  }else throw Error('Unknown finish '+id);

}
function bond(draw,a,b,kind,style,w,c,dense,span){
  const dx=b.x-a.x,dy=b.y-a.y,dist=Math.hypot(dx,dy)||.001;
  let nx=-dy/dist,ny=dx/dist;
  if(nx+ny>0){nx=-nx;ny=-ny;}
  if(kind==='double'||kind==='triple'){
    const shift=(p,t)=>({...p,x:p.x+nx*t*w,y:p.y+ny*t*w});
    for(const t of kind==='double'?[-.51,.51]:[-.72,0,.72])
      bond(draw,shift(a,t),shift(b,t),'single',style,w*(kind==='double'?.62:.46),c,dense,span);
    return;
  }
  const gap=kind==='Ag-contact'||kind==='H-bond'||kind==='eta5';
  const stop=Math.min(gap?1.04:.68,dist/(a.r+b.r)*.86);
  const [t0,t1]=span||[stop*a.r/dist,1-stop*b.r/dist];
  const p=(t,d)=>pt(a.x+dx*t+nx*d*w,a.y+dy*t+ny*d*w);
  const line=(name,col,k,d=0,l=t0,r=t1,op=1)=>draw(name,[['M',p(l,d)],['L',p(r,d)]],null,col,Math.max(.55,k*w),op);
  const {id,ink,page}=style;
  if(gap){
    const count=Math.min(10,Math.max(3,Math.round(dist*(t1-t0)/w/1.05)));
    const ops=[];
    for(let i=0;i<count;i++){
      const t=t0+(t1-t0)*i/count;
      ops.push(['M',p(t,0)],['L',p(t+.48*(t1-t0)/count,0)]);
    }
    const label=kind==='eta5'?'η⁵ ring contact':kind==='H-bond'?'Hydrogen bond':'Ag···Ag contact';
    draw(label,ops,null,id==='poster'?ink:c,kind==='Ag-contact'?Math.max(w*.24,1.25):Math.max(w*.5,2.8));
  }else if(id==='poster'){
    line('Key line',ink,1.25);
    line('Ink',mix(page,ink,.70),.28,.29);
  }else if(id==='engrave'||id==='wire'){
    line('Outline',c,1);
    line('Core',page,.61,.055);
    if(!dense)line('Incision',c,.1,.016);
  }else if(id==='ink'){
    line('Connection',c,1.1);
  }else if(id==='halo'){
    line('Diffusion',c,2.95,0,t0,t1,.14);
    line('Glow',c,1.33,0,t0,t1,.52);
    line('Channel',hi(c,.67),.52);
  }else if(id==='enamel'){
    line('Wire','9F6F36',1.1);
    line('Metal','FFDA84',.72,.104);
    line('Sheen','FFF8D9',.24,.25);
  }else if(id==='paper'||id==='press'){
    line('Shadow',lo(c,.32),1.05);
    line('Pigment',c,.77,.105);
  }else{
    const satin=id==='satin';
    line('Edge',lo(c,satin?.19:.38),1);
    line('Cylinder',c,.805,.073);
    line('Bright side',hi(c,satin?.20:.46),.476,.168);
    if(!dense&&id!=='facet'&&!satin)line('Reflection',hi(c,.83),.153,.197);
  }
}

// A packing diagram holds many small molecules. Reduce each finish to a few
// bands that stay clean at that size: colour, width and offset to the light.
function bands({id,page,ink},c,dim){
  switch(id){
    case 'porcelain':return [[lo(c,.46),1],[c,.8,.06],[hi(c,.52),.26,.2]];
    case 'satin':return [[lo(c,.24),1],[c,.86,.05],[hi(c,.22),.44,.16]];
    case 'facet':return [[lo(c,.36),1],[hi(c,.1),.62,.19],[hi(c,.44),.26,.32]];
    case 'engrave':return [[c,1],[page,.68,.05],[c,.13,-.17]];
    case 'halo':return [[mix(page,c,.3),1.7],[c,.9],[hi(c,.66),.36]];
    case 'poster':return [[mix(ink,page,dim),1.34],[c,.84]];
    case 'ink':return [[c,.72]];
    case 'enamel':return [[mix('9F6F36',page,dim),1.2],[mix('FFDA84',page,dim),1.02,.04],[lo(c,.12),.66],[hi(c,.34),.2,.14]];
    case 'wire':return [[c,1],[page,.62]];
    case 'press':return [[c,1],[hi(c,.52),.5,.14]];
    case 'paper':return [[lo(c,.24),1,-.12],[c,.94,.03],[hi(c,.36),.42,.25]];
    case 'chrome':return [[lo(c,.62),1],[hi(c,.5),.8,.05],[c,.36,-.1],[hi(c,.86),.18,.22]];
    default:throw Error('Unknown finish '+id);
  }
}
// A rod has round ends. Where two colours meet, its halves are square.
function rod(draw,a,b,w){
  const dx=b.x-a.x,dy=b.y-a.y,length=Math.hypot(dx,dy)||.001;
  const [ux,uy]=[dx/length,dy/length];
  let [nx,ny]=[-uy,ux];
  if(nx+ny>0){nx=-nx;ny=-ny;}
  const mid=[(a.x+b.x)/2,(a.y+b.y)/2],k=.55228475;
  const whole=a.color===b.color,halves=[[a,1,whole?[b.x,b.y]:mid]];
  if(!whole)halves.push([b,-1,mid]);
  a.bands.forEach((_,layer)=>{
    for(const [p,way,end] of halves){
      const [color,wide,shift=0]=p.bands[layer],r=w*wide/2;
      const at=(o,s,t)=>pt(o[0]+nx*(shift*w+s*r)-ux*way*t*r,o[1]+ny*(shift*w+s*r)-uy*way*t*r);
      const cap=(o,s)=>[['L',at(o,s,0)],['C',at(o,s,s*k),at(o,s*k,s),at(o,0,s)],['C',at(o,-s*k,s),at(o,-s,s*k),at(o,-s,0)]];
      draw('Rod',[['M',at(end,1,0)],...cap([p.x,p.y],1),...(whole?cap(end,-1):[['L',at(end,-1,0)]]),['Z']],color);
    }
  });
}
function bead(draw,p,style,plain){
  // Carbon continues the rods. Other elements stand out as small spheres.
  let paint=p.bands;
  if(plain){
    // Styles with a bright or coloured core carry it through the joint.
    const core=['halo','enamel'].includes(style.id)?paint.slice(1,3):[paint[Math.min(1,paint.length-1)]];
    for(const [color,wide,shift=0] of core)draw('Joint',ellipse(p.x-shift*p.r*1.4,p.y-shift*p.r*1.4,p.r*wide),color);
    return;
  }
  if(style.id==='chrome')paint=[paint[0],[p.color,.8,.04],[hi(p.color,.5),.5,.2],[hi(p.color,.9),.2,.34]];
  const solid=['engrave','wire'].includes(style.id);
  paint.forEach(([color,wide,shift=0],i)=>{
    if(solid&&i>1)return;
    const z=i?wide+(1-wide)*.42:Math.min(wide,1.18);
    draw(i?'Light '+i:'Sphere',ellipse(p.x-shift*p.r*1.3,p.y-shift*p.r*1.3,p.r*(i>1?wide:z)),color);
  });
}

export function positions(view){
  const center=[2,3,4].map(i=>view.atoms.reduce((v,a)=>v+a[i],0)/view.atoms.length);
  // Cell corners and the tips of principal axes follow the sites, so that one
  // rotation turns the whole drawing.
  const points=view.atoms.map(a=>a.slice(2)).concat(view.cell||[]);
  view.shapes?.forEach((s,i)=>{for(const v of s.axes||[])points.push(v.map((n,k)=>n+view.atoms[i][k+2]));});
  return points.map(p=>view.rot.map((r,j)=>(j===1?-1:1)*r.reduce((s,v,k)=>s+v*(p[k]-center[k]),0)));
}
// Turn the tips back into axis vectors on the page and find the outline.
function outline(p,shape,tips,k){
  p.axes=tips.map(t=>[t[0]-p.x,t[1]-p.y,t[2]-p.z].map(n=>n*k));
  let [a,b,d]=[0,0,0];
  for(const [x,y] of p.axes){a+=x*x;b+=x*y;d+=y*y;}
  if(!tips.length){a=d=(shape.radius*k)**2;b=0;}
  const root=Math.sqrt(a*d-b*b),t=Math.sqrt(a+d+2*root);
  p.r=Math.sqrt(root);
  p.stretch=[(a+root)/t/p.r,b/t/p.r,(d+root)/t/p.r];
  p.reach=[Math.sqrt(a),Math.sqrt(d)];
}
// Leave the farther atom at its surface and pass behind the nearer one.
function surface(p,q,shape,k){
  const d=[q.x-p.x,q.y-p.y,(q.z-p.z)*k],length=Math.hypot(...d)||1;
  const s=p.axes.length?1/Math.hypot(...p.axes.map(v=>v.reduce((t,n,i)=>t+n*d[i],0)/length/v.reduce((t,n)=>t+n*n,0))):shape.radius*k;
  return s/length;
}
// Put each name beside its atom, away from bonds, outlines and other names.
function names(sites,labels,links,size){
  const placed=[];
  if(!labels.some(Boolean))return placed;
  // The sampling grid is fixed for the whole projection, independent of
  // which label is being placed.
  const reach=sites.map(p=>Math.hypot(...p.reach));
  const samples=links.flatMap(([a,b])=>{
    const u=sites[a],v=sites[b],n=Math.ceil(Math.hypot(u.x-v.x,u.y-v.y)/size*2)+1;
    return Array.from({length:n+1},(_,m)=>[u.x+(v.x-u.x)*m/n,u.y+(v.y-u.y)*m/n]);
  });
  return sites.flatMap((p,i)=>{
    const text=labels[i];
    if(!text)return [];
    const w=size*(.57*text.length+.1)/2,h=size*.42,range=5*size+reach[i]*2;
    const local=sites.filter((q,j)=>Math.hypot(q.x-p.x,q.y-p.y)<range+reach[j]);
    const rods=samples.filter(([x,y])=>Math.hypot(x-p.x,y-p.y)<range);
    // The largest offset is .75 and clearance is capped at .6, with .1
    // extra for a label. Outside this box a label cannot reduce the score.
    const nearby=placed.filter(q=>Math.abs(q.x-p.x)<=p.reach[0]+2*w+q.w+1.5*size&&
      Math.abs(q.y-p.y)<=p.reach[1]+2*h+q.h+1.5*size);
    let best;
    for(let m=0;m<40;m++)for(const gap of [.3,.75]){
      const a=m*Math.PI/20,c=Math.cos(a),s=Math.sin(a);
      const x=p.x+c*(p.reach[0]+w+gap*size),y=p.y+s*(p.reach[1]+h+gap*size);
      const room=(u,v,rx=0,ry=0)=>Math.hypot(Math.max(0,Math.abs(u-x)-w-rx),Math.max(0,Math.abs(v-y)-h-ry));
      const penalty=gap*size*.35;
      let free=size*.6;
      // Further obstacles can only decrease clearance. Keep the first tie.
      for(const q of local)free=Math.min(free,room(q.x,q.y,q.reach[0]*.9,q.reach[1]*.9));
      if(best&&free-penalty<=best.score)continue;
      for(const [u,v] of rods)free=Math.min(free,room(u,v)-size*.12);
      if(best&&free-penalty<=best.score)continue;
      for(const q of nearby)free=Math.min(free,room(q.x,q.y,q.w,q.h)-size*.1);
      const score=free-penalty;
      if(!best||score>best.score)best={score,x,y,w,h,text,i};
    }
    placed.push(best);
    return [best];
  });
}
export function lettering(draw,name,text,x,y,size,fill,family='sans',bold=false){
  const w=size*(.62*text.length+.2),h=size*1.13;
  const box={x:q(x-w/2),y:q(y-h/2),w:q(w),h:q(h)},{group}=draw;
  group.marks.push({name,text,size:q(size),family,bold,fill,box,width:1,opacity:1,ops:[]});
  group.frame??=box;
}
export function render(view,style,opts={}){
  const {w=1400,h=1000,points=positions(view),paint={},focus='',mini=false,contacts=true,accent=true}=opts;
  // Displacement ellipsoids have a physical size. Do not scale them for effect.
  const thermal=view.shapes,scale=thermal?1:opts.scale??1;
  const {page,ink}=style, palette={...style.palette,...paint};
  const graph={format:'sci-vector.graph/1',w,h,title:opts.title||view.name+' · '+style.name,layers:[]};
  const count=view.atoms.length,dense=count>74;
  const sites=view.atoms.map(([name,elem],i)=>{
    const [x,y,z]=points[i];
    const base=i===view.metalIndex ? .51 : elementR[elem]||.34;
    const size=(opts.radii?.[elem]??(base*(dense?.81:1)*scale))*(opts.atomScale?.[i]??1);
    return {name,elem,x,y,z,size,i};
  });
  const corners=view.cell?points.slice(count,count+8):[];
  let tip=count+corners.length;
  const tips=thermal?.map(s=>s.axes?[points[tip++],points[tip++],points[tip++]]:[]);
  if(thermal)for(const p of sites){
    outline(p,thermal[p.i],tips[p.i],1);
    p.size=(Math.max(...p.reach)+.42)/1.6;
  }
  const minZ=Math.min(...sites.map(p=>p.z)),maxZ=Math.max(...sites.map(p=>p.z));
  const depth=z=>clamp((z-minZ)/Math.max(maxZ-minZ,.00001));
  // Include the outer aura and offset print shadows in space-filling views.
  const extent=opts.radii ? ({halo:1.34,paper:1.23,poster:1.16}[style.id]||1.13) : 1.6;
  const limits=axis=>[-1,1].map(s=>s*Math.max(...sites.map(p=>s*p[axis]+extent*p.size),...corners.map(p=>s*p[axis==='x'?0:1]+(thermal?0:1))));
  const [x0,x1]=limits('x'),[y0,y1]=limits('y');
  const k=(opts.fit||.92)*Math.min(w/(x1-x0),h/(y1-y0));
  // Give one group of a packing full colour. An element spotlight takes over.
  const hero=accent&&!focus?view.hero??null:null;
  const pale=(z,emph,lead=true)=>focus&&!emph?.83:hero===null?(dense?.34:.055)*(1-depth(z)):lead?0:.52+.2*(1-depth(z));
  const leads=i=>view.member?.[i]===hero;
  const thick=.2*k*scale;
  // An atom without a rod needs its own sphere.
  const joined=new Set();
  if(view.rods)for(const [a,b,kind] of view.edges){
    if(kind!=='H-bond'&&kind!=='Ag-contact'){joined.add(a);joined.add(b);}
  }
  const ordered=[];
  if(!opts.clear)layer(graph,'paper','ground',style.name+' paper')('Ground',polygon([[0,0],[w,0],[w,h],[0,h]]),page);
  for(const p of sites){
    p.x=(p.x-(x0+x1)/2)*k+w/2;
    p.y=(p.y-(y0+y1)/2)*k+h/2;
    if(thermal){
      const [u,v]=[p.x,p.y];
      [p.x,p.y]=[points[p.i][0],points[p.i][1]];
      outline(p,thermal[p.i],tips[p.i],k);
      [p.x,p.y]=[u,v];
    }else if(view.rods){
      p.plain=joined.has(p.i)&&/^[CHD]$/.test(p.elem);
      p.r=p.plain?thick*(p.elem==='C'?.5:.3):(elementR[p.elem]||.4)*.82*k*scale;
    }else p.r=p.size*style.radius*k;
    // Linked plates place hits at the actual projected centre, independent of
    // the style's highlight paths and the order in which atoms are painted.
    opts.onSite?.(p.i,p.x,p.y,p.reach?Math.max(...p.reach):p.r);
    p.dim=pale(p.z,focus===p.elem,leads(p.i));
    p.color=mix(opts.atomColor?.[p.i]||palette[p.elem]||extra[p.elem]||'6198A4',page,p.dim);
    // A bead and all rod ends meeting here share this frame's exact depth tint.
    if(view.rods)p.bands=bands(style,p.color,p.dim);
    ordered.push([p.z,1,p.i]);
  }
  view.edges.forEach(([i,j,kind],l)=>{
    if(!contacts&&(kind==='Ag-contact'||kind==='H-bond'))return;
    const a=sites[i].z,b=sites[j].z;
    ordered.push([thermal?(a+b)/2:Math.min(a,b)-.0001,0,l]);
  });
  corners.forEach((p,a)=>[1,2,4].forEach(step=>{
    if(!(a&step))ordered.push([Math.min(p[2],corners[a+step][2])-.0002,2,[a,a+step]]);
  }));
  const near=Math.max(...corners.map(p=>p[2])),far=Math.min(...corners.map(p=>p[2]));
  const frameX=x=>(x-(x0+x1)/2)*k+w/2,frameY=y=>(y-(y0+y1)/2)*k+h/2;
  ordered.sort((a,b)=>a[0]-b[0]);
  // Keep rods thinner than the ellipsoids, which shrink at low temperature.
  const radii=thermal&&sites.filter(p=>!/^[HD]$/.test(p.elem)).map(p=>p.r).sort((a,b)=>a-b);
  const slender=thermal&&.7*(radii[radii.length>>1]||Infinity);
  for(const [z,type,i] of ordered){
    if(type===2){
      const [a,b]=i.map(n=>pt(frameX(corners[n][0]),frameY(corners[n][1])));
      const axis='abc'[Math.log2(i[1]-i[0])];
      // Heavier lines are nearer to the reader.
      const front=(i.reduce((s,n)=>s+corners[n][2]/2,0)-far)/(near-far||1);
      layer(graph,'cell-'+(i[0]+1)+'-'+(i[1]+1),'cell','Unit cell edge '+axis)('Cell edge',[['M',a],['L',b]],null,mix(ink,page,.62-.5*front),1.5+2.3*front);
    }else if(type){
      const p=sites[i];
      const draw=layer(graph,'site-'+(i+1),'node',p.name+' · '+p.elem);
      if(view.rods)bead(draw,p,style,p.plain);
      else atom(thermal?stretched(draw,p):draw,p,style,dense,mini);
      if(p.axes?.length)principal(draw,p,style,dense,mini);
    }else{
      const [a,b,kind,len]=view.edges[i],u=sites[a],v=sites[b];
      const draw=layer(graph,'link-'+(i+1),'bond',u.name.split(' ')[0]+' / '+v.name.split(' ')[0]+' · '+kind+' · '+len.toFixed(3)+' Å');
      if(view.rods&&kind!=='H-bond'&&kind!=='Ag-contact'){
        rod(draw,u,v,thick*([u,v].some(p=>/^[HD]$/.test(p.elem))?.6:1));
        continue;
      }
      let c=palette.rod;
      if(kind==='H-bond')c=mix(c,palette.N,.85);
      else if(kind==='coordination'||kind==='eta5')c=mix(c,palette[sites[view.metalIndex].elem],.76);
      else if(kind==='Ag-O'||kind==='Ag-contact')c=mix(c,palette.Ag,.79);
      else if(kind==='K-O')c=mix(c,palette.K,.79);
      const lead=leads(a)||leads(b),dim=pale(z,focus===u.elem||focus===v.elem,lead),col=mix(opts.bondColor?.[i]||c,page,dim);
      const width=Math.max(1.34,k*style.width*(dense?.79:1)*scale*(view.rods&&hero!==null&&lead?1.35:1));
      if(!thermal){bond(draw,u,v,kind,view.rods?{...style,ink:mix(ink,page,dim)}:style,width,col,dense);continue;}
      const [far,near]=u.z<v.z?[u,v]:[v,u];
      bond(draw,far,near,kind,style,Math.max(1.34,Math.min(width*.62,slender)),col,dense,[.9*surface(far,near,thermal[far.i],k),1]);
    }
  }
  // Names would jump from side to side in a moving drawing.
  if(thermal&&!mini&&opts.labels!==false){
    const heavy=sites.filter(p=>!/^[HD]$/.test(p.elem)).length;
    const text=sites.map(p=>/^[HD]$/.test(p.elem)||heavy>60&&p.elem==='C'?'':view.labels[p.i]);
    const size=Math.max(18,Math.min(33,.27*k));
    for(const n of names(sites,text,view.edges,size))
      lettering(layer(graph,'label-'+(n.i+1),'label','Label '+n.text),'Atom label',n.text,n.x,n.y,size,mix(ink,page,focus&&focus!==sites[n.i].elem?.75:0));
  }
  if(corners.length){
    const at=n=>[frameX(corners[n][0]),frameY(corners[n][1])],size=Math.max(38,Math.min(46,.6*k)),o=at(0);
    const ends=[1,2,4].map(n=>at(n)),away=(from,to)=>{
      const d=[to[0]-from[0],to[1]-from[1]],m=Math.hypot(...d)||1;
      // Clear any atom drawn on the corner itself.
      const atom=Math.max(0,...sites.filter(p=>Math.hypot(p.x-to[0],p.y-to[1])<p.r).map(p=>p.r));
      const gap=atom?atom+size*.5:size*.72;
      return [to[0]+d[0]/m*gap,to[1]+d[1]/m*gap];
    };
    const middle=[0,1].map(i=>ends.reduce((s,e)=>s+e[i]-o[i],o[i]));
    ['o','a','b','c'].forEach((text,n)=>{
      const [x,y]=n?away(o,ends[n-1]):away(middle,o),draw=layer(graph,'axis-'+text,'label',n?'Cell axis '+text:'Cell origin');
      draw('Backing',ellipse(x,y,size*.52),page,null,1,.8);
      lettering(draw,'Axis',text,x,y,size,ink,'serif');
    });
  }
  return graph;
}
