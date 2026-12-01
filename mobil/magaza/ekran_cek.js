// Mağaza ekran görüntüleri: demo bayi hesabıyla, mağazaların istediği boyutlarda.
// Kullanım: node ekran_cek.js http://127.0.0.1:8765 demo SIFRE   (çıktı: ekran/<cihaz>/NN_ad.png)
const { chromium } = require('playwright');
const [ADRES, KULLANICI, SIFRE] = process.argv.slice(2);
const CIHAZLAR = {
  iphone_69: { viewport: { width: 440, height: 956 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true },
  ipad_13: { viewport: { width: 1032, height: 1376 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
  android: { viewport: { width: 360, height: 800 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true },
};
const SAYFALAR = [
  ['01_showroom', '/bayi/showroom/'],
  ['02_studyo', '/tasarim/parcali/?hazir=IPS-476&showroom=1'],
  ['03_model', '/bayi/showroom/model/BNA-010/'],
  ['04_ana_sayfa', '/bayi/'],
  ['05_siparislerim', '/bayi/#siparislerim'],
  ['06_kartela', '/bayi/showroom/kartela/'],
];
(async () => {
  const fs = require('fs');
  const b = await chromium.launch();
  for (const [ad, ayar] of Object.entries(CIHAZLAR)) {
    fs.mkdirSync(`ekran/${ad}`, { recursive: true });
    const ctx = await b.newContext(ayar); const p = await ctx.newPage();
    await p.goto(ADRES + '/giris/');
    await p.fill('input[name=username]', KULLANICI); await p.fill('input[name=password]', SIFRE);
    await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
    for (const [dosya, yol] of SAYFALAR) {
      await p.goto(ADRES + yol); await p.waitForLoadState('networkidle'); await p.waitForTimeout(2500);
      if (yol.includes('#')) await p.evaluate((h) => document.querySelector(h).scrollIntoView(), yol.split('#')[1] ? '#' + yol.split('#')[1] : 'body');
      await p.evaluate(() => { const k = document.getElementById('kur-bandi'); if (k) k.hidden = true; });
      await p.waitForTimeout(500);
      await p.screenshot({ path: `ekran/${ad}/${dosya}.png` });
    }
    await ctx.close();
  }
  // Google Play öne çıkan görsel 1024×500
  const p = await (await b.newContext({ viewport: { width: 1024, height: 500 } })).newPage();
  await p.goto(ADRES + '/giris/');
  await p.fill('input[name=username]', KULLANICI); await p.fill('input[name=password]', SIFRE);
  await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
  const resim = ADRES + '/bayi/model-kesik/IPS-476.webp?b=1000';
  await p.setContent(`<html><head><link rel="stylesheet" href="${ADRES}/static/uretim/yazi/yazi.css"></head>
    <body style="margin:0;width:1024px;height:500px;background:#121212;display:flex;align-items:center;justify-content:space-between;overflow:hidden">
    <div style="padding:0 60px;color:#F4EEDF;font-family:'Plus Jakarta Sans',sans-serif">
      <div style="letter-spacing:.3em;font-size:16px;color:#E2C992;font-weight:700">BIENNA FUR</div>
      <div style="font-family:'Cormorant Garamond',serif;font-size:64px;line-height:1.02;margin:12px 0">Halını tasarla,<br><i style="color:#E2C992">odanda</i> gör</div>
      <div style="font-size:18px;color:#CFC5B4">Deri · kürk · suni deri halı</div></div>
    <img src="${resim}" style="height:440px;margin-right:70px;transform:rotate(-8deg);filter:drop-shadow(0 20px 22px rgba(0,0,0,.7))"></body></html>`);
  await p.waitForTimeout(2500);
  await p.screenshot({ path: 'ekran/android_tanitim_1024x500.png' });
  await b.close();
  console.log('tamam');
})();
