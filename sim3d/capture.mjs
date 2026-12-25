// Render sim.html frame by frame (stepped clock) and pipe JPEG frames into ffmpeg.
import { chromium } from 'playwright-core';
import { spawn } from 'child_process';

const [,, url, out, secs = '7.5', fps = '30'] = process.argv;
const browser = await chromium.launch({
  executablePath: process.env.CHROME || '/usr/bin/google-chrome',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
const OW = +(process.env.SIM_W || 1080), OH = +(process.env.SIM_H || 1920);   // output size (16:9 for long-form)
const page = await browser.newPage({ viewport: { width: OW, height: OH } });
page.on('console', m => console.log('page:', m.text()));
page.on('pageerror', e => console.log('pageerror:', e.message));
await page.goto(url);
await page.waitForFunction(() => window.ready === true, null, { timeout: 60000 });

const n = Math.round(parseFloat(secs) * parseFloat(fps));
const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', fps, '-i', '-',
  '-vf', `scale=${OW}:${OH}:flags=lanczos`, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', out], { stdio: ['pipe', 'inherit', 'inherit'] });
const t0 = Date.now();
for (let f = 0; f < n; f++) {
  const b64 = await page.evaluate((t) => { window.renderFrame(t); return document.querySelector('canvas').toDataURL('image/jpeg', 0.9).split(',')[1]; }, f / parseFloat(fps));
  ff.stdin.write(Buffer.from(b64, 'base64'));
  if (f % 30 === 0) console.log(`frame ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(1)}s`);
}
ff.stdin.end();
await new Promise(r => ff.on('close', r));
console.log(`done ${n} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
await browser.close();
