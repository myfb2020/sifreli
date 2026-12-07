// 2 dakikalık tanıtım: yavaş, adım adım yüksek çözünürlüklü kareler (1170x1992). film2.json: {ad, sure, bolum, dokun?, gecis?}
const { chromium, devices } = require('playwright');
const fs = require('fs');
const A='http://127.0.0.1:8765', S=process.argv[2], K=S+'/adim3'; fs.rmSync(K,{recursive:true,force:true}); fs.mkdirSync(K);
const film=[]; let n=0;
(async()=>{
 const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars']});
 const c=await b.newContext({...devices['iPhone 13'], deviceScaleFactor:3});
 await c.addInitScript(()=>{ try{localStorage.setItem('kurulum-ipucu','1');localStorage.setItem('ios-kur-kapat','1')}catch(e){} });
 let p=await c.newPage();
 await p.goto(A+'/giris/'); await p.fill('input[name=username]','bayitest'); await p.fill('input[name=password]','Deneme.1234');
 await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
 const bekle=ms=>p.waitForTimeout(ms);
 let bolum='', cdp=await c.newCDPSession(p);
 async function kare(sure, ek={}){ const [sx,sy]=await p.evaluate(()=>[scrollX,scrollY]); const d=await cdp.send('Page.captureScreenshot',{format:'jpeg',quality:93,clip:{x:sx,y:sy,width:390,height:664,scale:3}});
   const ad=`${K}/${String(n++).padStart(4,'0')}.jpg`; fs.writeFileSync(ad,Buffer.from(d.data,'base64')); film.push({ad,sure,bolum,...ek}); }
 async function merkez(sel, orta=false){ const e=p.locator(sel).first(); if(orta){ await e.evaluate(el=>el.scrollIntoView({block:'center'})); await bekle(300);} else await e.scrollIntoViewIfNeeded(); await bekle(200); const k=await e.boundingBox(); return [k.x+k.width/2,k.y+k.height/2]; }
 async function dokun(sel, orta=false){ const [x,y]=await merkez(sel, orta); await kare(0.6,{dokun:[x,y]}); await p.mouse.click(x,y); return [x,y]; }
 async function resimBitti(id='onizleme'){ await bekle(300); await p.waitForFunction((id)=>{const r=document.getElementById(id); return r && r.complete && r.naturalWidth>50 && !r.src.startsWith('data:');},id,{timeout:40000}).catch(()=>{});
   await p.waitForFunction(()=>[...document.querySelectorAll('.bekle-orta')].every(e=>e.hidden||getComputedStyle(e).display==='none'),null,{timeout:20000}).catch(()=>{}); await bekle(600); }
 async function kaydir(dy, adim){ for(let i=0;i<adim;i++){ await p.evaluate(d=>scrollBy(0,d), dy/adim); await bekle(40); await kare(1/30);} }
 async function yaz(sel, metin){ const [x,y]=await merkez(sel); await kare(0.5,{dokun:[x,y]}); await p.mouse.click(x,y); await p.fill(sel,'');
   for(const ch of metin){ await p.type(sel, ch); await bekle(80); await kare(0.18);} }
 async function cevir(adim, dx, dy, x0=250, y0=430){ let x=x0,y=y0; await p.mouse.move(x,y); await p.mouse.down();
   for(let i=0;i<adim;i++){ x+=dx; y+=dy; await p.mouse.move(x,y); await bekle(110); await kare(1/30);} await p.mouse.up(); }
 async function akis(ms){ const t=Math.round(ms/1000*30); for(let i=0;i<t;i++){ await bekle(110); await kare(1/30);} }  // kendiliğinden hareket (Döndür, kamera geçişi)

 // ---- 1 Katalog: deri ----
 bolum='katalog'; await p.goto(A+'/bayi/siparis/?tur=deri'); await p.waitForLoadState('networkidle'); await bekle(2000);
 await kare(1.8); await kaydir(520, 75); await kare(1.0);
 const kes=await p.request.get(A+'/bayi/model-kesik/DPT-539.webp'); fs.writeFileSync(S+'/kesik/DPT-539.webp', await kes.body());
 // ---- 2 Model sayfası ----
 bolum='model'; await dokun('.hali-kart[href$="model=DPT-539"]'); await p.waitForLoadState('networkidle'); await bekle(1500); await kare(2.6,{gecis:true});
 bolum='olcu'; await yaz('[name="olcu-0-en_cm"]','200'); await yaz('[name="olcu-0-boy_cm"]','300'); await p.locator('[name="olcu-0-boy_cm"]').blur?.();
 await resimBitti('model-buyuk-resim'); await bekle(1500); await kare(0.8);
 await p.evaluate(()=>scrollTo(0,0)); await bekle(400); await kare(1.6,{gecis:true});
 // ---- 3 3B ----
 bolum='3b'; await dokun('#ucb-ac'); await p.waitForSelector('.ucb-kapat',{timeout:40000}); await bekle(7000); await kare(2.0,{gecis:true});
 await cevir(100, -2.8, 0); await kare(1.0);
 await cevir(30, 0, 2.0, 195, 400); await kare(0.8);
 for(let i=0;i<30;i++){ await p.mouse.wheel(0,-13); await bekle(110); await kare(1/30);} await kare(1.0);
 bolum='3b_ust'; await dokun('[data-aci="ust"]'); await akis(1500); await kare(1.3);
 bolum='3b_yan'; await dokun('[data-aci="yan"]'); await akis(1500); await kare(1.3);
 bolum='3b_don'; await dokun('[data-aci="don"]'); await akis(3500); await kare(0.6);
 await dokun('.ucb-kapat'); await bekle(800);
 // ---- 4 Odamda gör: düğme + açılan sayfa ----
 bolum='odamda'; await kare(1.0);
 const yeni = c.waitForEvent('page'); await dokun('[data-odamda-gor]'); const g = await yeni; await g.waitForLoadState('networkidle'); await g.waitForTimeout(6000);
 const anaP=p, anaC=cdp; p=g; cdp=await c.newCDPSession(g);
 await g.addStyleTag({content:'#ar-yok{display:none!important} #ar-adim{display:block!important} .ar-sahte{display:flex;margin:10px auto;justify-content:center;gap:6px}'});
 await g.evaluate(()=>{ const mv=document.querySelector('model-viewer'); const d=document.createElement('button'); d.className='ar-dugme ar-sahte'; d.innerHTML='🏠 <b>Odamda gör</b>'; mv.after(d); });
 await bekle(500); await kare(2.0,{gecis:true}); const [ax,ay]=await merkez('.ar-sahte'); await kare(0.8,{dokun:[ax,ay], gor:true});
 await p.screenshot({path:S+'/gor_sayfa.png'}); p=anaP; cdp=anaC; await g.close();
 // ---- 5 Müşteriye gönder ----
 bolum='gonder'; await dokun('[data-musteriye-gonder]'); await bekle(2500); await kare(2.6,{gecis:true});
 await p.keyboard.press('Escape'); await bekle(300);
 // ---- 6 Tasarım ----
 bolum='tasarla'; await p.goto(A+'/tasarim/parcali/?showroom=1&hazir=BNA-019'); await p.waitForLoadState('networkidle'); await resimBitti(); await kare(2.4,{gecis:true});
 bolum='zemin'; await dokun('.sade-grup:has-text("Zemin") .sade-mal >> nth=1'); await resimBitti(); await kare(2.0,{gecis:true});
 await dokun('.sade-grup:has-text("Zemin") .sade-mal >> nth=3'); await resimBitti(); await kare(2.0,{gecis:true});
 bolum='bordur'; await kaydir(150, 20);
 await dokun('.sade-grup:has-text("Bordür") .sade-mal >> nth=4'); await resimBitti(); await kare(2.2,{gecis:true});
 bolum='olcu2'; await dokun('#sade-olcu button:has-text("200 × 290")', true); await resimBitti(); await bekle(800); await kare(2.0,{gecis:true});
 await p.evaluate(()=>scrollTo(0,0)); await bekle(400);
 bolum='3b2'; await dokun('#ucb-ac'); await p.waitForSelector('.ucb-kapat',{timeout:40000}); await bekle(7000); await kare(1.8,{gecis:true});
 await cevir(90, -3.0, 0); await kare(1.0); await dokun('[data-aci="don"]'); await akis(3000); await kare(0.6);
 await dokun('.ucb-kapat'); await bekle(800);
 bolum='secim'; await dokun('.sr-sabit .btn:not(.ikincil)'); await bekle(2000); await kare(2.2,{gecis:true});
 fs.writeFileSync(S+'/film3.json', JSON.stringify(film)); console.log('kare',n, 'sure', film.reduce((a,b)=>a+b.sure,0).toFixed(1)); await b.close();
})();
