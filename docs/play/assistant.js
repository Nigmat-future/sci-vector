import { checkModel, endpoint, requestModel, createBrief, copyBrief, parseEdits } from './model.js';
import { pair, disconnect, share } from './link.js';

// This is fixed markup. Provider output, instructions and figure text only enter text nodes.
const markup = `
<button class="exit" id="model-close" aria-label="Close AI editor">×</button>
<h2 id="ai-title">Edit with AI</h2>
<div id="ai-compose">
  <fieldset class="routes">
    <legend>Choose how to edit</legend>
    <label><input type="radio" name="provider" value="api" checked>API key</label>
    <label><input type="radio" name="provider" value="codex">Codex</label>
    <label><input type="radio" name="provider" value="claude">Claude Code</label>
    <label><input type="radio" name="provider" value="manual">Copy &amp; paste</label>
  </fieldset>
  <div id="connection-state" role="status"></div>
  <div class="columns">
    <div id="edit-fields">
      <h3 id="edit-step">Describe your edit</h3>
      <label class="field">Instruction<textarea id="instruction" rows="3" maxlength="1600" spellcheck="false" autocomplete="off"></textarea></label>
      <label class="field">Share and edit<select id="edit-scope">
        <option value="selected">Selected layer</option>
        <option value="all">All layers</option>
      </select></label>
      <p class="fine" id="edit-hint"></p>
      <button id="agent-replay" class="thin" hidden>Local replay</button>
      <label class="tick" id="include-row"><input type="checkbox" id="include-image"> Include a preview of the whole figure</label>
      <details id="brief-detail"><summary>Inspect shared data</summary><pre id="brief-text"></pre></details>
    </div>
    <div id="api-fields">
      <h3>Set up your model</h3>
      <label class="field">API format<select id="api-format">
        <option value="chat">Chat Completions</option>
        <option value="responses">OpenAI Responses</option>
        <option value="messages">Anthropic Messages</option>
      </select></label>
      <label class="field">Base URL<input id="api-base" type="url" list="api-hosts" autocomplete="off" autocapitalize="off" spellcheck="false" value="https://api.openai.com/v1"></label>
      <datalist id="api-hosts">
        <option value="https://api.openai.com/v1">OpenAI</option>
        <option value="https://api.anthropic.com/v1">Anthropic</option>
        <option value="http://127.0.0.1:1234/v1">Local Chat Completions</option>
        <option value="http://127.0.0.1:11434/v1">Local Chat Completions</option>
      </datalist>
      <label class="field">Model<input id="api-model" type="text" maxlength="256" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="Your provider’s model ID"></label>
      <div class="field">
        <div class="pair-line"><label for="api-key">API key</label><button id="forget-key">Clear key</button></div>
        <input id="api-key" type="password" autocomplete="off" spellcheck="false" autocapitalize="off" maxlength="4096" placeholder="Kept in page memory">
      </div>
      <p class="fine">Use a restricted key on a trusted endpoint. Closing this dialog clears the key.</p>
      <button class="thin" id="test-model">Test connection</button>
      <span class="fine">Sends a short test without figure data. Charges may apply.</span>
    </div>
    <div id="client-fields" hidden>
      <h3 id="client-step">Link a client</h3>
      <label class="field">Connection<select id="transfer"><option value="mcp">Local MCP connector</option><option value="copy">Copy &amp; paste</option></select></label>
      <div id="setup">
        <details id="install"><summary>Set up once</summary>
          <p>Download <a download="sci-vector.mjs" href="./sci-vector.mjs">sci-vector.mjs</a> on this computer. With Node.js 18+ installed, open <span id="shell"></span> in its folder and run the command below. Keep the file there.</p>
          <pre id="setup-command"></pre><button class="thin" id="copy-command">Copy command</button>
          <p>Restart your client and use your normal sign-in. <a href="https://github.com/Nigmat-future/sci-vector/blob/main/docs/connections.md" target="_blank" rel="noopener">Setup guide ↗</a></p>
        </details>
        <p>Ask <span class="client-name"></span> to “Use Sci Vector’s pair_browser tool and show me the code.”</p>
        <label class="field">Pairing code<input id="pair-code" autocomplete="off" type="password" placeholder="Valid for three minutes" spellcheck="false" maxlength="42"></label>
        <button id="pair-client" class="thin">Link this tab</button>
        <p class="fine">Allow local network access if prompted.</p>
      </div>
      <div id="linked" hidden><p>Linked to the local connector. Keep <span class="client-name"></span> open.</p><button class="thin" id="unlink">Disconnect</button></div>
      <div id="handoff" hidden>
        <p>Write an instruction and check the shared data. Copy the request into <span class="client-name"></span>. Paste its JSON reply below to preview the edit.</p>
        <button id="copy-brief" class="thin">Copy request</button>
        <label class="field">Reply<textarea id="pasted" rows="3" spellcheck="false" maxlength="65536" placeholder='{"edits":[…]}'></textarea></label>
      </div>
    </div>
  </div>
  <div class="ai-actions"><p class="fine" id="destination"></p><button id="propose" class="solid">Request preview</button></div>
</div>
<div id="ai-pending" hidden><p id="wait-message"></p><button class="thin" id="ai-stop">Cancel request</button></div>
<div id="ai-review" hidden>
  <div class="proof">
    <div><div id="ai-figure"></div><button id="compare-proposal" aria-pressed="false">Show original</button></div>
    <div><p id="review-instruction"></p><h3>Proposed changes</h3><ol id="changes"></ol></div>
  </div>
  <div class="ai-actions"><button class="thin" id="revise">Back to request</button><button class="solid" id="accept">Apply changes</button></div>
</div>
<p id="ai-status" role="status" aria-live="polite"></p>`;

async function thumbnail(figure) {
  const image = new Image();
  const src = URL.createObjectURL(
    new Blob([new XMLSerializer().serializeToString(figure)], { type: 'image/svg+xml' }),
  );
  try {
    image.src = src;
    await image.decode();
    const size = Math.min(1, 896 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.ceil(image.naturalWidth * size);
    canvas.height = Math.ceil(image.naturalHeight * size);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = 'white';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/png');
  } finally {
    URL.revokeObjectURL(src);
  }
}

function description(edit, layer) {
  const rows = [];
  if (edit.color) rows.push('Colour #' + edit.color);
  for (const direction of ['left', 'right', 'up', 'down'])
    if (edit[direction]) rows.push(edit[direction] + ' px ' + direction);
  if (edit.scale) rows.push('Scale × ' + edit.scale);
  if (edit.hidden !== undefined) rows.push(edit.hidden ? 'Hide' : 'Show');
  edit.labels?.forEach((s, i) => {
    if (s !== layer.labels[i]) rows.push('“' + layer.labels[i] + '” → “' + s + '”');
  });
  return rows.join(' · ');
}

export function installAssistant({ describe, render, prepare, begin, instruction }) {
  const dialog = document.createElement('dialog');
  dialog.id = 'assistant';
  dialog.setAttribute('aria-labelledby', 'ai-title');
  dialog.innerHTML = markup;
  document.body.append(dialog);
  const $ = (id) => document.getElementById(id);
  const mode = () => dialog.querySelector('[name=provider]:checked').value;
  const api = () => mode() === 'api';
  const copying = () => mode() === 'manual' || (!api() && $('transfer').value === 'copy');
  const client = () => mode() === 'manual' ? 'your AI chat' : (mode() === 'codex' ? 'Codex' : 'Claude Code');
  let tested = false;
  function connection() {
    return { protocol: $('api-format').value, base: $('api-base').value,
      key: $('api-key').value.trim(), model: $('api-model').value };
  }
  function configure() {
    const message = $('connection-state');
    message.classList.remove('verified');
    $('client-step').textContent = copying() ? 'Bring back a reply' : 'Link ' + client();
    $('transfer').parentElement.hidden = mode() === 'manual';
    $('edit-fields').parentElement.classList.toggle('manual', copying());
    if (!api()) {
      message.textContent = copying() ? 'No API key needed. Studio only reads the reply you paste.'
        : link ? 'Paired with ' + client() + '. Ask the client to process each request.'
        : 'Sign in to ' + client() + ' on this computer, then pair this tab.';
      return;
    }
    let missing = '';
    try { checkModel(connection()); } catch (error) { missing = error.message; }
    message.textContent = missing ? 'Setup required · ' + missing + ' No built-in model. Use Copy & paste without an API key.'
      : tested ? 'Connection tested · Check the sharing scope before requesting a preview.'
      : 'Settings entered · Test the connection without sending your figure or request a preview.';
    message.classList.toggle('verified', tested && !missing);
    $('test-model').disabled = !!missing;
    $('test-model').title = missing;
    $('propose').textContent = missing ? 'Complete setup' : 'Request preview';
    if (agents && !missing) $('propose').textContent = 'Start 4 agents';
  }
  let context, snapshot, controller, link, proposal, original, proof;
  let agents;
  const status = (text = '', error = false) => {
    $('ai-status').textContent = text;
    $('ai-status').classList.toggle('error', error);
    if (text) $('ai-status').scrollIntoView({ block: 'nearest' });
  };
  const brief = () =>
    createBrief(
      context,
      $('instruction').value,
      $('edit-scope').value === 'selected',
      !api() && !copying(),
    );
  function inspect() {
    if (!$('brief-detail').open) return;
    try {
      if (agents) {
        $('brief-text').textContent = agents.briefs($('instruction').value).map(copyBrief).join('\n\n');
        return;
      }
      $('brief-text').textContent = copyBrief(brief());
    } catch (error) {
      $('brief-text').textContent = error.message;
    }
  }
  function stage(name) {
    for (const id of ['compose', 'pending', 'review']) $('ai-' + id).hidden = id !== name;
    $('ai-title').textContent = name === 'review' ? 'Review the edit' : 'Edit with AI';
    if (agents) $('ai-title').textContent = 'Draw with agents';
    dialog.scrollTop = 0;
    status();
  }
  function forget() {
    tested = false;
    $('api-key').value = '';
    $('forget-key').disabled = true;
  }
  function unlink() {
    disconnect(link);
    link = null;
    $('pair-code').value = '';
  }
  function resetReview() {
    proposal = original = proof = null;
    $('ai-figure').replaceChildren();
    $('review-instruction').textContent = '';
    $('changes').replaceChildren();
  }
  function update() {
    if (link?.until <= Date.now()) unlink();
    const native = !api() && !copying();
    $('api-fields').hidden = !api();
    $('client-fields').hidden = api();
    $('include-row').hidden = !api();
    dialog.querySelector('.routes').hidden = !!agents;
    $('edit-scope').parentElement.hidden = !!agents;
    if (agents) $('include-row').hidden = true;
    $('agent-replay').hidden = !agents;
    configure();
    $('setup').hidden = !native || !!link;
    $('linked').hidden = !native || !link;
    $('handoff').hidden = !copying();
    $('propose').disabled = native && !link;
    if (!api()) $('propose').textContent = native ? 'Share request' : 'Preview reply';
    for (const el of dialog.querySelectorAll('.client-name')) el.textContent = client();
    const windows = navigator.platform.startsWith('Win');
    $('shell').textContent = windows ? 'PowerShell' : 'a terminal';
    const path = windows ? '"$PWD\\sci-vector.mjs"' : '"$PWD/sci-vector.mjs"';
    const prefix =
      mode() === 'codex'
        ? 'codex mcp add sci-vector'
        : 'claude mcp add --transport stdio --scope user sci-vector';
    $('setup-command').textContent = prefix + ' -- node ' + path;
    if (api()) {
      try {
        const url = endpoint($('api-base').value, $('api-format').value);
        $('destination').textContent = 'Direct to ' + url.href + ' · Provider charges may apply.';
        $('api-key').placeholder = ['127.0.0.1', 'localhost'].includes(url.hostname)
          ? 'Optional on this computer'
          : 'Kept in page memory';
      } catch {
        $('destination').textContent = 'Enter a trusted API endpoint that permits browser requests.';
      }
    } else
      $('destination').textContent = copying() ? 'Review the request before sharing it outside Studio.' :
        'Sign in only inside ' + client() + '. Your client’s model, limits and billing apply.';
    inspect();
  }
  function guard() {
    if (!dialog.open || JSON.stringify(describe()) !== snapshot)
      throw Error('The drawing changed. Reopen the AI editor to start again.');
  }
  function showFigure(before) {
    $('compare-proposal').setAttribute('aria-pressed', String(before));
    $('compare-proposal').textContent = before ? 'Show proposal' : 'Show original';
    if (before && !original) original = render();
    const figure = before ? original : proof;
    for (const g of figure.querySelectorAll('[id]')) g.removeAttribute('id');
    $('ai-figure').replaceChildren(figure);
  }
  function review(value, request) {
    guard();
    const edits = parseEdits(value, request, context.kind);
    proposal = prepare(edits);
    proof = proposal.render();
    showFigure(false);
    $('review-instruction').textContent = request.data.instruction;
    const list = $('changes');
    list.replaceChildren();
    for (const edit of edits) {
      const layer = request.data.layers.find((o) => o.id === edit.id);
      const li = document.createElement('li'),
        title = document.createElement('strong');
      title.textContent = layer.label;
      title.title = layer.id;
      li.append(title, document.createTextNode(description(edit, layer)));
      list.append(li);
    }
    stage('review');
    $('compare-proposal').focus({ preventScroll: true });
  }

  async function run(message, timeout, action) {
    if (controller) return;
    const local = new AbortController();
    controller = local;
    const timer = setTimeout(() => local.abort(new DOMException('Timed out', 'TimeoutError')), timeout);
    stage('pending');
    $('wait-message').textContent = message;
    $('ai-stop').focus({ preventScroll: true });
    try {
      await action(local.signal);
      local.signal.throwIfAborted();
    } catch (error) {
      if (controller !== local) return;
      if (error.expired) unlink();
      stage('compose');
      update();
      status(
        local.signal.aborted ? 'Request timed out. Check the connection and try again.' : error.message,
        true,
      );
    } finally {
      clearTimeout(timer);
      if (controller === local) controller = null;
    }
  }
  function stop() {
    controller?.abort();
    controller = null;
    resetReview();
    stage('compose');
  }
  async function copy(text, showBrief = false) {
    try {
      await navigator.clipboard.writeText(text);
      status('Copied.');
    } catch {
      if (showBrief) {
        $('brief-detail').open = true;
        inspect();
      }
      status('Clipboard blocked. Select the text and copy it manually.', true);
    }
  }
  function open(drawing = null) {
    agents = drawing;
    if (agents) {
      unlink();
      dialog.querySelector('[value="api"]').checked = true;
    }
    begin();
    context = describe();
    snapshot = JSON.stringify(context);
    $('edit-scope').options[0].textContent =
      'Selected · ' + context.layers.find((o) => o.id === context.selected).label;
    $('edit-scope').options[1].textContent = 'Whole drawing · ' + context.layers.length + ' layers';
    $('edit-scope').value = 'selected';
    $('instruction').value = instruction?.() || $('prompt')?.value.trim() || '';
    $('instruction').placeholder = context.kind === 'study'
      ? 'Describe a colour or label change'
      : 'Describe a change to colour, position, size or visibility';
    $('edit-hint').textContent =
      (context.kind === 'study'
        ? 'Change colours or existing labels.'
        : 'Change colour, position, size or visibility.') +
      ' The request includes your instruction, figure title, page size and the layers in scope.';
    if (agents) {
      $('instruction').value = agents.example;
      $('instruction').placeholder = 'Left subject | Centre subject | Right subject';
      $('edit-hint').textContent = 'Separate three subjects with |. Mira, Kai and Sol draw one each. Iris writes the labels. ' +
        'Four parallel requests share the brief and tool list only. Check together sends the draft in four more requests.';
    }
    $('include-image').checked = false;
    $('brief-detail').open = false;
    $('pasted').value = '';
    stage('compose');
    update();
    dialog.showModal();
    const nextField = api() && !$('api-model').value ? 'api-model'
      : api() && $('test-model').disabled ? 'api-key' : 'instruction';
    $(nextField).focus({ preventScroll: true });
  }
  $('ai-edit').onclick = () => open();
  $('agent-replay').onclick = () => {
    const replay = agents.replay;
    dialog.close();
    replay();
  };
  function clearDialog() {
    forget();
    agents = null;
    stop();
    $('instruction').value = $('pasted').value = $('pair-code').value = $('brief-text').textContent = '';
  }
  $('model-close').onclick = () => dialog.close();
  dialog.onclose = clearDialog;
  window.addEventListener('pagehide', () => {
    clearDialog();
    unlink();
    dialog.close();
  });
  for (const button of dialog.querySelectorAll('[name=provider]'))
    button.onchange = () => {
      unlink();
      forget();
      $('pasted').value = '';
      status();
      update();
    };
  $('api-format').onchange = () => {
    forget();
    const base = $('api-base');
    if (['https://api.openai.com/v1', 'https://api.anthropic.com/v1'].includes(base.value))
      base.value =
        $('api-format').value === 'messages'
          ? 'https://api.anthropic.com/v1'
          : 'https://api.openai.com/v1';
    update();
  };
  $('api-base').oninput = () => {
    forget();
    update();
  };
  $('api-model').oninput = $('api-key').oninput = () => {
    tested = false;
    status();
    $('forget-key').disabled = !$('api-key').value;
    configure();
  };
  $('forget-key').onclick = () => {
    forget();
    configure();
    status('Key cleared.');
  };
  $('brief-detail').ontoggle = inspect;
  $('test-model').onclick = () => {
    tested = false;
    run('Checking the model without sending the figure…', 30000, async (signal) => {
      await requestModel(
        connection(),
        { rules: 'Reply only with OK.', data: { instruction: 'Connection test' } },
        null,
        signal,
      );
      if (signal.aborted) return;
      stage('compose');
      update();
      tested = true;
      configure();
      status('The model returned text. No drawing data was sent.');
    });
  };
  $('instruction').oninput = $('edit-scope').onchange = () => {
    $('pasted').value = '';
    inspect();
  };
  $('transfer').onchange = () => {
    unlink();
    $('pasted').value = '';
    status();
    update();
  };
  $('copy-command').onclick = () => copy($('setup-command').textContent);
  $('copy-brief').onclick = () => {
    try {
      copy(copyBrief(brief()), true);
    } catch (error) {
      status(error.message, true);
    }
  };
  $('unlink').onclick = () => {
    unlink();
    update();
    status('Disconnected.');
  };
  $('pair-client').onclick = () =>
    run('Linking this tab…', 20000, async (signal) => {
      const code = $('pair-code').value;
      $('pair-code').value = '';
      const connection = await pair(code, signal);
      if (signal.aborted) {
        disconnect(connection);
        return;
      }
      link = connection;
      stage('compose');
      update();
      status('Linked. Share a request when you are ready.');
    });
  $('ai-stop').onclick = () => {
    stop();
    update();
    status('Request cancelled. No edit was applied.');
  };
  $('revise').onclick = () => {
    resetReview();
    stage('compose');
    update();
  };
  $('compare-proposal').onclick = () =>
    showFigure($('compare-proposal').getAttribute('aria-pressed') !== 'true');
  $('propose').onclick = () => {
    let request;
    if (api()) {
      try { checkModel(connection()); } catch (error) {
        status(error.message, true);
        const target = error.message.includes('model ID') ? 'api-model'
          : error.message.includes('key') ? 'api-key' : 'api-base';
        $(target).focus();
        return;
      }
    }
    try {
      guard();
      if (agents) {
        const connection = {
          protocol: $('api-format').value, base: $('api-base').value,
          model: $('api-model').value, key: $('api-key').value.trim(),
        };
        checkModel(connection);
        const instruction = $('instruction').value;
        agents.briefs(instruction);
        agents.start(instruction, connection.model, (brief, signal) =>
          requestModel(connection, brief, null, signal));
        dialog.close();
        return;
      }
      request = brief();
      if (copying()) {
        review($('pasted').value, request);
        return;
      }
    } catch (error) {
      status(error.message, true);
      return;
    }
    const usingKey = api();
    run(
      usingKey ? 'Waiting for the model…' : 'Sharing your request…',
      usingKey ? 90000 : 305000,
      async (signal) => {
        let reply;
        if (usingKey) {
          const image = $('include-image').checked ? await thumbnail(render()) : null;
          signal.throwIfAborted();
          reply = await requestModel(
            {
              protocol: $('api-format').value,
              base: $('api-base').value,
              model: $('api-model').value,
              key: $('api-key').value.trim(),
            },
            request,
            image,
            signal,
          );
        } else {
          reply = await share(link, request, signal, () => {
            if (!signal.aborted)
              $('wait-message').textContent =
                'In ' +
                client() +
                ', say “Read my Sci Vector request with read_figure and return your changes with propose_edit.” Keep this tab open for the reply.';
          });
        }
        if (!signal.aborted) review(reply, request);
      },
    );
  };
  $('accept').onclick = () => {
    try {
      guard();
      proposal.apply();
      dialog.close();
    } catch (error) {
      status(error.message, true);
    }
  };
  forget();
  return open;
}

// Links can open a panel. They cannot supply credentials, set a destination or start a request.
export function openAssistantFromLink() {
  const hash = window.location.hash;
  const button = document.getElementById('ai-edit');
  if (button.disabled || !['#ai-edit', '#codex', '#claude-code'].includes(hash)) return;
  button.click();
  if (hash === '#ai-edit') return;
  const client = hash === '#codex' ? 'codex' : 'claude';
  document.querySelector('#assistant [name=provider][value=' + client + ']').click();
  document.getElementById('install').open = true;
}
