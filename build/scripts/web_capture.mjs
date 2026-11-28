import { chromium } from 'playwright';
const mode = process.argv[2] || 'check';
const browser = await chromium.launch({ headless: true, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'] });
const ctx = await browser.newContext({ viewport: { width: 540, height: 960 }, deviceScaleFactor: mode === 'capture' ? 2 : 1, isMobile: true, hasTouch: true });
const page = await ctx.newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.type() + ': ' + m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
page.on('requestfailed', (r) => errors.push('requestfailed: ' + r.url()));
const t0 = Date.now();
await page.goto('http://127.0.0.1:8765/index.html' + (mode === 'capture' ? '?demo=1&step=1' : ''), { waitUntil: 'load' });
await page.waitForFunction('window.__ready === true', null, { timeout: 120000 });
console.log('ready in', Date.now() - t0, 'ms');
const gl = await page.evaluate(() => { const c = document.createElement('canvas').getContext('webgl2'); const e = c.getExtension('WEBGL_debug_renderer_info'); return e ? c.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'n/a'; });
console.log('renderer:', gl);
const out = process.argv[3] || '.';
if (mode === 'check') {
  await page.waitForTimeout(800);
  await page.screenshot({ path: out + '/web_start.png' });
  // walk with the joystick for 2.5 s, then tap-to-walk, then drag-look
  const st = await page.$('#stick'); const b = await st.boundingBox();
  const s0 = await page.evaluate(() => ({ ...window.__state }));
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x + b.width / 2, b.y + 8, { steps: 4 });
  await page.waitForTimeout(3500); await page.mouse.up();
  const s1 = await page.evaluate(() => ({ ...window.__state }));
  await page.screenshot({ path: out + '/web_walk1.png' });
  await page.mouse.move(300, 300); await page.mouse.down(); await page.mouse.move(180, 310, { steps: 8 }); await page.mouse.up();
  const s2 = await page.evaluate(() => ({ ...window.__state }));
  await page.touchscreen.tap(270, 640); await page.waitForTimeout(2500);
  const s3 = await page.evaluate(() => ({ ...window.__state }));
  await page.screenshot({ path: out + '/web_walk2.png' });
  // collision: push into a wall for 6 s (west along the entry) and make sure we stay inside the hall
  await page.evaluate(() => { window.__state.x = 7.6; window.__state.y = 12; window.__state.yaw = Math.PI / 2; window.__state.target = null; });
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await page.mouse.move(b.x + b.width / 2, b.y + 8, { steps: 4 }); await page.waitForTimeout(3000); await page.mouse.up();
  const s4 = await page.evaluate(() => ({ ...window.__state }));
  console.log(JSON.stringify({ start: [s0.x, s0.y], afterStick: [s1.x, s1.y], yawAfterDrag: [s1.yaw, s2.yaw], afterTap: [s3.x, s3.y], wallTest: [s4.x, s4.y] }));
} else {
  await page.waitForTimeout(900);
  const n = parseInt(process.argv[4] || '360'); let worst = 0, worstF = 0, last = null; const zones = [];
  for (let i = 0; i < n; i++) {
    last = await page.evaluate(() => window.__advance(1 / 30));
    if (last.pend > worst) { worst = last.pend; worstF = i; }
    if (zones[zones.length - 1] !== last.zone) zones.push(last.zone);
    await page.screenshot({ path: `${out}/cap_${String(i).padStart(4, '0')}.png` });
  }
  console.log('zones:', zones.join(' > '), '| explored', last.seen, '| largest pendant share of frame width:', worst.toFixed(3), 'at frame', worstF);
}
console.log('console problems:', errors.length ? errors.join(' | ') : 'none');
await browser.close();
