const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1740, height: 1100 }, deviceScaleFactor: Number(process.argv[3] || 1) });
  await p.goto('file://' + process.argv[2] + '/studyo_taslak.html'); await p.waitForTimeout(800);
  await p.screenshot({ path: process.argv[2] + '/studyo_taslak.png', fullPage: true });
  await b.close();
})();
