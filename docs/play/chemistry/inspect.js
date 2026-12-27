import { geometry, measure } from './analysis.js';
import { svg } from '../crystal/projection.js';

const $ = (id) => document.getElementById(id);
export function inspector(redraw) {
  let ids = [],
    model,
    edits,
    sites;
  // Selection handles never become artwork or participate in export.
  const overlay = svg('svg', { id: 'site-overlay', viewBox: '0 0 1400 920', 'aria-hidden': 'true' });
  $('art').after(overlay);
  function bondIndex() {
    if (ids.length !== 2) return -1;
    return model.spatial.edges.findIndex(([a, b]) => ids.includes(a) && ids.includes(b));
  }
  function update() {
    const { spatial, ids: visible } = model;
    ids = ids.filter((i) => visible.includes(i));
    const names = ids.map((i) => spatial.atoms[i][0]);
    let value = '';
    try {
      value = measure(spatial.atoms, ids, edits.digits);
    } catch (error) {
      if (ids.length >= 2 && ids.length <= 4) value = error.message;
    }
    const usable = /[Å°]$/.test(value);
    $('selectedSites').textContent = ids.length
      ? names.join(' → ') + (value ? ' · ' + value : '')
      : 'Select atoms on the model or from the list, in order.';
    $('paintBond').disabled = bondIndex() < 0;
    $('resetBond').disabled = !edits.bonds?.[bondIndex()];
    const duplicate = ids.length === 2 && edits.measures.some(
      (pair) => pair.length === 2 && pair.every((i) => ids.includes(i)),
    );
    $('distance-digits').value = String(edits.digits ?? 2);
    const count = edits.measures.filter((m) => m.length === 2).length;
    $('pinned-count').textContent = duplicate ? 'Distance already added.' :
      count ? count + ' pinned · Open in Studio to plot distances.' : 'Pin a distance to plot it in Studio.';
    $('pin').disabled = !usable || duplicate || edits.measures.length >= 16;
    $('undoPin').disabled = !edits.measures.length;
    $('hideAtoms').disabled = !ids.length || ids.length === visible.length;
    $('reveal').disabled = !edits.hidden.length;
    $('paintAtoms').disabled = $('restoreAtoms').disabled = !ids.length;
    if (ids.length === 1) {
      const id = ids[0];
      $('atomColor').value = '#' + (edits.colors[id] || 'CE542F');
      $('atomRadius').value = (edits.radii[id] ?? 1) * 100;
      $('atomOpacity').value = (edits.alpha[id] ?? 1) * 100;
    }
    $('atomText').disabled = ids.length !== 1;
    $('atomText').value = ids.length === 1 ? edits.labels[ids[0]] || '' : '';
    $('ligand').disabled = !ids.length || spatial.center == null || ids.includes(spatial.center);
    $('metal').disabled = !visible.includes(spatial.center);
    const shape = geometry(spatial);
    $('polyRow').hidden = !shape;
    $('poly').checked = edits.poly;
    $('geometry').textContent = shape ? shape.name + ' · approximate' : '';
    overlay.replaceChildren();
    for (const i of ids) {
      const [cx, cy, r] = sites[visible.indexOf(i)];
      for (const [stroke, width] of [
        ['white', 9],
        ['#0166cc', 5],
      ])
        overlay.append(
          svg('circle', {
            class: 'site-ring',
            cx,
            cy,
            r: r + 6,
            fill: 'none',
            stroke,
            'stroke-width': width,
          }),
        );
    }
  }
  function toggle(i) {
    ids = ids.includes(i) ? ids.filter((n) => n !== i) : [...ids, i];
    update();
  }
  $('atomList').onchange = (e) => {
    if (e.target.value !== '') toggle(Number(e.target.value));
    e.target.value = '';
  };
  $('unpick').onclick = () => {
    ids = [];
    update();
  };
  $('inverse').onclick = () => {
    ids = model.ids.filter((i) => !ids.includes(i));
    update();
  };
  $('metal').onclick = () => {
    ids = [model.spatial.center];
    update();
  };
  $('ligand').onclick = () => {
    const { edges, center } = model.spatial;
    const group = new Set(ids);
    for (const i of group) {
      for (const [a, b] of edges) {
        if (a === center || b === center) continue;
        if (a === i) group.add(b);
        if (b === i) group.add(a);
      }
    }
    ids = [...group];
    update();
  };
  $('paintBond').onclick = () => {
    edits.bonds ??= {};
    edits.bonds[bondIndex()] = $('atomColor').value.slice(1).toUpperCase();
    redraw();
  };
  $('resetBond').onclick = () => {
    delete edits.bonds[bondIndex()];
    redraw();
  };
  $('paintAtoms').onclick = () => {
    for (const i of ids) {
      edits.colors[i] = $('atomColor').value.slice(1).toUpperCase();
      edits.radii[i] = Number($('atomRadius').value) / 100;
      edits.alpha[i] = Number($('atomOpacity').value) / 100;
      if (ids.length === 1) edits.labels[i] = $('atomText').value.trim();
    }
    redraw();
  };
  $('restoreAtoms').onclick = () => {
    for (const i of ids) for (const key of ['colors', 'radii', 'alpha', 'labels']) delete edits[key][i];
    redraw();
  };
  $('hideAtoms').onclick = () => {
    edits.hidden.push(...ids);
    ids = [];
    redraw();
  };
  $('reveal').onclick = () => {
    edits.hidden = [];
    redraw();
  };
  $('distance-digits').onchange = (e) => {
    edits.digits = Number(e.target.value);
    redraw();
  };
  $('pin').onclick = () => {
    edits.measures.push([...ids]);
    ids = [];
    redraw();
  };
  $('undoPin').onclick = () => {
    edits.measures.pop();
    redraw();
  };
  $('poly').onchange = (e) => {
    edits.poly = e.target.checked;
    redraw();
  };
  return {
    clearOverlay() {
      overlay.replaceChildren();
    },
    bind(next, state, projected) {
      if (edits !== state) ids = [];
      model = next;
      edits = state;
      sites = projected;
      $('atomList').replaceChildren(
        new Option('Choose atom…', ''),
        ...model.ids.map(
          (id, i) => new Option(id + 1 + ' · ' + model.atoms[i][0] + ' (' + model.atoms[i][1] + ')', id),
        ),
      );
      update();
    },
    box(drag, commit) {
      const picture = $('art').firstElementChild;
      overlay.querySelector('.site-box')?.remove();
      if (commit === false) return;
      const invert = picture.getScreenCTM().inverse();
      const a = new DOMPoint(drag.x, drag.y).matrixTransform(invert);
      const b = new DOMPoint(drag.x + drag.dx, drag.y + drag.dy).matrixTransform(invert);
      const x = Math.min(a.x, b.x),
        y = Math.min(a.y, b.y);
      const width = Math.abs(a.x - b.x),
        height = Math.abs(a.y - b.y);
      if (commit) {
        ids = model.ids.filter((id, i) => {
          const [u, v] = sites[i];
          return u >= x && u <= x + width && v >= y && v <= y + height;
        });
        $('inspect').open = true;
        update();
      } else
        overlay.append(
          svg('rect', {
            class: 'site-box',
            x,
            y,
            width,
            height,
            fill: '#0166cc',
            'fill-opacity': 0.09,
            stroke: '#0166cc',
            'stroke-width': 3,
          }),
        );
    },
    pick(e) {
      const picture = $('art').firstElementChild;
      const hit = new DOMPoint(e.clientX, e.clientY).matrixTransform(picture.getScreenCTM().inverse());
      for (const node of [...picture.children].reverse()) {
        if (
          node.id.startsWith('link-') &&
          [...node.children].some((p) => p.isPointInStroke(hit) || p.isPointInFill(hit))
        ) {
          const [a, b] = model.edges[Number(node.id.slice(5)) - 1];
          ids = [model.ids[a], model.ids[b]];
          $('inspect').open = true;
          update();
          return;
        }
        if (!node.id.startsWith('site-')) continue;
        const i = Number(node.id.slice(5)) - 1;
        const [x, y, r] = sites[i];
        if (Math.hypot(hit.x - x, hit.y - y) <= r + 3) {
          $('inspect').open = true;
          toggle(model.ids[i]);
          return;
        }
      }
    },
  };
}
