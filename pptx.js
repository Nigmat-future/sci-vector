// One native DrawingML slide from a final sci-vector.graph/1 drawing.
const mime = 'application/vnd.openxmlformats-officedocument.presentationml.presentation';
const office = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const pkg = 'http://schemas.openxmlformats.org/package/2006';
const drawing = 'http://schemas.openxmlformats.org/drawingml/2006/main';
const ns = `xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="${drawing}" xmlns:r="${office}"`;
const tree =
  '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>';
const colors = '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>';
const xml = (value) =>
  String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');

function solid(color, opacity = 1) {
  if (!color) return '<a:noFill/>';
  if (!/^[0-9a-f]{6}$/i.test(color)) throw new Error('Expected a six-digit RGB color.');
  const alpha = opacity < 1 ? `<a:alpha val="${Math.round(opacity * 100000)}"/>` : '';
  return `<a:solidFill><a:srgbClr val="${color}">${alpha}</a:srgbClr></a:solidFill>`;
}

function geometry({ box, ops }) {
  // Local thousandths of a viewBox unit match the desktop exporter.
  const w = Math.max(1, Math.round(box.w * 1000)),
    h = Math.max(1, Math.round(box.h * 1000));
  const pt = ([x, y]) =>
    `<a:pt x="${Math.round((x - box.x) * 1000)}" y="${Math.round((y - box.y) * 1000)}"/>`;
  const commands = ops.map((op) => {
    switch (op[0]) {
      case 'M':
        return `<a:moveTo>${pt(op[1])}</a:moveTo>`;
      case 'L':
        return `<a:lnTo>${pt(op[1])}</a:lnTo>`;
      case 'C':
        return `<a:cubicBezTo>${pt(op[1])}${pt(op[2])}${pt(op[3])}</a:cubicBezTo>`;
      case 'Z':
        return '<a:close/>';
      default:
        throw new Error('Unsupported drawing command.');
    }
  });
  return (
    '<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="l" t="t" r="r" b="b"/>' +
    `<a:pathLst><a:path w="${w}" h="${h}" extrusionOk="0">${commands.join('')}</a:path></a:pathLst></a:custGeom>`
  );
}

function textBody(mark, unit) {
  const face = mark.family === 'serif' ? 'Georgia' : mark.family === 'cjk' ? 'Microsoft YaHei' : 'Arial';
  const size = Math.max(100, Math.min(400000, Math.round((mark.size * unit) / 127)));
  const style =
    `<a:rPr sz="${size}" b="${mark.bold ? 1 : 0}">${solid(mark.fill, mark.opacity)}` +
    `<a:latin typeface="${face}"/><a:ea typeface="${face}"/><a:cs typeface="${face}"/></a:rPr>`;
  const runs = mark.text.split(/\r\n?|\n/).map((t) => `<a:r>${style}<a:t>${xml(t)}</a:t></a:r>`);
  return (
    '<p:txBody><a:bodyPr lIns="0" rIns="0" tIns="0" bIns="0" wrap="none" anchor="ctr">' +
    '<a:noAutofit/></a:bodyPr><a:lstStyle/><a:p><a:pPr algn="ctr"><a:buNone/></a:pPr>' +
    runs.join('<a:br/>') +
    '</a:p></p:txBody>'
  );
}

function bounds(marks) {
  let x = Infinity,
    y = Infinity,
    r = -Infinity,
    b = -Infinity;
  for (const { box } of marks) {
    x = Math.min(x, box.x);
    y = Math.min(y, box.y);
    r = Math.max(r, box.x + box.w);
    b = Math.max(b, box.y + box.h);
  }
  return { x, y, w: r - x, h: b - y };
}

// A returned deck finds its shapes again through PowerPoint's own Tags. WPS drops
// extension lists on save but keeps these. Number single shapes, not groups:
// ungrouping discards the container. rId1 is the slide layout.
export const tagName = 'SCIVECTOR';
const tagRef = (n) => `<p:nvPr><p:custDataLst><p:tags r:id="rId${n + 2}"/></p:custDataLst></p:nvPr>`;

function slide(graph, unit, token) {
  let id = 1; // Reserved for the root shape tree.
  let serial = 0;
  const nv = (name) => `<p:cNvPr id="${++id}" name="${xml(name)}"/>`;
  const emu = (n) => Math.round(n * unit);
  function transform(box, group = false) {
    const off = `x="${emu(box.x)}" y="${emu(box.y)}"`;
    const ext = `cx="${Math.max(1, emu(box.w))}" cy="${Math.max(1, emu(box.h))}"`;
    // Matching parent and child spaces keep every mark in absolute slide coordinates.
    const child = group ? `<a:chOff ${off}/><a:chExt ${ext}/>` : '';
    return `<a:xfrm><a:off ${off}/><a:ext ${ext}/>${child}</a:xfrm>`;
  }
  function shape(mark, name) {
    const { text, stroke, width = 1, opacity } = mark;
    const line =
      stroke && width > 0 && !text
        ? `<a:ln w="${Math.max(1, Math.min(20116800, emu(width)))}" cap="rnd">${solid(stroke, opacity)}<a:round/></a:ln>`
        : '<a:ln><a:noFill/></a:ln>';
    const style = text
      ? '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
      : geometry(mark) + solid(mark.fill, opacity);
    return (
      `<p:sp><p:nvSpPr>${nv(name)}<p:cNvSpPr${text ? ' txBox="1"' : ''}/>${token ? tagRef(serial++) : '<p:nvPr/>'}</p:nvSpPr>` +
      `<p:spPr>${transform(mark.box)}${style}${line}</p:spPr>${text ? textBody(mark, unit) : ''}</p:sp>`
    );
  }

  const parts = [`<p:sld ${ns}><p:cSld name="${xml(graph.title)}">${tree}`];
  for (const layer of graph.layers) {
    const { marks } = layer;
    if (!marks.length) continue;
    // The separator lets office_reader recover authored IDs, including unlabelled layers.
    const label = layer.label || (marks.length === 1 ? marks[0].name : '');
    const name = layer.id + '  ·  ' + label;
    if (marks.length === 1) {
      parts.push(shape(marks[0], name));
    } else {
      parts.push(
        `<p:grpSp><p:nvGrpSpPr>${nv(name)}<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>` +
          `<p:grpSpPr>${transform(bounds(marks), true)}</p:grpSpPr>`,
      );
      for (const mark of marks) parts.push(shape(mark, mark.name));
      parts.push('</p:grpSp>');
    }
  }
  parts.push(`</p:spTree></p:cSld>${colors}</p:sld>`);
  return new Blob(parts);
}

function theme() {
  const scheme = {
    dk1: '000000',
    lt1: 'FFFFFF',
    dk2: '243349',
    lt2: 'F1F3F5',
    accent1: '285B93',
    accent2: 'D36143',
    accent3: '41847B',
    accent4: 'B98935',
    accent5: '725990',
    accent6: '5597B1',
    hlink: '296097',
    folHlink: '725990',
  };
  const palette = Object.entries(scheme).map(([k, v]) => `<a:${k}><a:srgbClr val="${v}"/></a:${k}>`);
  const font = '<a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Arial"/>';
  // Office requires three entries in each of the theme's four style lists.
  const fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>';
  const lines = [6350, 12700, 19050].map((w) => `<a:ln w="${w}">${fill}</a:ln>`);
  const effects = '<a:effectStyle><a:effectLst/></a:effectStyle>'.repeat(3);
  return (
    `<a:theme xmlns:a="${drawing}" name="Sci Vector"><a:themeElements>` +
    `<a:clrScheme name="Sci Vector">${palette.join('')}</a:clrScheme>` +
    `<a:fontScheme name="Arial"><a:majorFont>${font}</a:majorFont><a:minorFont>${font}</a:minorFont></a:fontScheme>` +
    `<a:fmtScheme name="Sci Vector"><a:fillStyleLst>${fill.repeat(3)}</a:fillStyleLst>` +
    `<a:lnStyleLst>${lines.join('')}</a:lnStyleLst><a:effectStyleLst>${effects}</a:effectStyleLst>` +
    `<a:bgFillStyleLst>${fill.repeat(3)}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>`
  );
}

function rels(links) {
  const items = Object.entries(links).map(([key, target], i) => {
    const type = key === 'core' ? pkg + '/relationships/metadata/core-properties' : office + '/' + key;
    return `<Relationship Id="rId${i + 1}" Type="${type}" Target="${target}"/>`;
  });
  return `<Relationships xmlns="${pkg}/relationships">${items.join('')}</Relationships>`;
}

function presentation(graph, unit, token) {
  const width = Math.round(graph.w * unit),
    height = Math.round(graph.h * unit);
  const blank = `<p:cSld name="Blank">${tree}</p:spTree></p:cSld>`;
  const parts = {
    '_rels/.rels': rels({ officeDocument: 'ppt/presentation.xml', core: 'docProps/core.xml' }),
    'docProps/core.xml':
      `<cp:coreProperties xmlns:cp="${pkg}/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">` +
      `<dc:title>${xml(graph.title)}</dc:title><dc:creator>Sci Vector</dc:creator></cp:coreProperties>`,
    'ppt/presentation.xml':
      `<p:presentation ${ns}>` +
      '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>' +
      '<p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst>' +
      `<p:sldSz cx="${width}" cy="${height}" type="custom"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>`,
    'ppt/_rels/presentation.xml.rels': rels({
      slideMaster: 'slideMasters/slideMaster1.xml',
      slide: 'slides/slide1.xml',
    }),
    'ppt/slideMasters/slideMaster1.xml':
      `<p:sldMaster ${ns}>${blank}` +
      '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" ' +
      'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>' +
      '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>',
    'ppt/slideMasters/_rels/slideMaster1.xml.rels': rels({
      slideLayout: '../slideLayouts/slideLayout1.xml',
      theme: '../theme/theme1.xml',
    }),
    'ppt/slideLayouts/slideLayout1.xml': `<p:sldLayout ${ns} type="blank" preserve="1">${blank}${colors}</p:sldLayout>`,
    'ppt/slideLayouts/_rels/slideLayout1.xml.rels': rels({
      slideMaster: '../slideMasters/slideMaster1.xml',
    }),
    'ppt/theme/theme1.xml': theme(),
    'ppt/slides/slide1.xml': slide(graph, unit, token),
    'ppt/slides/_rels/slide1.xml.rels': rels({ slideLayout: '../slideLayouts/slideLayout1.xml' }),
  };
  const types = {
    'docProps/core.xml': 'package.core-properties',
    'ppt/presentation.xml': 'officedocument.presentationml.presentation.main',
    'ppt/slideMasters/slideMaster1.xml': 'officedocument.presentationml.slideMaster',
    'ppt/slideLayouts/slideLayout1.xml': 'officedocument.presentationml.slideLayout',
    'ppt/theme/theme1.xml': 'officedocument.theme',
    'ppt/slides/slide1.xml': 'officedocument.presentationml.slide',
  };
  const overrides = Object.entries(types).map(
    ([name, type]) =>
      `<Override PartName="/${name}" ContentType="application/vnd.openxmlformats-${type}+xml"/>`,
  );
  if (token) {
    const links = [];
    const count = graph.layers.reduce((n, layer) => n + layer.marks.length, 0);
    for (let n = 0; n < count; n++) {
      const name = `tags/tag${n + 1}.xml`;
      parts['ppt/' + name] = `<p:tagLst ${ns}><p:tag name="${tagName}" val="${token}-${n}"/></p:tagLst>`;
      links.push(`<Relationship Id="rId${n + 2}" Type="${office}/tags" Target="../${name}"/>`);
      overrides.push(`<Override PartName="/ppt/${name}" ` +
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.tags+xml"/>');
    }
    const key = 'ppt/slides/_rels/slide1.xml.rels';
    parts[key] = parts[key].replace('</Relationships>', links.join('') + '</Relationships>');
  }
  parts['[Content_Types].xml'] =
    `<Types xmlns="${pkg}/content-types">` +
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
    `<Default Extension="xml" ContentType="application/xml"/>${overrides.join('')}</Types>`;
  return parts;
}

const crcTable = Uint32Array.from({ length: 256 }, (_, i) => {
  let n = i;
  for (let bit = 0; bit < 8; bit++) n = (n >>> 1) ^ (n & 1 ? 0xedb88320 : 0);
  return n;
});

// gzip provides both the raw DEFLATE stream ZIP needs and its CRC-32.
// Fall back to stored entries if the browser lacks native compression.
// Thousands of tiny tags are quicker to store than to stream one by one.
async function compress(blob, store = false) {
  if (!store && typeof CompressionStream === 'function') {
    const stream = blob.stream().pipeThrough(new CompressionStream('gzip'));
    const buffer = await new Response(stream).arrayBuffer();
    const gzip = new DataView(buffer);
    if (gzip.getUint8(3) === 0) {
      // Standard ten-byte header with no optional fields.
      const crc = gzip.getUint32(buffer.byteLength - 8, true);
      return { method: 8, crc, bytes: new Uint8Array(buffer, 10, buffer.byteLength - 18) };
    }
  }
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let crc = -1;
  for (let i = 0; i < bytes.length; i++) crc = (crc >>> 8) ^ crcTable[(crc ^ bytes[i]) & 255];
  return { method: 0, crc: ~crc, bytes };
}

export async function zipPresentation(parts) {
  const files = [],
    directory = [];
  let offset = 0,
    size = 0;
  // Each name is a fixed ASCII package path. The 26 bytes after the local
  // signature are also stored in the central directory after its creator version.
  for (const [name, content] of Object.entries(parts)) {
    const blob = content instanceof Blob ? content : new Blob([content]);
    const { method, crc, bytes } = await compress(blob, name.startsWith('ppt/tags/'));
    const header = new DataView(new ArrayBuffer(30));
    header.setUint32(0, 0x04034b50, true);
    header.setUint16(4, 20, true);
    header.setUint16(8, method, true);
    header.setUint16(12, 33, true); // January 1, 1980
    header.setUint32(14, crc, true);
    header.setUint32(18, bytes.length, true);
    header.setUint32(22, blob.size, true);
    header.setUint16(26, name.length, true);
    const entry = new DataView(new ArrayBuffer(46));
    entry.setUint32(0, 0x02014b50, true);
    entry.setUint16(4, 20, true);
    new Uint8Array(entry.buffer).set(new Uint8Array(header.buffer, 4, 26), 6);
    entry.setUint32(42, offset, true);
    files.push(header, name, bytes);
    directory.push(entry, name);
    offset += header.byteLength + name.length + bytes.length;
    size += entry.byteLength + name.length;
  }
  const end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true);
  end.setUint16(8, directory.length / 2, true);
  end.setUint16(10, directory.length / 2, true);
  end.setUint32(12, size, true);
  end.setUint32(16, offset, true);
  return new Blob([...files, ...directory, end], { type: mime });
}

export function slideUnit(graph, widthMM) {
  // Match Sci Vector's 960 pt long edge (36 inches for posters), within
  // PowerPoint's 1–56 inch page limits. One point is 12,700 EMU.
  const short = Math.min(graph.w, graph.h),
    long = Math.max(graph.w, graph.h);
  if (!(short > 0 && long <= 56 * short)) throw new Error('Unsupported PowerPoint slide dimensions.');
  return widthMM ? widthMM * 36000 / graph.w : Math.max((graph.poster ? 2592 : 960) / long, 72 / short) * 12700;
}

// Only a deck sent out for edits carries a token. Paper exports stay untagged.
export async function pptx(graph, widthMM, token = '') {
  return zipPresentation(presentation(graph, slideUnit(graph, widthMM), token));
}
