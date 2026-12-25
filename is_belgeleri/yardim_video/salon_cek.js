// Salonda gör tek kare (yazılım çizimi ~1-2 dk): bayi videosu bunu kullanır
const {chromium}=require('playwright');const S=process.env.S,A='http://127.0.0.1:8772';(async()=>{const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--hide-scrollbars']});
const c=await b.newContext({viewport:{width:390,height:624},deviceScaleFactor:2.5,isMobile:true,hasTouch:true});const p=await c.newPage();p.setDefaultTimeout(200000);await p.goto(A+'/giris/');await p.fill('input[name=username]','bayi');await p.fill('input[name=password]','Deneme.1234');await p.click('form.dikey button[type=submit]');await p.waitForLoadState('networkidle');
await p.goto(A+'/bayi/siparis/?model=BNA-018');await p.waitForTimeout(1500);await p.click('#gorunum-dugmeler button:has-text("Salonda")');const t=Date.now();
await p.waitForTimeout(75000);await p.screenshot({path:S+'/salon.jpg',type:'jpeg',quality:93});console.log('salon',Date.now()-t);await b.close()})()
