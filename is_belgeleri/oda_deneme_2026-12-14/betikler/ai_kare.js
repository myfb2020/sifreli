// 3B odadan yapay zekâ denemesi için büyük boy görüntü + halı maskesi (yalnız deneme)
const { chromium } = require('playwright');
const fs=require('fs');
(async()=>{const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});
const NPM='/tmp/claude-0/s/390887117506/scratchpad/uc/npm/package',O=process.argv[2];
const p=await b.newPage({viewport:{width:1536,height:1024},deviceScaleFactor:1});const hata=[];p.on('pageerror',e=>hata.push(String(e)));
await p.route('https://cdn.jsdelivr.net/npm/three@0.170.0/**',r=>{const u=new URL(r.request().url()).pathname.replace('/npm/three@0.170.0','');r.fulfill({path:NPM+u,contentType:'application/javascript'})});
await p.goto('http://127.0.0.1:8833/deneme_ai.html');await p.waitForFunction(()=>window.HAZIR,null,{timeout:300000});
await p.addStyleTag({content:'.ust,.panel,.goruntu,.ipucu{display:none!important}.duzen{display:block!important;padding:0!important}.sahne{height:100vh!important;border-radius:0!important}'});
await p.waitForTimeout(1500);
const kare=async(ad,kam,aksam)=>{
  await p.evaluate(([kam,aksam])=>{if(aksam)document.getElementById('aksam').click();else document.getElementById('gun').click();window.KAMERA(...kam);
    window.__oda.S.traverse(o=>{if(o.isMesh&&o.geometry&&o.geometry.type==='RingGeometry')o.visible=false})},[kam,aksam]);
  await p.waitForTimeout(4000);
  const [img,mask]=await p.evaluate(()=>{const {S,R,K,KOMP}=window.__oda,h=window.__oda.hali;KOMP.render();const img=R.domElement.toDataURL('image/png');
    const eski=new Map(),siyah=new (h.material.constructor===Array?Object:Object)();
    const THREEm=h.material; const B=new (Object.getPrototypeOf(h.material).constructor)({color:0});
    S.traverse(o=>{if(o.isMesh){eski.set(o,o.material);o.material=o===h?new B.constructor({color:0xffffff,emissive:0xffffff,emissiveIntensity:5}):new B.constructor({color:0x000000,roughness:1})}});
    const bg=S.background,env=S.environment;S.background=null;S.environment=null;R.setClearColor(0,1);R.render(S,K);const mask=R.domElement.toDataURL('image/png');
    eski.forEach((m,o)=>o.material=m);S.background=bg;S.environment=env;return [img,mask]});
  fs.writeFileSync(O+'/'+ad+'.png',Buffer.from(img.split(',')[1],'base64'));fs.writeFileSync(O+'/'+ad+'_maske.png',Buffer.from(mask.split(',')[1],'base64'));};
await kare('gun_karsi',[[.9,1.75,2.3],[0,.3,-.75]],false);
await kare('aksam_karsi',[[.9,1.75,2.3],[0,.3,-.75]],true);
await kare('gun_kose',[[-.6,1.35,1.9],[-1.2,.5,-1.2]],false);
console.log('hata',JSON.stringify(hata));await b.close()})();
