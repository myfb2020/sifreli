const { chromium, devices } = require('playwright'); const fs=require('fs');
const A='http://127.0.0.1:8765', S=process.argv[2];
(async()=>{ const b=await chromium.launch(); const c=await b.newContext({...devices['iPhone 13']}); const p=await c.newPage();
 await p.goto(A+'/giris/'); await p.fill('input[name=username]','bayitest'); await p.fill('input[name=password]','Deneme.1234');
 await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
 await p.goto(A+'/tasarim/parcali/?showroom=1&hazir=BNA-019'); await p.waitForTimeout(3000);
 await p.locator('.sade-grup:has-text("Zemin") .sade-mal').nth(3).click(); await p.waitForTimeout(1500);
 await p.locator('.sade-grup:has-text("Bordür") .sade-mal').nth(4).click(); await p.waitForTimeout(1500);
 await p.locator('.secim-cipler button:has-text("200 × 290")').click(); await p.waitForTimeout(3000);
 const src=await p.evaluate(()=>document.getElementById('onizleme').src); console.log(src);
 for (const [ad,ek] of [['tasarim_1400.jpg',''],['tasarim_1400.webp','&sz=1']]) {
  const u=src.replace(/b=\d+/,'b=1400').replace(/&sz=1/,'')+ek; const r=await p.request.get(u); fs.writeFileSync(S+'/ref/'+ad, await r.body()); console.log(ad, r.status(), r.headers()['content-type']); }
 await b.close(); })();
