import { toPNG, toSVG } from './drawing.js';

// Keep only edit state in this tab. Private windows can disable storage.
const prefix = 'sci-vector.play.v1.';
export function readTab(name) {
  try {
    return JSON.parse(sessionStorage.getItem(prefix + name));
  } catch {
    return null;
  }
}
export function saveTab(name, value) {
  try {
    sessionStorage.setItem(prefix + name, JSON.stringify(value));
  } catch {
    try {
      sessionStorage.removeItem(prefix + name);
    } catch {}
  }
}

export async function downloadFile(data, type, base, widthMM, token) {
  const file =
    type === 'pptx'
      ? await (await import('./pptx.js')).pptx(data, widthMM, token)
      : type === 'svg'
        ? toSVG(data, widthMM)
        : type === 'png'
          ? await toPNG(data)
          : new Blob([JSON.stringify(data)], { type: 'application/json' });
  return saveBlob(file, type === 'json' ? 'graph.json' : base + '.' + type);
}

export function saveBlob(file, filename) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(file);
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  return a.download;
}
