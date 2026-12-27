/* Preview and clarify against a single revision. The local model is opt-in per request. */
import { $, S, el, button, field, select, root, note, count, work, request, cancelProposal, proposal } from './ui.js';
import { selectObjects, stopComparison, restoreView, previewChanges } from './stage.js';

function margin(kicker,title,hint){
  const panel=$('margin'),saved=[...panel.childNodes],offset=panel.scrollTop;
  const sheet=el('div','edit-plan');
  const head=el('div','heading');
  head.append(el('em','',kicker),button('Cancel',cancelProposal,'quiet'));
  sheet.append(head,el('h2','',title),el('p','hint',hint));
  panel.replaceChildren(sheet);
  panel.scrollTop=0;
  S.endPlan=()=>{
    if(!sheet.isConnected)return;
    panel.replaceChildren(...saved);
    panel.scrollTop=offset;
  };
  return sheet;
}

function caption(ids){
  if(ids.length>3)return count(ids.length,'layer');
  return ids.map(id=>S.layers.get(id)?.label||id).join(', ');
}

function question(payload,query){
  const choices=new Set(query.candidates);
  const box=query.direction?margin('Selection','Check the position',
    'The only match for “'+query.target+'” is on the other side or near the centre. Check the highlighted layer before continuing.'):
    query.guessed?margin('Selection','Is this the right shape?',
    'The drawing suggests “'+query.target+'” for this shape. Confirm it, or cancel and select the right one. Studio remembers a confirmed name once the edit is applied.'):
    margin('Selection','Which object?',
    '“'+query.target+'” matches '+count(choices.size,'layer')+'. Choose one here or in the drawing.');
  const scratch=[];
  const answer=(id,key=query.key)=>{
    if(key===query.key&&!choices.has(id)){note('Choose one of the matching layers.',true);return}
    const clarifications={...payload.clarifications,[key]:id};
    cancelProposal();
    check({...payload,clarifications});
  };
  S.answer=answer;
  for(const id of choices) {
    const o=S.layers.get(id);
    const b=button(o.label||id,()=>answer(id),'project-link');
    const chip=el('i','chip');chip.style.setProperty('--tone','#'+o.color);
    const name=el('span','',o.label||id);name.prepend(chip);
    b.replaceChildren(name,el('small','',o.hidden?'Hidden · '+id:id));
    const art=S.vectors.get(id);
    if(art){
      const show=()=>art.classList.add('candidate');
      const clear=()=>art.classList.remove('candidate');
      b.onpointerenter=show;b.onpointerleave=clear;b.onfocus=show;b.onblur=clear;
      scratch.push(clear);
    }
    box.append(b);
  }
  if(query.pick_key){
    if(S.doc.image){
      const image=el('img','edit-source');
      image.alt='Original image for comparison';
      box.append(image);
      request(root()+'/source',undefined,'blob').then(blob=>{
        if(!image.isConnected)return;
        image.src=URL.createObjectURL(blob);
        scratch.push(()=>URL.revokeObjectURL(image.src));
      }).catch(()=>{image.remove()});
    }
    const pick=button('Choose another object',()=>{
      const available=S.doc.objects.filter(o=>!o.locked&&!o.hidden&&o.visible_count&&
        !['ground','background'].includes(o.role));
      const allowed=new Set(available.map(o=>o.id));
      S.answer=id=>{
        if(allowed.has(id))answer(id,query.pick_key);
        else note('Choose a visible, unlocked object.',true);
      };
      const list=select([['','Choose a layer'],...available.map(o=>[o.id,o.label+' · '+o.id])],'');
      const confirm=button('Preview selected object',()=>S.answer(list.value),'outlined wide');
      confirm.disabled=true;
      list.onchange=()=>{confirm.disabled=!list.value};
      pick.replaceWith(el('p','hint','Click the object in the drawing, or choose its layer below.'),
        field('Choose a different layer',list),confirm);
      $('proposal').querySelector('p').textContent='Point to an object to preview the edit.';
      list.focus({preventScroll:true});
    },'outlined wide');
    box.append(pick);
  }
  const reset=S.endPlan;
  S.endPlan=()=>{scratch.forEach(clear=>clear());reset()};
  $('proposal').querySelector('p').textContent=query.direction?'Check the position or choose another object.':
    query.guessed?'Is this the right shape? Confirm it in the list.':
    'Which object? Choose one in the figure or the list.';
  $('proposal').hidden=false;
  $('apply').hidden=true;
  box.querySelector('.project-link')?.focus({preventScroll:true});
  if(matchMedia('(max-width:860px)').matches)box.scrollIntoView({block:'nearest'});
}

const number=x=>Math.round(x*100)/100;
function describe(s){
  switch(s.op){
    case 'recolor':return 'Set colour to #'+s.color;
    case 'rotate':return 'Rotate '+number(s.degrees||0)+'°';
    case 'scale':return 'Scale to '+number(100*(s.factor??1))+'%';
    case 'opacity':return 'Set opacity to '+number(100*(s.alpha??1))+'%';
    case 'move':return 'Move '+[s.dx&&number(Math.abs(s.dx))+' px '+(s.dx>0?'right':'left'),
      s.dy&&number(Math.abs(s.dy))+' px '+(s.dy>0?'down':'up')].filter(Boolean).join(', ');
    case 'text':return 'Replace text with “'+s.text+'”';
    case 'rename':return 'Rename to “'+s.text+'”';
    case 'front':return 'Bring to front';
    case 'back':return 'Send to back';
    default:return s.op[0].toUpperCase()+s.op.slice(1);
  }
}

function details(plan,assisted){
  const title=count(plan.changed.length,'layer')+' affected';
  const scope=plan.untouched+' unchanged. '+(plan.dependent.length?
    count(plan.dependent.length,'connected layer')+' included. ':'')+'The edit saves as one revision.';
  const panel=margin(assisted?'Local suggestion':'Edit preview',title,scope);
  if(assisted)panel.append(el('p','finding','Check every target, value and direction before applying this suggestion.'));
  const list=el('ol','plan-list');
  for(const s of plan.steps){
    const li=el('li'),title=el('strong','',describe(s));
    if(s.color){
      const ink=el('i','chip');ink.style.setProperty('--tone','#'+s.color);title.prepend(ink);
    }
    li.append(title,el('p','',caption(s.ids)),el('small','',s.ids.join(', ')));
    list.append(li);
  }
  panel.append(list);
  if(plan.dependent.length)panel.append(el('p','hint','Linked changes · '+caption(plan.dependent)));
}

function check(payload){
  const assisted=Boolean(payload.assist),stamp=S.stamp;
  work(assisted?'Waiting for the local model…':'Checking the selection…',async()=>{
    const plan=await request(root()+'/edit',{...payload,preview:true});
    if(stamp!==S.stamp||payload.prompt!==$('request').value.trim())return;
    if(plan.question){question(payload,plan.question);return}
    const ids=[...new Set(plan.steps.flatMap(s=>s.ids))];
    selectObjects(ids);
    previewChanges(plan);
    if(assisted||plan.steps.length>1||plan.dependent.length||ids.length>1||plan.steps[0].op==='delete'){
      details(plan,assisted);
    }
    const summary=assisted?'Local suggestion':plan.steps.length>1?count(plan.steps.length,'step'):'Preview';
    proposal(summary+' · '+caption(ids),async()=>{
      // Never sample again on Apply. Commit exactly the validated model output.
      const save=assisted?{expected:payload.expected,steps:plan.steps}:payload;
      if(!await S.send(save))return false;
      $('request').value='';
      return true;
    });
    $('proposal').scrollIntoView({block:'nearest'});
  });
}

function prepare(){
  cancelProposal();stopComparison();restoreView();
  if(!['figure','layers','properties'].includes(S.panel)||S.split)S.showFigure();
}

export function submitEdit(){
  if(!S.doc||S.busy)return;
  const prompt=$('request').value.trim();
  if(!prompt){$('request').focus();return}
  prepare();
  check({prompt,selection:[...S.selected],expected:S.doc.revision});
}

export function modelPreview(){
  if(S.busy||!S.catalog.assistance?.configured)return;
  const prompt=$('request').value.trim();
  if(!prompt){note('Enter an instruction first.');$('request').focus();return}
  prepare();
  const selection=[...S.selected],expected=S.doc.revision;
  const panel=margin('Local model','Request a suggestion',
    'This sends the instruction and layer IDs, short names, colours and positions to '+S.catalog.assistance.model+' on this computer.');
  panel.append(el('p','quote',prompt),
    el('p','hint',selection.length?'Scope · '+caption(selection):'Scope · all unlocked, visible foreground layers'),
    button('Request preview',()=>{
      cancelProposal();check({prompt,selection,expected,assist:true});
    },'solid wide'),
    el('p','hint','No image is sent. You can review every step before making an edit.'));
  panel.querySelector('.solid').focus();
}

export function suggestNames(panel,parts){
  if(!S.catalog.assistance?.configured||!parts.length||parts.length>6)return;
  const ids=parts.map(o=>o.id), expected=S.doc.revision;
  const entry=el('details','settings');
  const results=el('div');
  const ask=button('Suggest names',()=>work('Checking the selected crops…',async()=>{
    const data=await request(root()+'/suggest-names',{expected,selection:ids});
    if(!entry.isConnected||data.revision!==S.doc.revision)return;
    results.replaceChildren(el('p','finding','Tentative visual labels. Check them against the original figure.'));
    const choices=[];
    for(const o of data.suggestions){
      const line=el('label','check');
      const use=el('input');use.type='checkbox';
      use.disabled=!o.name||o.name===S.layers.get(o.id).label;
      line.append(el('span','',o.id+' · '+(o.name||'Uncertain')),use);
      results.append(line,el('p','hint',o.evidence));
      choices.push([use,o]);
    }
    const accept=button('Rename checked layers',()=>{
      const steps=choices.filter(([use])=>use.checked).map(([,o])=>({op:'rename',ids:[o.id],text:o.name}));
      if(steps.length)S.send({steps,expected});
    },'outlined wide');
    accept.disabled=true;
    results.onchange=()=>{accept.disabled=!choices.some(([use])=>use.checked)};
    results.append(accept);
  }),'outlined wide');
  entry.append(el('summary','','Identify with a local model'),
    el('p','hint','Send '+count(ids.length,'crop')+' from the original image, with nearby context, to '+
      S.catalog.assistance.model+' on this computer. The layer names stay unchanged until you choose them.'),ask,results);
  panel.append(entry);
}
