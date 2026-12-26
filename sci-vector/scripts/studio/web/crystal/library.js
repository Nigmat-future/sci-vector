// Files are kept only after an explicit save. Blobs let the list show names
// and block keys without decoding every stored coordinate file.
async function transaction(mode, run) {
  const db = await new Promise((resolve, reject) => {
    const open = indexedDB.open('sci-vector.crystals', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('files', { autoIncrement: true, keyPath: 'id' });
    open.onerror = open.onblocked = () => reject(Error('Cannot open saved files.'));
    open.onsuccess = () => resolve(open.result);
  });
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction('files', mode);
      const request = run(tx.objectStore('files'));
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = () => reject(tx.error);
    });
  } finally { db.close(); }
}

export function library($, current, keys, load) {
  const unavailable = 'Storage is unavailable. Keep your original CIF and open it again from disk.';
  const message = text => { $('storageMsg').textContent = text; };
  const list = () => transaction('readonly', store => store.getAll());
  let active = null, version = 0;
  const update = () => {
    $('remember').hidden = active !== null;
    $('saved').textContent = active === null ? 'Save CIF in browser' : 'Saved CIFs';
  };
  function opened(id = null) {
    active = id;
    $('library').hidden = true;
    $('saved').setAttribute('aria-expanded', 'false');
    update();
  }
  async function refresh() {
    const token = ++version;
    try {
      const files = (await list()).reverse();
      if (version !== token) return;
      if (active && !files.some(file => file.id === active)) active = null;
      update();
      $('savedList').replaceChildren(...files.map(file => {
        const row = document.createElement('div');
        const link = document.createElement('button'), remove = document.createElement('button');
        link.textContent = file.name;
        link.onclick = () => load(file);
        remove.textContent = 'Remove';
        remove.setAttribute('aria-label', 'Remove ' + file.name);
        remove.onclick = async () => {
          try {
            await transaction('readwrite', store => store.delete(file.id));
            await refresh();
          } catch { message(unavailable); }
        };
        row.append(link, remove);
        return row;
      }));
      message(files.length ? 'Select a file or enter a saved ID above. Removing a copy leaves the original on disk.' : 'No CIFs saved in this browser yet.');
    } catch { message(unavailable); }
  }
  $('saved').onclick = () => {
    $('library').hidden = !$('library').hidden;
    $('saved').setAttribute('aria-expanded', String(!$('library').hidden));
    if (!$('library').hidden) refresh();
  };
  $('remember').onclick = async () => {
    const { raw, blocks } = current();
    const label = blocks.map(b => keys(b)[0] || 'data_' + b.name);
    const name = label.slice(0, 3).join('  ·  ') + (label.length > 3 ? '  +' + (label.length - 3) : '');
    $('remember').disabled = true;
    try {
      const file = { name, keys: blocks.flatMap(keys), data: new Blob([raw]) };
      const id = await transaction('readwrite', store => store.add(file));
      if (current().blocks === blocks) active = id;
      await refresh();
      if (current().blocks === blocks) message('Saved in this browser. Select the file above or enter its ID to reopen it.');
    } catch { message(unavailable); }
    finally { $('remember').disabled = false; }
  };
  return {
    opened,
    async find(key) {
      try { return (await list()).reverse().find(file => file.keys.includes(key)); }
      catch { return null; } // Storage restrictions must never disable opening a CIF.
    },
  };
}
