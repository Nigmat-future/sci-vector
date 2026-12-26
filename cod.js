// COD CC0 snapshot, LMucko/crystallography-open-database, 2026-07-06.
// Index the file-number column only. The remote table can be replaced, so
// check both its file field and the actual CIF block before replacing a drawing.
const snapshot = 'https://datasets-server.huggingface.co/rows?dataset=LMucko%2Fcrystallography-open-database&config=default&split=train&offset=';
let rows;

async function index(signal) {
  const response = await fetch(new URL('cod-ids.svz', import.meta.url), { signal, credentials: 'omit' });
  if (!response.ok) throw Error('The COD index could not be opened.');
  const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
  const bytes = new DataView(await new Response(stream).arrayBuffer());
  if (bytes.byteLength !== 533486 * 4) throw Error('Incomplete COD index.');
  const ids = new Uint32Array(bytes.byteLength / 4);
  let id = 0;
  for (let i = 0; i < ids.length; i++) ids[i] = id += bytes.getInt32(4 * i, true);
  return ids;
}

async function readRow(response) {
  // Bound the decompressed JSON too. Some CIFs include large reflection tables.
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let count = 0, text = '';
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      count += value.byteLength;
      if (count > 20 * 1024 * 1024) throw Error('The online record is too large.');
      text += decoder.decode(value, { stream: true });
    }
    return JSON.parse(text + decoder.decode()).rows?.[0];
  } finally {
    reader.cancel().catch(() => {});
  }
}

export async function fetchCod(id, signal) {
  if (!/^[1-9][0-9]{6}$/.test(id)) throw Error('Enter a seven-digit COD ID.');
  rows ??= await index(signal);
  const offset = rows.indexOf(Number(id));
  if (offset < 0) throw Error('This ID is outside the July 2026 COD snapshot.');
  const response = await fetch(snapshot + offset + '&length=1', {
    signal, credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error'
  });
  if (!response.ok) throw Error('The COD mirror could not serve this record.');
  const entry = await readRow(response);
  if (String(entry?.row?.file) !== id || entry.truncated_cells?.includes('cif_text') ||
      typeof entry.row.cif_text !== 'string' || !entry.row.cif_text.trim()) {
    throw Error('The COD mirror returned an incomplete or mismatched record.');
  }
  return entry.row.cif_text;
}
