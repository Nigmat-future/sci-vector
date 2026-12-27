import { $,S,el,button,input,select,field,heading,row,work,root,note,request,download } from './ui.js';
import { selectObjects,atlas } from './stage.js';
import { unfold } from './unfold.js';
import { exportPreview,measureDelivery,printCopy,printDefaults } from './delivery-preview.js';

function saveButton(label,url,name,cls='download'){
  return button(label,()=>work('Opening file…',()=>download(url,name)),cls,'download');
}
export function deliver(result,options){
  return work(options.mode==='motion'?'Rendering frames…':'Preparing files…',async()=>{
    const version=S.doc.revision;
    const label=options.mode==='share'?'Scientific figure':(S.doc.name||S.doc.title||'Figure');
    const safe=Array.from(label.replace(/[^\p{L}\p{N} _-]+/gu,' ').trim()).slice(0,55).join('')||'Figure';
    const base=safe+'-v'+version;
    const data=await request(root()+'/deliver',{expected:version,...options});
    result.replaceChildren(el('h3','','Version '+version));
    if(options.mode==='print')result.append(el('p','hint',options.paper.width_mm+' mm · '+options.paper.dpi+' dpi. '+printCopy()));
    const launch=(label,kind)=>button(label,()=>work('Opening…',()=>request(data.desktop+kind,{})),'outlined wide','open');
    if(data.open_pptx)result.append(launch('Open PPTX','pptx'));
    if(data.desktop)result.append(launch('Open folder','folder'));
    if(data.files['figure.pptx']&&options.mode!=='share'){
      const suffix=options.mode==='print'?'-print':options.mode==='office'&&options.only?.length?'-selection':'';
      result.append(saveButton('Download PPTX',data.files['figure.pptx'],base+suffix+'.pptx','outlined wide'));
    }
    result.append(saveButton('Download all files',data.zip,base+'-'+options.mode+'.zip','solid wide'),
      button('Continue editing',()=>S.open('figure'),'quiet wide','back'));
    if(options.mode==='share')result.append(el('p','hint','Flattened copy. Send the ZIP to include all credits.'));
    if(options.mode==='project')result.append(el('p','hint','Keep the ZIP private. Follow REOPEN.txt to restore the history.'));
    for(const [name,url] of Object.entries(data.files)){
      const filename=options.mode==='office'?name:base+'-'+name;
      result.append(saveButton(name,url,filename));
    }
    if(data.powerpoint){
      const p=data.powerpoint;
      result.append(el('p','hint',p.kind==='selection'?
        'Selection only. This cropped slide has no checkout record. Open it as a new figure.':
        'For a return to version '+version+', keep checkout.json with the full PPTX. Use File → Merge PowerPoint edits.'));
      if(p.kind==='native'){
        result.append(el('p','hint','The full deck keeps native slides and speaker notes. Previews and vector extracts may simplify rotated text, charts, pictures and effects.'));
        for(const line of p.warnings)result.append(el('p','hint',line));
      }
    }
    note('Export saved with the local project.');
    result.scrollIntoView({block:'nearest'});
  });
}
function findings(container,data){
  const dim=data.dimensions;
  const states={pass:'No preset warnings',review:'Review findings ('+data.issues.length+')',blocked:'Resolve errors before export'};
  container.replaceChildren(el('h3','',states[data.status]),el('p','hint',
    dim.width_mm.toFixed(1)+' × '+dim.height_mm.toFixed(1)+' mm · '+dim.width_px+' × '+dim.height_px+' px'));
  for(const issue of data.issues.slice(0,40)){
    const p=el('div','finding '+issue.severity);
    if(S.layers.has(issue.layer)){
      const link=button(S.layers.get(issue.layer).label||issue.layer,()=>{
        selectObjects([issue.layer]);S.open('properties');
      },'quiet');
      p.append(link);
    }
    p.append(el('p','',issue.message));container.append(p);
  }
  if(data.issues.length>40)container.append(el('p','hint','See the full report for the remaining findings.'));
  const copy=el('details','settings');
  copy.append(el('summary','','Draft caption'),el('p','quote',data.caption));container.append(copy);
}
function settings(area,files,summary){
  const {profiles:presets,id}=printDefaults(summary,S.catalog.profiles[0].id);
  const preset=select(presets.map(p=>[p.id,p.label.replace(', ',' · ')]),id);
  preset.id='profile';
  const width=input('number','',{min:25.4,max:1422.4,step:.1});
  const dpi=input('number','',{min:72,max:2400,step:1});
  const font=input('number','',{min:.1,max:400,step:.1});
  const line=input('number','',{min:.01,max:100,step:.01});
  const color=select([['RGB','RGB'],['CMYK','CMYK']]);
  const preview=el('div','results');
  preview.id='preflight-result';
  const options=()=>({id:preset.value,width_mm:+width.value,dpi:+dpi.value,min_font_pt:+font.value,min_line_pt:+line.value,color_mode:color.value});
  function reset(){
    const profile=presets.find(p=>p.id===preset.value);
    width.value=profile.width_mm;dpi.value=profile.dpi;
    font.value=profile.min_font_pt;line.value=profile.min_line_pt;
    color.value=profile.color_mode;
  }
  reset();
  const changed=()=>{files.replaceChildren();preview.replaceChildren();update()};
  preset.onchange=()=>{reset();changed()};
  for(const control of [width,dpi,font,line,color])control.oninput=changed;
  const more=el('details','settings');
  more.append(el('summary','','Thresholds and TIFF color'),row(field('Min. type (pt)',font),field('Min. line (pt)',line)),field('TIFF color space',color),
    el('p','hint','The default CMYK conversion has no press profile. Use the CLI to supply a specific ICC file.'));
  const inspect=button('Run preflight',()=>work('Checking at print size…',async()=>{
    const data=await request(root()+'/preflight',options());
    findings(preview,data);
    preview.scrollIntoView({block:'nearest'});
  }),'outlined wide','check');
  inspect.id='preflight';
  const save=button('Save preset',()=>work('Saving print settings…',async()=>{
    await request('/api/preferences/print',options());
    note('Print preset saved in this workspace.');
  }),'outlined');
  const load=button('Use saved preset',()=>work('Loading print settings…',async()=>{
    const saved=await request('/api/preferences/print');
    preset.value=saved.id;
    reset();
    width.value=saved.width_mm??width.value;dpi.value=saved.dpi??dpi.value;
    font.value=saved.min_font_pt??font.value;line.value=saved.min_line_pt??line.value;
    color.value=saved.color_mode??color.value;
    changed();
    note('Print preset applied. Run preflight to check this figure.');
  }),'outlined');
  area.append(field('Journal and column',preset),row(field('Width (mm)',width),field('Resolution (dpi)',dpi)));
  const update=exportPreview(area,summary,()=>({mode:'print',paper:options()}));
  area.append(el('p','hint',printCopy()),more,row(save,load),
    el('p','hint','Vector PDF and SVG, raster TIFF and PNG, a caption and a preflight report. Check the current journal guidelines.'),inspect,preview);
  return options;
}
async function sharing(area,submit,files){
  submit.disabled=true;
  const message=el('p','hint','Checking visible labels and credits…');
  area.append(message);
  let data;
  try{data=await request(root()+'/sharing?expected='+S.doc.revision)}
  catch(error){message.textContent=error.message;return}
  if(!message.isConnected)return;
  message.textContent='PNG, PDF and single-slide PPTX use a flattened image on white. This removes hidden layers, source material and speaker notes. Check all visible text.';
  if(data.layout_width_mm)area.append(el('p','hint','PDF and PPTX · '+data.layout_width_mm+' mm wide. This copy cannot be merged.'));
  if(data.paths.length){
    area.append(el('p','hint','Remove local file paths before sharing. Check '+data.paths.slice(0,6).join(', ')+'.'));
    return;
  }
  const credits=el('textarea');
  credits.maxLength=4096;
  credits.value=data.credits;
  credits.placeholder='Add source, DOI, author and license as needed';
  const confirm=input('checkbox');
  area.append(field('Public credits in the ZIP',credits),
    el('p','hint',data.hidden+' hidden layers excluded. '+(data.original_deck?'Only drawn objects are included. Check for missing photos and charts. ':'')+
      'Copy any required citations from source papers and notes.'),
    field('I checked the figure and credits',confirm,'check'));
  confirm.onchange=()=>{submit.disabled=!confirm.checked;files.replaceChildren()};
  credits.oninput=()=>{confirm.checked=false;confirm.onchange()};
  submit.onclick=()=>deliver(files,{mode:'share',credits:credits.value,reviewed:confirm.checked});
}
export function output(){
  const panel=heading('Export','Save a copy');
  const mode=select([['office','Editable figure'],['share','Share a flattened copy'],['project','Private project with history'],['detail','Illustrated detail plate'],['unfold','Unfold a group'],['print','For publication'],['motion','Animation']]);
  mode.id='delivery-mode';
  const area=el('div','settings-body'),files=el('div','files');
  files.id='files';
  const only=input('checkbox');
  const submit=button('Prepare files',()=>{},'solid wide','download');submit.id='deliver';
  async function prepare(){
    const kind=mode.value;
    const selected=kind==='office'&&only.checked?[...S.selected]:[];
    const options=()=>({mode:kind,only:selected});
    const loading=el('p','hint','Checking page size and type…');
    area.replaceChildren(loading);files.replaceChildren();submit.disabled=true;
    if(kind==='office')area.prepend(field('Selection only ('+S.selected.length+')',only,'check'));
    try{
      const data=await measureDelivery(selected);
      if(!loading.isConnected)return;
      loading.remove();
      if(kind==='print'){
        const paper=settings(area,files,data);
        area.append(button('Journal Sheet & colour proof',()=>S.open('proof'),'outlined wide','check'),
          button('Arrange multiple panels',()=>S.open('panels'),'quiet wide','stack'));
        submit.onclick=()=>deliver(files,{mode:'print',paper:paper()});
      }else{
        exportPreview(area,data,options);
        area.append(el('p','hint','Editable PPTX, vector SVG and PDF, raster PNG and figure JSON.'),
          el('p','hint',data.roundtrip?
            'Keep the full PPTX and checkout.json to merge PowerPoint edits into version '+data.revision+'.':
            'This cropped slide has no checkout. Open it as a new figure.'));
        if(S.doc.native)area.append(el('p','hint','The full deck retains other slides and notes. The preview and extracts may omit photos, charts and effects.'));
        if(kind==='project'){
          area.append(el('p','hint','Keep this ZIP private. It includes history, hidden layers, input files, original slides and notes where available.'));
          if(S.doc.scene)area.append(el('p','hint','Rebuilding from the original scene omits later edits to the projection.'));
        }
        submit.onclick=()=>deliver(files,options());
      }
      submit.disabled=false;
    }catch(error){if(loading.isConnected)loading.textContent=error.message;else note(error.message,true)}
  }
  function draw(){
    if(S.closePanel){S.closePanel();S.closePanel=null}
    area.replaceChildren();files.replaceChildren();
    submit.hidden=mode.value==='motion';
    submit.disabled=false;
    if(mode.value==='share'){
      sharing(area,submit,files);return;
    }
    if(mode.value==='unfold'){
      unfold(area,submit,files,options=>deliver(files,options));
      return;
    }
    if(mode.value==='detail'){
      const ids=S.selected.filter(k=>{
        const layer=S.layers.get(k);
        return !layer.hidden&&!['ground','background'].includes(layer.role)&&k!=='ppt-background';
      });
      if(!ids.length){
        area.append(el('p','hint','Select a visible part of the drawing to enlarge it on the right.'));
        submit.disabled=true;return;
      }
      const item=S.layers.get(ids[0]);
      const group=S.groups.find(g=>g.keys.length===ids.length&&g.keys.every(k=>ids.includes(k)));
      const title=input('text',S.doc.title,{maxLength:120});
      const label=input('text',group?.en||(ids.length===1?item.label||item.id:'Selected detail'),{maxLength:120});
      const subject=select([['','All '+ids.length+' selected layers'],...ids.map(k=>[k,S.layers.get(k).label||k])]);
      const selected=()=>subject.value?[subject.value]:ids;
      const folio=input('text',atlas()?'Plate '+atlas().number:'',{maxLength:42,placeholder:'Optional'});
      const formats=new Map();
      const grid=el('div','formats');
      const detail=()=>({title:title.value,label:label.value,folio:folio.value});
      const proof=$('proof');
      const close=()=>{
        if(proof.firstChild)URL.revokeObjectURL(proof.firstChild.src);
        proof.replaceChildren();proof.hidden=true;check.lastChild.nodeValue='Preview plate';
      };
      const check=button('Preview plate',()=>{
        if(!proof.hidden){close();return}
        const stamp=S.stamp;
        work('Composing the plate…',async()=>{
          const form=detail();
          const only=selected();
          const data=await request(root()+'/detail',{expected:S.doc.revision,only,detail:form},'blob');
          if(stamp!==S.stamp||mode.value!=='detail'||only[0]!==selected()[0]||only.length!==selected().length||JSON.stringify(form)!==JSON.stringify(detail()))return;
          const img=new Image();img.src=URL.createObjectURL(data);
          img.alt=form.title+' · '+form.label;
          proof.append(img);proof.hidden=false;check.lastChild.nodeValue='Back to the drawing';
          $('viewport').scrollIntoView({block:'nearest'});
        });
      },'outlined wide','eye');
      S.closePanel=close;
      subject.onchange=()=>{
        close();files.replaceChildren();
        label.value=subject.value?(S.layers.get(subject.value).label||subject.value):(group?.en||'Selected detail');
      };
      for(const element of [title,label,folio])element.oninput=()=>{close();files.replaceChildren()};
      for(const name of ['html','pptx','gif','mp4']){
        const check=input('checkbox','',{checked:name==='html'});
        formats.set(name,check);grid.append(field(name.toUpperCase(),check,'check'));
      }
      area.append(el('p','hint','Set an enlarged detail beside the full drawing. The scale compares the two views on paper.'));
      if(ids.length>1)area.append(field('Enlarge',subject));
      area.append(field('Figure title',title),field('Detail label',label),field('Plate number',folio),check,el('h3','','Optional animation'),grid,
        el('p','hint','The still plate includes PPTX, SVG, PDF and PNG. MP4 requires FFmpeg. Complex drawings take longer to render.'));
      submit.onclick=()=>deliver(files,{mode:'detail',only:selected(),detail:detail(),
        formats:[...formats.keys()].filter(k=>formats.get(k).checked),width:1920,fps:30});
      return;
    }
    if(mode.value==='motion'){
      area.append(button('Set motion and timing',()=>S.open('motion'),'solid wide','play'));return;
    }
    only.checked=Boolean(S.isolated&&S.selected.length);
    only.disabled=!S.selected.length;
    only.onchange=()=>{S.closePanel?.();S.closePanel=null;prepare()};
    prepare();
  }
  panel.append(field('Format',mode),area,submit,files);
  const linked=el('div','plate-links');
  for(const [key,title] of [['proof','Publication proof'],['panels','Multi-panel figure'],['explorer','Layer Explorer'],['orbit','Orbit']]){
    linked.append(button(title,()=>S.open(key),'link wide','next'));
  }
  panel.append(linked);
  mode.onchange=draw;draw();
}
