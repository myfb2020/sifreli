const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 400, height: 900 }, deviceScaleFactor: 1 });
  const hatalar = []; p.on('console', m => { if (m.type() === 'error') hatalar.push(m.text()) }); p.on('pageerror', e => hatalar.push(String(e)));
  await p.goto('http://127.0.0.1:8811/odada_gor.html');
  await p.waitForSelector('#yuk', { state: 'hidden', timeout: 60000 });
  const S = '/tmp/claude-0/s/390887117506/scratchpad/oda/ekran';
  require('fs').mkdirSync(S, { recursive: true });
  await p.screenshot({ path: S + '/1_acilis.png', fullPage: true });
  let r; const olc = async () => { await p.evaluate(() => window.scrollTo(0, 0)); r = await p.$eval('#tuval', c => { const b = c.getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height } }) };
  await olc();
  const k = (x, y) => [r.x + x / 1200 * r.w, r.y + y / 1553 * r.h];
  // halıyı sürükle (halının ortası ~ (600,1120) -> sağa/öne)
  let [x0, y0] = k(480, 1060); await p.mouse.move(x0, y0); await p.mouse.down(); let [x1, y1] = k(560, 1160); await p.mouse.move(x1, y1, { steps: 8 }); await p.mouse.up();
  await p.click('button[data-a="15"]');
  await p.screenshot({ path: S + '/2_hali_tasindi.png' });
  await olc();
  // sehpayı sürükle (sehpa üstü ~ (600,870))
  [x0, y0] = k(600, 860); await p.mouse.move(x0, y0); await p.mouse.down(); [x1, y1] = k(420, 1000); await p.mouse.move(x1, y1, { steps: 8 }); await p.mouse.up();
  await p.click('.renk[data-r="#2A2623"]').catch(e => hatalar.push('renk yok ' + e));
  await olc();
  // kanepeye dokun, lacivert
  [x0, y0] = k(300, 760); await p.mouse.click(x0, y0);
  await p.click('.renk[data-r="#2B3954"]').catch(e => hatalar.push('kanepe renk ' + e));
  await olc();
  // duvar
  [x0, y0] = k(900, 300); await p.mouse.click(x0, y0);
  await p.click('.renk[data-r="#A2AC95"]').catch(e => hatalar.push('duvar renk ' + e));
  await p.waitForTimeout(1000); await olc();
  await p.screenshot({ path: S + '/3_boyandi.png' });
  await p.click('#aksam'); await p.waitForTimeout(300);
  await p.screenshot({ path: S + '/4_aksam.png' });
  const p2 = await b.newPage({ viewport: { width: 1280, height: 860 } });
  await p2.goto('http://127.0.0.1:8811/odada_gor.html'); await p2.waitForSelector('#yuk', { state: 'hidden', timeout: 60000 });
  await p2.screenshot({ path: S + '/5_masaustu.png' });
  console.log('hatalar', JSON.stringify(hatalar));
  await b.close();
})();
