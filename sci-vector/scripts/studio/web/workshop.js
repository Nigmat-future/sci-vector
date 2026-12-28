import {S,el,heading,button,request,sym,work} from './ui.js';
import {study,teaching} from './study.js';
const transfer=()=>import('./exchange.js').then(m=>m.transfer());
const discussion=()=>import('./exchange.js').then(m=>m.discussion());
const extensions=()=>import('./exchange.js').then(m=>m.extensions());

const pages={
  updates:()=>import('./updates.js').then(m=>m.updates()),
  editions:()=>import('./variations.js').then(m=>m.variations('editions')),
  orbit:()=>import('./variations.js').then(m=>m.variations('orbit')),
  explorer:()=>import('./variations.js').then(m=>m.variations('explorer')),
  proof:()=>import('./plates.js').then(m=>m.plates('proof')),
  atlas:()=>import('./plates.js').then(m=>m.plates('atlas')),
  panels:()=>import('./plates.js').then(m=>m.plates('panels')),
  reconstruct:()=>import('./readers140.js').then(m=>m.readers140('reconstruct')),
  evidence:()=>import('./readers140.js').then(m=>m.readers140('evidence'))
};
export const workshop={study,teaching,transfer,discussion,extensions,...pages};
export async function loadContent(){
  const installed=await request('/api/content');
  S.packError=null;
  S.bundles=installed;
  S.content=kind=>installed.filter(b=>b.enabled&&b.kind===kind);
}
const groups=[
  ['Draw & compare',
    ['study','Cutaway studies','Change the view, cut and light'],
    ['editions','Editions','Compare materials and colours'],
    ['atlas','Atlas & assemblies','Coordinate views and part drawings'],
    ['moire','Moiré patterns','Twist two triangular lattices',
      ()=>work('Opening the lattices…',async()=>(await import('./moire.js')).moire())],
    ['teaching','Teaching plates','Three bilingual illustration studies']],
  ['Explain & publish',
    ['orbit','Orbit','Animate a camera, section or light'],
    ['explorer','Layer Explorer','Share an interactive offline key'],
    ['panels','Multi-panel figure','Arrange and replace panels'],
    ['proof','Publication proof','Check size, lines and colour']],
  ['Read & review',
    ['reconstruct','Image comparison','Check regions against the source'],
    ['evidence','Evidence review','Trace statements and decisions'],
    ['discussion','Revision notes','Compare versions and exchange comments']],
  ['Manage',
    ['transfer','Project transfer','Restore an archive or share a proof'],
    ['extensions','Content packs','Install and manage local presets'],
    ['updates','Updates','Check releases and manage backups']]
];
export function tools(){
  const panel=heading('Workspace','Tools');
  for(const [title,...rows] of groups){
    panel.append(el('h3','',title));
    for(const [key,name,line,show] of rows){
      const item=button(name,show||(()=>S.open(key)),'tool-item');
      item.dataset.tool=key;
      const text=el('span','',name);
      text.append(el('small','',line));
      item.replaceChildren(text,sym('next'));
      panel.append(item);
    }
  }
}
