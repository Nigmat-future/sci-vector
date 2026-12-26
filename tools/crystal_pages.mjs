// Public, read-only COD lookup. No arbitrary paths, uploads or browser cookies.
const limit = 16 * 1024 * 1024;
const failure = (status, reason = 'request') => new Response(null, {
  status, headers: { 'Cache-Control': 'no-store', 'X-COD-Status': reason }
});

async function fetchRecord(id, source) {
  const base = source === 'COD' ? 'https://www.crystallography.net/cod/' : 'https://qiserver.ugr.es/cod/';
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 11500);
  try {
    const reply = await fetch(base + id + '.cif', {
      // Manual mode supports older Workers dates. Reject redirects below.
      redirect: 'manual', signal: controller.signal,
      cf: { cacheEverything: true, cacheTtlByStatus: { '200': 3600, '400-599': 0 } }
    });
    if (reply.status === 404 || reply.status === 410) return failure(404);
    if (reply.status !== 200 || !reply.body) return failure(502, 'upstream-' + reply.status);
    const length = Number(reply.headers.get('Content-Length'));
    if (length > limit) return failure(413);
    const parts = [], reader = reply.body.getReader();
    let bytes = 0;
    for (;;) {
      const {done, value: chunk} = await reader.read();
      if (done) break;
      bytes += chunk.byteLength;
      if (bytes > limit) {
        await reader.cancel();
        return failure(413);
      }
      parts.push(chunk);
    }
    if (!bytes || (length && !reply.headers.has('Content-Encoding') && bytes !== length)) return failure(502, 'incomplete');
    const file = new Blob(parts);
    const code = (await file.text()).match(/^[ \t]*_cod_database_code[ \t]+['"]?(\d+)['"]?(?:\s|$)/im);
    if (code?.[1] !== id) return failure(502, 'identity');
    return new Response(file, { headers: {
      'Content-Type': 'text/plain; charset=utf-8', 'X-Content-Type-Options': 'nosniff',
      'Cache-Control': 'public, max-age=3600', 'Cross-Origin-Resource-Policy': 'same-origin',
      'X-COD-Source': source
    }});
  } catch {
    return failure(controller.signal.aborted ? 504 : 502, 'transport');
  } finally {
    clearTimeout(timer);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!url.pathname.startsWith('/api/')) return env.ASSETS.fetch(request);
    if (request.method !== 'GET') return failure(405);
    const match = url.pathname.match(/^\/api\/cod\/([1-9]\d{6})$/);
    if (!match || url.search) return failure(400);
    const primary = await fetchRecord(match[1], 'COD');
    // Retry only temporary origin failures. A missing or withdrawn entry,
    // invalid identifier, or oversized record must not resolve to a stale copy.
    const reason = primary.headers.get('X-COD-Status') || '';
    if (!/^(transport|incomplete|upstream-5\d\d)$/.test(reason)) return primary;
    const mirror = await fetchRecord(match[1], 'UGR');
    return mirror.status === 404 ? primary : mirror;
  }
};
