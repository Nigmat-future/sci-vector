// Used only in the separate Pages bundle. The static GitHub site uses cod.js.
import { mount, fileText } from './crystal/viewer.js';
import { downloadFile } from './files.js';

async function fetchCod(id, signal) {
  if (!/^[1-9]\d{6}$/.test(id)) throw Error('Enter a seven-digit COD ID.');
  const response = await fetch('/api/cod/' + id, {
    signal, credentials: 'omit', redirect: 'error', referrerPolicy: 'no-referrer'
  });
  if (response.status === 404) throw Error('COD has no public record for ' + id + '.');
  if (response.status === 413) throw Error('The CIF exceeds 16 MiB.');
  if (!response.ok) throw Error('Could not reach COD.');
  const cif = await fileText(await response.blob());
  return { cif, mirror: response.headers.get('X-COD-Source') === 'UGR' };
}

const host = document.getElementById('crystals');
mount(host, { download: downloadFile, fetchCod, direct: true });
host.shadowRoot.getElementById('back').href = 'https://nigmat-future.github.io/sci-vector/molecules.html';
const chemistry = host.shadowRoot.getElementById('chemistry');
chemistry.href = 'https://sci-vector.pages.dev/chemistry';
chemistry.hidden = false;
