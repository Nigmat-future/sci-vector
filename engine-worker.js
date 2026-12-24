// The Python drawing engine from this repository, running on Pyodide in a worker.
const RUNTIME = 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/';
const PACKAGES = ['numpy', 'scipy', 'opencv-python', 'Pillow', 'fonttools', 'pydantic', 'pyclipper'];
const LIMIT = 160 * 1024 * 1024;
const files = new Map();
let engine;

const say = (stage, loaded) => postMessage({ stage, loaded });

// Count what arrives, so the page can show real progress.
let loaded = 0;
const download = self.fetch;
self.fetch = async (...args) => {
  const response = await download(...args);
  if (!response.body || !String(response.url).startsWith(RUNTIME)) return response;
  const counted = response.body.pipeThrough(
    new TransformStream({
      transform(chunk, out) {
        loaded += chunk.byteLength;
        say('engine', loaded);
        out.enqueue(chunk);
      },
    }),
  );
  return new Response(counted, { status: response.status, headers: response.headers });
};

async function start() {
  say('engine', 0);
  const { loadPyodide } = await import(RUNTIME + 'pyodide.mjs');
  const py = await loadPyodide({ indexURL: RUNTIME });
  await py.loadPackage(PACKAGES, { messageCallback() {} });
  const code = await download(new URL('engine.pyz', import.meta.url));
  if (!code.ok) throw Error('The drawing engine could not be loaded. Please reload.');
  py.unpackArchive(await code.arrayBuffer(), 'zip', { extractDir: '/engine' });
  say('starting');
  await py.runPythonAsync('import sys; sys.path.insert(0, "/engine"); import page_engine');
  py.FS.mkdirTree('/structures');
  return py;
}

async function text(url, missing) {
  let response;
  try {
    response = await download(url, { referrerPolicy: 'no-referrer', credentials: 'omit' });
  } catch {
    throw Error('Could not reach the structure archive. Check your connection and try again.');
  }
  if (!response.ok) throw Error(response.status === 404 ? missing : 'The archive returned HTTP ' + response.status + '.');
  return response;
}

async function coordinates(py, id) {
  if (files.has(id)) {
    const path = files.get(id);
    files.delete(id);
    files.set(id, path);
    return path;
  }
  say('coordinates', 0);
  let url = 'https://files.rcsb.org/download/' + id + '.cif.gz';
  if (id.length !== 4) {
    const list = await (
      await text('https://alphafold.ebi.ac.uk/api/prediction/' + id, 'AlphaFold has no model for ' + id + '.')
    ).json();
    url = list[0]?.cifUrl;
    if (!url?.startsWith('https://alphafold.ebi.ac.uk/')) throw Error('AlphaFold has no model for ' + id + '.');
  }
  const response = await text(url, id + ' is not in the Protein Data Bank.');
  let stream = response.body;
  if (url.endsWith('.gz')) stream = stream.pipeThrough(new DecompressionStream('gzip'));
  const chunks = [];
  let size = 0;
  const reader = stream.getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > LIMIT) {
      reader.cancel();
      throw Error(id + ' is too large for a browser. Draw it with the structures command instead.');
    }
    chunks.push(value);
    say('coordinates', size);
  }
  const path = '/structures/' + id + '.cif';
  if (files.size >= 2) {
    const oldest = files.keys().next().value;
    py.FS.unlink(files.get(oldest));
    files.delete(oldest);
  }
  py.FS.writeFile(path, new Uint8Array(await new Blob(chunks).arrayBuffer()));
  files.set(id, path);
  return path;
}

function readable(error) {
  const message = String(error?.message || error);
  const own = message.match(/StructureError: (.+)\s*$/);
  if (own) return own[1].trim();
  if (/MemoryError|out of memory|allocation/i.test(message))
    return 'The browser ran out of memory. Close other tabs or use the structures command.';
  return error?.name === 'PythonError' ? 'This entry could not be drawn. Try another look or entry.' : message;
}

self.onmessage = async ({ data: { id, look, turn, job } }) => {
  try {
    engine ??= start();
    const py = await engine.catch((error) => {
      engine = null;
      throw error;
    });
    const path = await coordinates(py, id);
    say('drawing');
    // Let the message leave before Python takes over this thread.
    await new Promise((resolve) => setTimeout(resolve));
    const page = py.pyimport('page_engine');
    const args = turn ? py.toPy(turn) : null;
    try {
      postMessage({ job, drawing: JSON.parse(page.draw(path, id, look, args)) });
    } finally {
      args?.destroy();
      page.destroy();
    }
  } catch (error) {
    console.error(error);
    postMessage({ job, error: readable(error) });
  }
};
