// Kılavuz PDF'lerini basar: cd uretim_takip/belgeler && NODE_PATH=$(npm root -g) node rehber_bas.js
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto('file://' + path.join(__dirname, 'kullanim_rehberi.html')); await p.evaluate(() => document.fonts.ready);
  const bas = ad => p.pdf({ path: path.join(__dirname, ad), preferCSSPageSize: true, printBackground: true });
  await bas('kullanim_rehberi.pdf');
  for (const id of ['yonetici', 'buro', 'istasyon', 'bayi']) {
    await p.evaluate(id => document.querySelectorAll('section.bolum').forEach(s => s.style.display = s.id === id ? '' : 'none'), id);
    await bas(`rehber_${id}.pdf`);
  }
  await b.close();
})();
