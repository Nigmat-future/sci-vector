import { mount } from './crystal/viewer.js';
import { downloadFile } from './files.js';
import { fetchCod } from './cod.js';

const host = document.getElementById('crystals');
mount(host, { download: downloadFile, fetchCod });
host.shadowRoot.getElementById('chemistry').hidden = false;
