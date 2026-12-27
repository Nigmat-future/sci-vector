import { geometry, measure } from './analysis.js';
import { svg } from '../crystal/projection.js';

const $ = id => document.getElementById(id);
export function cleanEdits() {
  return { colors:{}, radii:{}, alpha:{}, labels:{}, hidden:[], measures:[], poly:false };
}

export function inspector(redraw) {
  let ids = [], model, edits, sites;
  function update() {
    const { spatial, ids: visible } = model;
    ids = ids.filter(i => visible.includes(i));
    const names = ids.map(i => spatial.atoms[i][0]);
    let value = '';
    try { value = measure(spatial.atoms,ids); } catch (error) {
      if (ids.length >= 2 && ids.length <= 4) value = error.message;
    }
    const usable = /[Å°]$/.test(value);
    $('selectedSites').textContent = ids.length
      ? names.join(' → ') + (value ? ' · '+value : '')
      : 'Select atoms on the model or from the list, in order.';
    $('pin').disabled = !usable || edits.measures.length >= 16;
    $('undoPin').disabled = !edits.measures.length;
    $('hideAtoms').disabled = !ids.length || ids.length === visible.length;
    $('reveal').disabled = !edits.hidden.length;
    $('paintAtoms').disabled = $('restoreAtoms').disabled = !ids.length;
    $('atomText').disabled = ids.length !== 1;
    $('atomText').value = ids.length === 1 ? edits.labels[ids[0]] || '' : '';
    $('ligand').disabled = !ids.length || spatial.center == null || ids.includes(spatial.center);
    $('metal').disabled = !visible.includes(spatial.center);
    const shape = geometry(spatial);
    $('polyRow').hidden = !shape;
    $('poly').checked = edits.poly;
    $('geometry').textContent = shape ? shape.name + ' · approximate' : '';
    const picture = $('art').firstElementChild;
    picture.querySelectorAll('.site-ring').forEach(r => r.remove());
    for (const i of ids) {
      const [cx,cy,r] = sites[visible.indexOf(i)];
      for (const [stroke,width] of [['white',9],['#0166cc',5]]) picture.append(svg('circle',{
        class:'site-ring',cx,cy,r:r+6,fill:'none',stroke,'stroke-width':width,
      }));
    }
  }
  function toggle(i) {
    ids = ids.includes(i) ? ids.filter(n => n!==i) : [...ids,i];
    update();
  }
  $('atomList').onchange = e => {
    if (e.target.value !== '') toggle(Number(e.target.value));
    e.target.value = '';
  };
  $('unpick').onclick = () => { ids = []; update(); };
  $('inverse').onclick = () => { ids = model.ids.filter(i => !ids.includes(i)); update(); };
  $('metal').onclick = () => { ids = [model.spatial.center]; update(); };
  $('ligand').onclick = () => {
    const { edges,center } = model.spatial;
    const group = new Set(ids);
    for (const i of group) {
      for (const [a,b] of edges) {
        if (a === center || b === center) continue;
        if (a === i) group.add(b);
        if (b === i) group.add(a);
      }
    }
    ids = [...group]; update();
  };
  $('paintAtoms').onclick = () => {
    for (const i of ids) {
      edits.colors[i] = $('atomColor').value.slice(1).toUpperCase();
      edits.radii[i] = Number($('atomRadius').value)/100;
      edits.alpha[i] = Number($('atomOpacity').value)/100;
      if (ids.length === 1) edits.labels[i] = $('atomText').value.trim();
    }
    redraw();
  };
  $('restoreAtoms').onclick = () => {
    for (const i of ids) for (const key of ['colors','radii','alpha','labels']) delete edits[key][i];
    redraw();
  };
  $('hideAtoms').onclick = () => { edits.hidden.push(...ids); ids = []; redraw(); };
  $('reveal').onclick = () => { edits.hidden = []; redraw(); };
  $('pin').onclick = () => { edits.measures.push([...ids]); ids = []; redraw(); };
  $('undoPin').onclick = () => { edits.measures.pop(); redraw(); };
  $('poly').onchange = e => { edits.poly = e.target.checked; redraw(); };
  return {
    bind(next, state, projected) {
      if (edits !== state) ids = [];
      model = next; edits = state; sites = projected;
      $('atomList').replaceChildren(new Option('Choose atom…',''),
        ...model.ids.map((id,i) => new Option((id+1)+' · '+model.atoms[i][0]+' ('+model.atoms[i][1]+')',id)));
      update();
    },
    pick(e) {
      const picture = $('art').firstElementChild;
      const hit = new DOMPoint(e.clientX,e.clientY).matrixTransform(picture.getScreenCTM().inverse());
      for (const node of [...picture.children].reverse()) {
        if (!node.id.startsWith('site-')) continue;
        const i = Number(node.id.slice(5))-1;
        const [x,y,r] = sites[i];
        if (Math.hypot(hit.x-x,hit.y-y) <= r+3) {
          $('inspect').open = true;
          toggle(model.ids[i]);
          return;
        }
      }
    }
  };
}
