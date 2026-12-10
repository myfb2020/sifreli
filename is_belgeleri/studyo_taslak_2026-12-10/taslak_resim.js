const { chromium } = require('playwright');
const fs = require('fs');
const A = 'http://127.0.0.1:8765', D = process.argv[2] + '/img/';
(async () => {
  const b = await chromium.launch(); const c = await b.newContext(); const p = await c.newPage();
  await p.goto(A + '/giris/');
  await p.fill('input[name=username]', 'bayitest'); await p.fill('input[name=password]', 'Deneme.1234');
  await p.click('form.dikey button[type=submit]'); await p.waitForLoadState('networkidle');
  await p.goto(A + '/tasarim/parcali/?hazir=BNA-019'); await p.waitForTimeout(3000);
  const q = await p.evaluate(() => { const f = document.getElementById('studyo'); const v = new URLSearchParams();
    new FormData(f).forEach((d, a) => { if (!['adet','istenen_tarih','notlar','csrfmiddlewaretoken'].includes(a)) v.set(a, d); }); return v.toString(); });
  fs.writeFileSync(D + 'sorgu.txt', q);
  const al = async (yol, ad) => { const r = await c.request.get(A + yol); fs.writeFileSync(D + ad, await r.body()); console.log(ad, r.status()); };
  const v = new URLSearchParams(q);
  const ciz = async (deg, ad, b = 900) => { const w = new URLSearchParams(v); for (const [k, x] of Object.entries(deg)) w.set(k, x); w.set('b', b); w.set('sz', '1'); await al('/tasarim/parcali/onizleme.jpg?' + w, ad); };
  await ciz({}, 'hali_ilk.webp');
  await ciz({ zemin: 'bienca_bn02' }, 'hali_zemin.webp');
  await ciz({ zemin: 'bienca_bn02', h2_malzeme: 'gumus', h1_malzeme: 'gumus', kenar_renk: 'gumus' }, 'hali_bordur.webp');
  const desen = await p.evaluate(() => [...document.querySelectorAll('.halka[data-halka="2"] .desen-izgara label.desen')].slice(0, 8).map(l => ({ k: l.querySelector('input').value, s: (l.querySelector('img') || {}).dataset ? (l.querySelector('img').dataset.hedef || l.querySelector('img').src) : '' })));
  fs.writeFileSync(D + 'desen.json', JSON.stringify(desen));
  for (const d of desen) if (d.k && d.s) await al(d.s.replace(A, ''), 'desen_' + d.k + '.jpg');
  for (const m of ['bienca_bn01','bienca_bn02','bienca_bn03','bienca_bn04','bienca_bn05','krem_keten','gri_keten','antrasit_keten','vizon_keten','kahve_keten','beyaz_keten','acik_gri_keten','pelus_krem','pelus_beyaz','pelus_gri','pelus_vizon','pelus_siyah','altin','gumus'])
    await al('/tasarim/parcali/malzeme/' + m + '.jpg', 'm_' + m + '.jpg');
  const f = await (await c.request.get(A + '/tasarim/parcali/fikir/?katalog=BNA-019&en=160&boy=230')).json();
  let i = 0;
  for (const x of f.slice(0, 4)) { const w = new URLSearchParams(); for (const [k, y] of Object.entries(x.v)) w.set(k, y); w.set('b', 360); w.set('sz', '1'); await al('/tasarim/parcali/onizleme.jpg?' + w, `fikir_${i++}.webp`); }
  for (const k of ['BNA-018','BNA-019','IPS-442','IPS-457','IPS-476','RNO-004','RNO-010','RNO-011','RNO-012']) await al('/bayi/model-kesik/' + k + '.webp', 'model_' + k + '.webp');
  await b.close();
})();
