import { $,S,el,button,count,download,input,field,select,heading,row,work,request,note,root,step } from './ui.js';
import { reader, citation } from './reader.js';
import { spatial } from './spatial.js';

const themes={estuary:'Estuary',marine:'Marine',umber:'Umber',nocturne:'Nocturne',graphite:'Graphite',herbarium:'Herbarium'};
const layouts={flow:'Sequence',focus:'Focal point',panels:'Parallel views',landscape:'Landscape'};
function extension(file){return file.name.toLowerCase().split('.').pop()}
function chooser(label,accept,callback){
  const upload=input('file','',{accept});upload.hidden=true;
  upload.onclick=event=>event.stopPropagation();
  const b=button(label,()=>upload.click(),'wide outlined','file');
  upload.onchange=async()=>{
    const file=upload.files[0];
    if(!file)return;
    upload.value='';
    if(file.size>72000000){note('Files up to 72 MB are supported. Try a single figure or a shorter extract.',true);return}
    await callback(file);
  };
  b.append(upload);
  return b;
}
function make(kind,options={}){
  return work('Creating figure…',async()=>S.load(await request('/api/new',{kind,...options})));
}
export async function files(){
  const panel=heading('File','Projects');
  panel.append(button('Start with a description',()=>S.open('draft'),'outlined wide','pen'));
  const blank=el('details','settings');
  const title=input('text','',{placeholder:'Untitled figure',maxLength:200});
  const width=input('number',1600,{min:64,max:8192}),height=input('number',1050,{min:64,max:8192});
  blank.append(el('summary','','Blank figure'),field('Title',title),row(field('Width (px)',width),field('Height (px)',height)),
    button('Create figure',()=>make('blank',{title:title.value.trim()||'Untitled figure',width:+width.value,height:+height.value}),'wide outlined'));
  panel.append(button('Start with a manuscript',()=>S.open('draft'),'solid wide','pen'),
               button('2.5D scene',()=>work('Opening the section editor…',spatial),'outlined wide','stack'),
               blank);
  panel.append(el('h3','','Open a file'));
  const number=input('number',1,{min:1,max:10000});
  const ocr=input('checkbox','',{checked:true}),detail=input('checkbox');
  const settings=el('details','settings');
  settings.append(el('summary','','Slide and recognition settings'),field('Slide number',number),
                       field('Recognize text (OCR)',ocr,'check'),field('Trace finer details',detail,'check'));
  panel.append(chooser('Open PPTX, PNG, JPEG or JSON','.pptx,.png,.jpg,.jpeg,.json',file=>
    work('Reading objects and layers…',async()=>{
      const endpoint='/api/import?'+new URLSearchParams({kind:extension(file),name:file.name.replace(/\.[^.]+$/,'' ).slice(0,160),slide:number.value||1,ocr:ocr.checked,detail:detail.checked});
      await S.load(await request(endpoint,file));
    })),settings,
    el('p','hint','Open a figure graph or a self-contained scene recipe as JSON.'),
    el('p','hint','Use PNG or JPEG for diagrams. Keep photographs and measured data in their original form.'));
  if(S.doc?.scene)panel.append(button('Download original recipe',()=>
    work('Opening the original recipe…',()=>download(root()+'/scene','scene.json')),'wide outlined','download'));
  const structure=el('details','settings');
  const looks='ribbon cutout poster layered porcelain facets pattern embroidery atoms mesh bricks engraving darkfield'.split(' ');
  const look=select([['auto','Automatic'],...looks.map(k=>[k,k[0].toUpperCase()+k.slice(1)])]);
  structure.append(el('summary','','Draw a molecular structure'),field('Drawing style',look),
    chooser('Open mmCIF','.cif,.mmcif',file=>work('Drawing the structure…',async()=>{
      const params=new URLSearchParams({kind:extension(file),look:look.value,name:file.name.replace(/\.[^.]+$/,'').slice(0,160)});
      await S.load(await request('/api/import?'+params,file));
    })),el('p','hint','Choose a local, uncompressed PDBx/mmCIF file. Check the assembly and cite the original structure.'));
  panel.append(structure);
  if(S.doc){
    const entry=select([['','Read from the presentation'],...S.doc.versions.slice().reverse().map(r=>[r.id,'Version '+r.id+'  '+r.title])]);
    const sync=el('details','settings');
    sync.append(el('summary','','Merge PowerPoint edits'),field('Exported version',entry),
     el('p','hint','Select an edited copy of the full deck from this project. Conflicting changes stop the merge.'),
     chooser('Open the revised deck','.pptx',file=>work('Merging PowerPoint edits…',async()=>{
       const endpoint=root()+'/sync?'+new URLSearchParams({expected:S.doc.revision,...(entry.value?{base:entry.value}:{})});
       await S.load(await request(endpoint,file),'figure');
     })));
    panel.append(sync);
  }
  panel.append(el('h3','','Illustrated plates'),
    button('The vesicle',()=>make('sample'),'project-link','next'),
    button('Blue morpho',()=>make('morpho'),'project-link','next'),
    el('h3','','On this computer'));
  const rename=el('details','settings');
  const alias=input('text',S.doc.name||S.doc.title,{maxLength:200});
  rename.append(el('summary','','Rename this project'),field('Project name',alias),
    button('Save name',()=>{if(!alias.value.trim()){alias.focus();return}
      S.change('/name',{name:alias.value.trim()},'files')},'quiet'));
  panel.append(rename,el('p','hint','Sci Vector '+S.catalog.version+' · Local workspace'));
  const list=el('div','projects');panel.append(list);
  const items=await request('/api/projects');
  for(const item of items){
    const b=button(item.title||'Untitled',()=>work('Opening…',async()=>S.load(await request('/api/projects/'+item.key))),'project-link');
    b.replaceChildren(el('span','',item.title),el('small','','v'+item.revision));
    b.setAttribute('aria-pressed',item.key===S.doc?.key);list.append(b);
  }
}
export function history(){
  const panel=heading('Figure','Version history','Every edit is saved locally. Choose a version to continue from there.');
  for(const row of [...S.doc.versions].reverse()){
    const b=button('Version '+row.id,()=>S.change('/jump',{target:row.id},'history'),'project-link');
    b.replaceChildren(el('span','',row.title),el('small','',row.parent?row.parent+' → '+row.id:'01'));
    b.setAttribute('aria-pressed',row.id===S.doc.revision);panel.append(b);
  }
}
function showCandidates(info,urls){
  const surface=$('contact');surface.hidden=false;
  surface.replaceChildren();
  info.layouts.forEach((name,i)=>{
    const b=button(layouts[name],()=>work('Preparing the figure…',async()=>{
      const data=await request('/api/choose',{draft:info.key,layout:name});
      await S.load(data,'figure');
      note(layouts[name]+' selected. Check the source and relationships in Review.');
    }));
    const img=new Image();img.src=urls[i];img.alt=layouts[name];
    b.replaceChildren(img,el('span','',String.fromCharCode(65+i)+'  '+layouts[name]+(info.suggested===name?' · Suggested':'')));
    surface.append(b);
  });
  S.closePanel=()=>{surface.hidden=true;surface.replaceChildren();urls.forEach(url=>URL.revokeObjectURL(url))};
}
export function draft(){
  const panel=heading('Composition','Four readings','Start with a short description or a manuscript. Verify each claim and citation in the draft.');
  const text=el('textarea');text.rows=5;text.placeholder='Describe the subject and how the parts relate…';text.maxLength=6000;
  text.value=S.idea||'';text.oninput=()=>{S.idea=text.value};
  const sample=button('Use an example',()=>{
    text.value='Draw a leaf cross-section, a stoma, a plant cell and a chloroplast.';
    S.idea=text.value;
  },'quiet');
  const palette=select(S.catalog.themes.map(t=>[t,themes[t]||t]));
  const style=select([['','Default style'],['atlas','Atlas'],['flat','Flat'],['ink','Ink'],['wash','Wash'],['relief','Relief']]);
  const methods=input('checkbox');
  const report=el('div','source-arrows');
  const settings=()=>({theme:palette.value,style:style.value||null,workflow:methods.checked});
  async function display(info,options,previous=[]){
    if(!panel.contains(report))return;
    const images=await Promise.all(info.layouts.map(name=>
      request('/api/drafts/'+info.key+'/'+name,undefined,'blob')));
    if(!panel.contains(report))return;
    S.closePanel?.();
    showCandidates(info,images.map(blob=>URL.createObjectURL(blob)));
    report.replaceChildren(el('h3','','Review the arrows'),
      el('p','hint',count(info.edges.length,'arrow')+', '+info.edges.filter(e=>e.check).length+' to check. Correct them here and redraw, or choose a composition and edit it there.'));
    if(info.checks){
      const text=info.suggested?layouts[info.suggested]+' has the fewest print warnings among layouts without print errors.':'Check the flagged relationships and layout before choosing.';
      report.append(el('p','hint',text+' Scientific interpretation needs author review.'));
    }
    for(const change of info.changes||[])report.append(el('p','finding',change));
    if(options.workflow&&!info.methods)report.append(el('p','finding','No methods were identified for this draft.'));
    if(!info.edges.length)report.append(el('p','hint','No directed relationships in this draft. Check the source before adding a connection.'));
    const base='/api/drafts/'+info.key;
    const boxes=[];
    const omit=()=>boxes.filter(o=>!o.box.checked).map(o=>o.id);
    const fixes=()=>boxes.filter(o=>o.box.checked).map(o=>o.fix()).filter(Boolean);
    async function update(path,body){
      const next=settings();
      const result=await request(base+path,{...next,...body});
      await display(result,next,[...previous.slice(-9),{info,options}]);
    }
    const redraw=button('Redraw four compositions',()=>work('Rebuilding the four views…',()=>
      update('/redraw',{omit:omit(),fixes:fixes()})),'wide outlined');
    const chosen=JSON.stringify(options);
    const changed=()=>{
      const corrected=omit().length+fixes().length>0;
      const dirty=corrected||chosen!==JSON.stringify(settings());
      for(const b of $('contact').querySelectorAll('button'))b.disabled=dirty;
      if(cite)cite.disabled=corrected;
      redraw.disabled=!dirty;
      redraw.textContent=dirty?'Redraw four compositions':'Showing current choices';
    };
    palette.onchange=style.onchange=methods.onchange=changed;
    for(const edge of info.edges){
      const box=input('checkbox','',{checked:true});
      const verb=input('text',edge.verb,{maxLength:120});
      const optional=input('checkbox','',{checked:edge.kind==='optional'});
      let reversed=false;
      const name=el('span');
      const write=()=>{
        const ends=reversed?[edge.to,edge.from]:[edge.from,edge.to];
        name.textContent=ends.join(' '+(verb.value.trim()||'→')+' ');
      };
      write();
      const turn=button('Reverse direction',()=>{
        reversed=!reversed;
        turn.setAttribute('aria-pressed',reversed);
        write();
        changed();
      },'quiet');
      turn.setAttribute('aria-pressed','false');
      box.onchange=optional.onchange=changed;
      verb.oninput=()=>{write();changed()};
      boxes.push({id:edge.id,box,fix(){
        const fix={id:edge.id},words=verb.value.trim();
        if(words&&words!==edge.verb)fix.verb=words;
        if(reversed)fix.reverse=true;
        if(optional.checked!==(edge.kind==='optional'))fix.optional=optional.checked;
        return Object.keys(fix).length>1?fix:null;
      }});
      const node=el('details');
      node.open=!!edge.check;
      node.append(el('summary','',(edge.check?'Check this arrow · ':'')+(edge.refs.join(' · ')||'Source notes')));
      node.append(el('blockquote','passage',edge.quote||'No exact sentence was supplied. Check the source in Review.'));
      for(const issue of edge.issues)node.append(el('p','finding',issue));
      node.append(field('Wording',verb),field('Uncertain (dashed)',optional,'check'),turn);
      const line=el('label','check');
      line.append(name,box);
      report.append(line,node);
    }
    report.append(redraw);
    const cite=info.sentences.length?citation(info,body=>update('/cite',body)):null;
    if(cite)report.append(cite);
    if(previous.length)report.append(button('Restore previous draft',()=>work('Restoring draft…',async()=>{
      const last=previous.at(-1);
      await display(last.info,last.options,previous.slice(0,-1));
      if(!panel.contains(report))return;
      palette.value=last.options.theme;
      style.value=last.options.style||'';
      methods.checked=last.options.workflow;
      palette.onchange();
    }),'wide outlined'));
    changed();
    if(info.source)report.append(reader({base:base+'/plan',preview:suggestion=>update('/plan/preview',{suggestion})}));
    report.scrollIntoView({block:'nearest'});
    $('viewport').scrollIntoView({block:'nearest'});
  }
  function plan(kind,body){
    return work('Drawing four compositions…',async()=>{
      const options=settings();
      const params=new URLSearchParams({kind,theme:options.theme,workflow:options.workflow});
      if(options.style)params.set('style',options.style);
      await display(await request('/api/drafts?'+params,body),options);
    });
  }
  const advice=el('p','hint');
  const purpose=select([['','From the brief'],['talk','Presentation'],['paper','Publication'],['cover','Cover']]);
  function start(){
    if(!text.value.trim()){text.focus();return}
    work('Reading the brief…',async()=>{
      const hint=await request('/api/guide',{brief:text.value.slice(0,4000)});
      if(hint.example){
        const scene=(await request('/api/spatial/examples'))[hint.example];
        const payload=x=>new Blob([JSON.stringify(x)],{type:'application/octet-stream'});
        const choice=await request('/api/spatial/recommend?starter=true&purpose='+(purpose.value||hint.purpose),payload(scene));
        const selected=choice.views[choice.selected];
        if(selected.missing.length){
          advice.textContent='Some objects may be obscured. Review the section before use.';
        }
        $('spinner').textContent='Building editable layers…';
        const result=await request('/api/import?kind=json&name='+encodeURIComponent(scene.title),payload(choice.recipe));
        S.welcome=false;
        await S.load(result);
        note('Schematic starter · view '+(choice.selected+1)+' of 3. '+(selected.missing.length?'Check obscured parts. ':'')+'Review the content and change the cut in File → 2.5D scene.');
      }else if(hint.task==='compose'){
        const options=settings();
        const params=new URLSearchParams({kind:'idea',theme:options.theme,workflow:options.workflow});
        if(options.style)params.set('style',options.style);
        await display(await request('/api/drafts?'+params,new Blob([text.value],{type:'application/octet-stream'})),options);
      }else{
        advice.textContent=({structures:'Open a local mmCIF in File or use Codex with a PDB ID.',edit:'Open the existing project and use its edit field.',evidence:'Choose the manuscript below to check the evidence.',spatial:'Open File → 2.5D scene and start with a recipe.',reconstruct:'Choose the source in File → Open a file.',explode:'Use the explode workflow in Codex with a structure or layer recipe.'})[hint.task];
      }
    });
  }
  panel.append(field('Brief',text),sample,field('Section purpose',purpose),button('Suggest a first draft',start,'wide solid','next'),
    el('p','hint','Offline sectional starters for a vesicle, kidney, tissue block or cell. Check anatomical details before use.'),advice,row(field('Palette',palette),field('Illustrations',style)),
    field('Show cited methods when available',methods,'check'),
    button('Draw four compositions',()=>{
      if(!text.value.trim()){text.focus();return}
      plan('idea',new Blob([text.value],{type:'application/octet-stream'}));
    },'solid wide'),el('h3','','Use a local source'),
    chooser('Open manuscript or FigureSpec','.docx,.txt,.pdf,.md,.json',file=>plan(extension(file),file)),
    el('p','hint','Text PDFs, DOCX, Markdown, TXT and FigureSpec JSON. The source and its index stay on this computer.'),report);
}
export function help(){
  const panel=heading('Guide','Working with plates');
  for(const [title,body] of [
    ['Select and move','Select a part or its letter. Drag to move it. Shift-click to select more, use the arrow keys to nudge and Alt-drag to pan. Press I to isolate the selection.'],
    ['Make a local edit','Combine instructions in English or Chinese. If a name matches several objects, choose one in the figure or the margin. Review the steps and affected layers before applying them together.'],
    ['Return to a version','Edits are saved locally. Ctrl Z undoes, Ctrl Y redoes. The figure number opens version history.'],
    ['Continue in PowerPoint','Export the full editable deck. After saving in PowerPoint, go to File and choose Merge PowerPoint edits.'],
    ['Look inside a group','Select a drawing and choose Export, then Unfold a group. Preview the animation or drag the slider to see each shape separately.'],
    ['Before publication','Use Review to check source passages. Check image rights, claims, citations and journal requirements. A native PPTX can contain speaker notes and other slides.']
  ])panel.append(el('h3','',title),el('p','hint',body));
  panel.append(el('h3','','Try an instruction'));
  for(const text of ['Make the second receptor blue and move it up 12 px','Make the receptor teal','Move selected right by 20 px','Enlarge selected by 15%','Rotate selected by 12 degrees']){
    panel.append(button(text,()=>{$('request').value=text;$('request').focus()},'example'));
  }
}
