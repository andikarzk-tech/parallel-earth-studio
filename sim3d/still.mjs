// Render single frames of a spec at given times -> PNGs (fast visual checks).
import { chromium } from 'playwright-core';
const [,, spec, times, prefix] = process.argv;
const browser = await chromium.launch({executablePath: process.env.CHROME, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
const page = await browser.newPage({viewport: {width: +(process.env.SIM_W || 1080), height: +(process.env.SIM_H || 1920)}});
page.on('pageerror', e => console.log('pageerror:', e.message));
await page.goto('http://localhost:8765/render.html?msaa=0&spec=' + Buffer.from(spec).toString('base64'));
await page.waitForFunction(() => window.ready === true, null, {timeout: 60000});
const ts = times.split(',').map(Number); let prev = 0;
for (const t of ts) { for (let x = prev; x < t; x += 0.5) await page.evaluate(tt => window.renderFrame(tt), x);   // step state forward
  const b64 = await page.evaluate(tt => { window.renderFrame(tt); return document.querySelector('canvas').toDataURL('image/jpeg', 0.85).split(',')[1]; }, t);
  (await import('fs')).writeFileSync(`${prefix}_${t}.jpg`, Buffer.from(b64, 'base64')); prev = t; }
await browser.close();
