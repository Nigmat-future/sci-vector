import { loadDrawing } from './drawing.js';
import { showRecording } from './recording.js';

const buttons = document.querySelectorAll('[data-take]');
const status = document.querySelector('main [role=status]');
for (const button of buttons) {
  button.disabled = false;
  button.onclick = async () => {
    const label = button.querySelector('span');
    status.textContent = '';
    label.textContent = 'Loading…';
    for (const item of buttons) item.disabled = true;
    try {
      const recording = await loadDrawing('./swarm-' + button.dataset.take + '.svz');
      button.disabled = false;
      button.focus({ preventScroll: true });
      showRecording(recording, null);
    } catch {
      status.textContent = 'Could not open the recording. Retry in a current browser or download the offline replays below.';
    } finally {
      label.textContent = 'Replay';
      for (const item of buttons) item.disabled = false;
      if (!document.querySelector('dialog[open]')) button.focus({ preventScroll: true });
    }
  };
}
