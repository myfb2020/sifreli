// Adım adım yüksek çözünürlüklü kareler: her kare bir olay (resim, süre sn, dokunma x,y, başlık)
const { chromium, devices } = require('playwright');
const fs = require('fs');
const A='http://127.0.0.1:8765', S=process.argv[2], K=S+'/adim'; fs.rmSync(K,{recursive:true,force:true}); fs.mkdirSync(K);
const film=[]; let n=0;
(async()=>{
 const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars']});
 const c=await b.newContext({...devices['iPhone 13'], deviceScaleFactor:3});
 await c.addInitScript(()=>{ try{localStorage.setItem('kurulum-ipucu','1')}catch(e){} });
 const p=await c.newPage();
 await p.goto(A+'/giris/'); await p.fill('input[name=username]','bayitest'); await p.fill('input[name=password]','Deneme.1234');
 await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
 const cdp=await c.newCDPSession(p);
 const bekle=ms=>p.waitForTimeout(ms);
 let bolum='';
 async function kare(sure, ek={}){ const [sx,sy]=await p.evaluate(()=>[scrollX,scrollY]); const d=await cdp.send('Page.captureScreenshot',{format:'jpeg',quality:93,clip:{x:sx,y:sy,width:390,height:664,scale:3}});
   const ad=`${K}/${String(n++).padStart(4,'0')}.jpg`; fs.writeFileSync(ad,Buffer.from(d.data,'base64')); film.push({ad,sure,bolum,...ek}); }
 async function merkez(sel){ const e=p.locator(sel).first(); await e.scrollIntoViewIfNeeded(); await bekle(150); const k=await e.boundingBox(); return [k.x+k.width/2,k.y+k.height/2]; }
 async function dokun(sel){ const [x,y]=await merkez(sel); await kare(0.45,{dokun:[x,y]}); await p.mouse.click(x,y); return [x,y]; }
 async function resimBitti(){ await bekle(250); await p.waitForFunction(()=>{const r=document.getElementById('onizleme'); return r && r.complete && r.naturalWidth>50 && !r.src.startsWith('data:');},null,{timeout:40000}).catch(()=>{});
   await p.waitForFunction(()=>!document.querySelector('.bekle-orta:not([hidden])') || getComputedStyle(document.querySelector('.bekle-orta')).display==='none',null,{timeout:20000}).catch(()=>{}); await bekle(500); }
 async function kaydir(dy, adim){ for(let i=0;i<adim;i++){ await p.evaluate(d=>scrollBy(0,d), dy/adim); await bekle(40); await kare(1/30);} }
 // 1 vitrin
 bolum='vitrin'; await p.goto(A+'/bayi/showroom/'); await p.waitForLoadState('networkidle'); await bekle(1500);
 await kare(1.6); await kaydir(560, 45); await kare(0.8);
 // 2 model seç
 bolum='model'; await dokun('a[href*="hazir=BNA-019"]'); await p.waitForLoadState('networkidle'); await resimBitti(); await kare(1.8, {gecis:true});
 // 3 zemin
 bolum='zemin';
 await dokun('.sade-grup:has-text("Zemin") .sade-mal >> nth=1'); await resimBitti(); await kare(1.6,{gecis:true});
 await dokun('.sade-grup:has-text("Zemin") .sade-mal >> nth=3'); await resimBitti(); await kare(1.6,{gecis:true});
 // 4 bordür
 bolum='bordur'; await kaydir(150, 12);
 await dokun('.sade-grup:has-text("Bordür") .sade-mal >> nth=4'); await resimBitti(); await kare(1.6,{gecis:true});
 // 5 ölçü
 bolum='olcu'; await dokun('.secim-cipler button:has-text("200 × 290")'); await resimBitti(); await kare(1.4,{gecis:true});
 // 6 3B
 bolum='3b'; await kaydir(-150, 10); await dokun('#ucb-ac');
 await p.waitForSelector('.ucb-kapat',{timeout:40000}); await bekle(6000); await kare(1.2,{gecis:true});
 let x=250,y=420; await p.mouse.move(x,y); await p.mouse.down();
 for(let i=0;i<50;i++){ x-=4.2; await p.mouse.move(x,y); await bekle(120); await kare(1/24); } await p.mouse.up(); await bekle(400); await kare(0.8);
 for(let i=0;i<20;i++){ await p.mouse.wheel(0,-12); await bekle(120); await kare(1/24);} await kare(1.0);
 await dokun('.ucb-kapat'); await bekle(700);
 // 7 seçimime ekle
 bolum='secim'; await dokun('.sr-sabit .btn:not(.ikincil)'); await bekle(2000); await kare(2.0,{gecis:true});
 fs.writeFileSync(S+'/film.json', JSON.stringify(film,null,0)); console.log('kare',n); await b.close();
})();
