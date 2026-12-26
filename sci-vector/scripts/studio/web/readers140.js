/* One revision per deliberate decision. A visual check is never automatic. */
import { S,el,heading,request,root,row,button,field,input,select,note,proposal } from './ui.js';
import { selectObjects } from './stage.js';
import { compareRegions } from './readers140-view.js';
import { hint,details,importStudy,imageDetail,paperDetail,layoutTools,handoff } from './readers140-tools.js';

export async function readers140(section){
  const picture=section==='reconstruct',stamp=S.stamp;
  const panel=heading('Source review',picture?'Compare regions':'Review relations',
    picture?'Check each part against the original pixels. Measurements require the source data.':
      'Keep the exact quotation with each arrow. Confirmation records your decision, not scientific validation.');
  const container=el('section','r14-panel');
  panel.append(container);
  if(picture)importStudy(container);
  if(!S.doc.reference||picture!==S.doc.image){
    container.append(hint(picture?'Open a PNG or JPEG schematic to compare it with the trace.':
      'Choose a manuscript and a layout, then reopen this panel from Review.'),
      button(picture?'Open a schematic':'Start with a manuscript',()=>S.open(picture?'files':'draft'),'outlined wide','file'));
    return;
  }
  const data=await request(root()+'/readers');
  if(S.stamp!==stamp||data.revision!==S.doc.revision)return;
  const base={expected:data.revision,digest:data.digest};
  const pending=data.items.filter(it=>it.status!=='confirmed').length;
  const status=el('p','r14-summary',data.complete?'All items confirmed by author':
    pending+' pending · '+data.items.length+(picture?' items':' arrows'));
  container.append(status);
  if(data.stale)container.append(el('p','finding high','Source changed. Import it as a new project before confirming this version.'));
  if(!picture&&data.source_kind==='idea')container.append(hint('This is an author brief. It is not study evidence.'));
  if(!picture)layoutTools(container,data,base,stamp);
  const selected=new Set();
  const list=el('div','r14-list'),description=el('section','r14-current');
  const search=input('search','',{placeholder:'Find a layer or ID'});
  const filter=select([
    ['all','All items'],['open','Needs review'],['flagged','Flagged'],['confirmed','Confirmed'],
    ...(picture?[['unnamed','Unnamed'],['busy','Dense or simplified'],['text','Text'],['arrow','Arrows and bars']]:[])
  ]);
  let active=data.items.find(it=>S.selected.includes(it.id))||data.items.find(it=>it.status!=='confirmed')||data.items[0];
  if(active)selected.add(active.id);
  const caption=el('p','hint');
  const checks=el('div','r14-checks');
  const comment=input('text','',{placeholder:'E.g. terminal differs from source',maxLength:300});
  const attest=input('checkbox');
  const context=input('text','',{maxLength:180,placeholder:'Copy exact condition from quote'});
  let show;
  const send=action=>{
    const ids=Array.from(selected);
    if(!ids.length)return note('Select an item before recording a decision.',true);
    const body={...base,action,ids,attested:attest.checked,note:comment.value};
    if(!picture&&ids.length===1&&ids[0]===active?.id)body.context=context.value.trim();
    const apply=()=>S.change('/readers',body,section);
    if(action==='delete')proposal('Remove '+ids.length+' cited arrow(s) from every layout? Undo restores the earlier plan.',apply);
    else apply();
  };
  const accept=button('Confirm selected',()=>send('confirm'),'solid wide','check');
  const flag=button('Flag issue',()=>send('flag'),'outlined');
  const defer=button('Defer',()=>send('defer'),'outlined');
  const decisions=[flag,defer];
  checks.append(caption,field('Review note',comment),field('I compared each selected item with its source',attest,'check'),
    accept,row(flag,defer));
  if(!picture){
    const reverse=button('Reverse',()=>send('reverse'),'quiet');
    const uncertain=button('Uncertain',()=>send('uncertain'),'quiet');
    const remove=button('Remove',()=>send('delete'),'quiet');
    decisions.push(reverse,uncertain,remove);
    checks.append(row(reverse,uncertain,remove));
  }
  function update(){
    caption.textContent=selected.size+' selected · Version '+data.revision;
    context.disabled=selected.size!==1||!selected.has(active?.id);
    const blocked=!selected.size||data.stale;
    accept.disabled=blocked||!attest.checked;
    for(const b of decisions)b.disabled=blocked;
  }
  attest.onchange=update;
  function display(item){
    active=item;
    selectObjects([item.id],!picture);
    description.replaceChildren(el('h3','',item.label),hint(item.id+' · '+item.status));
    if(picture){
      imageDetail(description,item,base);
      if(show)show(item);
    }else{
      paperDetail(description,item);
      context.value=item.context||'';
      description.append(field('Retain source condition',context));
    }
    for(const warning of item.risks)description.append(el('p','finding high',warning));
    for(const check of item.checks)description.append(el('p','finding',check));
    if(item.note)description.append(hint('Review note · '+item.note));
    attest.checked=false;
    update();
  }
  function matches(item){
    const term=search.value.trim().toLowerCase();
    return [item.id,item.label,item.verb,item.quote,...(item.words||[]).map(w=>w.text)]
      .filter(Boolean).join(' ').toLowerCase().includes(term)&&({
        all:true,open:item.status!=='confirmed',flagged:item.status==='flagged',confirmed:item.status==='confirmed',
        unnamed:item.unnamed,busy:['dense','simplified'].includes(item.complexity),
        text:item.words?.length||item.basis==='rejected',arrow:!!item.route
      })[filter.value];
  }
  function fill(){
    const entries=data.items.filter(matches);
    list.replaceChildren();
    for(const item of entries){
      const pick=input('checkbox','',{checked:selected.has(item.id)});
      pick.setAttribute('aria-label','Select '+item.id);
      pick.onchange=()=>{
        if(pick.checked)selected.add(item.id);else selected.delete(item.id);
        attest.checked=false;update();
      };
      const target=button(item.label,()=>{
        selected.clear();selected.add(item.id);comment.value='';
        const offset=list.scrollTop;
        display(item);fill();list.scrollTop=offset;
      },'r14-target');
      target.setAttribute('aria-pressed',item.id===active?.id);
      target.append(el('small','',item.id+' · '+item.status));
      list.append(row(pick,target));
    }
    if(!entries.length)list.append(hint('No matching items.'));
    update();
  }
  search.oninput=filter.onchange=()=>{
    selected.clear();attest.checked=false;comment.value='';
    const first=data.items.find(matches);
    if(first){selected.add(first.id);display(first)}
    else description.replaceChildren();
    fill();
  };
  if(data.items.length){
    container.append(row(field('Filter',filter),field('Search',search)),list,description,checks);
    display(active);fill();
    if(picture){
      show=await compareRegions(stamp);
      if(S.stamp!==stamp)return;
      if(active)show(active);
    }
  }else{
    container.append(hint('There are no active items to confirm. Use Review to inspect the source passages.'));
  }
  if(data.removed.length)container.append(details('Removed relations · '+data.removed.length,
    ...data.removed.map(r=>hint(r.stable+' · '+r.label+' · '+r.reason))));
  container.append(handoff(data,base),details('Decision history',...data.history.map(r=>hint('V'+r.id+' · '+r.action))),
    button('Back to Review',()=>S.open('review'),'quiet','back'));
  if(data.stale)note('This source no longer matches the original.',true);
}
