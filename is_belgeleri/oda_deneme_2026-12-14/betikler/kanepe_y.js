const { chromium } = require('playwright');
(async()=>{const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
const NPM='/tmp/claude-0/s/390887117506/scratchpad/uc/npm/package',S=process.argv[2];const hatalar=[];
const p=await b.newPage({viewport:{width:1200,height:800}});p.on('pageerror',e=>hatalar.push(String(e)));
await p.route('https://cdn.jsdelivr.net/npm/three@0.170.0/**',r=>{const u=new URL(r.request().url()).pathname.replace('/npm/three@0.170.0','');r.fulfill({path:NPM+u,contentType:'application/javascript'})});
await p.goto('http://127.0.0.1:8833/deneme.html');await p.waitForFunction(()=>window.HAZIR,{timeout:300000});const s=await p.$('#sahne');
await p.evaluate(()=>window.KAMERA([.3,1.05,-.6],[.5,.45,-2.1]));await p.waitForTimeout(2500);await s.screenshot({path:S+'.png'});
console.log(JSON.stringify(hatalar));await b.close()})();
