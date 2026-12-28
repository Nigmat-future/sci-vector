import { distance } from './chemistry/measure.js';
import { complexes } from './chemistry/complexes.js';
import { changes, table } from './table.js';

// Coordinates may change within a model. Never match another model by label or by value.
function modelIdentity(r) {
  return JSON.stringify([r.cid, r.ccd, r.smiles, r.reference,
    r.spatial.atoms.map(([name, element]) => [name, element]),
    r.spatial.edges.map(([a, b, type]) => [a, b, type])]);
}

function sourceName(r) {
  if (!r.reference) return 'Computed conformer';
  if (r.ccd) return 'CCD ' + r.ccd + ' · ideal';
  const ref = complexes.find((c) => c.cid === r.cid);
  if (!ref) return 'Unknown coordinate source';
  return ref.source.startsWith('wwPDB CCD') ? 'CCD ' + ref.id + ' · ideal' : ref.source + ' · ' + ref.method;
}

function visibleSites(r) {
  const { atoms, edges } = r.spatial;
  const sphere = new Set();
  for (const [a, b, type] of edges) {
    if (type === 'coordination' || type === 'eta5') {
      sphere.add(a);
      sphere.add(b);
    }
  }
  const heavy = atoms.some((a) => a[1] !== 'H');
  return atoms.map(([, element], i) => !r.edits.hidden.includes(i) && (
    r.shell && !r.plate ? sphere.has(i) : r.hydrogen || !heavy || element !== 'H'
  ));
}

export function pinTable(study, previous, includeHidden = previous?.distance.includeHidden ?? false,
    fixed = Boolean(previous?.min || previous?.max)) {
  const r = study?.recipe;
  if (r?.kind !== 'viewer' || r.app !== 'chemistry' || !r.spatial || r.view === '2d')
    throw Error('No matching 3D source. Keep the last chart or detach a snapshot.');
  const model = modelIdentity(r);
  if (previous && (previous.distance.key !== study.key || previous.distance.model !== model))
    throw Error('Model or atom identities changed. Make a new chart from the verified structure.');
  const atoms = r.spatial.atoms;
  const visible = visibleSites(r);
  const rows = [], seen = new Set();
  let angles = 0, duplicates = 0;
  for (const ids of r.edits.measures) {
    if (ids.length !== 2) {
      angles++;
      continue;
    }
    const [a, b] = ids.slice().sort((x, y) => x - y);
    const id = 'd' + a + '-' + b;
    if (seen.has(id)) {
      duplicates++;
      continue;
    }
    seen.add(id);
    const label = (i) => {
      const name = atoms[i][0];
      // Fall back to the source index for ambiguous, long or unsafe names.
      return /^[A-Za-z0-9][A-Za-z0-9'_+-]{0,13}$/.test(name) &&
        atoms.filter((atom) => atom[0] === name).length === 1 ? name : atoms[i][1] + '#' + (i + 1);
    };
    rows.push({ id, a, b, label: label(a) + '–' + label(b), value: distance(atoms, a, b),
      hidden: !visible[a] || !visible[b] });
  }
  const source = sourceName(r);
  const chosen = rows.filter((item) => !item.hidden || includeHidden);
  const digits = r.edits.digits ?? 2;
  // Refresh a generated title with its source. Keep one that somebody wrote.
  const generated = 'Distances · ' + source;
  const heading = previous && previous.heading !== 'Distances · ' + previous.distance.source
    ? previous.heading : generated;
  const colors = previous?.colors?.filter(([id]) => chosen.some((row) => row.id === id));
  const csv = ['id,label,value,unit', ...chosen.map((row) =>
    [row.id, row.label, row.value, 'Å'].join(','))].join('\n');
  const recipe = chosen.length ? {
    kind: 'plot', style: 'points', heading, csv, digits,
    min: '', max: '', ...(colors?.length && { colors }),
    distance: { key: study.key, model, source, includeHidden },
  } : null;
  if (recipe && fixed && previous) {
    const { start, end } = table(previous);
    recipe.min = previous.min || String(start);
    recipe.max = previous.max || String(end);
  }
  if (recipe) table(recipe);
  return { rows, source, digits, angles, duplicates, recipe };
}

export function distanceStatus(chart, study) {
  try {
    const data = pinTable(study, chart);
    if (!data.recipe) return { ...data, issue: 'No eligible distances. Check hidden sites or add measurements.' };
    const notes = changes(chart, data.recipe);
    if (chart.digits !== data.digits) notes.push('Distance precision → ' + data.digits + ' decimals');
    if (chart.distance.source !== data.source) notes.push('Coordinate source → ' + data.source);
    return { ...data, notes, issue: notes.length ? 'Distances changed. Review the chart.' : '' };
  } catch (err) {
    return { issue: err.message };
  }
}

export function pendingCharts(states) {
  const objects = new Map();
  const visible = new Set();
  for (const s of states) {
    if (!s.study) continue;
    objects.set(s.study.key, s.study);
    if (!s.hidden) visible.add(s.study.key);
  }
  const pending = [];
  for (const key of visible) {
    const recipe = objects.get(key).recipe;
    if (!recipe.distance) continue;
    const { issue } = distanceStatus(recipe, objects.get(recipe.distance.key));
    if (issue) pending.push({ key, issue, title: recipe.heading });
  }
  return pending;
}
