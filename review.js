import { downloadFile, saveBlob } from './files.js';
import { forDisplay } from './import-graph.js';
import { vector } from './drawing.js';
import { emptyReview, captionParts, readComments, unconfirm } from './review-state.js';
import { prepareFigure, editionOf } from './review-figure.js';
import { activate, legend, reader, standalone } from './review-reader.js';
import { compareNote, replySlide, replyText } from './review-replies.js';

export function make(tag, text = '', cls = '') {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
}
export function row(...children) {
  const box = make('div', '', 'review-actions');
  box.append(...children);
  return box;
}
export function control(label, input) {
  const el = make('label', label);
  el.append(input);
  return el;
}
export const plain = (s, name) => saveBlob(new Blob([s], { type: 'text/plain;charset=utf-8' }), name);

export function openReview(studio) {
  let review = studio.review || emptyReview();
  const dialog = make('dialog');
  dialog.id = 'figure-review';
  dialog.setAttribute('aria-label', 'Interactive figure');
  const message = make('p', '', 'review-message');
  message.setAttribute('role', 'status');
  const body = make('div');
  const set = (next) => {
    studio.apply(next);
    review = next;
  };
  function action(fn) {
    return async () => {
      message.textContent = '';
      try {
        await fn();
      } catch (err) {
        message.textContent = err.message;
        message.scrollIntoView({ block: 'nearest' });
      }
    };
  }
  const button = (text, fn, cls) => {
    const b = make('button', text, cls);
    b.onclick = action(fn);
    return b;
  };
  const close = button('×', () => dialog.close(), 'exit');
  close.setAttribute('aria-label', 'Close interactive figure');
  const share = button('Figure & caption', compose);
  const inbox = button('Comments & replies', () => feedback());
  const backup = button('Download private project', studio.backup);
  const tabs = row(share, inbox, backup);
  const selected = (active) => {
    for (const b of [share, inbox]) b.setAttribute('aria-pressed', b === active);
    body.replaceChildren();
  };
  dialog.append(close, make('h2', 'Interactive figure'), tabs, message, body);
  dialog.onclose = () => dialog.remove();
  const limited = prepareFigure(studio);
  const locate = (f) => { dialog.close(); studio.locate(f); };
  let caption = review.caption, links = review.links.slice();
  function compose() {
    selected(share);
    const area = make('textarea');
    area.rows = 3;
    area.maxLength = 4000;
    area.placeholder = 'Write a caption. Insert a reading at the cursor to link it to its source.';
    area.value = caption;
    const select = make('select');
    select.setAttribute('aria-label', 'Reading to insert');
    const full = make('input');
    full.type = 'checkbox';
    const stage = make('div');
    const notice = make('div', '', 'review-notice');
    const save = button('Save caption', () => {
      saveCaption();
      caption = area.value = review.caption;
      links = review.links.slice();
      message.textContent = 'Caption saved in the project. Keep a private backup.';
    });
    const insert = button('Insert reading', () => {
      if (links.length >= 96) throw Error('Use up to 96 field references. Save your caption to remove unused ones.');
      if (area.value.length - area.selectionEnd + area.selectionStart > 3994)
        throw Error('Shorten the caption before adding a field.');
      const ref = current.fields[select.selectedIndex].ref;
      links.push(ref);
      area.setRangeText('[[' + links.length + ']]', area.selectionStart, area.selectionEnd, 'end');
      area.focus();
      update(select.selectedIndex);
    });
    const go = button('Locate in Studio', () => locate(current.fields[select.selectedIndex]));
    const svg = button('Paper · SVG', () => paper('svg'));
    const pptx = button('Paper · PPTX', () => paper('pptx'));
    const text = button('Caption · TXT', () => plain(result.text, 'caption.txt'));
    const explore = button('Explore · HTML', () => saveBlob(standalone(current, result.parts), 'explore.html'));
    const send = button('Review · HTML', () => {
      const edition = editionOf(current, result.text, studio.widthMM);
      const page = standalone(current, result.parts, edition);
      set({ ...nextCaption(), editions: [...review.editions, edition] });
      saveBlob(page, 'review.html');
      message.textContent = 'Review saved. Download the updated private project to match returns. Share only review.html.';
      backup.focus();
    }, 'solid');
    const controls = row(select, insert, go, save);
    const output = row(svg, pptx, text, explore, send);
    const help = make('p', 'Only the visible drawing, linked fields, source lines and caption below are shared. ' +
      'Charts are redrawn with automatic axes. Check all labels and text. A 2D projection can reveal geometry.', 'fine');
    const privacy = control('Include full numeric chart values and endpoints', full);
    privacy.prepend(full);
    body.append(control('Caption · [[n]] links a reading', area), controls, privacy, help, notice, stage, output);
    let current, result, pick, view;
    function saveCaption() {
      if (result.errors.length) throw Error('Replace the flagged fields or remove their tokens before saving.');
      set(nextCaption());
    }
    function nextCaption() {
      const kept = [], index = new Map();
      const clean = caption.replace(/\[\[(\d+)\]\]/g, (_, n) => {
        if (!index.has(n)) index.set(n, kept.push(links[Number(n) - 1]));
        return '[[' + index.get(n) + ']]';
      });
      const next = { ...review, links: kept, caption: clean };
      if (clean !== review.caption || JSON.stringify(kept) !== JSON.stringify(review.links)) return unconfirm(next);
      return next;
    }
    function paper(type) {
      if (type === 'pptx' && studio.widthMM) {
        const h = studio.widthMM * current.graph.h / current.graph.w;
        if (h < 25.4 || h > 1422.4) throw Error('Choose a slide height between 25.4 and 1422.4 mm.');
      }
      return downloadFile(forDisplay(current.graph), type, 'paper', studio.widthMM);
    }
    function update(index = 0) {
      caption = area.value;
      result = captionParts(caption, links, current);
      const errors = [...current.issues, ...result.errors];
      const unavailable = !current.fields.length;
      notice.replaceChildren(...[...errors, ...current.warnings].map((s) => make('p', s)));
      if (unavailable) notice.append(make('p', 'Add a linked distance plot or a CSV chart with unique IDs for interactive export.'));
      if (current.full) notice.append(make('p', 'Full numeric values will be shared, including extra decimals.'));
      for (const b of [select, insert, go]) b.disabled = unavailable;
      save.disabled = !!result.errors.length;
      for (const b of [svg, pptx, text, explore, send]) b.disabled = !!errors.length;
      explore.disabled ||= unavailable;
      send.disabled ||= unavailable || review.editions.length >= 8;
      text.disabled ||= !result.text;
      if (!view) {
        view = reader(current, result.parts);
        stage.replaceChildren(view);
        pick = activate(view, (i) => { select.selectedIndex = i; });
      } else {
        view.querySelector('.legend').replaceWith(legend(current, result.parts));
        if (index >= 0 && index < current.fields.length) pick(index);
      }
    }
    function redraw() {
      view = null;
      current = full.checked ? prepareFigure(studio, true) : limited;
      select.replaceChildren(...current.fields.map((f) => new Option(f.label + ' · ' + f.display)));
      update();
    }
    area.oninput = () => update(select.selectedIndex);
    select.onchange = () => pick(select.selectedIndex);
    full.onchange = action(redraw);
    redraw();
  }

  function feedback(index = 0) {
    selected(inbox);
    const file = make('input');
    file.type = 'file';
    file.accept = '.json,application/json';
    file.hidden = true;
    const preview = make('div');
    const items = make('div');
    const version = review.editions.length;
    const count = make('p', version + ' / 8 editions · ' + review.notes.length + (review.notes.length === 1 ? ' comment. ' : ' comments. ') +
      'Import only comments.json from a shared edition. Reviewer names are unverified.', 'fine');
    const load = button('Import comments…', () => file.click(), 'solid');
    const draft = button('Responses · TXT', () =>
      plain(replyText(review, limited, studio.widthMM), 'responses.txt'));
    draft.disabled = !review.notes.length;
    file.onchange = action(async () => {
      preview.replaceChildren();
      const source = file.files[0];
      file.value = '';
      if (!source) return;
      if (source.size > 1024 * 1024) throw Error('Use a comments.json file up to 1 MiB.');
      const bytes = await source.arrayBuffer();
      if (!file.isConnected) return;
      let data;
      try { data = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)); }
      catch { throw Error('Expected a UTF-8 comments.json file.'); }
      const fresh = readComments(review, data);
      if (!fresh.length) {
        message.textContent = 'All comments already imported.';
        return;
      }
      const apply = button('Import ' + fresh.length + ' new', () => {
        const first = review.notes.length;
        set({ ...review, notes: review.notes.concat(fresh) });
        feedback(first);
        message.textContent = 'Imported. Undo in Studio restores the previous review.';
      }, 'solid');
      const cancel = button('Cancel import', () => preview.replaceChildren());
      const list = make('ol');
      for (const n of fresh) {
        const { before, facts } = compareNote(n, review, limited, studio.widthMM);
        list.append(make('li', [n.author || 'Anonymous', n.text, before.label, facts].join(' · ')));
      }
      preview.append(make('h3', 'Preview · nothing imported yet'), list, row(apply, cancel));
    });
    body.append(row(load, file, draft), count, preview, items);
    if (!review.notes.length) return;
    const picker = make('select');
    picker.setAttribute('aria-label', 'Review comment');
    picker.replaceChildren(...review.notes.map((n, i) => new Option(
      '#' + (i + 1) + (n.confirmed ? ' · Confirmed · ' : ' · Open · ') + (n.author || 'Anonymous') + ' · ' +
      n.text.slice(0, 60))));
    picker.selectedIndex = index;
    picker.onchange = () => feedback(picker.selectedIndex);
    const note = review.notes[index];
    const comparison = compareNote(note, review, limited, studio.widthMM);
    const { edition, before, field, status, facts } = comparison;
    const picture = (heading, graph, f) => {
      const panel = make('section');
      panel.append(make('h3', heading));
      if (!f) panel.append(make('p', status));
      else {
        const view = reader({ graph, fields: [f] }, []);
        panel.append(view);
      }
      return panel;
    };
    const previews = make('div', '', 'review-pair');
    previews.append(picture('Original · row ' + before.row, edition.graph, before),
      picture('Current' + (field ? ' · row ' + field.row : ''), limited.graph, field));
    const original = make('details');
    original.append(make('summary', 'Original caption'), make('p', edition.caption || 'No caption'));
    const reply = make('textarea');
    reply.rows = 4;
    reply.maxLength = 2000;
    reply.value = note.reply;
    const checked = make('input');
    checked.type = 'checkbox';
    checked.checked = note.confirmed;
    const verify = control('I checked the comparison and confirm this reply', checked);
    verify.prepend(checked);
    const save = button('Save reply', () => {
      if (checked.checked && !reply.value.trim()) throw Error('Enter your response before confirming.');
      const notes = review.notes.slice();
      notes[index] = { ...note, reply: reply.value, confirmed: checked.checked };
      set({ ...review, notes });
      feedback(index);
      message.textContent = checked.checked ? 'Reply confirmed.' : 'Private draft saved.';
    }, 'solid');
    const slide = button('Comparison · PPTX', () =>
      downloadFile(forDisplay(replySlide(note, comparison, limited)), 'pptx', 'comparison'));
    slide.disabled = !note.confirmed;
    checked.onchange = () => { slide.disabled = draft.disabled = true; };
    reply.oninput = () => { checked.checked = false; checked.onchange(); };
    items.append(picker, make('p', note.text, 'review-quote'), previews, original, make('p', facts, 'review-facts'));
    for (const view of previews.querySelectorAll('.reader')) activate(view);
    if (field) items.append(button('Locate in Studio', () => locate(field)));
    items.append(control('Author response', reply), verify, row(save, slide),
      make('p', 'Only confirmed replies are exported. Open comments appear separately in the text draft. ' +
      'Changing the figure or caption reopens confirmed responses.', 'fine'));
  }
  document.body.append(dialog);
  dialog.showModal();
  compose();
}
