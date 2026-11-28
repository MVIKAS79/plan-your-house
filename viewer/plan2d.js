/**
 * 2D Floor Plan Image -> Vector Walls & Room Segmentation
 * Runs completely client-side on HTML5 Canvas ImageData.
 */

export function computeOtsuThreshold(gray, ignoreNearWhite = false) {
  const hist = new Int32Array(256);
  let total = 0;
  for (let i = 0; i < gray.length; i++) {
    const v = gray[i];
    if (ignoreNearWhite && v > 245) continue;
    hist[v]++;
    total++;
  }
  if (total < 10) return 140;

  let sum = 0;
  for (let i = 0; i < 256; i++) sum += i * hist[i];

  let sumB = 0;
  let wB = 0;
  let maxVar = -1;
  let bestStart = 140;
  let bestEnd = 140;

  for (let t = 0; t < 256; t++) {
    wB += hist[t];
    if (wB === 0) continue;
    const wF = total - wB;
    if (wF === 0) break;
    sumB += t * hist[t];
    const mB = sumB / wB;
    const mF = (sum - sumB) / wF;
    const between = wB * wF * (mB - mF) * (mB - mF);
    if (between > maxVar + 1e-6) {
      maxVar = between;
      bestStart = t;
      bestEnd = t;
    } else if (Math.abs(between - maxVar) <= 1e-6) {
      bestEnd = t;
    }
  }
  return Math.round((bestStart + bestEnd) * 0.5);
}

export function preprocessImage(img, maxDim = 340) {
  const scale = Math.min(1, maxDim / Math.max(img.naturalWidth || img.width, img.naturalHeight || img.height));
  const w = Math.max(32, Math.round((img.naturalWidth || img.width) * scale));
  const h = Math.max(32, Math.round((img.naturalHeight || img.height) * scale));

  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  const ctx = c.getContext('2d', { willReadFrequently: true });
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(img, 0, 0, w, h);

  const data = ctx.getImageData(0, 0, w, h).data;
  const gray = new Uint8Array(w * h);
  let darkCount = 0;
  for (let i = 0; i < w * h; i++) {
    const o = i * 4;
    const a = data[o + 3] / 255;
    const r = data[o] * a + 255 * (1 - a);
    const g = data[o + 1] * a + 255 * (1 - a);
    const b = data[o + 2] * a + 255 * (1 - a);
    const lum = Math.round(0.299 * r + 0.587 * g + 0.114 * b);
    gray[i] = lum;
    if (lum < 128) darkCount++;
  }

  const autoInvert = darkCount > w * h * 0.55;
  const norm = new Uint8Array(w * h);
  for (let i = 0; i < gray.length; i++) {
    norm[i] = autoInvert ? 255 - gray[i] : gray[i];
  }
  // Auto threshold biased slightly toward darker walls so pastel room fills aren't treated as walls
  const otsuAll = computeOtsuThreshold(norm, false);
  const otsuDark = computeOtsuThreshold(norm, true);
  let nonWhiteCount = 0;
  for (let i = 0; i < norm.length; i++) if (norm[i] <= 245) nonWhiteCount++;
  const rawThresh = nonWhiteCount > norm.length * 0.18 && otsuDark < otsuAll
    ? Math.round((otsuAll + otsuDark) * 0.5)
    : otsuAll;
  const suggestedThreshold = Math.max(55, Math.min(205, rawThresh));

  return { w, h, gray, autoInvert, suggestedThreshold };
}

function dilate(mask, w, h, r) {
  if (r <= 0) return mask.slice();
  let cur = mask.slice();
  const next = new Uint8Array(w * h);
  for (let step = 0; step < r; step++) {
    next.fill(0);
    for (let y = 0; y < h; y++) {
      const y0 = Math.max(0, y - 1);
      const y1 = Math.min(h - 1, y + 1);
      for (let x = 0; x < w; x++) {
        if (cur[y * w + x]) {
          next[y * w + x] = 1;
          continue;
        }
        const x0 = Math.max(0, x - 1);
        const x1 = Math.min(w - 1, x + 1);
        let hit = 0;
        for (let yy = y0; yy <= y1 && !hit; yy++) {
          for (let xx = x0; xx <= x1; xx++) {
            if (cur[yy * w + xx]) {
              hit = 1;
              break;
            }
          }
        }
        next[y * w + x] = hit;
      }
    }
    cur.set(next);
  }
  return cur;
}

function erode(mask, w, h, r) {
  if (r <= 0) return mask.slice();
  let cur = mask.slice();
  const next = new Uint8Array(w * h);
  for (let step = 0; step < r; step++) {
    next.fill(0);
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        if (!cur[y * w + x]) continue;
        let ok = 1;
        for (let dy = -1; dy <= 1 && ok; dy++) {
          for (let dx = -1; dx <= 1; dx++) {
            if (!cur[(y + dy) * w + (x + dx)]) {
              ok = 0;
              break;
            }
          }
        }
        next[y * w + x] = ok;
      }
    }
    cur.set(next);
  }
  return cur;
}

function removeSmallComponents(mask, w, h, minSpanPx, minAreaPx) {
  if (minSpanPx <= 1 && minAreaPx <= 1) return mask.slice();
  const out = mask.slice();
  const visited = new Uint8Array(w * h);
  const queue = new Int32Array(w * h);

  for (let i = 0; i < w * h; i++) {
    if (!out[i] || visited[i]) continue;
    let head = 0;
    let tail = 0;
    queue[tail++] = i;
    visited[i] = 1;
    let minX = w, maxX = 0, minY = h, maxY = 0;

    while (head < tail) {
      const idx = queue[head++];
      const x = idx % w;
      const y = (idx - x) / w;
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;

      for (let dy = -1; dy <= 1; dy++) {
        const ny = y + dy;
        if (ny < 0 || ny >= h) continue;
        for (let dx = -1; dx <= 1; dx++) {
          const nx = x + dx;
          if (nx < 0 || nx >= w || (dx === 0 && dy === 0)) continue;
          const ni = ny * w + nx;
          if (out[ni] && !visited[ni]) {
            visited[ni] = 1;
            queue[tail++] = ni;
          }
        }
      }
    }

    const span = Math.max(maxX - minX + 1, maxY - minY + 1);
    if (span < minSpanPx && tail < minAreaPx) {
      for (let k = 0; k < tail; k++) out[queue[k]] = 0;
    }
  }
  return out;
}

function distanceTransform(mask, w, h) {
  const dist = new Float32Array(w * h);
  const INF = 1e6;
  for (let i = 0; i < w * h; i++) dist[i] = mask[i] ? INF : 0;

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const idx = y * w + x;
      if (!dist[idx]) continue;
      let d = dist[idx];
      if (x > 0) d = Math.min(d, dist[idx - 1] + 1);
      if (y > 0) d = Math.min(d, dist[idx - w] + 1);
      if (x > 0 && y > 0) d = Math.min(d, dist[idx - w - 1] + 1.414);
      if (x < w - 1 && y > 0) d = Math.min(d, dist[idx - w + 1] + 1.414);
      dist[idx] = d;
    }
  }
  for (let y = h - 1; y >= 0; y--) {
    for (let x = w - 1; x >= 0; x--) {
      const idx = y * w + x;
      if (!dist[idx]) continue;
      let d = dist[idx];
      if (x < w - 1) d = Math.min(d, dist[idx + 1] + 1);
      if (y < h - 1) d = Math.min(d, dist[idx + w] + 1);
      if (x < w - 1 && y < h - 1) d = Math.min(d, dist[idx + w + 1] + 1.414);
      if (x > 0 && y < h - 1) d = Math.min(d, dist[idx + w - 1] + 1.414);
      dist[idx] = d;
    }
  }
  return dist;
}

/** Zhang-Suen morphological thinning to 1px skeleton */
function zhangSuenThin(mask, w, h) {
  const img = mask.slice();
  const toClear = [];
  let changed = true;
  let iter = 0;

  while (changed && iter < 40) {
    changed = false;
    iter++;
    for (let pass = 0; pass < 2; pass++) {
      toClear.length = 0;
      for (let y = 1; y < h - 1; y++) {
        const row = y * w;
        for (let x = 1; x < w - 1; x++) {
          const i = row + x;
          if (!img[i]) continue;
          const p2 = img[i - w];
          const p3 = img[i - w + 1];
          const p4 = img[i + 1];
          const p5 = img[i + w + 1];
          const p6 = img[i + w];
          const p7 = img[i + w - 1];
          const p8 = img[i - 1];
          const p9 = img[i - w - 1];
          const B = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9;
          if (B < 2 || B > 6) continue;
          const A =
            (!p2 && p3 ? 1 : 0) +
            (!p3 && p4 ? 1 : 0) +
            (!p4 && p5 ? 1 : 0) +
            (!p5 && p6 ? 1 : 0) +
            (!p6 && p7 ? 1 : 0) +
            (!p7 && p8 ? 1 : 0) +
            (!p8 && p9 ? 1 : 0) +
            (!p9 && p2 ? 1 : 0);
          if (A !== 1) continue;
          if (pass === 0) {
            if (p2 * p4 * p6 !== 0) continue;
            if (p4 * p6 * p8 !== 0) continue;
          } else {
            if (p2 * p4 * p8 !== 0) continue;
            if (p2 * p6 * p8 !== 0) continue;
          }
          toClear.push(i);
        }
      }
      if (toClear.length > 0) {
        changed = true;
        for (let k = 0; k < toClear.length; k++) img[toClear[k]] = 0;
      }
    }
  }
  return img;
}

function rdp(pts, eps) {
  if (pts.length <= 2) return pts;
  const a = pts[0];
  const b = pts[pts.length - 1];
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len2 = dx * dx + dy * dy;
  let maxD = -1;
  let idx = 0;
  for (let i = 1; i < pts.length - 1; i++) {
    const p = pts[i];
    let d;
    if (len2 < 1e-9) {
      d = Math.hypot(p[0] - a[0], p[1] - a[1]);
    } else {
      const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2));
      d = Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
    }
    if (d > maxD) {
      maxD = d;
      idx = i;
    }
  }
  if (maxD > eps) {
    const left = rdp(pts.slice(0, idx + 1), eps);
    const right = rdp(pts.slice(idx), eps);
    return left.slice(0, -1).concat(right);
  }
  return [a, b];
}

function traceSkeletonPolylines(skel, w, h) {
  const dirs = [
    [1, 0], [0, 1], [-1, 0], [0, -1],
    [1, 1], [-1, 1], [-1, -1], [1, -1]
  ];
  const deg = new Uint8Array(w * h);
  const nodes = [];
  for (let y = 1; y < h - 1; y++) {
    for (let x = 1; x < w - 1; x++) {
      const i = y * w + x;
      if (!skel[i]) continue;
      let c = 0;
      for (const [dx, dy] of dirs) if (skel[(y + dy) * w + (x + dx)]) c++;
      deg[i] = c;
      if (c !== 2) nodes.push(i);
    }
  }

  const visitedEdges = new Set();
  const edgeKey = (a, b) => (a < b ? `${a}_${b}` : `${b}_${a}`);
  const polylines = [];

  function walkFrom(startIdx, nextIdx) {
    const key = edgeKey(startIdx, nextIdx);
    if (visitedEdges.has(key)) return;
    visitedEdges.add(key);

    const pts = [[startIdx % w, (startIdx / w) | 0]];
    let prev = startIdx;
    let cur = nextIdx;
    while (true) {
      const cx = cur % w;
      const cy = (cur / w) | 0;
      pts.push([cx, cy]);
      if (deg[cur] !== 2) break;
      let nxt = -1;
      for (const [dx, dy] of dirs) {
        const nx = cx + dx, ny = cy + dy;
        if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
        const ni = ny * w + nx;
        if (skel[ni] && ni !== prev && !visitedEdges.has(edgeKey(cur, ni))) {
          nxt = ni;
          break;
        }
      }
      if (nxt === -1) break;
      visitedEdges.add(edgeKey(cur, nxt));
      prev = cur;
      cur = nxt;
      if (cur === startIdx) {
        pts.push([startIdx % w, (startIdx / w) | 0]);
        break;
      }
    }
    if (pts.length >= 2) polylines.push(pts);
  }

  // Trace from endpoints and junctions first
  for (const s of nodes) {
    const sx = s % w, sy = (s / w) | 0;
    for (const [dx, dy] of dirs) {
      const nx = sx + dx, ny = sy + dy;
      if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
      const ni = ny * w + nx;
      if (skel[ni]) walkFrom(s, ni);
    }
  }

  // Trace any closed loops
  for (let i = 0; i < w * h; i++) {
    if (!skel[i] || deg[i] !== 2) continue;
    const sx = i % w, sy = (i / w) | 0;
    for (const [dx, dy] of dirs) {
      const nx = sx + dx, ny = sy + dy;
      if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
      const ni = ny * w + nx;
      if (skel[ni] && !visitedEdges.has(edgeKey(i, ni))) walkFrom(i, ni);
    }
  }

  return polylines;
}

function mergeAxisSegments(segments, tolPx = 3.0) {
  const horiz = [];
  const vert = [];
  const diag = [];

  for (const s of segments) {
    const dx = s.x2 - s.x1;
    const dy = s.y2 - s.y1;
    const len = Math.hypot(dx, dy);
    if (len < 3.5) continue;
    const ang = Math.abs(Math.atan2(dy, dx));
    if (ang < 0.06 || Math.abs(ang - Math.PI) < 0.06) {
      const y = (s.y1 + s.y2) * 0.5;
      horiz.push({ x1: Math.min(s.x1, s.x2), x2: Math.max(s.x1, s.x2), y, t: s.t });
    } else if (Math.abs(ang - Math.PI * 0.5) < 0.06) {
      const x = (s.x1 + s.x2) * 0.5;
      vert.push({ y1: Math.min(s.y1, s.y2), y2: Math.max(s.y1, s.y2), x, t: s.t });
    } else {
      diag.push(s);
    }
  }

  horiz.sort((a, b) => a.y - b.y || a.x1 - b.x1);
  const mergedH = [];
  for (const hSeg of horiz) {
    let merged = false;
    for (const m of mergedH) {
      if (Math.abs(m.y - hSeg.y) <= tolPx && hSeg.x1 <= m.x2 + tolPx && hSeg.x2 >= m.x1 - tolPx) {
        const l1 = m.x2 - m.x1;
        const l2 = hSeg.x2 - hSeg.x1;
        m.y = (m.y * l1 + hSeg.y * l2) / Math.max(1, l1 + l2);
        m.x1 = Math.min(m.x1, hSeg.x1);
        m.x2 = Math.max(m.x2, hSeg.x2);
        m.t = Math.max(m.t, hSeg.t);
        merged = true;
        break;
      }
    }
    if (!merged) mergedH.push({ ...hSeg });
  }

  vert.sort((a, b) => a.x - b.x || a.y1 - b.y1);
  const mergedV = [];
  for (const vSeg of vert) {
    let merged = false;
    for (const m of mergedV) {
      if (Math.abs(m.x - vSeg.x) <= tolPx && vSeg.y1 <= m.y2 + tolPx && vSeg.y2 >= m.y1 - tolPx) {
        const l1 = m.y2 - m.y1;
        const l2 = vSeg.y2 - vSeg.y1;
        m.x = (m.x * l1 + vSeg.x * l2) / Math.max(1, l1 + l2);
        m.y1 = Math.min(m.y1, vSeg.y1);
        m.y2 = Math.max(m.y2, vSeg.y2);
        m.t = Math.max(m.t, vSeg.t);
        merged = true;
        break;
      }
    }
    if (!merged) mergedV.push({ ...vSeg });
  }

  const out = [];
  for (const m of mergedH) {
    if (m.x2 - m.x1 >= 6) out.push({ x1: m.x1, y1: m.y, x2: m.x2, y2: m.y, t: m.t });
  }
  for (const m of mergedV) {
    if (m.y2 - m.y1 >= 6) out.push({ x1: m.x, y1: m.y1, x2: m.x, y2: m.y2, t: m.t });
  }
  for (const d of diag) {
    if (Math.hypot(d.x2 - d.x1, d.y2 - d.y1) >= 7) out.push(d);
  }
  return out;
}

/**
 * Extracts vector walls in pixel coordinates from preprocessed grayscale buffer.
 */
export function extractWallsFromPreprocessed(prep, opts) {
  const { w, h, gray } = prep;
  const {
    threshold = prep.suggestedThreshold,
    invert = prep.autoInvert,
    closeRadius = 1,
    minThickness = 0,
    detailFilter = 35
  } = opts;

  let mask = new Uint8Array(w * h);
  for (let i = 0; i < w * h; i++) {
    const val = invert ? 255 - gray[i] : gray[i];
    mask[i] = val < threshold ? 1 : 0;
  }

  if (minThickness > 0) {
    mask = erode(mask, w, h, minThickness);
    mask = dilate(mask, w, h, minThickness);
  }

  if (closeRadius > 0) {
    mask = dilate(mask, w, h, closeRadius);
    mask = erode(mask, w, h, closeRadius);
  }

  const minSpan = Math.round(4 + (detailFilter / 100) * 18);
  const minArea = Math.round(6 + (detailFilter / 100) * 80);
  mask = removeSmallComponents(mask, w, h, minSpan, minArea);

  const dist = distanceTransform(mask, w, h);
  const skel = zhangSuenThin(mask, w, h);
  const polylines = traceSkeletonPolylines(skel, w, h);

  const rawSegs = [];
  for (const pl of polylines) {
    const simp = rdp(pl, 2.0);
    for (let i = 0; i < simp.length - 1; i++) {
      const a = simp[i];
      const b = simp[i + 1];
      // Sample thickness along segment
      const steps = Math.max(2, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 3));
      const ts = [];
      for (let s = 0; s <= steps; s++) {
        const u = s / steps;
        const sx = Math.max(0, Math.min(w - 1, Math.round(a[0] + (b[0] - a[0]) * u)));
        const sy = Math.max(0, Math.min(h - 1, Math.round(a[1] + (b[1] - a[1]) * u)));
        const d = dist[sy * w + sx];
        if (d > 0) ts.push(Math.max(1.5, d * 2 - 1));
      }
      ts.sort((u, v) => u - v);
      const medT = ts.length ? ts[(ts.length / 2) | 0] : 3;
      rawSegs.push({ x1: a[0], y1: a[1], x2: b[0], y2: b[1], t: medT });
    }
  }

  const wallsPx = mergeAxisSegments(rawSegs, 3.0);
  return { wallsPx, mask };
}

/**
 * Given pixel walls (possibly edited by user), builds metric walls, rooms, floor mask, and spawn pose.
 */
export function buildPlanModel(wallsPx, imgW, imgH, planWidthM = 15.0, wallHeightM = 2.8) {
  const scale = planWidthM / imgW; // metres per working pixel
  const planHeightM = imgH * scale;

  const walls = wallsPx.map((s, idx) => {
    const x1 = s.x1 * scale;
    const y1 = (imgH - s.y1) * scale;
    const x2 = s.x2 * scale;
    const y2 = (imgH - s.y2) * scale;
    const thickness = Math.max(0.12, Math.min(0.45, (s.t || 3) * scale));
    return {
      id: `W${idx + 1}`,
      start: [Number(x1.toFixed(3)), Number(y1.toFixed(3))],
      end: [Number(x2.toFixed(3)), Number(y2.toFixed(3))],
      thickness: Number(thickness.toFixed(3)),
      height: wallHeightM,
      kind: 'wall'
    };
  });

  // Build coarse grid (~180px wide) to segment interior rooms and floor footprint
  const gw = Math.min(180, imgW);
  const gh = Math.max(24, Math.round((imgH / imgW) * gw));
  const gScale = imgW / gw;
  const cellM = planWidthM / gw;

  const grid = new Uint8Array(gw * gh); // 1 = wall
  const drawThickSeg = (g, s, extraRadiusCells = 0) => {
    const ax = s.x1 / gScale, ay = s.y1 / gScale;
    const bx = s.x2 / gScale, by = s.y2 / gScale;
    const rad = Math.max(0.7, ((s.t || 3) * 0.5) / gScale) + extraRadiusCells;
    const steps = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) * 2));
    const rCeil = Math.ceil(rad);
    for (let k = 0; k <= steps; k++) {
      const u = k / steps;
      const cx = ax + (bx - ax) * u;
      const cy = ay + (by - ay) * u;
      for (let dy = -rCeil; dy <= rCeil; dy++) {
        for (let dx = -rCeil; dx <= rCeil; dx++) {
          if (dx * dx + dy * dy > rad * rad) continue;
          const gx = Math.round(cx + dx);
          const gy = Math.round(cy + dy);
          if (gx >= 0 && gx < gw && gy >= 0 && gy < gh) g[gy * gw + gx] = 1;
        }
      }
    }
  };

  for (const s of wallsPx) drawThickSeg(grid, s, 0);

  // For room flood-fill, bridge doorway gaps up to ~1.1m
  const doorBridgeCells = Math.max(1, Math.round(0.55 / cellM));
  const roomMask = dilate(grid, gw, gh, doorBridgeCells);

  // Flood-fill exterior from grid borders
  const exterior = new Uint8Array(gw * gh);
  const q = new Int32Array(gw * gh);
  let head = 0, tail = 0;
  const seed = (x, y) => {
    const idx = y * gw + x;
    if (!roomMask[idx] && !exterior[idx]) {
      exterior[idx] = 1;
      q[tail++] = idx;
    }
  };
  for (let x = 0; x < gw; x++) { seed(x, 0); seed(x, gh - 1); }
  for (let y = 0; y < gh; y++) { seed(0, y); seed(gw - 1, y); }

  while (head < tail) {
    const idx = q[head++];
    const x = idx % gw, y = (idx - x) / gw;
    const nbs = [
      x > 0 ? idx - 1 : -1,
      x < gw - 1 ? idx + 1 : -1,
      y > 0 ? idx - gw : -1,
      y < gh - 1 ? idx + gw : -1
    ];
    for (const ni of nbs) {
      if (ni >= 0 && !roomMask[ni] && !exterior[ni]) {
        exterior[ni] = 1;
        q[tail++] = ni;
      }
    }
  }

  // Connected components of interior cells -> rooms
  const visited = new Uint8Array(gw * gh);
  const rooms = [];
  for (let i = 0; i < gw * gh; i++) {
    if (exterior[i] || roomMask[i] || visited[i]) continue;
    let h2 = 0, t2 = 0;
    q[t2++] = i;
    visited[i] = 1;
    let sumX = 0, sumY = 0;
    let minGx = gw, maxGx = 0, minGy = gh, maxGy = 0;
    while (h2 < t2) {
      const idx = q[h2++];
      const x = idx % gw, y = (idx - x) / gw;
      sumX += x; sumY += y;
      if (x < minGx) minGx = x;
      if (x > maxGx) maxGx = x;
      if (y < minGy) minGy = y;
      if (y > maxGy) maxGy = y;
      const nbs = [
        x > 0 ? idx - 1 : -1,
        x < gw - 1 ? idx + 1 : -1,
        y > 0 ? idx - gw : -1,
        y < gh - 1 ? idx + gw : -1
      ];
      for (const ni of nbs) {
        if (ni >= 0 && !exterior[ni] && !roomMask[ni] && !visited[ni]) {
          visited[ni] = 1;
          q[t2++] = ni;
        }
      }
    }
    const areaM2 = t2 * cellM * cellM;
    if (areaM2 < 1.5) continue;
    const cx = ((sumX / t2) + 0.5) * cellM;
    const cy = (gh - ((sumY / t2) + 0.5)) * cellM;
    const x0 = minGx * cellM;
    const x1 = (maxGx + 1) * cellM;
    const y0 = (gh - (maxGy + 1)) * cellM;
    const y1 = (gh - minGy) * cellM;
    rooms.push({
      areaM2: Number(areaM2.toFixed(1)),
      center: [cx, cy],
      rect: [x0, y0, x1, y1]
    });
  }

  rooms.sort((a, b) => b.areaM2 - a.areaM2);
  rooms.forEach((r, idx) => {
    r.name = idx === 0 ? 'Main Room' : `Room ${idx + 1}`;
  });

  // Floor footprint cells: everything not exterior (includes wall bases + doorways), or bounding box fallback
  const floorCells = new Uint8Array(gw * gh);
  let floorCount = 0;
  for (let i = 0; i < gw * gh; i++) {
    if (!exterior[i]) {
      floorCells[i] = 1;
      floorCount++;
    }
  }

  // Fallback if uploaded image has no closed loops at all
  let minWx = Infinity, maxWx = -Infinity, minWy = Infinity, maxWy = -Infinity;
  for (const w of walls) {
    minWx = Math.min(minWx, w.start[0], w.end[0]);
    maxWx = Math.max(maxWx, w.start[0], w.end[0]);
    minWy = Math.min(minWy, w.start[1], w.end[1]);
    maxWy = Math.max(maxWy, w.start[1], w.end[1]);
  }
  if (!isFinite(minWx)) {
    minWx = 0; maxWx = planWidthM; minWy = 0; maxWy = planHeightM;
  }

  if (floorCount < 16 && walls.length > 0) {
    const gx0 = Math.max(0, Math.floor(minWx / cellM));
    const gx1 = Math.min(gw - 1, Math.ceil(maxWx / cellM));
    const gy0 = Math.max(0, Math.floor((gh * cellM - maxWy) / cellM));
    const gy1 = Math.min(gh - 1, Math.ceil((gh * cellM - minWy) / cellM));
    for (let gy = gy0; gy <= gy1; gy++) {
      for (let gx = gx0; gx <= gx1; gx++) {
        floorCells[gy * gw + gx] = 1;
      }
    }
  }

  // Safe starting position inside largest room (or center of bounds avoiding walls)
  let startX = (minWx + maxWx) * 0.5;
  let startY = (minWy + maxWy) * 0.5;
  if (rooms.length > 0) {
    startX = rooms[0].center[0];
    startY = rooms[0].center[1];
  }
  // Nudge out of wall if needed
  const isBlocked = (x, y) => {
    const r = 0.35;
    for (const w of walls) {
      const dx = w.end[0] - w.start[0], dy = w.end[1] - w.start[1];
      const l2 = dx * dx + dy * dy;
      const t = l2 < 1e-9 ? 0 : Math.max(0, Math.min(1, ((x - w.start[0]) * dx + (y - w.start[1]) * dy) / l2));
      const px = w.start[0] + t * dx, py = w.start[1] + t * dy;
      if (Math.hypot(x - px, y - py) < w.thickness * 0.5 + r) return true;
    }
    return false;
  };
  if (isBlocked(startX, startY)) {
    outer: for (let rad = 0.4; rad < 5; rad += 0.4) {
      for (let a = 0; a < Math.PI * 2; a += Math.PI / 6) {
        const cx = startX + Math.cos(a) * rad;
        const cy = startY + Math.sin(a) * rad;
        if (!isBlocked(cx, cy)) {
          startX = cx; startY = cy;
          break outer;
        }
      }
    }
  }

  return {
    planWidthM,
    planHeightM,
    wallHeightM,
    scale,
    walls,
    rooms,
    floorGrid: { gw, gh, cellM, cells: floorCells },
    bounds: [minWx, minWy, maxWx, maxWy],
    start: { x: startX, y: startY, yaw: Math.PI * 0.15 }
  };
}
