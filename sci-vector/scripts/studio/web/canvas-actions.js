import { $,S,current,step,el,input,keyButton,note } from './ui.js';
import { bounds,centre,clamp,movable,transformSteps } from './canvas-geometry.js';
import { canTransform } from './canvas-guides.js';

export const uncovered=()=>['compare-art','proof','contact'].every(id=>$(id).hidden);
export const editable=()=>S.doc&&!S.busy&&!S.preview&&!S.pending&&!S.endPlan&&
  !S.isolated&&!S.answer&&!S.split&&uncovered();

export function actions({selectObjects,fit,zoom,zoomTo,view}){
  let popup=null,save=null,snap=true;
  function close(focus=true){
    if(!popup)return;
    popup.remove();popup=save=null;
    if(focus)view.focus({preventScroll:true});
  }
  function place(box,x,y){
    const r=view.getBoundingClientRect();
    view.append(box);
    box.style.left=clamp(x-r.left,4,r.width-box.offsetWidth-4)+'px';
    box.style.top=clamp(y-r.top,4,r.height-box.offsetHeight-4)+'px';
    popup=box;
  }
  document.addEventListener('pointerdown',e=>{
    if(!popup||popup.contains(e.target))return;
    if(save){
      e.preventDefault();e.stopPropagation();
      save();
    }else close(false);
  },true);

  function editText(o,text){
    if(!editable()||!o||o.locked||!o.text.length)return;
    const group=S.vectors.get(o.id);
    if(!group)return;
    const marks=Array.from(group.querySelectorAll('text'));
    // PowerPoint relies on a precise native run index. Join reflowed lines
    // only for captions that the local editor itself can wrap again.
    const whole=!S.doc.native&&marks.length>1&&o.text.map(t=>t.value).join(' ')===o.label;
    if(!text&&!whole&&marks.length>1){S.open('properties');return}
    text??=marks[0];
    const target=whole?{value:o.label}:o.text[marks.indexOf(text)];
    if(!target||marks.length!==o.text.length){S.open('properties');return}
    close();
    if(S.selected.length!==1||S.selected[0]!==o.id)selectObjects([o.id]);
    const doc=S.doc,r=text.getBoundingClientRect();
    const form=el('form','canvas-editor'),field=input('text',target.value,{maxLength:1024,dir:'auto'});
    field.setAttribute('aria-label','Edit text');
    field.title='Enter to save · Esc to cancel';
    field.autocomplete='off';
    const done=keyButton('Save text','check',()=>save());
    const cancel=keyButton('Cancel text edit','close',()=>close());
    form.append(field,done,cancel);
    form.style.width=clamp(r.width+104,250,540)+'px';
    place(form,r.left-8,r.top+r.height/2-20);
    field.focus({preventScroll:true});field.select();
    save=async()=>{
      if(doc!==S.doc||form!==popup||!editable())return;
      const value=field.value;
      if(value===target.value){close();return}
      if(!value.trim()){note('Enter text or press Esc to cancel.',true);field.focus();return}
      done.disabled=cancel.disabled=field.readOnly=true;
      const ok=await step('text',{mark:target.mark,text:value},[o.id]);
      if(form!==popup)return;
      if(ok)close();
      else{
        done.disabled=cancel.disabled=field.readOnly=false;
        field.focus({preventScroll:true});
      }
    };
    form.onsubmit=e=>{e.preventDefault();save()};
    form.onkeydown=e=>{
      e.stopPropagation();
      if(!e.isComposing&&e.key==='Escape'&&!field.readOnly){e.preventDefault();close()}
    };
    form.onfocusout=e=>{
      if(e.relatedTarget&&!form.contains(e.relatedTarget))save?.();
    };
  }

  function commands(){
    const items=current(),first=items[0],locked=items.some(o=>o.locked);
    const visible=items.length>0&&items.every(o=>!o.hidden);
    const free=visible&&!locked;
    const copy=free&&items.every(o=>movable(o,S.doc.native));
    const list=[];
    function add(label,hint,action,enabled=true,checked){
      list.push({label,hint,action,enabled,checked});
    }
    if(items.length){
      if(items.length===1&&first.text.length)add('Edit text','F2',()=>editText(first),free);
      add('Properties','Enter',()=>S.open('properties'));
      add('Duplicate','Ctrl+D',()=>step('duplicate'),copy);
      add('Bring to front',']',()=>step('front'),free);
      add('Send to back','[',()=>step('back'),free);
      add(locked?'Unlock':'Lock','Ctrl+Shift+L',()=>{
        step(locked?'unlock':'lock',{},items.filter(o=>o.locked===locked).map(o=>o.id));
      },!items.some(o=>S.doc.native&&o.id==='ppt-background'));
      add('Hide','',()=>step('hide'),free);
      add('Delete','Del',()=>step('delete'),free);
      add('Zoom to selection','Shift+2',()=>zoomTo(bounds(items)),visible);
    }
    add('Select all','Ctrl+A',()=>{
      const ids=S.doc.objects.filter(o=>movable(o,S.doc.native)).map(o=>o.id);
      selectObjects(ids);
    });
    add('Fit to page','Shift+1',fit);
    add('Snap to objects',snap?'On':'Off',()=>{snap=!snap},true,snap);
    return list;
  }

  function showMenu(x,y){
    if(!editable()||save)return;
    close(false);
    const menu=el('div','canvas-menu'),doc=S.doc,ids=S.selected;
    menu.setAttribute('role','menu');
    menu.setAttribute('aria-label','Canvas actions');
    const buttons=[];
    for(const {label,hint,action,enabled,checked} of commands()){
      const item=el('button','',label);
      item.type='button';item.tabIndex=-1;item.disabled=!enabled;
      item.setAttribute('role',checked==null?'menuitem':'menuitemcheckbox');
      if(checked!=null)item.setAttribute('aria-checked',checked);
      const key=el('kbd','',hint);
      key.setAttribute('aria-hidden','true');
      item.append(key);
      item.onclick=()=>{
        close();
        if(editable()&&doc===S.doc&&ids===S.selected)action();
      };
      if(enabled)buttons.push(item);
      menu.append(item);
    }
    menu.onkeydown=e=>{
      e.stopPropagation();
      const i=buttons.indexOf(document.activeElement),n=buttons.length;
      const jump={ArrowDown:(i+1)%n,ArrowUp:(i+n-1)%n,Home:0,End:n-1}[e.key];
      if(jump!=null){e.preventDefault();buttons[jump].focus()}
      else if(e.key==='Escape'||e.key==='Tab'){e.preventDefault();close()}
    };
    place(menu,x,y);
    buttons[0].focus({preventScroll:true});
    menu.onfocusout=e=>{if(e.relatedTarget&&!menu.contains(e.relatedTarget))close(false)};
  }

  function keydown(e){
    if(!editable()||popup||e.altKey||e.isComposing||e.defaultPrevented||
       e.target.closest('dialog,input,select,textarea,[contenteditable]'))return;
    const key=e.key.toLowerCase(),mod=e.ctrlKey||e.metaKey;
    const here=view===e.target||e.target===document.body||view.contains(e.target);
    if(!here&&(!mod||!['a','d','l'].includes(key)))return;
    if(e.target.closest('[data-ink]'))return;
    const handle=e.target.closest('[data-handle]')?.dataset.handle;
    const arrow={ArrowLeft:-1,ArrowUp:1,ArrowRight:1,ArrowDown:-1}[e.key];
    if(!mod&&(arrow||key==='delete')&&current().some(o=>o.locked)){
      e.preventDefault();note('Unlock the selection before editing it.');return;
    }
    if(!mod&&arrow&&S.doc.native&&current().some(o=>o.source||o.target)){
      e.preventDefault();note('Move the endpoints of attached PowerPoint connectors.');return;
    }
    if(!mod&&handle&&key===' '){
      e.preventDefault();S.open('properties');return;
    }
    if(!mod&&handle&&arrow){
      e.preventDefault();
      const items=current(),turn=handle==='rotate';
      if(!canTransform(items))return;
      const degrees=turn?arrow*(e.shiftKey?15:1):0;
      const factor=turn?1:1+arrow*(e.shiftKey ? .1 : .01);
      const steps=transformSteps(items,centre(bounds(items)),factor,degrees);
      S.send({steps}).then(()=>view.querySelector('[data-handle="'+handle+'"]')?.focus({preventScroll:true}));
      return;
    }
    if(!mod&&(key==='contextmenu'||key==='f10'&&e.shiftKey)){
      e.preventDefault();
      const r=(view.querySelector('[data-selection]')||view).getBoundingClientRect();
      showMenu(r.left+r.width/2,r.top+r.height/2);
      return;
    }
    if(!mod&&['+','=','-'].includes(key)){e.preventDefault();zoom(key==='-' ? .8 : 1.25);return}
    const hint=mod?({a:'Ctrl+A',d:'Ctrl+D',l:e.shiftKey?'Ctrl+Shift+L':'',0:'Shift+1'})[key]:
      e.shiftKey?({Digit1:'Shift+1',Digit2:'Shift+2'})[e.code]:
      ({enter:'Enter',f2:'F2','[':'[',']':']',0:'Shift+1',backspace:'Del'})[key];
    if(!hint)return;
    const command=commands().find(c=>c.hint===hint);
    if(!command)return;
    e.preventDefault();
    if(command.enabled&&!e.repeat)command.action();
  }

  return {showMenu,editText,keydown,close,get snap(){return snap},get open(){return Boolean(popup)}};
}
