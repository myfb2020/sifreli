// 2 dakikalık video başlıkları (site yazı tipleriyle, saydam PNG)
const { chromium } = require('playwright'); const fs=require('fs');
const A='http://127.0.0.1:8765', S=process.argv[2];
const B={  // ad: [üst küçük yazı | numara, büyük başlık, alt açıklama]
 intro1:['BIENNA FUR','Her halı bir <i>zanaat.</i>',''],
 intro2:['DERİ VE KÜRK HALILAR','Atölyemizde<br><i>tek tek</i> hazırlanır',''],
 katalog:['UYGULAMADA','Deri ve kürk <i>koleksiyonu</i>','Bütün modeller cebinizde'],
 model:['1','Modeli <i>açın</i>','Büyük fotoğraf, adı ve kodu'],
 olcu:['2','Ölçünüzü <i>yazın</i>','Halı istediğiniz ölçüde hazırlanır'],
 '3b':['3','3B’de <i>çevirin</i>','Parmağınızla döndürün, yaklaşın'],
 '3b_ust':['3','Üstten <i>bakın</i>','Deseni bütünüyle görün'],
 '3b_yan':['3','Yandan <i>bakın</i>','Kalınlığı ve kenarı görün'],
 '3b_don':['3','Kendi kendine <i>dönsün</i>','Müşterinize her yönden gösterin'],
 odamda:['4','Odamda gör’e <i>dokunun</i>','Telefonun kamerası açılır'],
 ar1:['4','Odanızda, <i>gerçek ölçüsünde</i>','200 × 300 cm halı, odadaki yerinde'],
 gonder:['5','Müşterinize <i>gönderin</i>','WhatsApp’tan bağlantı; müşteri kendi evinde görür'],
 tasarla:['TASARLANABİLİR MODELLER','Kendi halınızı <i>tasarlayın</i>',''],
 zemin:['1','Zemin rengini <i>seçin</i>','Bienca, Rono, peluş kartelası'],
 bordur:['2','Bordürü <i>seçin</i>','Desen ve renk birlikte'],
 olcu2:['3','Ölçüyü <i>seçin</i>','Resim ölçüye göre yeniden çizilir'],
 '3b2':['4','Tasarımınız <i>3B’de</i>','Kalınlığı, bordürü, biyesi'],
 ar2:['5','Tasarımınız <i>odanızda</i>','Sipariş vermeden önce görün'],
 secim:['6','Seçiminize <i>ekleyin</i>','Sonra tek dokunuşla sipariş'],
 outro1:['','Halını tasarla,<br><i>odanda gör.</i>',''],
 outro2:['','Bienna Fur',''],
 outro3:['GOOGLE PLAY’DE YAKINDA','',''],
};
const ETIKET={ h_TOS035:'Toskana · TOS-035', h_DPT546:'Dana Patchwork · DPT-546', h_SPC736:'SPC-736', h_DPT534:'Dana Patchwork · DPT-534', h_HMK162:'Hamteks · HMK-162', h_FDA635:'Deniz Aslanı · FDA-635', h_TOS038:'Toskana · TOS-038', h_SPC734:'SPC-734', temsili:'Temsilî görüntü', ar_tos:'TOS-035 · 200 × 300 cm', ar_dpt:'Dana Patchwork · DPT-539 · 200 × 300 cm', ar_bna:'BNA-019 · 200 × 290 cm', ar_ipucu:'Telefonu yere doğru tutun' };
(async()=>{ const b=await chromium.launch(); const c=await b.newContext({viewport:{width:1080,height:900}}); const p=await c.newPage();
 await p.goto(A+'/giris/');
 const css=fs.readFileSync('/home/user/sifreli/uretim_takip/uretim/static/uretim/yazi/yazi.css','utf8');
 const bas=`<base href="${A}/static/uretim/yazi/"><style>${css} html,body{margin:0;background:transparent}</style>`;
 for (const [ad,[ust,baslik,alt]] of Object.entries(B)) {
  const adim=/^\d$/.test(ust);
  await p.setContent(`<html><head>${bas}<style>
   #k{display:inline-block;padding:16px 30px;text-align:center;width:1020px;box-sizing:border-box}
   .ust{font:700 36px 'Plus Jakarta Sans';letter-spacing:.22em;color:#8a6a2e;margin-bottom:10px}
   .no{display:inline-flex;width:78px;height:78px;border-radius:50%;background:#1e1b18;color:#e2c27e;font:700 42px 'Plus Jakarta Sans';align-items:center;justify-content:center;margin-bottom:10px}
   .bas{font:600 ${ad==='outro2'?138:(ad.startsWith('intro')||ad.startsWith('outro')?104:90)}px/1.04 'Cormorant Garamond';color:#1e1b18;letter-spacing:${ad==='outro2'?'.06em':'0'}}
   .bas i{font-style:italic;color:#9a7a3c}
   .alt{font:500 36px/1.3 'Plus Jakarta Sans';color:#5b4f44;margin-top:12px}
  </style></head><body><div id="k">${ust?(adim?`<div class="no">${ust}</div>`:`<div class="ust">${ust}</div>`):''}${baslik?`<div class="bas">${baslik}</div>`:''}${alt?`<div class="alt">${alt}</div>`:''}</div></body></html>`);
  await p.evaluate(()=>document.fonts.ready); await p.waitForTimeout(200);
  await p.locator('#k').screenshot({path:`${S}/yazi2/${ad}.png`, omitBackground:true});
 }
 for (const [ad,yazi] of Object.entries(ETIKET)) {
  const kucuk = ad==='temsili'; const hali = ad.startsWith('h_');
  if (hali) { await p.setContent(`<html><head>${bas}<style>#k{display:inline-block;padding:6px 20px;font:600 64px 'Cormorant Garamond';color:#1e1b18}</style></head><body><div id="k">${yazi}</div></body></html>`); await p.evaluate(()=>document.fonts.ready); await p.waitForTimeout(150); await p.locator('#k').screenshot({path:`${S}/yazi2/${ad}.png`, omitBackground:true}); continue; }
  await p.setContent(`<html><head>${bas}<style>#k{display:inline-block;padding:${kucuk?'8px 18px':'14px 28px'};border-radius:999px;
   background:${kucuk?'rgba(0,0,0,.38)':'rgba(255,255,255,.92)'};color:${kucuk?'#fff':'#1e1b18'};font:${kucuk?'500 26px':'700 34px'} 'Plus Jakarta Sans';box-shadow:0 6px 18px rgba(0,0,0,.18)}</style></head>
   <body><div id="k">${yazi}</div></body></html>`);
  await p.evaluate(()=>document.fonts.ready); await p.waitForTimeout(150);
  await p.locator('#k').screenshot({path:`${S}/yazi2/${ad}.png`, omitBackground:true});
 }
 await b.close(); console.log('tamam'); })();
