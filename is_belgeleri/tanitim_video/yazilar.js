const { chromium, devices } = require('playwright'); const fs=require('fs');
const A='http://127.0.0.1:8765', S=process.argv[2];
const Y={
 intro1:['BIENNA FUR','Her halı bir <i>zanaat.</i>'],
 intro2:['DERİ VE KÜRK HALILAR','Atölyemizde<br><i>tek tek</i> hazırlanır'],
 vitrin:['UYGULAMADA','Koleksiyonu <i>gezin</i>'],
 model:['1','Modeli <i>seçin</i>'],
 zemin:['2','Zemin rengini <i>değiştirin</i>'],
 bordur:['3','Bordürü <i>seçin</i>'],
 olcu:['4','Ölçüyü <i>girin</i>'],
 '3b':['5','3B’de <i>çevirin</i>'],
 secim:['6','Seçiminize <i>ekleyin</i>'],
 outro1:['','Halını tasarla,<br><i>odanda gör.</i>'],
 outro2:['','Bienna Fur'],
 outro3:['GOOGLE PLAY’DE YAKINDA',''],
};
(async()=>{ const b=await chromium.launch(); const c=await b.newContext({viewport:{width:1080,height:900}}); const p=await c.newPage();
 await p.goto(A+'/giris/'); await p.fill('input[name=username]','bayitest'); await p.fill('input[name=password]','Deneme.1234');
 await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
 for (const k of ['TOS-035','DPT-546','SPC-736','DPT-534','HMK-162','FDA-635','TOS-038','SPC-734']) {
   const r=await p.request.get(A+`/bayi/model-kesik/${k}.webp?b=1000`); fs.writeFileSync(`${S}/kesik/${k}.webp`, await r.body()); console.log(k, r.status()); }
 const css=fs.readFileSync('/home/user/sifreli/uretim_takip/uretim/static/uretim/yazi/yazi.css','utf8');
 for (const [ad,[ust,bas]] of Object.entries(Y)) {
  const adim=/^\d$/.test(ust);
  await p.setContent(`<html><head><base href="${A}/static/uretim/yazi/"><style>${css}
   html,body{margin:0;background:transparent}
   #k{display:inline-block;padding:20px 40px;text-align:center;width:1000px;box-sizing:border-box}
   .ust{font:700 36px 'Plus Jakarta Sans';letter-spacing:.24em;color:#8a6a2e;margin-bottom:12px}
   .no{display:inline-flex;width:78px;height:78px;border-radius:50%;background:#1e1b18;color:#e2c27e;font:700 42px 'Plus Jakarta Sans';align-items:center;justify-content:center;margin-bottom:14px}
   .bas{font:600 ${ad==='outro2'?138:112}px/1.04 'Cormorant Garamond';color:#1e1b18;letter-spacing:${ad==='outro2'?'.06em':'0'}}
   .bas i{font-style:italic;color:#9a7a3c;font-weight:600}
  </style></head><body><div id="k">${ust?(adim?`<div class="no">${ust}</div>`:`<div class="ust">${ust}</div>`):''}${bas?`<div class="bas">${bas}</div>`:''}</div></body></html>`);
  await p.evaluate(()=>document.fonts.ready); await p.waitForTimeout(300);
  await p.locator('#k').screenshot({path:`${S}/yazi/${ad}.png`, omitBackground:true});
 }
 await b.close(); })();
