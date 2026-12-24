import { $,S,el,button,input,select,field,heading,row,work,root,note,request,download } from './ui.js';
import { selectObjects,atlas } from './stage.js';
import { unfold } from './unfold.js';

function saveButton(label,url,name,cls='download'){
  return button(label,()=>work('Opening file…',()=>download(url,name)),cls,'download');
}
export function deliver(result,options){
  return work(options.mode==='motion'?'Rendering frames…':'Preparing files…',async()=>{
    const version=S.doc.revision;
    const data=await request(root()+'/deliver',{expected:version,...options});
    result.replaceChildren(el('h3','','Version '+version),
      saveButton('Download all files',data.zip,'Sci-Vector-v'+version+'.zip','solid wide'));
    for(const [name,url] of Object.entries(data.files))result.append(saveButton(name,url,name));
    if(data.native)result.append(el('p','hint','Check other slides and speaker notes before sharing the full deck.'));
    note('Export saved with the local project.');
    result.scrollIntoView({block:'nearest'});
  });
}
const titles={single:'Single column',double:'Double column','nature-single':'Nature · Single column','nature-double':'Nature · Double column',
  'plos-column':'PLOS ONE · Text column','plos-page':'PLOS ONE · Full page'};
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
function settings(area,files){
  const presets=S.catalog.profiles;
  const preset=select(presets.map(p=>[p.id,titles[p.id]||p.label]));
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
  reset();preset.onchange=reset;
  for(const control of [preset,width,dpi,font,line,color])control.oninput=()=>{files.replaceChildren();preview.replaceChildren()};
  const more=el('details','settings');
  more.append(el('summary','','Thresholds and TIFF color'),row(field('Min. type (pt)',font),field('Min. line (pt)',line)),field('TIFF color space',color),
    el('p','hint','The default CMYK conversion has no press profile. Use the CLI to supply a specific ICC file.'));
  const inspect=button('Run preflight',()=>work('Checking at print size…',async()=>{
    const data=await request(root()+'/preflight',options());
    findings(preview,data);
    preview.scrollIntoView({block:'nearest'});
  }),'outlined wide','check');
  inspect.id='preflight';
  area.append(field('Journal and column',preset),row(field('Width (mm)',width),field('Resolution (dpi)',dpi)),more,
    el('p','hint','Includes TIFF, PDF, PNG, SVG, PPTX, a caption and a preflight report. Check the current journal guidelines.'),inspect,preview);
  return options;
}
export function output(){
  const panel=heading('Export','Save a copy');
  const mode=select([['office','Editable figure'],['detail','Illustrated detail plate'],['unfold','Unfold a group'],['print','For publication'],['motion','Animation']]);
  mode.id='delivery-mode';
  const area=el('div','settings-body'),files=el('div','files');
  files.id='files';
  const only=input('checkbox');
  const submit=button('Prepare files',()=>{},'solid wide','download');submit.id='deliver';
  function draw(){
    if(S.closePanel){S.closePanel();S.closePanel=null}
    area.replaceChildren();files.replaceChildren();
    submit.hidden=mode.value==='motion';
    submit.disabled=false;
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
    if(mode.value==='print'){
      const options=settings(area,files);
      submit.onclick=()=>deliver(files,{mode:'print',paper:options()});
      return;
    }
    only.checked=Boolean(S.isolated);
    only.disabled=!S.selected.length;
    only.onchange=()=>files.replaceChildren();
    area.append(el('p','hint','Includes editable PowerPoint, SVG, PDF, PNG and figure JSON. Selection marks and the letter key stay in the editor.'),
      field('Selection only ('+S.selected.length+')',only,'check'));
    if(S.doc.native)area.append(el('p','hint','The full PPTX retains other slides and notes. Photos and charts may be omitted in extracted artwork and other formats.'));
    else area.append(el('p','hint','To bring PowerPoint edits back, keep the full deck. This export is version '+S.doc.revision+'.'));
    submit.onclick=()=>deliver(files,{mode:'office',only:only.checked?S.selected:[]});
  }
  panel.append(field('Format',mode),area,submit,files);
  mode.onchange=draw;draw();
}
