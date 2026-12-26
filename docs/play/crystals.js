import { mount } from './crystal/viewer.js';

const host = document.getElementById('crystals');
mount(host, {
  download: async (...args) => (await import('./files.js')).downloadFile(...args),
  fetchCod: async (...args) => (await import('./cod.js')).fetchCod(...args),
});
host.shadowRoot.getElementById('chemistry').hidden = false;
