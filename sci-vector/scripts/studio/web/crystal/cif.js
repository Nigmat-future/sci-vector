// Bounded coreCIF 1.1 reader. Ignore refinement and reflection records, including
// semicolon-delimited text. Quoted values can start with a reserved word.
export const maxBytes = 16 * 1024 * 1024;
export function requireThat(ok, message) { if (!ok) throw new Error(message); }

function* tokens(text) {
  let count = 0;
  for (let i = 0; i < text.length;) {
    if (/\s/.test(text[i])) { i++; continue; }
    if (text[i] === '#') {
      const end = text.indexOf('\n',i);
      if (end < 0) break;
      i = end+1;
      continue;
    }
    requireThat(++count <= 1000000, 'Too many values. Open one smaller coordinate file.');
    const quote = text[i];
    if (quote === ';' && (!i || text[i-1] === '\n')) {
      const end = text.indexOf('\n;',i+1);
      requireThat(end >= 0, 'Unterminated CIF text field.');
      yield {value:text.slice(i+1,end), key:''};
      i=end+2;
    } else if (quote === '"' || quote === "'") {
      const start = ++i;
      while (i<text.length && !(text[i]===quote && (i+1===text.length || /\s/.test(text[i+1])))) i++;
      requireThat(i<text.length && i-start<=65536,'Invalid quoted CIF value.');
      yield {value:text.slice(start,i++),key:''};
    } else {
      const start=i++;
      while (i<text.length && !/\s/.test(text[i])) i++;
      const value=text.slice(start,i);
      requireThat(value.length<=65536,'CIF token too long.');
      yield {value,key:/^(?:_|data_|save_|loop_$|stop_$|global_$)/i.test(value)?value.toLowerCase():''};
    }
  }
}

const relevant = /^(?:_atom_site_(?:label|type_symbol|fract_[xyz]|occupancy|disorder_assembly|disorder_group|[ub]_iso_or_equiv|aniso_label|aniso_[ub]_(?:11|22|33|12|13|23))|_geom_bond_(?:atom_site_label_[12]|site_symmetry_[12]|distance)|_space_group_symop_(?:operation_xyz|id)|_symmetry_equiv_pos_(?:as_xyz|site_id))$/;
const keep = /^_(?:cell_(?:length|angle)_.+|audit_block_doi|journal_paper_doi|chemical_(?:formula_sum|name_common)|cod_database_code|database_code_depnum_ccdc_archive|space_group_it_number|symmetry_int_tables_number|space_group_name_h-m_alt|symmetry_space_group_name_h-m)$/;
// Both coreCIF and the wwPDB component dictionary use CIF 1.1 tables.
export function readTables(raw, relevant, keep) {
  requireThat(raw.length<=maxBytes, 'Choose a coreCIF up to 16 MiB.');
  const text=raw.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n');
  requireThat(!/^#\\#CIF_2\.0/i.test(text),'CIF 2.0 is not supported. Use a CIF 1.1 coordinate file.');
  requireThat(!/[\u0000-\u0008\u000b\u000e-\u001f]/.test(text),'Choose a plain-text CIF file.');
  const it=tokens(text), blocks=[];
  let cur=it.next().value,block=null, pdb=false;
  const take=()=>{const t=cur;cur=it.next().value;return t;};
  function put(tag,value,loop){
    if (tag.startsWith('_atom_site.')) pdb=true;
    if (!(loop?relevant:keep).test(tag)) return;
    requireThat(value.length<=512,'Unexpectedly long coordinate or metadata field.');
    if (loop) {
      const list=block.cols[tag];
      requireThat(list.length < (tag.startsWith('_geom')?8192:2048),'CIF table exceeds the drawing limit.');
      list.push(value);
    } else {
      requireThat(!(tag in block.tags),'Repeated CIF field '+tag);
      block.tags[tag]=value;
    }
  }
  while(cur) {
    const {key,value}=take();
    if (key.startsWith('data_')) {
      requireThat(blocks.length<128 && value.length<=140,'Too many data blocks or block name too long.');
      block={name:value.slice(5),cols:Object.create(null),tags:Object.create(null)};
      blocks.push(block);
    } else if(block && key==='loop_'){
      const columns=[];
      while(cur?.key.startsWith('_')){
        const tag=take().key;
        requireThat(columns.length<512 && !columns.includes(tag) && !(tag in block.cols),'Invalid or repeated CIF column.');
        columns.push(tag);
        if(relevant.test(tag))block.cols[tag]=[];
      }
      requireThat(columns.length,'CIF loop has no columns.');
      let n=0;
      while(cur && !cur.key)put(columns[n++%columns.length],take().value,true);
      requireThat(n%columns.length===0,'Incomplete CIF loop in '+block.name+'.');
      if(cur?.key==='stop_')take();
    } else if(block && key.startsWith('_')) {
      requireThat(cur&&!cur.key,'Missing value for '+key);
      put(key,take().value,false);
    } else throw Error('Expected CIF 1.1 data blocks and coordinate loops.');
  }
  return {blocks,pdb};
}

export function readBlocks(raw) {
  const {blocks,pdb}=readTables(raw,relevant,keep);
  const choices=blocks.filter(b=>b.cols._atom_site_label?.length);
  requireThat(choices.length,pdb?'PDBx/mmCIF coordinates belong in Molecules.':'No coreCIF atom sites. Choose a coordinate file with fractional positions.');
  return choices;
}

export function number(token,field) {
  const m=/^([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\(\d+\))?([eE][+-]?\d+)?$/.exec(token);
  const n=m?Number(m[1]+(m[2]||'')):NaN;
  requireThat(Number.isFinite(n),'Missing or invalid '+field+'.');
  return n;
}
export function matrix(tags) {
  const [a,b,c]=[...'abc'].map(k=>number(tags['_cell_length_'+k],'cell length '+k));
  const [alpha,beta,gamma]=['alpha','beta','gamma'].map(k=>number(tags['_cell_angle_'+k],'cell angle '+k)*Math.PI/180);
  requireThat([a,b,c].every(v=>v>0&&v<10000)&&[alpha,beta,gamma].every(v=>v>0&&v<Math.PI),'Invalid unit cell.');
  const u=Math.cos(beta), v=(Math.cos(alpha)-u*Math.cos(gamma))/Math.sin(gamma);
  requireThat(1-u*u-v*v>1e-10,'Degenerate unit cell.');
  return ([x,y,z])=>[a*x+b*Math.cos(gamma)*y+c*u*z,b*Math.sin(gamma)*y+c*v*z,c*Math.sqrt(1-u*u-v*v)*z];
}

// Parse linear fractional-coordinate operations without executing input text.
function expression(field) {
  const s=field.toLowerCase().replace(/\s/g,'');
  const terms=s.match(/[+-]?[^+-]+/g);
  requireThat(terms?.join('')===s && terms.length<=6,'Invalid symmetry expression.');
  const coefficients=[0,0,0,0];
  for(const term of terms){
    const sign=term[0]==='-'?-1:1, x=term.replace(/^[+-]/,'');
    if(/^[xyz]$/.test(x)) coefficients['xyz'.indexOf(x)]+=sign;
    else {
      const m=/^(\d+(?:\.\d+)?|\.\d+)(?:\/([1-9]\d*))?$/.exec(x);
      requireThat(m,'Unsupported symmetry term '+term);
      coefficients[3]+=sign*Number(m[1])/Number(m[2]||1);
    }
  }
  requireThat(Math.abs(coefficients[3])<=20&&coefficients.slice(0,3).every(t=>Math.abs(t)<=1),'Invalid symmetry coefficients.');
  return coefficients;
}
export function symmetry(block){
  const c=block.cols,t=block.tags;
  const rows=c._space_group_symop_operation_xyz||c._symmetry_equiv_pos_as_xyz;
  const ids=c._space_group_symop_operation_xyz?c._space_group_symop_id:c._symmetry_equiv_pos_site_id;
  const ops=new Map();
  requireThat(!rows||rows.length<=192,'Too many symmetry operators.');
  for(const [index,s] of (rows||[]).entries()){
    const id=ids?ids[index]:String(index+1);
    requireThat(/^\d+$/.test(id)&&!ops.has(id),'Repeated or invalid symmetry ID.');
    const xyz=s.split(',').map(expression);
    requireThat(xyz.length===3,'Expected an x,y,z symmetry operation.');
    const [[a,b,d],[e,f,g],[h,i,j]]=xyz;
    requireThat(Math.abs(a*(f*j-g*i)-b*(e*j-g*h)+d*(e*i-f*h))===1,'Singular symmetry operation.');
    ops.set(id,([x,y,z])=>xyz.map(([u,v,w,l])=>u*x+v*y+w*z+l));
  }
  const trivial=String(t._space_group_it_number||t._symmetry_int_tables_number)==='1'||
    /^p\s*1$/i.test(t['_space_group_name_h-m_alt']||t['_symmetry_space_group_name_h-m']);
  if(!ops.size&&trivial)ops.set('1',p=>p);
  function image(p,code='.'){
    if(code==='.')return p;
    const m=/^(\d+)(?:[_ ](\d{3}))?$/.exec(code);
    requireThat(m&&ops.has(m[1]),'Missing or unknown symmetry operation '+code+'.');
    return ops.get(m[1])(p).map((v,k)=>v+Number((m[2]||'555')[k])-5);
  }
  return {operations:[...ops.values()],image};
}
