// Reklam 06: bayi Siparişlerim (aşama çizgisi) + Atölyeye yaz. Hesap: videobayi (yerel DB, video_bayi.py ile kurulur).
const { chromium, devices } = require('playwright'); const fs = require('fs');
const A='http://127.0.0.1:8765', S=process.argv[2], K=S+'/adim4'; fs.rmSync(K,{recursive:true,force:true}); fs.mkdirSync(K);
const film=[]; let n=0, bolum='siparis';
(async()=>{
 const b=await chromium.launch({args:['--hide-scrollbars']});
 const c=await b.newContext({...devices['iPhone 13'], deviceScaleFactor:3});
 await c.addInitScript(()=>{ try{localStorage.setItem('kurulum-ipucu','1');localStorage.setItem('ios-kur-kapat','1')}catch(e){} });
 require('child_process').execSync(`cd /home/user/sifreli/uretim_takip && ../.venv/bin/python manage.py shell -c "from uretim.models import *; SiparisMesaji.objects.filter(musteri__ad='Kaya Halı').delete()"`);
 const p=await c.newPage(); const bekle=ms=>p.waitForTimeout(ms);
 await p.goto(A+'/giris/'); await p.fill('input[name=username]','videobayi'); await p.fill('input[name=password]','Deneme.1234');
 await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle'); await bekle(1500);
 const cdp=await c.newCDPSession(p);
 async function kare(sure, ek={}){ const [sx,sy]=await p.evaluate(()=>[scrollX,scrollY]); const d=await cdp.send('Page.captureScreenshot',{format:'jpeg',quality:93,clip:{x:sx,y:sy,width:390,height:664,scale:3}});
   const ad=`${K}/${String(n++).padStart(4,'0')}.jpg`; fs.writeFileSync(ad,Buffer.from(d.data,'base64')); film.push({ad,sure,bolum,...ek}); }
 async function kaydir(dy, adim){ for(let i=0;i<adim;i++){ await p.evaluate(d=>scrollBy(0,d), dy/adim); await bekle(30); await kare(1/30);} }
 // Siparişlerim başlığına
 const y0=await p.evaluate(()=>{const e=document.getElementById('siparislerim'); return e? e.getBoundingClientRect().top+scrollY-70 : 0;});
 await p.evaluate(y=>scrollTo(0,y), y0); await bekle(500); await kare(1.2);
 await kaydir(900, 60); await kare(1.0);
 // DPT-539 kartında Atölyeye yaz
 bolum='mesaj';
 await p.goto(A+'/bayi/mesajlarim/'); await p.waitForLoadState('networkidle'); await bekle(800); await kare(1.0,{gecis:true});
 const ta=p.locator('textarea:visible').first(); await ta.evaluate(e=>e.scrollIntoView({block:'center'})); await bekle(300);
 const kb=await ta.boundingBox(); await kare(0.4,{dokun:[kb.x+kb.width/2,kb.y+kb.height/2]}); await ta.click();
 for(const ch of 'SP-2026-0501 için müşterim 1 hafta erken teslim isteyebilir mi?'){ await ta.type(ch); await bekle(25); await kare(0.06);} await kare(0.8);
 const gb=await p.locator('button:has-text("Gönder")').first().boundingBox(); await kare(0.4,{dokun:[gb.x+gb.width/2,gb.y+gb.height/2]});
 await p.locator('button:has-text("Gönder")').first().click(); await p.waitForLoadState('networkidle'); await bekle(600); await kare(1.0,{gecis:true});
 // atölyenin cevabı (yerel DB)
 require('child_process').execSync(`cd /home/user/sifreli/uretim_takip && ../.venv/bin/python manage.py shell -c "from uretim.models import *; m=Musteri.objects.get(ad='Kaya Halı'); SiparisMesaji.objects.create(musteri=m, bayiden=False, metin='Olur 👍 SP-2026-0501 bir hafta öne alındı, 9 Aralık’ta hazır.')"`);
 await p.reload(); await p.waitForLoadState('networkidle'); await bekle(600); await kare(2.2,{gecis:true});
 fs.writeFileSync(S+'/film4.json', JSON.stringify(film)); console.log('kare', n); await b.close(); })();
