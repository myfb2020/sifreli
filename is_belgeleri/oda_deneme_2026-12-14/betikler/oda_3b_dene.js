const { chromium } = require('playwright');
(async()=>{const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
const NPM='/tmp/claude-0/s/390887117506/scratchpad/uc/npm/package',S='/tmp/claude-0/s/390887117506/scratchpad/uc/ekran';
const hatalar=[];const p=await b.newPage({viewport:{width:400,height:860},deviceScaleFactor:1,hasTouch:false});p.on('pageerror',e=>hatalar.push(String(e)));p.on('console',m=>{if(m.type()=='error')hatalar.push(m.text())});
await p.route('https://cdn.jsdelivr.net/npm/three@0.170.0/**',r=>{const u=new URL(r.request().url()).pathname.replace('/npm/three@0.170.0','');r.fulfill({path:NPM+u,contentType:'application/javascript'})});
await p.goto('http://127.0.0.1:8833/deneme.html');await p.waitForFunction(()=>window.HAZIR,{timeout:240000});await p.waitForTimeout(2000);
await p.screenshot({path:S+'/t1_acilis.png'});
const kutu=async()=>{await p.evaluate(()=>scrollTo(0,0));return p.$eval('#tuval',c=>{const r=c.getBoundingClientRect();return{x:r.x,y:r.y,w:r.width,h:r.height}})};
// koltuğa basıp sürükle: koltuğun ekrandaki yeri
const yer=async ad=>p.evaluate(ad=>window.EKRAN&&window.EKRAN(ad),ad);
let k=await kutu();let e=await yer('sehpa');console.log('koltuk ekranda',JSON.stringify(e));
if(e){await p.mouse.move(k.x+e[0],k.y+e[1]);await p.mouse.down();await p.mouse.move(k.x+e[0]-120,k.y+e[1]+40,{steps:10});await p.mouse.up()}
await p.waitForTimeout(800);await p.screenshot({path:S+'/t2_koltuk_tasindi.png'});
await p.click('button[data-a="90"]');await p.click('.renk[data-r="#2B2A28"]');await p.click('[data-sec="esya:koltuk"]');await p.click('button[data-a="90"]');await p.click('.renk[data-r="#2E5A60"]');await p.waitForTimeout(800);
k=await kutu();await p.screenshot({path:S+'/t3_koltuk_dondu_boyandi.png'});
await p.click('[data-sec="esya:kanepe"]');await p.click('.renk[data-r="#2B3954"]');
await p.click('[data-sec="bolge:duvar"]');await p.click('.renk[data-r="#A2AC95"]');
await p.click('[data-sec="hali"]');await p.$eval('#olcu',i=>{i.value=5;i.dispatchEvent(new Event('input'))});
await p.waitForTimeout(1500);k=await kutu();await p.screenshot({path:S+'/t4_boyali_buyuk_hali.png'});
console.log('hatalar',JSON.stringify(hatalar));await b.close()})();
