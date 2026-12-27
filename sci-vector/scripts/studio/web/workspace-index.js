/* The index only navigates. Edits and previews go through the existing panels. */
import { $,S,button,count,el,nodes,request,sym,work } from './ui.js';
import { selectObjects } from './stage.js';

// API images require the local session header. Keep them out of web storage,
// load only visible rows, and release each URL once the browser has decoded it.
export function thumbnails(){
  const controller=new AbortController();
  const observer=new IntersectionObserver(entries=>{
    for(const entry of entries){
      if(!entry.isIntersecting)continue;
      const img=entry.target;
      observer.unobserve(img);
      request(img.dataset.preview,undefined,'blob',controller.signal).then(blob=>{
        if(!img.isConnected||controller.signal.aborted)return;
        const url=URL.createObjectURL(blob);
        img.onload=()=>URL.revokeObjectURL(url);
        img.onerror=()=>{URL.revokeObjectURL(url);img.remove()};
        img.src=url;
      }).catch(()=>img.remove());
    }
  });
  return {
    watch(path){
      const img=new Image();
      img.alt='';img.dataset.preview=path;
      observer.observe(img);
      return img;
    },
    close(){observer.disconnect();controller.abort()}
  };
}

export function projectLink(item,images){
  const path='/api/projects/'+item.key;
  const b=button(item.title||'Untitled',()=>work('Opening…',async()=>S.load(await request(path))),'project-link');
  const preview=el('span','project-preview');
  preview.append(sym('file'));
  if(images)preview.append(images.watch(path+'/art?revision='+item.revision));
  b.replaceChildren(preview,el('span','',b.title),el('small','','v'+item.revision));
  b.setAttribute('aria-pressed',item.key===S.doc.key);
  return b;
}

function pickLayer(o,e){
  if(S.busy)return;
  if(S.answer){S.answer(o.id);return}
  const ids=new Set(e.shiftKey||e.ctrlKey||e.metaKey?S.selected:[]);
  if(ids.has(o.id))ids.delete(o.id);else ids.add(o.id);
  S.open(ids.size?'properties':'figure');
  selectObjects([...ids]);
  if(e.detail===0&&$('navigator').hidden)$('margin').focus({preventScroll:true});
}

function layer(o){
  const name=o.label||o.id;
  const key=S.groups.find(g=>g.keys.includes(o.id))?.key;
  const b=button('Select layer '+name,e=>pickLayer(o,e),'index-layer');
  const chip=el('i','chip');
  chip.style.setProperty('--tone','#'+o.color);
  b.replaceChildren(chip,el('span','',name));
  b.dataset.layer=o.id;
  b.title=[name+'  ['+o.id+']',...(o.aliases||[])].join(' · ');
  if(key)b.append(el('em','',key));
  if(o.locked)b.append(sym('lock'));
  if(o.hidden)b.append(sym('hidden'));
  if(o.locked||o.hidden)b.setAttribute('aria-label',b.getAttribute('aria-label')+
    (o.locked?', locked':'')+(o.hidden?', hidden':''));
  return b;
}

function asset(item,images){
  const b=button('Find '+item.label+' in Library',()=>{
    S.open('components');
    const panel=$('margin');
    const search=panel.querySelector('input[type=search]');
    panel.querySelector('select').value='';
    search.value=item.id;
    search.dispatchEvent(new Event('input'));
    const match=nodes('.motif',panel).find(n=>n.dataset.key===item.id);
    (match||search).focus();
  },'index-asset');
  b.replaceChildren(images.watch('/api/icons/'+encodeURIComponent(item.id)),el('span','',item.label),sym('next'));
  return b;
}

export function projectIndex(){
  const search=$('index-query'),list=$('index-items'),summary=$('index-summary');
  const tabs=nodes('[data-index]',$('index-tabs'));
  const placeholders={layers:'Find a layer',assets:'Find an illustration',recent:'Find a project'};
  let section='layers',doc,images,projects,limit;
  const queries={layers:'',assets:'',recent:''};
  function selected(){
    if(section!=='layers')return;
    const ids=new Set(S.selected);
    const buttons=nodes('[data-layer]',list);
    for(const b of buttons)b.setAttribute('aria-pressed',ids.has(b.dataset.layer));
    if(!summary.children.length){
      const total=search.value.trim()?count(buttons.length,'match','matches'):count(doc.objects.length,'layer');
      summary.textContent=total+' · '+ids.size+' selected';
    }
  }
  function draw(){
    const q=search.value.trim().toLowerCase();
    const matches=parts=>parts.some(t=>t?.toLowerCase().includes(q));
    $('clear-query').hidden=!search.value;
    images?.close();
    list.replaceChildren();summary.replaceChildren();
    if(section==='recent'&&!projects){summary.textContent='Loading projects…';return}
    let rows,make;
    if(section==='layers'){
      const groups=new Set(S.groups.filter(g=>matches([g.en,g.description])).flatMap(g=>g.keys));
      rows=doc.objects.filter(o=>!q||groups.has(o.id)||
        matches([o.label,o.id,o.group,...(o.aliases||[]),...o.text.map(t=>t.value)])).reverse();
      make=layer;
    }else{
      images=thumbnails();
      if(section==='assets'){
        rows=S.catalog.items.filter(o=>!q||matches([o.label,o.zh,o.id,o.category]));
        make=o=>asset(o,images);
      }else{
        rows=projects.filter(o=>!q||matches([o.title]));
        make=(o,i)=>projectLink(o,i<6?images:null);
      }
    }
    list.append(...rows.slice(0,limit).map(make));
    if(!rows.length)list.append(el('p','hint','No matches.'));
    selected();
    if(section!=='layers')summary.textContent=count(rows.length,section==='assets'?'illustration':'project');
    if(rows.length>limit){
      const more=button('Show more',()=>{
        const first=limit;
        limit+=60;draw();
        list.children[first].focus();
      },'quiet');
      summary.replaceChildren(el('span','',limit+' of '+rows.length),more);
    }
    const active=list.querySelector('[aria-pressed=true]')||list.querySelector('button');
    for(const b of nodes('button',list))b.tabIndex=b===active?0:-1;
  }
  function change(){
    queries[section]=search.value;
    list.scrollTop=0;limit=60;
    draw();
  }
  async function browse(name){
    if(!doc)return;
    section=name;
    for(const b of tabs)b.setAttribute('aria-pressed',b.dataset.index===section);
    search.value=queries[name];
    search.placeholder=placeholders[name];
    search.setAttribute('aria-label',placeholders[name]);
    projects=null;
    change();
    if(name!=='recent')return;
    const current=doc;
    try{
      const result=await request('/api/projects');
      if(section!=='recent'||doc!==current)return;
      projects=result;draw();
    }catch(err){
      if(section==='recent'&&doc===current)summary.textContent=err.message;
    }
  }
  for(const b of tabs)b.onclick=()=>browse(b.dataset.index);
  $('project-title').onclick=()=>S.open('files');
  $('open-history').onclick=()=>S.open('history');
  search.oninput=change;
  $('clear-query').onclick=()=>{search.value='';change();search.focus()};
  search.onkeydown=e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'){
      e.preventDefault();
      if(search.value)$('clear-query').click();
      else $('viewport').focus();
    }else if(e.key==='ArrowDown'||e.key==='Enter'){
      e.preventDefault();
      const first=list.querySelector('button');
      if(first&&e.key==='Enter'&&list.childElementCount===1)first.click();
      else first?.focus();
    }
  };
  list.onkeydown=e=>{
    const b=e.target.closest('button');
    if(!b)return;
    const next={ArrowUp:b.previousElementSibling,ArrowDown:b.nextElementSibling,
      Home:list.firstElementChild,End:list.lastElementChild}[e.key];
    if(next!==undefined){
      e.preventDefault();
      (next||b).focus();
    }
  };
  list.onfocusin=e=>{
    for(const b of nodes('button',list))b.tabIndex=b===e.target?0:-1;
  };
  return ()=>{
    if(doc===S.doc){selected();return}
    const same=doc?.key===S.doc.key;
    doc=S.doc;
    search.disabled=false;
    const title=doc.name||doc.title||'Untitled figure';
    $('project-name').textContent=title;
    $('project-title').title=title+' · Open projects';
    $('project-title').setAttribute('aria-label','Open projects · '+title);
    $('page-size').textContent=doc.width+' × '+doc.height+' px';
    if(!same)queries.layers='';
    if(!same||section==='recent')browse(same?section:'layers');
    else if(section==='layers')draw();
  };
}
