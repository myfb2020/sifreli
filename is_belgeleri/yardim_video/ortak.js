// Yardım videosu çekim aracı: ekranlar yüksek çözünürlüklü durağan kareler + kaydırma kareleri olarak alınır.
// adim('altyazı', async()=>{...}) → bir cümle ve o sırada ekranda olanlar. bolum('Başlık') → videodaki bölüm (atlama düğmesi).
const { chromium } = require(process.platform === 'win32' ? 'playwright-core' : 'playwright'); const fs = require('fs'); const path = require('path');
const A = process.env.YARDIM_ADRES || 'http://127.0.0.1:8766', S = process.env.YARDIM_KLASORU, SIFRE = 'Deneme.1234';
const EKRAN = { tablet: { w: 1152, h: 558, olcek: 5 / 3, dokunmatik: true }, ofis: { w: 1280, h: 620, olcek: 1.5 },
  telefon: { w: 390, h: 624, olcek: 2.5, dokunmatik: true, mobil: true } };
exports.cek = async (ad, tur, senaryo) => {
  const E = EKRAN[tur], K = path.join(S, 'kare_' + ad); fs.mkdirSync(K, { recursive: true });
  const b = await chromium.launch({ ...(process.platform === 'win32' ? { channel: 'msedge' } : { executablePath: '/opt/pw-browsers/chromium' }), args: ['--headless=new', '--lang=tr', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars'], env: { ...process.env, LANGUAGE: 'tr', LANG: 'tr_TR.UTF-8' } });
  const film = { tur, bolumler: [], adimlar: [] }; let n = 0, p, c, cdp, adim = null;
  const x = {
    get p() { return p; }, A, S,
    async gir(kullanici) {
      if (c) await c.close();
      c = await b.newContext({ viewport: { width: E.w, height: E.h }, deviceScaleFactor: E.olcek, hasTouch: !!E.dokunmatik, isMobile: !!E.mobil, locale: 'tr-TR', timezoneId: 'Europe/Istanbul' });
      await c.addInitScript(() => { try { localStorage.setItem('magaza-bandi-kapat', '1'); } catch (e) {} });
      p = await c.newPage(); p.setDefaultTimeout(8000); p.on('dialog', d => d.accept()); cdp = await c.newCDPSession(p);
      await p.goto(A + '/giris/'); await p.fill('input[name=username]', kullanici); await p.fill('input[name=password]', SIFRE);
      await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
    },
    bekle: ms => p.waitForTimeout(ms),
    async git(yol) { await p.goto(A + yol); await p.waitForLoadState('networkidle'); await p.waitForTimeout(500); },
    async kare(sure = 0.8, ek = {}) {
      if (sure >= 0.3) await p.waitForFunction(() => ![...document.querySelectorAll('.bekle-orta,#sayfa-bekle')].some(e => e.offsetParent !== null || (!e.hidden && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' && +getComputedStyle(e).opacity > 0)), null, { timeout: 6000 }).catch(() => {});
      const ad = `${K}/${String(n++).padStart(4, '0')}.jpg`; await p.screenshot({ path: ad, type: 'jpeg', quality: 92 });
      adim.kareler.push({ ad, sure, ...ek }); },
    resim(ad, sure) { adim.kareler.push({ ad, sure, gecis: true }); },
    async kutu(sel, orta = true) { const e = typeof sel === 'string' ? p.locator(sel).locator('visible=true').first() : sel; await e.waitFor({ state: 'visible', timeout: 8000 });
      if (orta) await e.evaluate(el => { const r = el.getBoundingClientRect(); if (r.top < 90 || r.bottom > innerHeight - 90) el.scrollIntoView({ block: 'center' }); });
      await p.waitForTimeout(250); return e.boundingBox(); },
    async goster(sel, sure = 1.2) { const k = await x.kutu(sel); await x.kare(sure, { kutu: [k.x, k.y, k.width, k.height] }); },
    async dokun(sel, sonra = 0.8) { const k = await x.kutu(sel); const y = [k.x + k.width / 2, k.y + k.height / 2];
      await x.kare(0.9, { dokun: y }); await p.mouse.click(...y); await p.waitForTimeout(350); await p.waitForLoadState('networkidle'); await p.waitForTimeout(450);
      if (sonra) await x.kare(sonra, { gecis: true }); },
    async yaz(sel, metin) { const e = typeof sel === 'string' ? p.locator(sel).locator('visible=true').first() : sel; const k = await x.kutu(e); await x.kare(0.4, { dokun: [k.x + Math.min(k.width / 2, 120), k.y + k.height / 2] });
      await e.fill(''); const adim = Math.max(1, Math.ceil(metin.length / 12));
      for (let i = adim; i < metin.length + adim; i += adim) { await e.fill(metin.slice(0, i)); await x.kare(0.13); } await x.kare(0.3); },
    async sec(sel, deger) { const e = p.locator(sel).locator('visible=true').first(); const k = await x.kutu(e); await x.kare(0.6, { dokun: [k.x + k.width / 2, k.y + k.height / 2] });
      if (deger.icerir) { const o = (await e.locator('option').allTextContents()).findIndex(t => t.trim().startsWith(deger.icerir)); if (o < 0) throw Error('seçenek yok: ' + deger.icerir + ' / ' + (await e.locator('option').allTextContents()).join('|').slice(0, 300)); deger = { index: o }; } await e.selectOption(deger); await p.waitForTimeout(400); await x.kare(0.7); },
    async kaydir(dy, kac = 18) { for (let i = 1; i <= kac; i++) { const t = i / kac, o = (i - 1) / kac, f = u => u * u * (3 - 2 * u); await p.evaluate(d => scrollBy({ top: d, behavior: 'instant' }), dy * (f(t) - f(o))); await p.waitForTimeout(30); await x.kare(0.04); } },
    bolum(baslik) { film.bolumler.push({ baslik, adim: film.adimlar.length }); },
    async adim(metin, is) { adim = { metin, kareler: [] }; film.adimlar.push(adim); try { await is(); } catch (h) { await p.screenshot({ path: `${S}/hata_${ad}.png` }); console.log('HATA ·', metin, '·', p.url(), '·', h.message.split('\n')[0]); throw h; } console.log('✓', metin); },
  };
  try { await senaryo(x); } finally { fs.writeFileSync(`${S}/film_${ad}.json`, JSON.stringify(film)); await b.close(); }
  console.log(ad, 'kare', n);
};
