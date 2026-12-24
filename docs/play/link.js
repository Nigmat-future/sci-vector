// The browser talks only to the loopback port named in the short-lived pairing code.
import { readJSON } from './model.js';

async function post(connection, path, data, signal) {
  let response;
  try {
    response = await fetch('http://127.0.0.1:' + connection.port + '/' + path, {
      method: 'POST',
      mode: 'cors',
      cache: 'no-store',
      credentials: 'omit',
      redirect: 'error',
      referrerPolicy: 'no-referrer',
      headers: { Authorization: 'Bearer ' + connection.secret, 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
      signal,
    });
  } catch {
    if (signal?.aborted) throw signal.reason;
    throw Error(
      'Cannot reach the local connector. Keep your client open and allow local network access, or use Copy & paste.',
    );
  }
  if (response.status === 401)
    throw Object.assign(Error('The code or link expired. Ask your client for a fresh pairing code.'), {
      expired: true,
    });
  if (response.status === 409) throw Error('A request is already pending. Cancel it or pair again.');
  if (response.status === 410) throw Error('The edit request expired. Share it again.');
  if (!response.ok) throw Error('The connector could not accept the request.');
  return readJSON(response);
}

export async function pair(code, signal) {
  const match = code.trim().match(/^(\d{4,5})-([\w-]{32})$/);
  if (!match || Number(match[1]) < 1024 || Number(match[1]) > 65535)
    throw Error('Paste the entire pairing code from your client.');
  const port = Number(match[1]);
  const link = await post({ port, secret: match[2] }, 'pair', {}, signal);
  if (
    typeof link?.secret !== 'string' ||
    !/^[\w-]{32}$/.test(link.secret) ||
    !Number.isFinite(link.until)
  )
    throw Error('Check your connector version.');
  return { port, secret: link.secret, until: link.until };
}
export function disconnect(connection) {
  if (connection) post(connection, 'disconnect', {}, AbortSignal.timeout(3000)).catch(() => {});
}
export async function share(connection, brief, signal, ready) {
  const id = crypto.randomUUID();
  let done = false;
  try {
    await post(connection, 'request', { id, brief }, signal);
    ready();
    while (!signal.aborted) {
      const reply = await post(connection, 'result', { id }, signal);
      if (reply?.waiting === true) continue;
      if (reply?.id !== id) throw Error('The reply is for another request.');
      done = true;
      return { edits: reply.edits };
    }
    throw signal.reason;
  } finally {
    if (!done) post(connection, 'cancel', { id }, AbortSignal.timeout(3000)).catch(() => {});
  }
}
