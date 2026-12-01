const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({viewport:{width:1540,height:900}, deviceScaleFactor: Number(process.argv[2]||1)});
  await p.goto('file://' + __dirname + '/karsilastir.html');
  await p.waitForTimeout(1200);
  await p.screenshot({path: process.argv[3]||'karsilastir.png', fullPage:true});
  await b.close();
})();
