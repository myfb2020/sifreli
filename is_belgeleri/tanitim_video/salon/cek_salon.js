const { chromium } = require('playwright');
const fs = require('fs');
const O = '/tmp/claude-0/s/390887117506/scratchpad/salon_video/kare/';
fs.rmSync(O, { recursive: true, force: true }); fs.mkdirSync(O, { recursive: true });
let n = 0, son = null;
(async () => {
  const b = await chromium.launch({ headless: false, args: ['--use-gl=angle', '--use-angle=gl', '--ignore-gpu-blocklist', '--hide-scrollbars'] });
  const c = await b.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 });
  const p = await c.newPage(); const hatalar = []; p.on('pageerror', e => hatalar.push(e.message));
  const kare = async () => { const f = O + String(n++).padStart(5, '0') + '.jpg'; await p.screenshot({ path: f, type: 'jpeg', quality: 92 }); son = f; };
  const tut = (sn) => { for (let i = 0; i < Math.round(sn * 25); i++) fs.copyFileSync(son, O + String(n++).padStart(5, '0') + '.jpg'); };
  const parmak = (x, y, bas) => p.evaluate(([x, y, bas]) => {
    let d = document.getElementById('parmak');
    if (!d) { d = document.createElement('div'); d.id = 'parmak'; d.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #fff;box-shadow:0 0 0 2px rgba(0,0,0,.35),0 2px 10px rgba(0,0,0,.4);background:rgba(184,146,74,.45);transition:transform .1s'; document.body.appendChild(d); }
    d.style.display = x < 0 ? 'none' : 'block'; d.style.left = x + 'px'; d.style.top = y + 'px'; d.style.transform = bas ? 'scale(.8)' : 'scale(1)';
  }, [x, y, bas]);
  const dokun = async (x, y, bekle = 0.5) => { await parmak(x, y, false); await kare(); tut(0.25); await parmak(x, y, true); await p.mouse.click(x, y); await p.waitForTimeout(250); await kare(); tut(0.15); await parmak(x, y, false); if (bekle) { await p.waitForTimeout(bekle * 1000); } };
  const sec = async (s) => { const el = await p.$(s); await el.scrollIntoViewIfNeeded(); await p.waitForTimeout(200); const bb = await el.boundingBox(); return [bb.x + bb.width / 2, bb.y + bb.height / 2]; };
  const surukle = async (x0, y0, yol, adim) => {
    await parmak(x0, y0, false); await kare(); tut(0.2);
    await p.mouse.move(x0, y0); await p.mouse.down(); await parmak(x0, y0, true);
    let x = x0, y = y0;
    for (const [dx, dy] of yol) {
      for (let i = 1; i <= adim; i++) {
        const t = (1 - Math.cos(Math.PI * i / adim)) / 2, tp = (1 - Math.cos(Math.PI * (i - 1) / adim)) / 2;
        x += dx * (t - tp); y += dy * (t - tp);
        await p.mouse.move(x, y); await parmak(x, y, true); await p.waitForTimeout(30); await kare();
      }
    }
    await p.mouse.up(); await parmak(x, y, false); await kare(); tut(0.2); await parmak(-1, -1); await kare();
  };
  await p.goto('http://127.0.0.1:8765/giris/');
  await p.fill('input[name=username]', 'bayitest'); await p.fill('input[name=password]', 'Deneme.1234');
  await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
  await p.goto('http://127.0.0.1:8765/tasarim/parcali/?hazir=BNA-019'); await p.waitForTimeout(3000);
  await p.click('#salon-ac');
  await p.waitForFunction(() => window.SALON_HAZIR && !document.querySelector('.sln-bekle'), null, { timeout: 180000 });
  await p.waitForTimeout(4000);
  await p.addStyleTag({ content: '::-webkit-scrollbar{display:none} *{scrollbar-width:none}' });
  await p.evaluate(() => { const k = document.querySelector('.sln-bilgi'); if (k) k.hidden = true; });
  await kare(); tut(1.6);
  // 1) halıyı seç ve taşı
  await dokun(290, 505, 0.8); await kare(); tut(0.5);
  await surukle(290, 505, [[150, 40], [-90, -25]], 30);
  await dokun(...(await sec('.sln-don [data-don-a="15"]')), 0.6); await kare(); tut(0.5);
  await dokun(...(await sec('.sln-don [data-don-a="-15"]')), 0.6); await kare(); tut(0.6);
  // 2) halının rengi: zemin + dış bordür (kartela)
  const etiket = await p.$$eval('.sln-yuvarlak', g => g.map(x => [...x.querySelectorAll('button')].map(b => b.title)));
  console.log(JSON.stringify(etiket));
  const zIdx = etiket[0].findIndex(t => /RN06|Koyu kahve/i.test(t));
  await dokun(...(await sec(`.sln-yuvarlak >> nth=0 >> button >> nth=${zIdx}`)), 0);
  await p.waitForTimeout(9000); await kare(); tut(1.8);
  const bIdx = etiket[1].findIndex(t => /RN07|Ekru/i.test(t));
  if (bIdx >= 0) { await dokun(...(await sec(`.sln-yuvarlak >> nth=1 >> button >> nth=${bIdx}`)), 0); await p.waitForTimeout(9000); await kare(); tut(1.8); }
  // 3) deri koltuğu seç, taşı, rengini değiştir
  await dokun(...(await sec('[data-sec="esya:koltuk"]')), 0.6); await kare(); tut(0.4);
  const [kx, ky] = await p.evaluate(() => window.SALON_EKRAN('koltuk', 0.35));
  await surukle(kx, ky, [[-120, -30]], 34);
  const kk = await p.$$eval('.sln-secim .sln-kartela', g => g.map(x => [...x.querySelectorAll('button')].map(b => b.textContent.trim())));
  console.log('koltuk', JSON.stringify(kk));
  await dokun(...(await sec('.sln-secim .sln-kartela >> nth=0 >> button:has-text("Krem")')), 1.2); await kare(); tut(1.6);
  // 4) kanepe rengi
  await dokun(...(await sec('[data-sec="esya:kanepe"]')), 0.6); await kare(); tut(0.3);
  const kn = await p.$$eval('.sln-secim .sln-kartela', g => g.map(x => [...x.querySelectorAll('button')].map(b => b.textContent.trim())));
  console.log('kanepe', JSON.stringify(kn));
  await dokun(...(await sec('.sln-secim .sln-kartela >> nth=0 >> button:has-text("Petrol")')), 1.2); await kare(); tut(1.6);
  // 5) sehpayı taşı
  await dokun(...(await sec('[data-sec="esya:sehpa"]')), 0.6); await kare(); tut(0.3);
  const [sx, sy] = await p.evaluate(() => window.SALON_EKRAN('sehpa', 0.42));
  await surukle(sx, sy, [[90, 25]], 28);
  // 6) duvar rengi
  await dokun(...(await sec('[data-sec="bolge:duvar"]')), 0.6); await kare(); tut(0.3);
  await dokun(...(await sec('.sln-secim .sln-kartela >> nth=0 >> button:has-text("Kum")')), 1.5); await kare(); tut(2.2);
  console.log('kare', n, 'sn', n / 25, hatalar);
  await b.close();
})();
