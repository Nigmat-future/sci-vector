/* A source-bound file exchange, with a separate opt-in for a loopback reader. */
import { $,S,button,count,download,el,field,input,note,request,root,row,select,svg,work } from './ui.js';
import { stopComparison } from './stage.js';

export function citation({sentences,edges},submit){
  const box=el('fieldset','citation'),block=el('details','settings');
  const filter=input('search','',{placeholder:'Find a word or passage ID'});
  const options=select([]),quote=el('blockquote','passage');
  const subject=input('text','',{maxLength:120}),verb=input('text','',{maxLength:120});
  const target=input('text','',{maxLength:120}),optional=input('checkbox');
  const add=button('Check and add arrow',()=>{
    for(const part of [subject,verb,target])if(!part.value.trim()){part.focus();return}
    const sentence=sentences[options.value];
    if(sentence)work('Checking the arrow and its source…',()=>submit({
      ...sentence,subject:subject.value.trim(),verb:verb.value.trim(),target:target.value.trim(),optional:optional.checked
    }));
  },'wide outlined');
  options.onchange=()=>{
    const sentence=sentences[options.value];
    quote.textContent=sentence?.quote||'No matching sentence.';
    add.disabled=!sentence;
  };
  filter.oninput=()=>{
    const term=filter.value.trim().toLowerCase();
    options.replaceChildren(...sentences.flatMap(({ref,quote},i)=>
      (ref+' '+quote).toLowerCase().includes(term)?[new Option(ref+' · '+quote.slice(0,72),String(i))]:[]));
    options.onchange();
  };
  filter.oninput();
  block.append(el('summary','','Cite a sentence'),
    el('p','hint',edges.length?'Add a connection to this draft. Redraw any corrections first.':'Start a connected draft in place of the unconnected subjects. You can restore this view.'),
    field('Search the selected passages',filter),field('Source sentence',options),quote,
    el('p','hint','Name both subjects and the relation. The arrow is compared with this sentence and marked if they differ.'),
    field('From subject',subject),field('Relation wording',verb),field('To subject',target),
    field('Qualified claim (dashed)',optional,'check'),add);
  box.append(block);
  return box;
}

export function reader({picture=false,base,query='',preview}){
  const block=el('details','settings');
  const content=picture?'source image, crops, label text and previous corrections':'selected manuscript passages and their references';
  block.append(el('summary','',picture?'Read objects and labels':'Read the source again'),
    el('p','hint','The question contains the '+content+'. Check it before sharing it with a reader.'),
    button('Download question',()=>work('Preparing question…',()=>
      download(base+'/question'+query,picture?'picture-question.zip':'paper-question.zip')),'outlined wide','download'),
    el('p','hint','Unzip the question. Ask your reader to fill in reply-template.json, keeping the digest. Open the completed JSON here.'));
  const upload=input('file','',{accept:'.json,application/json',hidden:true});
  const open=button('Open reply',()=>upload.click(),'outlined wide','file');
  upload.onchange=()=>{
    const file=upload.files[0];
    upload.value='';
    if(!file)return;
    if(file.size>524288){note('The reply file exceeds 512 KiB.',true);return}
    work('Checking reply against the source…',async()=>{
      const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      if(block.isConnected)await preview({file:text});
    });
  };
  block.append(upload,open);
  if(S.catalog.assistance.configured){
    const local=picture?'one view of the diagram for object boxes':'numbered source sentences for suggested arrows';
    block.append(el('p','hint','Only on request, send '+local+' to the local server running '+S.catalog.assistance.model+'.'),
      button('Preview with local model',()=>work('Waiting for local reader…',()=>preview({local:true})),'outlined wide'));
  }
  return block;
}

export function pictureReader(panel,data){
  const base=root()+'/reading',expected=S.doc.revision,stamp=S.stamp;
  const query='?expected='+expected;
  panel.append(reader({base,query,picture:true,preview:async body=>{
    const result=await request(base+'/preview'+query,body);
    if(stamp!==S.stamp)return;
    const source=await request(root()+'/source',undefined,'blob');
    if(stamp!==S.stamp)return;
    showOutlines(panel,data.labels,source,result);
  }}));
}

function showOutlines(panel,labels,source,{expected,digest,changes,skipped}){
  S.closePanel?.();
  stopComparison();
  const saved=[...panel.childNodes],offset=panel.scrollTop;
  const proof=$('proof'),url=URL.createObjectURL(source);
  const {width,height}=S.doc;
  const view=svg('svg',{viewBox:[0,0,width,height].join(' '),role:'img','aria-label':'Proposed outlines on original picture'});
  view.append(svg('image',{href:url,width,height}));
  const marks=svg('g',{class:'reading-outlines'});
  view.append(marks);
  proof.replaceChildren(view);
  proof.hidden=false;
  const close=()=>{
    S.closePanel=null;
    URL.revokeObjectURL(url);
    proof.hidden=true;
    proof.replaceChildren();
    panel.replaceChildren(...saved);
    panel.scrollTop=offset;
  };
  S.closePanel=close;
  const list=el('div','proposed-parts');
  const items=changes.map(change=>{
    const on=input('checkbox','',{checked:true});
    const word=change.ids?.length?labels.find(item=>item.id===change.ids[0]):null;
    const [x,y,r,b]=word?.box||[];
    const points=word?[[x,y],[r,y],[r,b],[x,b]]:change.outline;
    const mark=svg('polygon',{points:points.map(p=>p.join(',')).join(' '),'vector-effect':'non-scaling-stroke'});
    marks.append(mark);
    const line=field(word?word.text+' → '+change.text:change.name,on,'check');
    const highlight=value=>mark.classList.toggle('active',value);
    line.onmouseenter=on.onfocus=()=>highlight(true);
    line.onmouseleave=on.onblur=()=>highlight(false);
    on.onchange=()=>{mark.classList.toggle('omitted',!on.checked);update()};
    list.append(line);
    return {change,on};
  });
  const selected=()=>items.filter(o=>o.on.checked).map(o=>o.change);
  const tally=el('p','hint');
  const save=button('Apply selected',()=>S.change('/reading/apply',{expected,digest,changes:selected()},'review'),'solid');
  function update(){
    save.disabled=!selected().length;
    tally.textContent=selected().length+' of '+items.length+' selected. '+count(skipped.length,'suggestion')+' skipped.';
  }
  update();
  panel.replaceChildren(el('h2','','Check the outlines'),tally,
    el('p','hint','These are guides on the original image. Check boundaries and nearby arrows. Only selected changes will be saved, together in one revision.'),
    row(button('Discard',close,'outlined'),save),list);
  for(const item of skipped)panel.append(el('p','finding',
    [item.name||item.item||item.id,item.reason].filter(Boolean).join(' · ')));
  panel.scrollTop=0;
}
