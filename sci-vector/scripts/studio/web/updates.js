import {S,el,button,note,request,heading,input,field,row,failure} from './ui.js';

const api='/api/updates';
const releases='https://github.com/Nigmat-future/sci-vector/releases/';
const mb=n=>(n/1048576).toFixed(1)+' MB';
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const hint=text=>el('p','hint',text);

function link(label,url){
  const a=el('a','',label);
  a.href=url;
  a.target='_blank';
  a.rel='noreferrer noopener';
  return a;
}

export async function announce(){
  let info=await request(api);
  while(info.phase==='checking_release'){
    await delay(1500);
    info=await request(api);
  }
  if(info.auto&&info.status==='available'){
    note('Sci Vector '+info.manifest.version+' is available. Open Tools > Updates.');
  }
}

async function reconnect(){
  note('Studio is restarting. Keep this tab open.');
  const end=Date.now()+120000;
  while(Date.now()<end){
    await delay(1000);
    try{
      const response=await fetch('/',{cache:'no-store',signal:AbortSignal.timeout(2500)});
      if(response.ok&&(await response.text()).includes('name="sv-token"')){
        const check=await request(api).catch(()=>null);
        if(!check){location.reload();return}
      }
    }catch{/* The previous server has closed. */}
  }
  note('Open Sci Vector.exe again or use the new Studio tab.',true);
}

export async function updates(){
  const stamp=S.stamp;
  const panel=heading('Manage','Updates');
  let timer,skill;
  S.closePanel=()=>clearTimeout(timer);
  const active=()=>S.stamp===stamp;
  async function action(path,body={}){
    clearTimeout(timer);
    if(path==='check')note('Checking GitHub…');
    if(path==='skill'&&body.confirm)note('Installing and testing the Skill…');
    try{
      const result=await request(api+'/'+path,body);
      if(result.status==='restarting')return reconnect();
      if(path==='skill'){
        skill=result;
        if(body.confirm)note('Skill upgraded. Start a new Codex session.');
      }
      if(path==='check')note(result.status==='available'?'Sci Vector '+result.manifest.version+' is available. Open Tools > Updates.':result.detail||'Check complete.');
      if(active())await show();
    }catch(error){
      failure(error);
      if(active())await show();
    }
  }
  async function show(){
    if(!active())return;
    const info=await request(api+'?details=true');
    if(!active())return;
    const {phase,status,manifest:m,history:h}=info;
    const a=m?.artifacts['windows-x64'];
    const pick={version:m?.version,sha256:a?.sha256};
    const group=el('section');
    const auto=input('checkbox','',{checked:info.auto,disabled:info.disabled});
    auto.onchange=()=>action('settings',{auto:auto.checked});
    const last=info.last?new Date(info.last*1000).toLocaleString():'Never';
    group.append(el('h3','','Sci Vector '+info.current),hint('Last checked · '+last));
    if(info.withdrawn)group.append(hint('This version has been withdrawn.'));
    if(!info.portable)group.append(hint('This folder needs a manual update.'));
    if(info.disabled)group.append(hint('Update requests are disabled by SCI_VECTOR_NO_UPDATE_CHECK.'));
    const check=button(info.last?'Check again':'Check now',()=>action('check'),'quiet');
    check.disabled=info.disabled;
    if(info.error)group.append(hint(info.error));
    if(phase==='checking_release'||phase==='checking'||phase==='downloading'){
      const line=hint(phase==='checking_release'?'Checking GitHub…':phase==='checking'?'Checking the new version…':mb(info.received)+' of '+mb(a.size));
      line.setAttribute('role','status');
      group.append(line);
      if(phase!=='checking_release')group.append(button('Cancel',()=>action('cancel')));
      timer=setTimeout(()=>show().catch(failure),1100);
    }else if(phase==='ready'){
      group.append(hint('Ready. Studio will close and reopen. Close other copies and terminals in the application folder.'),
        button('Restart and update',()=>{if(confirmRelease())action('apply',pick)},'primary'),
        button('Later',()=>S.open('figure'),'quiet'),check);
    }else{
      if(status==='available'){
        group.append(el('h3','','Version '+m.version+' · '+mb(a.size)),
          link('Release notes',releases+'tag/v'+m.version));
        if(info.portable&&m.min_updater<=1&&!info.disabled){
          group.append(row(button('Download',()=>{if(confirmRelease())action('download',pick)},'primary'),
            button('Skip this version',()=>action('settings',{skip:m.version}),'quiet')));
          if(info.skip===m.version)group.append(hint('Skipped for automatic checks.'));
        }else if(info.portable)group.append(hint('Use the manual download for this version.'));
      }else group.append(hint(status==='current'?'Sci Vector '+info.current+' is up to date.':
        info.detail||(info.auto?'Check at startup, at most once a day.':'Updates are checked only when you ask.')));
      group.append(check);
    }
    function confirmRelease(){
      return confirm('Sci Vector '+m.version+' · '+mb(a.size)+'\n'+releases+'download/v'+m.version+'/'+a.name+
        '\nSHA-256 '+a.sha256+'\nUnsigned. The checksum verifies integrity only. Continue with the self-test and update process?');
    }
    group.append(field('Check at startup',auto),hint('At most once in 24 hours. GitHub sees your IP address and request time. No project, version or device details are sent.'),
      hint(info.instructions),link('Open instructions','https://github.com/Nigmat-future/sci-vector/blob/main/docs/v1.5.2.md'));
    if(h?.result==='restored'){
      const details=el('details');
      details.append(el('summary','','View details'),hint(h.detail));
      group.append(hint('The update did not start. Version '+info.current+' was restored.'),details);
    }
    if(info.backup){
      group.append(el('h3','','Previous installation · '+mb(info.backup)));
      if(h.kept?.length)group.append(hint('Only in the backup · '+h.kept.join(', ')));
      group.append(button('Roll back',()=>{
        if(confirm('Back up projects first. The previous version may not read new settings. Restore it?'))action('rollback',{confirm:true});
      }),button('Delete backup',()=>{
        if(confirm('Permanently delete the backup, including any user files in it?'))action('cleanup',{confirm:true});
      },'quiet'));
    }
    if(info.portable){
      const current=skill||info.skill;
      const target=input('text',current?.target||'');
      group.append(el('h3','','Installed Skill'),field('Skill folder',target),
        button('Check folder',()=>action('skill',{target:target.value}),'quiet'));
      if(current){
        group.append(hint((current.version?'Version '+current.version:'No installed Skill found')+' · Backups '+mb(current.bytes)));
        if(current.recovery)group.append(hint(current.recovery));
        else if(current.version&&current.version!==info.current)group.append(button('Upgrade Skill',()=>{
          if(confirm('Close Codex first. Back up and upgrade '+current.target+'?'))action('skill',{target:current.target,confirm:true});
        }));
      }
      const offline=el('details');
      offline.append(el('summary','','Offline installation'),hint('Close Studio. Run from outside its folder with a trusted checksum.'),
        el('code','','"Sci Vector.exe" --cli update apply --from Sci-Vector-Windows.zip --sha256 <digest>'));
      group.append(offline);
    }
    group.style.overflowWrap='anywhere';
    panel.querySelector('section')?.remove();
    panel.append(group);
  }
  await show();
}
