// Kullanım: node resim.js URL ONEK [genişlik yükseklik]  → ONEK_gun_karsi.png, ONEK_aksam_karsi.png, ONEK_gun_kose.png, ONEK_gun_kanepe.png
const { chromium } = require('playwright');
(async()=>{const [url,onek,w='1200',h='800']=process.argv.slice(2);
const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
const NPM='/tmp/claude-0/s/390887117506/scratchpad/uc/npm/package',N2='/tmp/claude-0/s/390887117506/scratchpad/uc/npm2';
const p=await b.newPage({viewport:{width:+w,height:+h},deviceScaleFactor:1});const hatalar=[];p.on('pageerror',e=>hatalar.push(String(e)));p.on('console',m=>{if(m.type()=='error'||m.text().startsWith('OLC'))hatalar.push(m.text())});
await p.route('https://cdn.jsdelivr.net/npm/**',r=>{const u=new URL(r.request().url()).pathname;let f;
 if(u.startsWith('/npm/three@0.170.0'))f=NPM+u.replace('/npm/three@0.170.0','');else if(u.startsWith('/npm/three-gpu-pathtracer@0.0.23'))f=N2+'/three-gpu-pathtracer-0.0.23/package'+u.replace('/npm/three-gpu-pathtracer@0.0.23','');else if(u.startsWith('/npm/three-mesh-bvh@0.8.3'))f=N2+'/three-mesh-bvh-0.8.3/package'+u.replace('/npm/three-mesh-bvh@0.8.3','');
 if(f)r.fulfill({path:f,contentType:'application/javascript'});else r.abort()});
await p.goto(url);await p.waitForFunction(()=>window.HAZIR,{timeout:300000});await p.waitForTimeout(3000);
const sahne=await p.$('#sahne');
const cek=async ad=>{await p.waitForTimeout(2500);await sahne.screenshot({path:`${onek}_${ad}.png`})};
await cek('gun_karsi');
await p.evaluate(()=>{window.KAMERA&&window.KAMERA([-.6,1.35,1.9],[-1.2,.5,-1.2])});if(await p.evaluate(()=>!!window.KAMERA))await cek('gun_kose');
await p.click('[data-gor="kanepe"]');await cek('gun_kanepe');await p.click('[data-gor="ust"]');await cek('gun_ust');
await p.click('[data-gor="karsi"]');await p.click('#aksam');await cek('aksam_karsi');
if(await p.evaluate(()=>!!window.KAMERA)){await p.evaluate(()=>window.KAMERA([-.6,1.35,1.9],[-1.2,.5,-1.2]));await cek('aksam_kose')}
console.log('hatalar',JSON.stringify(hatalar));await b.close()})();
