import { mountCrystal } from './crystal-studio.js';

const host = document.getElementById('crystals');
mountCrystal(host, {
  fetchCod: async (...args) => (await import('./cod.js')).fetchCod(...args),
});
host.shadowRoot.getElementById('chemistry').hidden = false;
