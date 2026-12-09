// node render.cjs specs.json outdir  -> renders each {id, spec, w, h} to outdir/<id>.png with Chromium
const fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const { scene } = require('./svgkit.js');
(async () => {
  const items = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const out = process.argv[3];
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({ args: ['--no-sandbox'] });
  const page = await browser.newPage({ viewport: { width: 400, height: 400 } });
  for (const it of items) {
    const f = path.join(out, it.id + '.png');
    if (fs.existsSync(f)) continue;
    await page.setViewportSize({ width: it.w, height: it.h });
    await page.setContent(`<html><body style="margin:0;background:#000">${scene(it.spec, it.w, it.h)}</body></html>`);
    await page.screenshot({ path: f, clip: { x: 0, y: 0, width: it.w, height: it.h } });
    process.stdout.write('.');
  }
  await browser.close();
  console.log(' rendered', items.length);
})().catch(e => { console.error(e); process.exit(1); });
