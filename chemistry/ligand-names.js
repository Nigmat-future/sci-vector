import { entries } from './ligand-index.js';
import { complexes, referenceFor } from './complexes.js';

// Use component names and selected synonyms only. The unfiltered CCD synonyms
// include parent drugs for bound fragments (e.g. 1PT lacks the oxalate).
const aliases = {
  QPT: ['卡铂', '碳铂'],
  PC4: ['Tetrachloroplatinate', '四氯合铂(II)酸根', '四氯合铂酸根', '[PtCl4]2-'],
  '3G0': ['Tetracyanoplatinate', '四氰合铂(II)酸根', '[Pt(CN)4]2-'],
  '6BP': ['Hexabromoplatinate', '六溴合铂(IV)酸根', '[PtBr6]2-'],
  YPT: ['cis-diamminediiodoplatinum(II)', '顺式二碘二氨合铂(II)'],
  HEC: ['Haem c', '血红素c'],
  HEA: ['Heme a', 'Haem a', '血红素a'],
  HEO: ['血红素o'],
  DHE: ['血红素d'],
  CHL: ['叶绿素b'],
  CL7: ['叶绿素d'],
  KC1: ['叶绿素c1'],
  KC2: ['叶绿素c2'],
  A1ECV: ['叶绿素c3'],
  F6C: ['叶绿素f'],
  BCL: ['细菌叶绿素a'],
  BCB: ['细菌叶绿素b'],
  GBF: ['细菌叶绿素g'],
  A1JWG: ['脱植基叶绿素a'],
  B1Z: ['Cobamamide', 'AdoCbl', '腺苷钴胺', '腺苷钴胺素'],
  COB: ['甲钴胺', '甲基钴胺素'],
  F43: ['F430', 'Coenzyme F430', '辅酶F430'],
  FC6: [
    'Ferricyanide ion',
    'Hexacyanoferrate(III)',
    'Hexacyanidoferrate(III)',
    '铁氰根',
    '铁氰根离子',
    '六氰合铁(III)酸根',
    '[Fe(CN)6]3-',
  ],
  NT3: ['硝普根', '亚硝酰铁氰根'],
  AC9: ['Tris(acetylacetonato)chromium(III)', 'Cr(acac)3', '乙酰丙酮铬(III)', '三乙酰丙酮铬'],
  NCO: [
    'Hexaamminecobalt(III) ion',
    'Hexamminecobalt(III)',
    'Cobalt(III) hexaammine',
    '六氨合钴(III)',
    '六氨合钴(III)离子',
    '[Co(NH3)6]3+',
  ],
  NRU: ['Hexaammineruthenium(III) ion', '六氨合钌(III)'],
  RHD: ['Hexaamminerhodium(III)', '六氨合铑(III)'],
  IRI: ['Hexaammineiridium(III)', '六氨合铱(III)'],
  TCN: ['四氰合镍(II)酸根', '四氰合镍酸根', '[Ni(CN)4]2-'],
  AUC: ['二氰合金(I)酸根'],
  WPC: ['FePc', '酞菁铁'],
  MQP: ['FeTPP', '四苯基卟啉铁'],
  J83: ['CoTPP', '四苯基卟啉钴'],
  J7X: ['MnTPP', '四苯基卟啉锰'],
  J7U: ['CrTPP', '四苯基卟啉铬'],
  '6KI': ['CoOEP', '八乙基卟啉钴'],
  ZNH: ['Zinc protoporphyrin', 'ZnPP', '原卟啉锌', '锌原卟啉IX'],
  HEG: ['原卟啉镁'],
  COH: ['原卟啉钴'],
  HNI: ['原卟啉镍'],
  MM1: ['Cu-cyclam', 'Copper(II) cyclam'],
  BW9: ['原卟啉铬'],
  CQ4: ['Chromate ion', '铬酸根'],
  MOO: ['Molybdate', '钼酸根'],
  REO: ['Perrhenate ion', '高铼酸根'],
  MGF: ['三氟合镁酸根'],
  MF4: ['Tetrafluoromagnesate', '四氟合镁酸根'],
  R1Z: ['Ru(bpy)2dppz', '[Ru(bpy)2dppz]2+', 'Δ-[Ru(bpy)2dppz]2+'],
  RLB: ['Ru(bpy)2dppz', '[Ru(bpy)2dppz]2+', 'Λ-[Ru(bpy)2dppz]2+'],
  '0TN': ['Ru(phen)2(dppz)'],
  RKP: ['Ru(phen)2(dppz)'],
  VO4: ['Vanadate', '钒酸根'],
  VN3: ['Vanadate', '钒酸根'],
  WO4: ['Tungstate', '钨酸根'],
  WO5: ['Tungstate', '钨酸根'],
};

// Short display names for common compounds. Retain the original CCD name
// for source inspection and keep stereospecific names on ambiguous rows.
const titles = {
  QPT: 'Carboplatin',
  HEC: 'Heme c',
  CHL: 'Chlorophyll b',
  CL7: 'Chlorophyll d',
  A1ECV: 'Chlorophyll c3',
  F6C: 'Chlorophyll f',
  COB: 'Methylcobalamin',
  FC6: 'Ferricyanide',
  NT3: 'Nitroprusside',
  AC9: 'Chromium(III) acetylacetonate',
  NCO: 'Hexaamminecobalt(III)',
  NRU: 'Hexaammineruthenium(III)',
  TCN: 'Tetracyanonickelate(II)',
  AUC: 'Dicyanoaurate(I)',
  WPC: 'Iron phthalocyanine',
  MQP: 'Iron tetraphenylporphyrin',
  J83: 'Cobalt tetraphenylporphyrin',
  J7X: 'Manganese tetraphenylporphyrin',
  J7U: 'Chromium tetraphenylporphyrin',
  '6KI': 'Cobalt octaethylporphyrin',
  ZNH: 'Zinc protoporphyrin IX',
  HEG: 'Magnesium protoporphyrin IX',
  COH: 'Cobalt protoporphyrin IX',
  HNI: 'Nickel protoporphyrin IX',
};

// Retain charges, oxidation states, locants, primes and stereochemical markers.
function key(value) {
  return value.normalize('NFKC').toLowerCase().replace(/\s+/g, '').replace(/[‐‑−]/g, '-');
}
const names = new Map();
function register(entry, labels) {
  for (const label of labels) {
    const normalized = key(label);
    if (!names.has(normalized)) names.set(normalized, []);
    const list = names.get(normalized);
    if (!list.includes(entry)) list.push(entry);
  }
}
// A suggestion and a typed name must select the same geometry. In particular
// cyanocobalamin uses the six-coordinate PDB model unless CCD CNC is explicit.
for (const item of complexes) register(item, [item.title, ...item.aliases]);
export const library = new Map();
for (const [id, name, formula, metal, contacts] of entries) {
  const entry = { id, name, title: titles[id], formula, metal, contacts };
  library.set(id, entry);
  if (!referenceFor({ mode: 'name', value: name }))
    register(entry, [name, entry.title, ...(aliases[id] || [])].filter(Boolean));
}

export function namedLigands(value) {
  return names.get(key(value));
}

// Prefix matches are suggestions only. Never auto-select a related compound.
export function suggestions(value) {
  const prefix = key(value);
  if (prefix.length < 2 || prefix.length > 240) return [];
  const exact = names.get(prefix);
  if (exact) return exact;
  const matches = new Set();
  for (const [name, records] of names) {
    if (name.startsWith(prefix)) for (const entry of records) matches.add(entry);
    if (matches.size >= 6) break;
  }
  return [...matches].slice(0, 6);
}
