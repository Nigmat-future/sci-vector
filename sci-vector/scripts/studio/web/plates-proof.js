import { S,button,el,field,heading,input,note,request,root,row,select } from './ui.js';
import { selectObjects } from './stage.js';
import { action,checked,files,group,hint,preview,selectSources,sourceRef,values } from './plates-common.js';
import { measureDelivery,printCopy,printDefaults,sizeNote } from './delivery-preview.js';

export function draw(){
  const area=heading('Print room','Publication proof','Inspect the source, then compare the final PNG at the same print settings.');
  const mode=select([['one','Figure & colour'],['matrix','Journal Sheet · multiple figures']]);
  const stage=preview(),body=el('div','plate-form');
  const summary=measureDelivery();
  area.append(field('Proof type',mode),body,button('Back to export',()=>S.open('export'),'quiet wide','back'));
  async function change(){
    stage.clear();body.replaceChildren();body.oninput=null;
    const loading=hint('Checking page size and type…');
    body.append(loading);
    try{
      const data=await summary;
      if(!loading.isConnected)return;
      loading.remove();
      if(mode.value==='matrix')matrix(body,data.layout_width_mm);else single(body,stage,data);
    }catch(error){
      if(!loading.isConnected)return;
      if(mode.value==='matrix'){loading.remove();matrix(body,null);return}
      loading.textContent=error.message;
    }
  }
  mode.onchange=change;change();
}
function matrix(area,layoutWidth){
  const result=el('div'),figures=group('Figures in this workspace',true);
  const [one,a]=checked('Single · 85 mm',true),[two,b]=checked('Double · 180 mm',true);
  const widths=input('text',[85,180].includes(layoutWidth)?'':layoutWidth??89,{placeholder:'89, 114',maxLength:80});
  let list=[],checks=[];
  const run=action('Build Journal Sheet','Preparing actual-size proofs…',async()=>{
    const sources=checks.filter(([,tick])=>tick.checked).map(([id])=>sourceRef(list,id));
    const profiles=[...(a.checked?['single']:[]),...(b.checked?['double']:[])];
    const custom=values(widths.value);
    if(!sources.length||!profiles.length&&!custom.length)throw new Error('Choose a figure and at least one print width.');
    const answer=await request(root()+'/proof/matrix/deliver',{expected:S.doc.revision,sources,profiles,widths:custom});
    result.replaceChildren(el('h3','',answer.rows.length+' size checks'));
    for(const item of answer.rows){
      const line=el('div','finding');
      line.append(el('strong','','Fig. '+item.figure+' · '+item.title+' · v'+item.revision),
        el('p','',item.width_mm+' mm  ·  '+item.status+'  ·  '+item.findings+' findings  ·  '+(item.page?'PDF p. '+item.page:'No PDF page')));
      result.append(line);
    }
    files(result,answer,'journal-sheet',[['proof.pdf','Actual-size PDF'],['matrix.csv','Matrix CSV'],['report.json','Full report JSON']]);
    result.scrollIntoView({block:'nearest'});
  },'solid wide','check');
  run.disabled=true;
  area.append(figures,one,two,field('Extra widths (mm)',widths),hint('Select up to 12 figures and 36 checks. The offline index links each eligible result to its PDF page.'),run,result);
  area.oninput=()=>result.replaceChildren();
  request('/api/projects').then(items=>{
    if(!run.isConnected)return;
    list=items;
    for(const [key,title] of selectSources(items)){
      const [line,tick]=checked(title,key===S.doc.key);
      checks.push([key,tick]);figures.append(line);
    }
    run.disabled=false;
  }).catch(err=>note(err.message,true));
}
function single(area,stage,summary){
  const {profiles,id}=printDefaults(summary,'nature-single');
  const choices=profiles.map(p=>[p.id,p.label]);
  const packs=S.content?.('profile')||[];
  const packIndex=packs.findIndex(p=>p.id===S.chosenPack?.id);
  if(S.chosenPack?.kind==='profile')S.chosenPack=null;
  const repeat=S.proofAgain?.key===S.doc.key?S.proofAgain:null;
  S.proofAgain=null;
  const selected=packIndex>=0?'pack'+packIndex:repeat?.preset||id;
  const preset=select([...choices,...packs.map((p,i)=>['pack'+i,p.name+' · r'+p.revision])],selected);
  const width=input('number',89,{min:25.4,max:1422.4,step:.1}),dpi=input('number',450,{min:72,max:2400});
  const color=select([['RGB','RGB'],['CMYK','CMYK']]);
  const paper=input('color','#ffffff'),icc=input('file','',{accept:'.icc,.icm'});
  const advanced=group('Type, lines & press profile');
  const font=input('number',5,{min:.1,max:400,step:.1}),line=input('number',.25,{min:.01,max:100,step:.01});
  const iccField=field('CMYK output ICC · optional',icc);
  const size=hint('');
  size.setAttribute('aria-live','polite');
  const update=()=>{size.textContent=sizeNote(summary,+width.value)};
  function reset(){
    const data=preset.value.startsWith('pack')?packs[+preset.value.slice(4)].data:profiles.find(p=>p.id===preset.value);
    width.value=data.width_mm;dpi.value=data.dpi??300;color.value=data.color_mode??'RGB';
    font.value=data.min_font_pt??7;line.value=data.min_line_pt??.25;
    iccField.hidden=color.value!=='CMYK';icc.value='';
    update();
  }
  preset.onchange=reset;color.onchange=()=>{iccField.hidden=color.value!=='CMYK';icc.value=''};reset();
  if(repeat){
    const profile=repeat.paper;
    width.value=profile.width_mm;dpi.value=profile.dpi;color.value=profile.color_mode;
    font.value=profile.min_font_pt;line.value=profile.min_line_pt;
    iccField.hidden=color.value!=='CMYK';paper.value=repeat.background;
    update();
  }
  const config=()=>({expected:S.doc.revision,paper:{
    id:preset.value.startsWith('pack')?'custom':preset.value,width_mm:+width.value,dpi:+dpi.value,
    color_mode:color.value,min_font_pt:+font.value,min_line_pt:+line.value
  }});
  const settings=el('div'),source=el('div'),pixels=el('div'),bundle=el('div');
  advanced.append(row(field('Min. type (pt)',font),field('Min. line (pt)',line)),field('TIFF mode',color),iccField,
    hint('An unmanaged CMYK conversion needs a separate press check. PNG is sRGB and retains transparency.'));
  settings.append(field('Profile',preset),row(field('Width (mm)',width),field('Resolution (dpi)',dpi)),size,advanced);
  const clear=()=>{
    update();stage.clear();source.replaceChildren();pixels.replaceChildren();bundle.replaceChildren();
    for(const tick of Object.values(ticks))tick.checked=false;
  };
  settings.oninput=clear;
  async function scan(){
    stage.clear();
    const {before}=await request(root()+'/proof/repair',config());
    findings(source,before,stage,config,async value=>{
      width.value=value;clear();await scan();
    },()=>({key:S.doc.key,paper:config().paper,preset:preset.value,background:paper.value}));
  }
  area.append(settings,action('Check source layers','Inspecting final-size type and strokes…',scan,'outlined wide','check'),source);
  const showPixels=async data=>{
    const {modes,eligible_pairs,analysis_px}=data.pixels;
    pixels.replaceChildren(el('h3','','Pixel proof'),hint(eligible_pairs?
      eligible_pairs+' comparable boundaries. Loss is a share of pairs in this image. It does not estimate a share of people.':
      'No comparable samples. Check the image visually.'));
    for(const [name,info] of Object.entries(modes)){
      const xy=info.largest_loss?.xy;
      const loss=info.lost_percent;
      const text=name==='original'?'Reference':name+'  ·  '+(loss==null?'No samples':loss.toFixed(2)+'% loss');
      pixels.append(action(text,'Viewing pixels…',()=>stage.file(data.files[name+'.png'],name),'quiet wide','eye'));
      if(xy)pixels.append(hint('Largest loss at '+xy.map(pair=>'('+pair.join(', ')+')').join(' to ')+'.'));
    }
    pixels.append(hint('Coordinates start at the upper left of the '+analysis_px.join(' × ')+' analysis image. Red marks exclude greyscale.'),
      row(action('Loss map','Opening the map…',()=>stage.file(data.files['map.png'],'Loss map')),
        action('Six views','Opening the sheet…',()=>stage.file(data.files['proof.png'],'Six colour views'))),
      button('Back to artwork',stage.clear,'quiet wide','back'));
    await stage.file(data.files['proof.png'],'Six colour views');
  };
  const background=()=>paper.value.slice(1);
  paper.oninput=()=>{stage.clear();ticks.color.checked=false;pixels.replaceChildren();bundle.replaceChildren()};
  area.append(el('h3','','Final PNG'),field('Paper behind transparent pixels',paper),
    hint('White by default. Compare greyscale, protanopia, deuteranopia and tritanopia simulations with the composite and loss map.'),
    action('Run Colour Proof','Comparing rendered pixels…',async()=>{
      const data=await request(root()+'/proof/pixels/deliver',{...config(),background:background()});
      await showPixels(data);
      files(pixels,data,'colour-proof',[['proof.pdf','Six-view PDF'],['pixel-report.json','Coordinates JSON']]);
    },'outlined wide','eye'),pixels);
  const manual=group('Author checklist'),ticks={};
  for(const [key,label] of [['labels','Labels & units'],['color','Colour and print legibility'],['credits','Sources & permissions'],['guidelines','Current journal instructions']]){
    const [line,tick]=checked(label);manual.append(line);ticks[key]=tick;
  }
  const notes=el('textarea');notes.maxLength=1820;notes.placeholder='Reason for retaining a warning';
  manual.append(field('Review notes included in the ZIP',notes));
  manual.oninput=()=>bundle.replaceChildren();
  area.append(manual,hint('Unchecked items stay open. Preflight cannot certify journal acceptance.'),
    hint('Vector PDF and SVG, raster TIFF and PNG. '+printCopy()),
    action('Prepare verified files','Reading back the delivered artwork…',async()=>{
      const review=Object.fromEntries(Object.entries(ticks).map(([key,t])=>[key,t.checked]));
      const file=icc.files[0];
      const pack=preset.value.startsWith('pack')?packs[+preset.value.slice(4)]:null;
      const description=pack?'Profile pack '+pack.id+' · r'+pack.revision+'\n':'';
      const body={...config(),review:{...review,notes:description+notes.value},background:background()};
      if(file&&color.value==='CMYK'){
        if(file.size>16777216)throw new Error('Choose a CMYK profile up to 16 MiB.');
        body.icc_base64=await new Promise((ok,fail)=>{
          const reader=new FileReader();reader.onload=()=>ok(reader.result.split(',')[1]);
          reader.onerror=()=>fail(new Error('Cannot read this ICC profile.'));reader.readAsDataURL(file);
        });
      }
      const data=await request(root()+'/proof/deliver',body);
      await showPixels(data);
      const m=data.handoff,tiff=m.files['figure.tiff'];
      bundle.replaceChildren(el('h3','','Handoff · '+(m.status==='pass'?'No preset warnings':'Review findings')),
        hint('PPTX, PDF and SVG · '+m.files['figure.pptx'].width_mm.toFixed(2)+' × '+m.files['figure.pptx'].height_mm.toFixed(2)+' mm.'),
        hint('TIFF · '+tiff.width_px+' × '+tiff.height_px+' px · '+tiff.mode+' · '+tiff.icc_status+' · '+m.findings.length+' findings.'));
      files(bundle,data,'publication',[['handoff.json','Readback & review record'],['report.md','Source findings'],['proof.pdf','Colour proof PDF']]);
      bundle.scrollIntoView({block:'nearest'});
    },'solid wide','download'),bundle);
  if(repeat)scan().catch(err=>note(err.message,true));
}
function findings(area,data,stage,config,fit,recheck){
  const d=data.dimensions,issues=data.issues;
  area.replaceChildren(el('h3','',issues.length?issues.length+' source findings':'No preset warnings'),
    hint(d.width_mm.toFixed(2)+' × '+d.height_mm.toFixed(2)+' mm · '+d.dpi+' dpi'));
  if(data.fit_width_mm>=25.4)area.append(action('Recheck at '+data.fit_width_mm+' mm','Checking the height limit…',()=>fit(data.fit_width_mm)));
  const fixes=[],seen=new Set(),report=el('div');
  const jump=id=>{stage.clear();selectObjects([id])};
  const list=el('div','plate-findings');
  for(const issue of issues){
    const item=el('div','finding '+issue.severity);
    const id=issue.layer,layer=S.layers.get(id),key=id+':'+issue.code;
    if(layer)item.append(button(layer.label||id,()=>jump(id),'quiet','spot'));
    item.append(el('p','',issue.message));
    if(layer&&!seen.has(key)&&['line_too_thin','font_too_small'].includes(issue.code)){
      seen.add(key);
      const [line,tick]=checked(issue.code==='line_too_thin'?'Widen fine strokes':'Enlarge small type');
      tick.disabled=layer.locked||S.doc.native;item.append(line);
      fixes.push(()=>tick.checked?{code:issue.code,layer:id}:null);
    }
    list.append(item);
  }
  area.append(list);
  for(const [color,ids] of Object.entries(data.swatches)){
    const box=group('Inspect #'+color+' · '+ids.length+' layers');
    const next=input('color','#'+color);
    box.append(field('Replace in selected layers only',next));
    for(const id of ids){
      const layer=S.layers.get(id),[check,tick]=checked(layer?.label||id);
      tick.disabled=layer?.locked||S.doc.native;
      box.append(row(check,button('Locate',()=>jump(id),'quiet','spot')));
      fixes.push(()=>tick.checked?{code:'cvd_pair',layer:id,original:color,replacement:next.value.slice(1)}:null);
    }
    area.append(box);
  }
  if(S.doc.native){area.append(hint('Preserve this deck by making corrections in PowerPoint.'));return}
  if(!fixes.length)return;
  area.oninput=()=>{stage.clear();report.replaceChildren()};
  area.append(action('Preview corrections','Checking the proposed changes…',async()=>{
    const body={...config(),fixes:fixes.map(f=>f()).filter(Boolean)};
    if(!body.fixes.length)throw new Error('Select a finding to adjust.');
    const result=await request(root()+'/proof/repair',body);
    stage.svg(result.svg,'Proposed corrections');
    report.replaceChildren(hint('After correction · '+result.after.issues.length+' findings. Check labels, overlaps and the colour key.'),
      ...result.after.issues.slice(0,8).map(issue=>hint(issue.message)),
      action('Apply one revision','Saving the correction…',async()=>{
        const doc=await request(root()+'/proof/repair',{...body,apply:true});
        S.proofAgain=recheck();
        await S.load(doc,'proof');
      },'solid wide','check'),
      button('Discard preview',()=>{stage.clear();report.replaceChildren()},'quiet wide','close'));
    report.scrollIntoView({block:'nearest'});
  },'outlined wide','eye'),report,hint('Use the author notes below to document any retained warnings.'));
}
