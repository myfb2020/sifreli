// Broşür PDF'i + sayfa resimleri (kontrol için). Çalıştırma: NODE_PATH=$(npm root -g) node brosur_bas.js
const { chromium } = require("playwright");
const K = "/home/user/sifreli/is_belgeleri/fuar_2027/";
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 794, height: 1123 } });
  await p.goto("file://" + K + "brosur.html"); await p.waitForTimeout(1200);
  await p.pdf({ path: K + "Bienna_Fur_Fuar_Paketleri_2027.pdf", preferCSSPageSize: true, printBackground: true });
  const n = await p.locator("section.sayfa").count();
  for (let i = 0; i < n; i++) await p.locator("section.sayfa").nth(i).screenshot({ path: `/tmp/claude-0/s/390887117506/scratchpad/duyuru/sayfa_${i + 1}.png` });
  console.log("sayfa", n); await b.close();
})();
