// Turn a backbone on the page. Coordinates are x right, y down, z toward the viewer.
export const still = [0, 0, 0, 1];

export function times([a, b, c, d], [x, y, z, w]) {
  return [
    d * x + a * w + b * z - c * y,
    d * y - a * z + b * w + c * x,
    d * z + a * y - b * x + c * w,
    d * w - a * x - b * y - c * z,
  ];
}
export function about([x, y, z], degrees) {
  const half = (degrees * Math.PI) / 360,
    n = Math.hypot(x, y, z) || 1,
    s = Math.sin(half) / n;
  return [x * s, y * s, z * s, Math.cos(half)];
}
// The engine turns a view with y up. Reflecting an axis reverses the other two senses.
export const forEngine = ([x, y, z, w]) => [-x, y, -z, w];

function matrix([x, y, z, w]) {
  return [
    1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
    2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
    2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y),
  ]; // prettier-ignore
}

export function rotate(points, turn, centre) {
  const m = matrix(turn),
    [cx, cy] = centre;
  return points.map(([x, y, z]) => {
    const a = x - cx,
      b = y - cy;
    return [
      cx + m[0] * a + m[1] * b + m[2] * z,
      cy + m[3] * a + m[4] * b + m[5] * z,
      m[6] * a + m[7] * b + m[8] * z,
    ];
  });
}

// Far segments are drawn first and paler. That is enough to read the turn.
export function sketch(canvas, trace, turn, { size, paper, colour }) {
  const box = canvas.getBoundingClientRect(),
    ratio = Math.min(2, devicePixelRatio || 1);
  canvas.width = Math.round(box.width * ratio);
  canvas.height = Math.round(box.height * ratio);
  const ctx = canvas.getContext('2d'),
    k = Math.min(canvas.width, canvas.height) / size;
  ctx.setTransform(k, 0, 0, k, (canvas.width - size * k) / 2, (canvas.height - size * k) / 2);
  ctx.lineCap = ctx.lineJoin = 'round';
  const segments = [];
  let near = -Infinity,
    far = Infinity;
  for (const part of trace) {
    const points = rotate(part.line, turn, [size / 2, size / 2]),
      ink = colour(part);
    for (let i = 1; i < points.length; i++) {
      const z = (points[i][2] + points[i - 1][2]) / 2;
      near = Math.max(near, z);
      far = Math.min(far, z);
      segments.push([z, points[i - 1], points[i], ink]);
    }
  }
  segments.sort((a, b) => a[0] - b[0]);
  const depth = near - far || 1;
  for (const [z, a, b, ink] of segments) {
    const t = (z - far) / depth;
    for (const [width, style, alpha] of [
      [4 + 5 * t, paper, 1],
      [1.6 + 3.4 * t, '#' + ink, 0.35 + 0.65 * t],
    ]) {
      ctx.globalAlpha = alpha;
      ctx.lineWidth = width;
      ctx.strokeStyle = style;
      ctx.beginPath();
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
      ctx.stroke();
    }
  }
}
