import {S,button,el,field,input,note,row,select,work} from './ui.js';
import {check,details,hint,links} from './variations.js';

const cap=s=>s[0].toUpperCase()+s.slice(1);
const number=n=>String(n+1).padStart(2,'0');

function toggles(labels,chosen){
  const list=el('div','va-options');
  const options=new Map();
  for(const [id,name] of labels){
    const line=check(name,chosen.includes(id));
    options.set(id,line.querySelector('input'));
    list.append(line);
  }
  return {
    list,
    value:()=>Array.from(options).filter(([,v])=>v.checked).map(([id])=>id),
    add:id=>{if(options.has(id))options.get(id).checked=true},
  };
}
function image(variant){
  const pic=new Image();
  pic.src=variant.image;pic.alt=variant.label;
  return pic;
}

export function study({panel,recipe,info,post,show,hide,active,keep}){
  const finishes=toggles(info.finishes.map(k=>[k,cap(k)]),[recipe.finish,recipe.finish==='halo'?'paper':'halo']);
  const palettes=toggles(info.palettes.map(k=>[k,cap(k)]),['original']);
  const overrides=recipe.items.filter(o=>o.finish);
  const parts=toggles(recipe.items.map(o=>[o.id,o.label+' · '+o.id+(o.finish?' / '+cap(o.finish):'')]),keep);
  parts.list.classList.add('va-parts');
  const protect=details('Protect objects',hint('Retain the base, section colour and effective finish of these IDs, including in Colour. Lighting can still change the displayed pixels.'),parts.list);
  const tally=el('p','va-count');
  const preview=button('Compare editions',()=>run('draw'),'solid wide','compare');
  const result=el('div','va-result');
  const output=el('div');
  const draft=check('Use draft quality for the comparison files');
  const deliver=button('Prepare comparison files',()=>run('deliver'),'outlined wide','download');
  let version=0,items=[],chosen=1,fixed=0;
  function options(){
    return {finishes:finishes.value(),palettes:palettes.value(),keep:parts.value(),draft:draft.querySelector('input').checked};
  }
  function update(){
    version++;hide();items=[];
    result.replaceChildren();output.replaceChildren();
    const value=options(),n=value.finishes.length*value.palettes.length;
    preview.disabled=deliver.disabled=n===0||n>24;
    tally.textContent=n+' / 24 editions · '+value.keep.length+' protected'+
      (!n?' · Choose a material and a palette.':n>24?' · Reduce the selection.':'');
    tally.classList.toggle('va-risk',preview.disabled);
  }
  for(const set of [finishes,palettes,parts])set.list.onchange=update;
  draft.onchange=()=>{output.replaceChildren();version++};
  const presets=S.content?.('material')||[];
  if(presets.length){
    const list=select([['','Choose a material pack'],...presets.map((p,i)=>[i,p.name])]);
    list.onchange=()=>{
      if(list.value==='')return;
      const {finish,palette}=presets[+list.value].data;
      finishes.add(finish);palettes.add(palette);update();list.value='';
    };
    panel.append(field('Add to this study',list));
    const chosen=presets.findIndex(p=>p.id===S.chosenPack?.id);
    if(chosen>=0){list.value=String(chosen);list.onchange();S.chosenPack=null}
  }
  panel.append(el('h3','','Materials'),finishes.list,
    ...(overrides.length?[hint('Existing material overrides · '+overrides.map(o=>o.id+' / '+cap(o.finish)).join(', ')+'. Protect them below to retain their finish.')]:[]),
    el('h3','','Base palettes'),palettes.list,
    hint('Palettes assign up to eight base colours before they repeat. Check category colours and the legend after shading.'),
    protect,tally,preview,result,draft,deliver,output,
    hint('Comparison files contain ordered previews, editable slides, PDF and recipes. For PowerPoint return, create a copy and use a full project export with its checkout.'));
  function run(action){
    const now=version;
    work(action==='draw'?'Comparing editions…':'Building the comparison…',async()=>{
      const response=await post(action,options());
      if(!active()||now!==version)return;
      if(action==='draw'){
        items=response.variants;chosen=items.length>1?1:0;fixed=0;
        compare();
        if(!matchMedia('(max-width:860px)').matches)result.scrollIntoView({block:'nearest'});
      }else{
        links(output,response,'Editions',[['editions.pptx','PPTX'],['editions.pdf','PDF'],['contact.png','Sheet']]);
        const risks=response.report.variants.filter(v=>v.colour_review.affected.length);
        if(risks.length)output.append(hint('Check merged colours in '+risks.map(r=>r.label+' · '+r.colour_review.affected.join(', ')).join(' / ')));
      }
    });
  }
  function compare(){
    const board=el('div','va-board');
    const pair=el('div','va-pair');
    const strip=el('div','va-strip');
    const split=input('range',50,{min:0,max:100});
    const cuts=field('Wipe',split,'va-split');
    const mode=button('Split view',()=>{
      pair.classList.toggle('va-wipe');
      cuts.hidden=!pair.classList.contains('va-wipe');
      mode.setAttribute('aria-pressed',!cuts.hidden);
      split.oninput();
    },'quiet','compare');
    cuts.hidden=true;
    split.oninput=()=>pair.style.setProperty('--split',split.value+'%');
    const nav=row(mode,cuts,button('Close preview',()=>{hide();result.replaceChildren()},'quiet','close'));
    const reference=select(items.map((x,i)=>[i,number(i)+' · '+x.label]),fixed);
    const selected=select(items.map((x,i)=>[i,number(i)+' · '+x.label]),chosen);
    const warnings=el('div');
    const open=button('Create editable copy',()=>{
      const now=version;
      const index=chosen;
      work('Creating editable copy…',async()=>{
        const copy=await post('choose',{...options(),index,confirmed:!!warnings.querySelector('input')?.checked});
        if(!active()||now!==version)return;
        await S.load(copy,'palette');
        note('Independent edition saved. Your source and its revisions are unchanged.');
      });
    },'solid wide','duplicate');
    const picks=items.map((entry,i)=>{
      const pick=button('Compare '+entry.label,()=>{chosen=i;paint()});
      pick.replaceChildren(image(entry),el('small','',number(i)+' · '+entry.label));
      return pick;
    });
    const figure=(index,title)=>{
      const frame=el('figure');
      frame.append(image(items[index]),el('figcaption','',title+' · '+number(index)+' · '+items[index].label));
      return frame;
    };
    function paint(){
      reference.value=fixed;selected.value=chosen;
      picks.forEach((p,i)=>{p.setAttribute('aria-pressed',chosen===i);p.classList.toggle('pinned',fixed===i)});
      pair.replaceChildren(figure(fixed,'Reference'),figure(chosen,'Selected'));
      const entry=items[chosen],review=entry.colour_review;
      warnings.replaceChildren();
      if(entry.issues.length)warnings.append(hint('Hidden or small · '+entry.issues.join(', ')));
      open.disabled=Boolean(review.affected.length);
      if(open.disabled){
        const confirm=check('I reviewed the merged category colours');
        confirm.onchange=()=>open.disabled=!confirm.querySelector('input').checked;
        warnings.append(el('p','va-risk',(review.cycled?'Palette repeats after eight base colours. ':'')+
          'Merged base colours affect '+review.affected.join(', ')+'.'),confirm);
      }
    }
    reference.onchange=()=>{fixed=+reference.value;paint()};
    selected.onchange=()=>{chosen=+selected.value;paint()};
    strip.append(...picks);
    board.append(nav,pair,strip);show(board);
    result.replaceChildren(field('Pinned reference',reference),field('Selected edition',selected),warnings,open);
    paint();
  }
  update();
}
