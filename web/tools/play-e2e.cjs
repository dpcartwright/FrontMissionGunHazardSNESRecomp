// Headless check of the play page's host features against a throwaway server:
//   python3 web/server/serve.py --rom vanilla/gh-agtp.sfc --dist web/dist \
//       --data /tmp/gh-e2e --bind 127.0.0.1 --http 8490 --https 0 &
//   PLAYWRIGHT=/path/to/node_modules/playwright node web/tools/play-e2e.cjs shot.png
// New game, save state (F2), turbo (C), load state (F4), fast-forward (Tab),
// pause (P), save, remap. Then replay the two recorded sessions natively:
//   gh-verify ROM DATA/<first sid> DATA/<second sid>   (0 mismatched)
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const page = await browser.newPage();
  page.on('console', m => console.log('console:', m.text()));
  page.on('dialog', d => d.accept());
  page.on('pageerror', e => console.log('pageerror:', e.message));
  await page.goto(process.env.GH_URL || 'http://127.0.0.1:8490/');
  await page.waitForSelector('#new:not([hidden])', { timeout: 60000 });
  await page.click('#new');
  const st = async () => (await page.textContent('#status'));
  const frame = async () => page.evaluate(() => m._sim_frame_count());
  await sleep(3000);
  console.log('after 3s', await st());
  for (let i = 0; i < 6; i++) { await page.keyboard.down('Enter'); await sleep(80); await page.keyboard.up('Enter'); await sleep(700); }
  console.log('frame before save', await frame());
  await page.keyboard.press('F2'); await sleep(1500);
  console.log('save:', await st());
  const savedAt = await page.evaluate(() => fetch('/api/states').then(r => r.json()));
  console.log('states', JSON.stringify(savedAt));
  await page.keyboard.down('KeyC'); await sleep(1500); await page.keyboard.up('KeyC');
  const pads = await page.evaluate(() => cur.pads.slice(-80).join(','));
  console.log('turbo pads tail', pads);
  console.log('frame before load', await frame());
  await page.keyboard.press('F4'); await sleep(2000);
  console.log('load:', await st(), 'frame now', await frame(), 'sid', await page.evaluate(() => cur.sid));
  const f0 = await frame(); const t0 = Date.now();
  await page.keyboard.down('Tab'); await sleep(3000); await page.keyboard.up('Tab');
  const f1 = await frame(); console.log('ff fps', ((f1 - f0) / ((Date.now() - t0) / 1000)).toFixed(1));
  const g0 = await frame(); const u0 = Date.now(); await sleep(3000);
  console.log('normal fps', (((await frame()) - g0) / ((Date.now() - u0) / 1000)).toFixed(1));
  await page.keyboard.press('KeyP'); await sleep(1000); const p0 = await frame(); await sleep(1000);
  console.log('paused advance', (await frame()) - p0, 'button', await page.textContent('#pause'));
  await page.keyboard.press('KeyP');
  await sleep(500);
  await page.click('#save'); await sleep(2500);
  console.log('final', await st(), 'frame', await frame());
  await page.click('#controls'); await sleep(200);
  console.log('panel rows', await page.locator('#maps tr').count());
  await page.click('#maps button[data-kind="key"][data-bit="2"]'); await page.keyboard.press('KeyV'); await sleep(100);
  console.log('Y rebinding ->', await page.evaluate(() => localStorage.getItem('gh-keys')));
  await page.click('#reset');
  await page.click('#close'); console.log('panel hidden', await page.evaluate(() => document.getElementById('panel').hidden));
  await page.screenshot({ path: process.argv[2] });
  await browser.close();
})();
