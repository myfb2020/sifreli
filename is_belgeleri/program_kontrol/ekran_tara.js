const {chromium,devices}=require('playwright');const fs=require('fs');
const [,,KUL,BAS]=process.argv;const S='/tmp/claude-0/s/390887117506/scratchpad/tarama/',U='http://127.0.0.1:8766';
(async()=>{const b=await chromium.launch();const sonuc=[];const gor=new Map();
const c=await b.newContext({...devices['iPhone 13'],locale:'tr-TR'}),p=await c.newPage();
let hata=[];p.on('pageerror',e=>hata.push('JS '+e.message.slice(0,150)));p.on('response',r=>{if(r.status()>=400&&!r.url().includes('favicon'))hata.push(r.status()+' '+r.url().replace(U,''))});p.on('dialog',d=>d.dismiss());
await p.goto(U+'/giris/');await p.fill('[name=username]',KUL);await p.fill('[name=password]',KUL.startsWith('t_')?'x':'Deneme.1234');await p.click('form.dikey button[type=submit]');await p.waitForLoadState();
const kuy=BAS.split(',');const t0=Date.now();
while(kuy.length&&Date.now()-t0<75000){const u=kuy.shift();const d=u.split('?')[0].replace(/\d+/g,'N').replace(/[A-Z]{3}-\d+/,'K');
 if((gor.get(d)||0)>=2||/cikis|yonetim|admin|medya|\.pdf|\.jpg|yedek|lazer\.|excel=1|gozu|\.sqlite/.test(u))continue;gor.set(d,(gor.get(d)||0)+1);hata=[];
 try{await p.goto(U+u,{waitUntil:'load',timeout:15000});await p.waitForTimeout(120);}catch(e){sonuc.push([u,'AÇILMADI '+e.message.slice(0,80)]);continue}
 const r=await p.evaluate(()=>({tas:document.documentElement.scrollWidth-innerWidth,kirik:[...document.images].filter(i=>i.complete&&i.src&&!i.naturalWidth&&i.offsetWidth&&!i.src.startsWith('data:')).map(i=>i.src.slice(-60)).slice(0,3),
  kucuk:[...document.querySelectorAll('main button,main a.btn')].filter(e=>e.offsetWidth&&e.offsetHeight<30).map(e=>e.innerText.trim().slice(0,25)).slice(0,4),l:[...document.querySelectorAll('a[href^="/"]')].map(a=>a.getAttribute('href').split('#')[0])}));
 if(r.tas>2||r.kirik.length||hata.length)sonuc.push([u,{tasma:r.tas>2?r.tas:0,kirik:r.kirik,hata:[...new Set(hata)].slice(0,4)}]);
 for(const l of r.l)if(!kuy.includes(l))kuy.push(l);}
console.log(KUL,'ekran',[...gor.values()].reduce((a,b)=>a+b,0),'tür',gor.size);for(const s of sonuc)console.log(JSON.stringify(s));await b.close();})().catch(e=>{console.error(e);process.exit(1)});
