// 🛋 Salonda gör (2026-12-14): halı, eşyalı örnek bir salonda (3B). Odada parmakla dönülür; halı ve eşyalar
// sürüklenir, döndürülür; duvar, parke, perde ve eşyalar kartelayla boyanır; gündüz / akşam; 📷 fotoğraf.
// Halının resmini sayfanın kendisi verir (bugünkü çizim): tasarım kuralları tek yerde kalır.
// Kullanım: import("/static/uretim/salon.js").then((m) => m.ac({
//   hali: (olcu) => ({ yuzey, kabartma }),   // olcu {en, boy} ya da null (o anki ölçü); kabartma isteğe bağlı
//   bilgi: { en, boy, sekil },               // yüzey resminde X-Bilgi başlığı yoksa
//   olcuDegisir: true,                       // ölçü düğmeleri
//   secimler: () => [ { baslik, ad, tur: "renk"|"desen"|"secici", yenidenCiz?, liste: [ { ad, arka, resim, secili, sec } ] } ],
//   siparis: (olcu) => {}, siparisYazisi: "✓ Bu hâliyle sipariş ver", not: "" }))
// Eşya modelleri: Poly Haven (CC0), static/uretim/salon/.
import * as THREE from "./vendor/three/three.module.min.js";
import { OrbitControls } from "./vendor/three/OrbitControls.js";
import { GLTFLoader } from "./vendor/three/jsm/loaders/GLTFLoader.js";
import { RoundedBoxGeometry } from "./vendor/three/jsm/geometries/RoundedBoxGeometry.js";
import { RectAreaLightUniformsLib } from "./vendor/three/jsm/lights/RectAreaLightUniformsLib.js";
import { EffectComposer } from "./vendor/three/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "./vendor/three/jsm/postprocessing/RenderPass.js";
import { GTAOPass } from "./vendor/three/jsm/postprocessing/GTAOPass.js";
import { OutputPass } from "./vendor/three/jsm/postprocessing/OutputPass.js";
import { UnrealBloomPass } from "./vendor/three/jsm/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "./vendor/three/jsm/postprocessing/ShaderPass.js";
import { RoomEnvironment } from "./vendor/three/jsm/environments/RoomEnvironment.js";

const Y = (p) => new URL("./salon/" + p, import.meta.url).href;
export const destekli = (() => {
  try { const c = document.createElement("canvas"); return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl"))); }
  catch (e) { return false; }
})();

const KUMAS = [["Krem", "#E6DDCD"], ["Kum", "#CDBA9C"], ["Taba", "#A4693E"], ["Kiremit", "#A24E36"], ["Hardal", "#C29434"], ["Zeytin", "#75744A"], ["Adaçayı", "#97A389"], ["Petrol", "#2E5A60"], ["Lacivert", "#2B3954"], ["Antrasit", "#474849"], ["Gül kurusu", "#B6837D"], ["Bordo", "#6B2932"]];
const DERI = [["Konyak", "#8A4B2A"], ["Taba", "#A4693E"], ["Kahve", "#5A3724"], ["Siyah", "#262321"], ["Krem", "#E3D6C1"], ["Bordo", "#5E2226"], ["Lacivert", "#27314A"], ["Yeşil", "#3E4A3A"]];
const AHSAP = [["Beyaz", "#E9E4DC"], ["Açık meşe", "#C8A274"], ["Doğal meşe", "#A97C4E"], ["Ceviz", "#6E4A31"], ["Koyu ceviz", "#47301F"], ["Gri meşe", "#978E83"], ["Siyah", "#2A2623"]];
const PARKE = [["Beyaz meşe", "#E2D7C6"], ["Açık meşe", "#CBA77A"], ["Doğal meşe", "#B08352"], ["Bal", "#B9864E"], ["Ceviz", "#6E4A31"], ["Gri meşe", "#9C948A"], ["Koyu", "#4A3426"]];
const DUVAR = [["Kırık beyaz", "#ECE6DC"], ["Kum", "#E0D3BF"], ["Vizon", "#B19D89"], ["Adaçayı", "#A2AC95"], ["Toz pembe", "#D8B6AC"], ["Gök mavisi", "#A8BBC7"], ["Gece mavisi", "#3F4D64"], ["Zeytin", "#888860"], ["Kiremit", "#B5735A"], ["Antrasit", "#4C4E51"]];
const SAKSI = [["Terrakota", "#B5653E"], ["Beyaz", "#EAE6DF"], ["Siyah", "#2B2A28"], ["Gri", "#8E8C88"], ["Yeşil", "#5F6E52"], ["Altın", "#B8963F"]];
const MASA = [["Beyaz mermer", "#EFEDE8"], ["Bej", "#D9CBB4"], ["Gri", "#9A9893"], ["Siyah", "#2B2A28"], ["Yeşil", "#5F6E52"], ["Taba", "#A4693E"]];
const OLCULER = [[80, 150], [120, 180], [160, 230], [200, 300], [250, 350], [300, 400]];
const YUVARLAK = [[100, 100], [150, 150], [200, 200], [250, 250], [300, 300]];
const W = 6, D = 5, YUK = 2.8, ORT = 0.604;
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let acik = null;

function kabuk(o) {
  const kap = document.createElement("div");
  kap.className = "sln-kap";
  kap.innerHTML = `
    <div class="sln-ust"><b>🛋 Salonda gör</b><span class="sln-ipucu">Parmakla odayı çevirin · eşyaya dokunup seçin, sonra sürükleyin</span>
      <button type="button" class="sln-kapat" aria-label="Kapat">✕</button></div>
    <div class="sln-duzen">
      <div class="sln-sahne">
        <div class="sln-gor">
          <button type="button" data-gor="karsi" aria-pressed="true">Karşıdan</button>
          <button type="button" data-gor="kanepe">Kanepeden</button>
          <button type="button" data-gor="ust">Üstten</button>
          <button type="button" data-gor="don" aria-pressed="false">⟳ Dön</button>
          <button type="button" class="sln-foto" data-foto>📷 Fotoğraf</button>
        </div>
        <div class="sln-bilgi" hidden></div>
        <div class="sln-don" hidden><span></span><button type="button" data-don-a="-15" aria-label="Sola döndür">↺</button><button type="button" data-don-a="15" aria-label="Sağa döndür">↻</button></div>
        <div class="sln-bekle">Salon hazırlanıyor…</div>
      </div>
      <div class="sln-panel">
        <div class="sln-segment" role="group" aria-label="Işık"><button type="button" data-zaman="gun" aria-pressed="true">☀ Gündüz</button><button type="button" data-zaman="aksam" aria-pressed="false">☾ Akşam</button></div>
        <div class="sln-bolumler"></div>
        <div class="sln-secim"></div>
        <button type="button" class="sln-cip sln-sifirla" data-sifirla>↺ Odayı başa al</button>
        <div class="sln-alt">${o.siparis ? `<button type="button" class="sln-ana" data-siparis>${esc(o.siparisYazisi || "✓ Bu hâliyle sipariş ver")}</button>` : ""}
          <button type="button" class="sln-ikincil" data-don>${esc(o.donus || "← Geri dön")}</button></div>
        <p class="sln-not">Örnek salon; eşyalar ve renkler fikir vermek içindir. Halı programın kendi çiziminden, seçilen ölçüde.</p>
      </div>
    </div>`;
  const stil = document.createElement("style");
  stil.textContent = `
    .sln-kap { position:fixed; inset:0; z-index:900; background:#f4efe8; color:#1d1915; display:flex; flex-direction:column;
      font-family:inherit; overflow:auto; overscroll-behavior:contain; }
    .sln-kap *, .sln-kap *::before { box-sizing:border-box; }
    .sln-kap [hidden] { display:none !important; }
    .sln-ust { display:flex; align-items:center; gap:12px; padding:calc(8px + env(safe-area-inset-top)) 14px 8px; background:#1b1714; color:#f3ead7; }
    .sln-ust b { font-size:18px; } .sln-ipucu { color:#b9ad9c; font-size:13px; }
    .sln-kapat { margin-left:auto; flex:none; width:44px; height:44px; border-radius:50%; border:0; background:#fff; color:#1b1714; font-size:21px; cursor:pointer; }
    .sln-duzen { display:grid; gap:0; flex:1; min-height:0; }
    .sln-sahne { position:relative; background:#2a241e; height:58svh; min-height:300px; position:sticky; top:0; z-index:2; }
    .sln-sahne canvas { display:block; width:100%; height:100%; touch-action:none; }
    .sln-bekle { position:absolute; inset:0; display:grid; place-items:center; color:#f1e9dd; font-size:16px; text-align:center; padding:16px; background:#2a241e; }
    .sln-gor { position:absolute; top:8px; left:8px; right:8px; display:flex; gap:6px; flex-wrap:wrap; justify-content:flex-end; }
    .sln-gor { pointer-events:none; } .sln-gor button { pointer-events:auto; }  /* düğme aralarındaki boşluk dokunuşu yutmasın */
    .sln-gor button { border:0; background:rgba(20,17,14,.7); color:#f6efe4; border-radius:10px; padding:7px 10px; font:600 12px/1 inherit; font-family:inherit; min-height:34px; cursor:pointer; }
    .sln-gor button[aria-pressed=true] { background:#d9b56a; color:#1d1915; }
    .sln-gor .sln-foto { background:#f3ead7; color:#1b1714; }
    .sln-bilgi { position:absolute; left:10px; right:10px; bottom:10px; text-align:center; pointer-events:none; }
    .sln-bilgi span { display:inline-block; background:rgba(20,17,14,.78); color:#f6efe4; border-radius:999px; padding:6px 14px; font-size:13px; }
    .sln-don { position:absolute; right:10px; bottom:10px; display:flex; align-items:center; gap:6px; background:rgba(20,17,14,.72); border-radius:999px; padding:4px 4px 4px 12px; }
    .sln-don span { color:#f6efe4; font-size:12px; white-space:nowrap; max-width:110px; overflow:hidden; text-overflow:ellipsis; }
    .sln-don button { width:42px; height:42px; border-radius:50%; border:0; background:#f3ead7; color:#1b1714; font-size:21px; line-height:1; cursor:pointer; }
    .sln-bilgi { right:150px; }
    .sln-panel { padding:14px 16px calc(18px + env(safe-area-inset-bottom)); }
    .sln-segment { display:inline-flex; border:1px solid #e3d9cc; border-radius:999px; padding:3px; background:#fffdf9; }
    .sln-segment button { border:0; background:transparent; color:#1d1915; font:600 14px inherit; font-family:inherit; padding:8px 16px; border-radius:999px; min-height:40px; cursor:pointer; }
    .sln-segment button[aria-pressed=true] { background:#1d1915; color:#fffdf9; }
    .sln-bolumler { display:flex; gap:6px; flex-wrap:wrap; margin-top:12px; }
    .sln-cip { border:1px solid #e3d9cc; background:#fffdf9; color:#1d1915; border-radius:10px; padding:8px 12px; font:600 13px inherit; font-family:inherit; min-height:40px; cursor:pointer; }
    .sln-cip[aria-pressed=true] { border-color:#b08a3e; box-shadow:inset 0 0 0 1px #b08a3e; color:#8a6a28; }
    .sln-panel h2 { font-size:21px; margin:16px 0 2px; }
    .sln-panel h3 { font-size:13px; font-weight:700; margin:14px 0 8px; }
    .sln-panel h3 small { font-weight:400; color:#6d6256; margin-left:6px; }
    .sln-alt-yazi { color:#6d6256; font-size:13px; margin:0 0 8px; }
    .sln-satir { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
    .sln-kartela { display:grid; grid-template-columns:repeat(auto-fill,minmax(62px,1fr)); gap:8px; }
    .sln-renk { border:0; background:none; padding:0; cursor:pointer; color:#1d1915; font:500 11px/1.2 inherit; font-family:inherit; text-align:center; }
    .sln-renk i { display:block; height:36px; border-radius:8px; border:1px solid rgba(0,0,0,.12); margin-bottom:4px; background-size:cover; background-position:center; }
    .sln-renk[aria-pressed=true] i { outline:2px solid #b08a3e; outline-offset:2px; }
    .sln-renk.asil i { background:repeating-linear-gradient(135deg,#f4efe8 0 6px,#e3d9cc 6px 12px); }
    .sln-yuvarlak { display:flex; flex-wrap:wrap; gap:8px; }
    .sln-yuvarlak button { width:42px; height:42px; border-radius:50%; border:1px solid #e3d9cc; background-size:cover; background-position:center; cursor:pointer; padding:0; }
    .sln-yuvarlak button[aria-pressed=true] { outline:2px solid #b08a3e; outline-offset:2px; }
    .sln-desen { display:grid; grid-template-columns:repeat(auto-fill,minmax(84px,1fr)); gap:6px; }
    .sln-desen button { border:1px solid #e3d9cc; border-radius:10px; background:#fffdf9; padding:2px; cursor:pointer; font:10px inherit; font-family:inherit; color:#6d6256; }
    .sln-desen button img { width:100%; aspect-ratio:264/184; object-fit:cover; border-radius:8px; display:block; background:#e6ddd2; }
    .sln-desen button[aria-pressed=true] { outline:2px solid #b08a3e; outline-offset:1px; color:#1d1915; }
    .sln-sifirla { margin-top:18px; width:100%; }
    .sln-alt { display:flex; flex-direction:column; gap:8px; margin-top:14px; }
    .sln-alt button { border:0; border-radius:12px; padding:13px 16px; font:600 16px inherit; font-family:inherit; cursor:pointer; }
    .sln-ana { background:#b8924a; color:#fff; } .sln-ikincil { background:#e9e1d5; color:#1d1915; }
    .sln-not { color:#6d6256; font-size:12px; margin:12px 0 0; }
    @media (min-width: 900px) {
      .sln-kap { overflow:hidden; }
      .sln-duzen { grid-template-columns:minmax(0,1fr) 380px; }
      .sln-sahne { height:auto; position:relative; }
      .sln-panel { overflow:auto; max-height:100%; border-left:1px solid #e3d9cc; }
      .sln-gor { flex-direction:column; left:auto; align-items:stretch; }
    }
    @media (max-width: 560px) { .sln-ipucu { display:none; } }`;
  kap.appendChild(stil);
  document.body.appendChild(kap);
  return kap;
}

// ---- halı resmi
async function resimAl(adres) {
  const y = await fetch(adres, { credentials: "same-origin" });
  if (!y.ok) throw new Error("resim alınamadı");
  let bilgi = null;
  try { bilgi = JSON.parse(y.headers.get("X-Bilgi") || "null"); } catch (e) { bilgi = null; }
  const url = URL.createObjectURL(await y.blob());
  const resim = await new Promise((tamam, hata) => { const i = new Image(); i.onload = () => tamam(i); i.onerror = hata; i.src = url; });
  URL.revokeObjectURL(url);
  return { resim, bilgi };
}
function kenarRengi(resim) {
  const c = document.createElement("canvas"); c.width = 64; c.height = 64;
  const x = c.getContext("2d"); x.drawImage(resim, 0, 0, 64, 64);
  const d = x.getImageData(0, 0, 64, 64).data;
  let r = 0, g = 0, b = 0, n = 0;
  for (let y = 1; y < 63; y++) for (let k = 1; k < 63; k++) {
    if (k > 2 && k < 61 && y > 2 && y < 61) continue;
    const i = (y * 64 + k) * 4; r += d[i]; g += d[i + 1]; b += d[i + 2]; n++;
  }
  return new THREE.Color(r / n / 255, g / n / 255, b / n / 255).convertSRGBToLinear().multiplyScalar(0.8);
}
// kabartma resmi yoksa: halının deseninden yüzey kabartması (koyu çizgiler çukur)
function normalYap(img) {
  const w = Math.min(1200, img.width), h = Math.round(img.height * w / img.width), c = document.createElement("canvas");
  c.width = w; c.height = h; const x = c.getContext("2d");
  x.filter = "blur(1.6px)"; x.drawImage(img, 0, 0, w, h); x.filter = "none";
  const d = x.getImageData(0, 0, w, h).data, L = new Float32Array(w * h);
  for (let i = 0; i < w * h; i++) L[i] = (0.2126 * d[4 * i] + 0.7152 * d[4 * i + 1] + 0.0722 * d[4 * i + 2]) / 255;
  const o = x.createImageData(w, h), q = o.data, k = 1.3;
  const a = (yy, xx) => L[Math.min(h - 1, Math.max(0, yy)) * w + Math.min(w - 1, Math.max(0, xx))];
  for (let y = 0; y < h; y++) for (let X = 0; X < w; X++) {
    const dx = (a(y - 1, X + 1) + 2 * a(y, X + 1) + a(y + 1, X + 1) - a(y - 1, X - 1) - 2 * a(y, X - 1) - a(y + 1, X - 1)) * k;
    const dy = (a(y + 1, X - 1) + 2 * a(y + 1, X) + a(y + 1, X + 1) - a(y - 1, X - 1) - 2 * a(y - 1, X) - a(y - 1, X + 1)) * k;
    const n = 1 / Math.hypot(dx, dy, 1), i = 4 * (y * w + X);
    q[i] = (-dx * n * 0.5 + 0.5) * 255; q[i + 1] = (dy * n * 0.5 + 0.5) * 255; q[i + 2] = (n * 0.5 + 0.5) * 255; q[i + 3] = 255;
  }
  x.putImageData(o, 0, 0);
  return new THREE.CanvasTexture(c);
}
function haliSekli(en, boy, sekil) {
  const s = new THREE.Shape(), w = en / 2, h = boy / 2;
  if (sekil === "oval") { // atölyenin kestiği oval: yanları düz, uçları yarım daire (en = boy ise daire)
    const u = Math.min(w, h), dx = w - u, dy = h - u;
    if (dx < 1e-4 && dy < 1e-4) s.absarc(0, 0, u, 0, Math.PI * 2, false);
    else if (dy > 0) { s.absarc(0, dy, u, 0, Math.PI, false); s.absarc(0, -dy, u, Math.PI, Math.PI * 2, false); }
    else { s.absarc(dx, 0, u, -Math.PI / 2, Math.PI / 2, false); s.absarc(-dx, 0, u, Math.PI / 2, Math.PI * 1.5, false); }
    return s;
  }
  const r = Math.min(0.03, w, h);
  s.moveTo(-w + r, -h); s.lineTo(w - r, -h); s.quadraticCurveTo(w, -h, w, -h + r);
  s.lineTo(w, h - r); s.quadraticCurveTo(w, h, w - r, h); s.lineTo(-w + r, h); s.quadraticCurveTo(-w, h, -w, h - r);
  s.lineTo(-w, -h + r); s.quadraticCurveTo(-w, -h, -w + r, -h);
  return s;
}

export async function ac(o) {
  if (acik) acik.kapat();
  const kap = kabuk(o);
  const el = (s) => kap.querySelector(s);
  const sahne = el(".sln-sahne"), bekle = el(".sln-bekle");
  let durdu = false, kare = 0;
  const temizlikler = [];
  const kapat = () => {
    if (durdu) return;
    durdu = true; cancelAnimationFrame(kare);
    temizlikler.forEach((f) => { try { f(); } catch (e) { /* */ } });
    kap.remove(); document.body.style.overflow = ""; acik = null;
    if (history.state && history.state.salon) history.back();
    if (o.kapaninca) { try { o.kapaninca(); } catch (e) { /* */ } }
  };
  acik = { kapat };
  document.body.style.overflow = "hidden";
  history.pushState({ salon: 1 }, "");
  // üstte 📷 fotoğraf açıksa geri tuşu yalnız onu kapatır (Chrome'da pencere olayları kayıt sırasıyla çalışır)
  const geri = () => { if (!durdu && !document.querySelector(".fp-kap")) { history.replaceState(null, ""); kapat(); } };
  window.addEventListener("popstate", geri);
  temizlikler.push(() => window.removeEventListener("popstate", geri));
  el(".sln-kapat").addEventListener("click", kapat);
  el("[data-don]").addEventListener("click", kapat);
  const tus = (e) => { if (e.key === "Escape") kapat(); };
  document.addEventListener("keydown", tus);
  temizlikler.push(() => document.removeEventListener("keydown", tus));
  if (!destekli) { bekle.textContent = "Bu cihaz 3B görünümü desteklemiyor."; return; }

  // ---- çizici
  const TEL = matchMedia("(pointer:coarse)").matches || Math.min(screen.width, screen.height) < 700;
  const R = new THREE.WebGLRenderer({ antialias: !TEL, powerPreference: "high-performance" });
  R.setPixelRatio(Math.min(devicePixelRatio || 1, TEL ? 1.5 : 2));
  R.toneMapping = THREE.AgXToneMapping; R.toneMappingExposure = 1;
  R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFSoftShadowMap;
  const cv = R.domElement;
  sahne.insertBefore(cv, sahne.firstChild);
  temizlikler.push(() => { R.dispose(); R.forceContextLoss(); });
  RectAreaLightUniformsLib.init();
  const S = new THREE.Scene(); S.background = new THREE.Color(0x2a241e);
  const pm = new THREE.PMREMGenerator(R);
  const K = new THREE.PerspectiveCamera(62, 1, 0.05, 60);
  const C = new OrbitControls(K, cv);
  C.enableDamping = true; C.dampingFactor = 0.08; C.minDistance = 0.7; C.maxDistance = 4.3; C.maxPolarAngle = 1.42;  // çok alçaktan bakmasın
  C.enablePan = false; C.rotateSpeed = 0.42; C.zoomSpeed = 0.55; C.autoRotateSpeed = 1.2;  // daha sakin (2026-12-15)
  temizlikler.push(() => C.dispose());
  const GORUS = { karsi: { p: [0.9, 1.75, 2.3], t: [0, 0.3, -0.75] }, kanepe: { p: [0, 1.15, -1.6], t: [0, 0.6, 1.8] }, ust: { p: [0, 2.62, 0.08], t: [0, 0, -0.05] } };
  const gorus = (ad) => { const g = GORUS[ad]; K.position.set(...g.p); C.target.set(...g.t); C.update(); };
  const KOMP = new EffectComposer(R, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 }));
  KOMP.addPass(new RenderPass(S, K));
  const AO = new GTAOPass(S, K, 1, 1); AO.blendIntensity = 1;
  AO.updateGtaoMaterial({ radius: 0.45, distanceExponent: 1.5, thickness: 1, scale: 1.1, samples: TEL ? 8 : 16 });
  AO.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: TEL ? 4 : 6, rings: 2, samples: TEL ? 8 : 16 });
  KOMP.addPass(AO);
  const PARLA = new UnrealBloomPass(new THREE.Vector2(256, 256), 0, 0.6, 1.05); KOMP.addPass(PARLA);
  KOMP.addPass(new OutputPass());
  // Renk canlılığı (2026-12-15): gündüz ışığı halıyı ve mobilyayı soluk gösteriyordu; ekranda doygunluk + karşıtlık
  const RENK = new ShaderPass({
    uniforms: { tDiffuse: { value: null }, doy: { value: 1 }, kars: { value: 1 } },
    vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: "uniform sampler2D tDiffuse; uniform float doy; uniform float kars; varying vec2 vUv;" +
      "void main(){ vec4 c = texture2D(tDiffuse, vUv); float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));" +
      "vec3 r = mix(vec3(l), c.rgb, doy); r = (r - 0.5) * kars + 0.5; gl_FragColor = vec4(clamp(r, 0.0, 1.0), c.a); }",
  });
  KOMP.addPass(RENK);
  temizlikler.push(() => KOMP.dispose());
  const notrOrtam = pm.fromScene(new RoomEnvironment(), 0.04).texture;
  const yukleyici = new THREE.TextureLoader();
  const doku = (ad, tx, ty, renkli = true) => {
    const t = yukleyici.load(Y("doku/" + ad)); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(tx, ty); t.anisotropy = 8;
    if (renkli) t.colorSpace = THREE.SRGBColorSpace; return t;
  };
  const ac_ = (hex) => new THREE.Color(hex).multiplyScalar(1 / ORT);

  // ---- oda
  const bolgeler = { duvar: [], zemin: [], perde: [] };
  const duvarMat = () => new THREE.MeshStandardMaterial({ map: doku("boya.jpg", 3, 1.4), normalMap: doku("boya_n.jpg", 3, 1.4, false), normalScale: new THREE.Vector2(0.25, 0.25), roughness: 0.95, color: new THREE.Color("#ECE6DC").multiplyScalar(1 / 0.716) });
  function duvar(w, h, x, y, z, ry) {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), duvarMat()); m.material.userData.asil = "#ECE6DC";
    m.position.set(x, y, z); m.rotation.y = ry; m.receiveShadow = true; m.castShadow = true; m.userData.bolge = "duvar";
    bolgeler.duvar.push(m); S.add(m); return m;
  }
  const TX = W / 3.4, TY = D / 3.4;
  const zeminM = new THREE.Mesh(new THREE.PlaneGeometry(W, D), new THREE.MeshStandardMaterial({ map: doku("balik.jpg", TX, TY), normalMap: doku("balik_n.jpg", TX, TY, false), roughnessMap: doku("balik_p.jpg", TX, TY, false), roughness: 1, envMapIntensity: 0.55, color: ac_("#B58A5A") }));
  zeminM.material.userData.asil = "#B58A5A"; zeminM.rotation.x = -Math.PI / 2; zeminM.receiveShadow = true; zeminM.userData.bolge = "zemin";
  bolgeler.zemin.push(zeminM); S.add(zeminM);
  duvar(W, YUK, 0, YUK / 2, -D / 2, 0); duvar(W, YUK, 0, YUK / 2, D / 2, Math.PI); duvar(D, YUK, W / 2, YUK / 2, 0, -Math.PI / 2);
  const PZ = 1.3, PA = 0.45, PU = 2.45;  // sol duvarda pencere
  duvar(D / 2 - PZ, YUK, -W / 2, YUK / 2, -(PZ + D / 2) / 2, Math.PI / 2); duvar(D / 2 - PZ, YUK, -W / 2, YUK / 2, (PZ + D / 2) / 2, Math.PI / 2);
  duvar(2 * PZ, PA, -W / 2, PA / 2, 0, Math.PI / 2); duvar(2 * PZ, YUK - PU, -W / 2, (YUK + PU) / 2, 0, Math.PI / 2);
  const girinti = new THREE.MeshStandardMaterial({ color: 0xf1ede6, roughness: 0.9 });
  for (const [sx, sy, sz, y, z] of [[0.18, 0.02, 2 * PZ, PA, 0], [0.18, 0.02, 2 * PZ, PU, 0], [0.18, PU - PA, 0.02, (PA + PU) / 2, -PZ], [0.18, PU - PA, 0.02, (PA + PU) / 2, PZ]]) {
    const b = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), girinti); b.position.set(-W / 2 - 0.09, y, z); b.castShadow = b.receiveShadow = true; S.add(b);
  }
  const tavan = new THREE.Mesh(new THREE.PlaneGeometry(W + 0.4, D + 0.4), new THREE.MeshStandardMaterial({ color: 0xf6f3ee, roughness: 1 }));
  tavan.rotation.x = Math.PI / 2; tavan.position.y = YUK; tavan.castShadow = tavan.receiveShadow = true; S.add(tavan);
  const beyazBoya = new THREE.MeshStandardMaterial({ color: 0xf2efe9, roughness: 0.55 });
  for (const [w, x, z, ry] of [[W, 0, -D / 2, 0], [W, 0, D / 2, Math.PI], [D, W / 2, 0, -Math.PI / 2], [D, -W / 2, 0, Math.PI / 2]]) {
    const n = new THREE.Vector3(0, 0, 1).applyAxisAngle(new THREE.Vector3(0, 1, 0), ry);
    if (Math.abs(x + W / 2) > 0.01) { const b = new THREE.Mesh(new THREE.BoxGeometry(w, 0.1, 0.018), beyazBoya); b.position.set(x + n.x * 0.009, 0.05, z + n.z * 0.009); b.rotation.y = ry; b.receiveShadow = true; S.add(b); }
    const k1 = new THREE.Mesh(new THREE.BoxGeometry(w, 0.07, 0.03), beyazBoya), k2 = new THREE.Mesh(new THREE.BoxGeometry(w, 0.03, 0.06), beyazBoya);
    k1.position.set(x + n.x * 0.015, YUK - 0.035, z + n.z * 0.015); k2.position.set(x + n.x * 0.03, YUK - 0.015, z + n.z * 0.03);
    k1.rotation.y = k2.rotation.y = ry; k1.receiveShadow = k2.receiveShadow = true; S.add(k1, k2);
  }
  for (const [w, z] of [[D / 2 - PZ, -(PZ + D / 2) / 2], [D / 2 - PZ, (PZ + D / 2) / 2]]) {
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.018, 0.1, w), beyazBoya); b.position.set(-W / 2 + 0.009, 0.05, z); b.receiveShadow = true; S.add(b);
  }
  const manzaraT = { gun: yukleyici.load(Y("doku/manzara_gun.jpg")), gece: yukleyici.load(Y("doku/manzara_gece.jpg")) };
  for (const t of Object.values(manzaraT)) t.colorSpace = THREE.SRGBColorSpace;
  const manzara = new THREE.Mesh(new THREE.PlaneGeometry(9, 6.2), new THREE.MeshStandardMaterial({ color: 0, emissive: 0xffffff, emissiveMap: manzaraT.gun, emissiveIntensity: 1, roughness: 1 }));
  manzara.position.set(-W / 2 - 3.2, 1.35, 0); manzara.rotation.y = Math.PI / 2; S.add(manzara);
  const cam = new THREE.Mesh(new THREE.PlaneGeometry(2 * PZ, PU - PA), new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.05, metalness: 0, transparent: true, opacity: 0.08, envMapIntensity: 1.4 }));
  cam.position.set(-W / 2 - 0.12, (PA + PU) / 2, 0); cam.rotation.y = Math.PI / 2; S.add(cam);
  const cerceve = new THREE.MeshStandardMaterial({ color: 0x2b2b2b, roughness: 0.45, metalness: 0.4 });
  for (const [sy, sz, y, z] of [[PU - PA, 0.05, (PA + PU) / 2, -PZ + 0.025], [PU - PA, 0.05, (PA + PU) / 2, PZ - 0.025], [PU - PA, 0.035, (PA + PU) / 2, 0], [0.05, 2 * PZ, PA + 0.025, 0], [0.05, 2 * PZ, PU - 0.025, 0], [0.035, 2 * PZ, 1.75, 0]]) {
    const b = new THREE.Mesh(new THREE.BoxGeometry(0.06, sy, sz), cerceve); b.position.set(-W / 2 - 0.12, y, z); b.castShadow = true; S.add(b);
  }
  const perdeMat = new THREE.MeshPhysicalMaterial({ map: doku("keten.jpg", 2, 3), normalMap: doku("keten_n.jpg", 2, 3, false), roughness: 1, sheen: 0.6, sheenRoughness: 0.8, side: THREE.DoubleSide, color: ac_("#E8DFD2") });
  perdeMat.userData.asil = "#E8DFD2";
  for (const z of [-PZ - 0.32, PZ + 0.32]) {
    const g = new THREE.PlaneGeometry(0.78, YUK - 0.1, 64, 8), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i); p.setZ(i, Math.sin(x * 26 + y * 0.4) * 0.04 * (1 - 0.25 * (y / YUK + 0.5))); }
    g.computeVertexNormals();
    const m = new THREE.Mesh(g, perdeMat); m.position.set(-W / 2 + 0.12, (YUK - 0.1) / 2, z); m.rotation.y = Math.PI / 2;
    m.castShadow = true; m.receiveShadow = true; m.userData.bolge = "perde"; bolgeler.perde.push(m); S.add(m);
  }
  { const ray = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 2 * PZ + 1.5, 12), cerceve); ray.rotation.x = Math.PI / 2; ray.position.set(-W / 2 + 0.12, YUK - 0.06, 0); S.add(ray); }
  {
    const tm = new THREE.MeshPhysicalMaterial({ map: doku("keten.jpg", 3, 4), color: 0xffffff, roughness: 1, sheen: 0.4, side: THREE.DoubleSide, transparent: true, opacity: 0.34, depthWrite: false });
    const g = new THREE.PlaneGeometry(2 * PZ + 0.5, YUK - 0.1, 90, 6), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i); p.setZ(i, Math.sin(x * 30) * 0.025 + Math.sin(x * 7.3) * 0.012); }
    g.computeVertexNormals();
    const t = new THREE.Mesh(g, tm); t.position.set(-W / 2 + 0.07, (YUK - 0.1) / 2, 0); t.rotation.y = Math.PI / 2; t.renderOrder = 1; S.add(t);
  }
  {  // duvar tablosu
    const tc = document.createElement("canvas"); tc.width = 384; tc.height = 512; const x = tc.getContext("2d");
    x.fillStyle = "#e7dccb"; x.fillRect(0, 0, 384, 512); x.fillStyle = "#cdb796"; x.beginPath(); x.arc(250, 330, 170, 0, 7); x.fill();
    x.fillStyle = "#e7dccb"; x.beginPath(); x.arc(250, 330, 110, 0, 7); x.fill(); x.fillStyle = "#b89a72"; x.beginPath(); x.arc(90, 140, 90, 0, 7); x.fill();
    x.strokeStyle = "#a88a62"; x.lineWidth = 6; x.beginPath(); x.arc(250, 330, 140, 3.3, 5.6); x.stroke();
    const t = new THREE.CanvasTexture(tc); t.colorSpace = THREE.SRGBColorSpace; const g = new THREE.Group();
    const c = new THREE.Mesh(new THREE.BoxGeometry(0.96, 1.26, 0.04), new THREE.MeshStandardMaterial({ color: 0x5a4330, roughness: 0.6 }));
    const pas = new THREE.Mesh(new THREE.PlaneGeometry(0.88, 1.18), new THREE.MeshStandardMaterial({ color: 0xf4f0e8, roughness: 0.9 })); pas.position.z = 0.0205;
    const r = new THREE.Mesh(new THREE.PlaneGeometry(0.68, 0.96), new THREE.MeshStandardMaterial({ map: t, roughness: 0.9 })); r.position.z = 0.021;
    g.add(c, pas, r); g.traverse((m) => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; } }); g.position.set(0, 1.62, -D / 2 + 0.03); S.add(g);
  }
  // ---- ışık
  const hemi = new THREE.HemisphereLight(0xfff7ee, 0xb59b7f, 0.12); S.add(hemi);
  const gunes = new THREE.DirectionalLight(0xffeccf, 6); gunes.position.set(-7.5, 3.9, 1.6); gunes.castShadow = true;
  gunes.shadow.mapSize.set(TEL ? 1024 : 2048, TEL ? 1024 : 2048);
  Object.assign(gunes.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: 1, far: 18 });
  gunes.shadow.bias = -0.0003; gunes.shadow.normalBias = 0.025; S.add(gunes);
  const pencereIsik = new THREE.RectAreaLight(0xdfe9f6, 3.2, 2 * PZ, PU - PA);
  pencereIsik.position.set(-W / 2 + 0.02, (PA + PU) / 2, 0); pencereIsik.lookAt(0, (PA + PU) / 2, 0); S.add(pencereIsik);
  const spotMat = new THREE.MeshStandardMaterial({ color: 0xf3f0ea, emissive: 0xffd2a0, emissiveIntensity: 0, roughness: 0.4 });
  const tavanIsik = [[-1.3, -0.9], [1.3, -0.9], [-1.3, 1.3], [1.3, 1.3]].map(([x, z]) => {
    const l = new THREE.PointLight(0xffc58a, 0, 6.5, 1.8); l.position.set(x, 2.66, z); S.add(l);
    const s = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.01, 24), spotMat); s.position.set(x, YUK - 0.004, z); S.add(s); return l;
  });
  // odanın kendi ışık yansıması (gündüz)
  const kupRT = new THREE.WebGLCubeRenderTarget(128, { type: THREE.HalfFloatType }); const kupK = new THREE.CubeCamera(0.05, 20, kupRT);
  kupK.position.set(0, 1.25, 0.2); S.add(kupK);
  let ortamRT = null, ortamZaman = 0, zaman = "gun";
  temizlikler.push(() => { kupRT.dispose(); if (ortamRT) ortamRT.dispose(); pm.dispose(); clearTimeout(ortamZaman); });
  function ortamYenile() {
    if (durdu) return;
    if (zaman !== "gun") { S.environment = notrOrtam; return; }
    const g = isaretMat.visible; isaretMat.visible = false;
    S.environment = notrOrtam;  // hep aynı yerden başlasın: her seferinde ilk açılıştaki gündüz görünüşü (2026-12-16)
    for (let i = 0; i < 2; i++) { kupK.update(R, S); const rt = pm.fromCubemap(kupRT.texture); if (ortamRT) ortamRT.dispose(); ortamRT = rt; S.environment = rt.texture; }
    isaretMat.visible = g;
  }
  const ortamSonra = () => { clearTimeout(ortamZaman); ortamZaman = setTimeout(ortamYenile, 350); };

  // ---- eşyalar
  const esyalar = [];
  function esya(id, ad, grup, x, z, ry, parcalar) {
    grup.userData = { esya: true, id, ad, parcalar, baslangic: { x, z, ry } };
    grup.position.set(x, 0, z); grup.rotation.y = ry;
    grup.traverse((m) => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; } });
    S.add(grup); esyalar.push(grup);
    const s = new THREE.Box3().setFromObject(grup).getSize(new THREE.Vector3()); grup.userData.yaricap = Math.max(s.x, s.z) / 2;
  }
  function minder(w, h, d, r, kab = 0.035, on = 0.02) {  // dolgun minder: üstü ve önü kabarık
    const g = new RoundedBoxGeometry(w, h, d, 6, r), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i) / (w / 2), y = p.getY(i) / (h / 2), z = p.getZ(i) / (d / 2);
      const f = Math.max(0, 1 - x * x) * Math.max(0, 1 - z * z), fo = Math.max(0, 1 - x * x) * Math.max(0, 1 - y * y);
      if (y > 0) p.setY(i, p.getY(i) + kab * f * y); if (z > 0) p.setZ(i, p.getZ(i) + on * fo * z);
    }
    g.computeVertexNormals(); return g;
  }
  function kumasMat(ad, tx, renk, ek = {}) {
    const m = new THREE.MeshPhysicalMaterial(Object.assign({ map: doku(ad + ".jpg", tx, tx), normalMap: doku(ad + "_n.jpg", tx, tx, false), roughness: 1, sheen: 0.7, sheenRoughness: 0.75, color: ac_(renk) }, ek));
    m.sheenColor.copy(m.color).multiplyScalar(0.5); return m;
  }
  function kanepe() {
    const g = new THREE.Group(), km = kumasMat("keten", 1.6, "#E3DBCD", { normalScale: new THREE.Vector2(1.1, 1.1) });
    const ym = kumasMat("kadife", 1, "#B9A58C", { roughness: 0.85, sheen: 1, sheenRoughness: 0.4 }); ym.sheenColor.copy(ym.color).multiplyScalar(0.6);
    const ayak = new THREE.MeshStandardMaterial({ color: 0x3b2c20, roughness: 0.45 });
    const k = (geo, x, y, z, m = km) => { const mm = new THREE.Mesh(geo, m); mm.position.set(x, y, z); g.add(mm); return mm; };
    k(new RoundedBoxGeometry(2.3, 0.22, 0.94, 5, 0.06), 0, 0.19, 0);
    for (const x of [-0.53, 0.53]) { k(minder(1.05, 0.18, 0.72, 0.07, 0.03, 0.025), x, 0.385, 0.1); k(minder(1.0, 0.5, 0.2, 0.08, 0.02, 0.035), x, 0.66, -0.33).rotation.x = -0.12; }
    k(new RoundedBoxGeometry(2.24, 0.42, 0.18, 5, 0.07), 0, 0.5, -0.39);
    for (const x of [-1.08, 1.08]) k(minder(0.18, 0.52, 0.94, 0.07, 0.02, 0.01), x, 0.34, 0);
    const y1 = k(minder(0.46, 0.44, 0.14, 0.065, 0, 0.03), -0.7, 0.66, -0.17, ym), y2 = k(minder(0.46, 0.44, 0.14, 0.065, 0, 0.03), 0.7, 0.66, -0.17, ym);
    y1.rotation.set(-0.22, 0.18, 0.06); y2.rotation.set(-0.22, -0.18, -0.06);
    for (const [x, z] of [[-1.08, -0.4], [1.08, -0.4], [-1.08, 0.4], [1.08, 0.4]]) { const a = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.016, 0.08, 12), ayak); a.position.set(x, 0.04, z); g.add(a); }
    const bm = kumasMat("keten", 1, "#A86B4A", { sheen: 0.6 });
    const bel = k(minder(0.5, 0.28, 0.13, 0.06, 0, 0.03), -0.28, 0.6, -0.13, bm); bel.rotation.set(-0.25, 0.05, 0);
    const om = kumasMat("keten", 3, "#8F7B66", { normalScale: new THREE.Vector2(1.6, 1.6), sheen: 0.9, sheenRoughness: 0.6 }); om.sheenColor.copy(om.color).multiplyScalar(0.6);
    for (const [i, dx, dz, ry] of [[0, 0, 0, 0.08], [1, 0.012, -0.01, 0.02]]) { const t = new THREE.Mesh(minder(0.46, 0.045, 0.36, 0.02, 0.01, 0.006), om); t.position.set(0.78 + dx, 0.5 + i * 0.046, 0.12 + dz); t.rotation.y = ry; g.add(t); }
    return { g, parcalar: [{ ad: "Kumaş", mats: [km], k: KUMAS }, { ad: "Yastıklar", mats: [ym], k: KUMAS }, { ad: "Bel yastığı", mats: [bm], k: KUMAS }, { ad: "Örtü", mats: [om], k: KUMAS }] };
  }
  const lambaIsik = new THREE.PointLight(0xffb067, 0, 7, 1.6);
  function lambader() {
    const g = new THREE.Group(), met = new THREE.MeshStandardMaterial({ color: 0x1f1f1f, roughness: 0.3, metalness: 0.85 });
    const ab = new THREE.MeshPhysicalMaterial({ map: doku("keten.jpg", 2, 1), roughness: 1, sheen: 0.5, side: THREE.DoubleSide, color: ac_("#EFE8DC"), emissive: new THREE.Color(0xffc27a), emissiveIntensity: 0, transparent: true, opacity: 0.97 });
    const t = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.02, 40), met); t.position.y = 0.01; g.add(t);
    const d = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1.42, 12), met); d.position.y = 0.72; g.add(d);
    const s = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.23, 0.28, 48, 1, true), ab); s.position.y = 1.5; g.add(s);
    lambaIsik.position.set(0, 1.42, 0); g.add(lambaIsik);
    return { g, parcalar: [{ ad: "Abajur", mats: [ab], k: KUMAS }], ab, s };
  }
  // hazır model: dokuyu griye çevirip renk vermek
  function griDoku(tex) {
    const im = tex.image, w = Math.min(1024, im.width), h = Math.min(1024, im.height), c = document.createElement("canvas"); c.width = w; c.height = h;
    const x = c.getContext("2d"); x.drawImage(im, 0, 0, w, h); const d = x.getImageData(0, 0, w, h), p = d.data; let t = 0;
    for (let i = 0; i < p.length; i += 4) { const l = 0.2126 * p[i] + 0.7152 * p[i + 1] + 0.0722 * p[i + 2]; p[i] = p[i + 1] = p[i + 2] = l; t += l; }
    const k = 204 / (t / (p.length / 4)); for (let i = 0; i < p.length; i += 4) p[i] = p[i + 1] = p[i + 2] = Math.min(255, p[i] * k);
    x.putImageData(d, 0, 0); const n = new THREE.CanvasTexture(c); n.colorSpace = THREE.SRGBColorSpace; n.flipY = tex.flipY;
    n.wrapS = tex.wrapS; n.wrapT = tex.wrapT; n.repeat.copy(tex.repeat); n.offset.copy(tex.offset); return n;
  }
  // maskeli boyama: tek dokulu koltukta yalnız maskedeki bölge (deri / ahşap) boyanır
  let maske = null;
  const maskeYukle = () => new Promise((tamam) => {
    const i = new Image(); i.onload = () => { const c = document.createElement("canvas"); c.width = i.width; c.height = i.height; const x = c.getContext("2d"); x.drawImage(i, 0, 0); maske = x.getImageData(0, 0, i.width, i.height).data; tamam(); };
    i.onerror = () => tamam(); i.src = Y("koltuk_maske.png");
  });
  function maskeliBoya(m) {
    const u = m.userData, im = u.asil.map.image, w = im.width, h = im.height;
    if (!u.kanvas) {
      u.kanvas = document.createElement("canvas"); u.kanvas.width = w; u.kanvas.height = h; const x = u.kanvas.getContext("2d"); x.drawImage(im, 0, 0); u.ham = x.getImageData(0, 0, w, h);
      const o = [0, 0, 0, 0]; for (let i = 0; i < maske.length; i += 4) for (const j of [0, 1]) if (maske[i + j] > 127) { const p = u.ham.data; o[j] += 0.2126 * p[i] + 0.7152 * p[i + 1] + 0.0722 * p[i + 2]; o[j + 2]++; }
      u.orts = [o[0] / o[2], o[1] / o[3]];
      u.tex = new THREE.CanvasTexture(u.kanvas); u.tex.colorSpace = THREE.SRGBColorSpace; u.tex.flipY = u.asil.map.flipY; u.tex.wrapS = u.asil.map.wrapS; u.tex.wrapT = u.asil.map.wrapT;
    }
    const x = u.kanvas.getContext("2d"), cik = new ImageData(new Uint8ClampedArray(u.ham.data), w, h), p = cik.data;
    const tint = u.renk.map((hx) => hx ? { r: parseInt(hx.slice(1, 3), 16) / 255, g: parseInt(hx.slice(3, 5), 16) / 255, b: parseInt(hx.slice(5, 7), 16) / 255 } : null);
    for (let i = 0; i < p.length; i += 4) for (let j = 0; j < 2; j++) {
      const t = tint[j]; if (!t || maske[i + j] <= 127) continue;
      const l = (0.2126 * p[i] + 0.7152 * p[i + 1] + 0.0722 * p[i + 2]) / u.orts[j];
      p[i] = Math.min(255, l * t.r * 255); p[i + 1] = Math.min(255, l * t.g * 255); p[i + 2] = Math.min(255, l * t.b * 255);
    }
    x.putImageData(cik, 0, 0); u.tex.needsUpdate = true; m.map = u.renk.some(Boolean) ? u.tex : u.asil.map; m.needsUpdate = true;
  }
  const gl = new GLTFLoader();
  async function model(kod, olcek = 1) {
    const r = await gl.loadAsync(Y("model/" + kod + ".glb")), m = r.scene; m.scale.setScalar(olcek);
    const b = new THREE.Box3().setFromObject(m), c = b.getCenter(new THREE.Vector3()); m.position.set(-c.x, -b.min.y, -c.z);
    const g = new THREE.Group(); g.add(m); return g;
  }
  function parcaBul(g, adlar, tam = false) {
    const mats = [];
    g.traverse((m) => {
      if (m.isMesh && adlar.some((a) => { const ad = [m.name, m.material.name]; return tam ? ad.includes(a) : ad.some((n) => n && n.includes(a)); })) {
        if (!m.userData.kopya) { m.material = m.material.clone(); m.userData.kopya = true; }
        if (!mats.includes(m.material)) mats.push(m.material);
      }
    });
    return mats;
  }
  function kitaplar() {
    const g = new THREE.Group(), sayfa = new THREE.MeshStandardMaterial({ color: 0xf3eee4, roughness: 0.9 });
    [[0.30, 0.035, 0.23, "#2B3954", 0], [0.27, 0.03, 0.21, "#C9B79C", 0.08], [0.24, 0.028, 0.19, "#6B2932", -0.12]].reduce((y, [w, h, d, r, a]) => {
      const k = new THREE.Group(), c = new THREE.MeshStandardMaterial({ color: r, roughness: 0.6 });
      const kp = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 2, 0.004), c), ic = new THREE.Mesh(new THREE.BoxGeometry(w - 0.012, h - 0.008, d - 0.01), sayfa); ic.position.x = 0.004;
      k.add(kp, ic); k.position.y = y + h / 2; k.rotation.y = a; g.add(k); return y + h;
    }, 0);
    return g;
  }
  function tepsi() {
    const g = new THREE.Group(), m = new THREE.MeshStandardMaterial({ color: 0x5b3b26, roughness: 0.45 });
    const t = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.19, 0.012, 48), m); t.position.y = 0.006;
    const k = new THREE.Mesh(new THREE.TorusGeometry(0.195, 0.008, 8, 48), m); k.rotation.x = Math.PI / 2; k.position.y = 0.016; g.add(t, k); return g;
  }

  // ---- halı
  const ilkBilgi = o.bilgi || null;
  let haliM = null, haliBilgi = null, haliIstek = 0;
  const haliDur = { x: 0, z: -0.45, a: 0 };
  const haliYan = new THREE.MeshStandardMaterial({ color: 0x3a322b, roughness: 0.9 });
  temizlikler.push(() => { if (haliM) { haliM.geometry.dispose(); haliM.material[0].map?.dispose(); haliM.material[0].normalMap?.dispose(); haliM.material[0].bumpMap?.dispose(); } });
  // salonda halı Tasarla önizlemesiyle aynı boyda (700) istenir: sunucuda çizim ortak, 1200'e göre ~3,5× hızlı
  // (2026-12-18, 11. iş; b'yi tanımayan adresler yok sayar)
  const boyla = (u) => u ? u + (u.includes("?") ? "&" : "?") + "b=700" : u;
  async function haliYukle(olcu) {
    const benim = ++haliIstek;
    const kaynak = o.hali(olcu);
    if (haliM) bilgi("Halı çiziliyor…", 0);
    haliMesgul = true;
    let y, k = null;
    try {
      // sırayla: yüzey çizilince kabartma sunucuda hazırdan gelir (aynı anda istenince halı iki kez çiziliyordu)
      y = await resimAl(boyla(kaynak.yuzey));
      if (durdu || benim !== haliIstek) return;
      k = kaynak.kabartma ? await resimAl(boyla(kaynak.kabartma)).catch(() => null) : null;
    } catch (e) { if (benim === haliIstek) bilgi("Halı resmi alınamadı. Bağlantıyı kontrol edin."); throw e; }
    finally { if (benim === haliIstek) { haliMesgul = false; setTimeout(desenIlerle, 0); } }
    if (durdu || benim !== haliIstek) return;
    const b = Object.assign({ en: 160, boy: 230, sekil: "dikdortgen" }, ilkBilgi || {}, y.bilgi || {}, olcu && !y.bilgi ? olcu : {});
    if (b.sekil !== "oval") b.sekil = "dikdortgen";
    haliBilgi = b;
    const en = b.en / 100, boy = b.boy / 100, kalin = Math.min(0.03, Math.max(0.012, (b.kalinlik || 1.4) / 100));
    const ust = new THREE.Texture(y.resim); ust.colorSpace = THREE.SRGBColorSpace; ust.anisotropy = 8;
    ust.repeat.set(1 / en, 1 / boy); ust.offset.set(0.5, 0.5); ust.needsUpdate = true;
    const mat = new THREE.MeshPhysicalMaterial({ map: ust, roughness: 0.74, metalness: 0.02, sheen: 0.35, sheenRoughness: 0.6, sheenColor: new THREE.Color(0.35, 0.33, 0.3) });
    if (k) { const kd = new THREE.Texture(k.resim); kd.repeat.copy(ust.repeat); kd.offset.copy(ust.offset); kd.needsUpdate = true; mat.bumpMap = kd; mat.bumpScale = 1.6; }
    else { const n = normalYap(y.resim); n.repeat.copy(ust.repeat); n.offset.copy(ust.offset); mat.normalMap = n; mat.normalScale = new THREE.Vector2(0.45, 0.45); }
    haliYan.color.copy(kenarRengi(y.resim));
    const pah = Math.min(0.005, kalin * 0.35);
    const geo = new THREE.ExtrudeGeometry(haliSekli(en, boy, b.sekil), { depth: kalin - 2 * pah, bevelEnabled: true, bevelThickness: pah, bevelSize: pah * 0.8, bevelSegments: 3, curveSegments: b.sekil === "oval" ? 96 : 6 });
    if (!haliM) {
      haliM = new THREE.Mesh(geo, [mat, haliYan]); haliM.rotation.order = "YXZ"; haliM.rotation.x = -Math.PI / 2;
      haliM.castShadow = true; haliM.receiveShadow = true; haliM.userData.hali = true; S.add(haliM);
    } else {
      haliM.geometry.dispose(); const eski = haliM.material[0]; eski.map?.dispose(); eski.normalMap?.dispose(); eski.bumpMap?.dispose(); eski.dispose();
      haliM.geometry = geo; haliM.material = [mat, haliYan];
    }
    haliM.position.set(haliDur.x, pah, haliDur.z); haliYerlestir();
    const yazi = `${Math.round(b.en)} × ${Math.round(b.boy)} cm`;
    bilgi(o.not ? `${yazi} · ${o.not}` : yazi, 3500);
    if (secili.tur === "hali") panelCiz();
    halka(); ortamSonra();
  }
  // seçili halı / eşya için görüntünün üstünde ↺ ↻ (döndürmek için panele inmek gerekmesin)
  function donDugme() {
    const k = el(".sln-don"), acik = isaretli && (secili.tur === "hali" || secili.tur === "esya");
    k.hidden = !acik;
    if (acik) k.querySelector("span").textContent = secili.tur === "hali" ? "Halı" : (esyalar.find((e) => e.userData.id === secili.id) || { userData: { ad: "" } }).userData.ad;
  }
  function dondur(a) {
    if (secili.tur === "hali") { haliDur.a = a === 0 ? 0 : haliDur.a + a; haliYerlestir(); }
    else { const m = esyalar.find((x) => x.userData.id === secili.id); if (m) m.rotation.y -= a * Math.PI / 180; kutulariBoz(); }
    ortamSonra();
  }
  el(".sln-don").addEventListener("click", (e) => { const b = e.target.closest("[data-don-a]"); if (b) dondur(+b.dataset.donA); });
  function haliYerlestir() { if (haliM) haliM.rotation.y = Math.PI / 2 - haliDur.a * Math.PI / 180; if (typeof halka === "function") halka(); }

  // ---- seçim halkası
  // seçim işareti (2026-12-15): eşyada ayak izi kadar ince altın halka, halıda kenarını saran ince çerçeve
  const isaretMat = new THREE.MeshBasicMaterial({ color: 0xe0b85c, transparent: true, opacity: 0.95, depthWrite: false });
  const halkaM = new THREE.Mesh(new THREE.RingGeometry(0.94, 1, 96), isaretMat);
  halkaM.rotation.x = -Math.PI / 2; halkaM.position.y = 0.006; halkaM.renderOrder = 2; S.add(halkaM);
  const cerceveM = new THREE.Mesh(new THREE.BufferGeometry(), isaretMat);
  cerceveM.rotation.order = "YXZ"; cerceveM.rotation.x = -Math.PI / 2; cerceveM.position.y = 0.004; cerceveM.renderOrder = 2; S.add(cerceveM);
  let cerceveOlcu = "";
  let secili = { tur: "hali" }, isaretli = false;  // isaretli: kullanıcı seçti → işaret görünür, sürüklenebilir
  function halka() {
    halkaM.visible = false; cerceveM.visible = false;
    if (!isaretli) return;
    if (secili.tur === "hali" && haliM && haliBilgi) {
      const en = haliBilgi.en / 100, boy = haliBilgi.boy / 100, anahtar = `${en}x${boy}x${haliBilgi.sekil}`;
      if (anahtar !== cerceveOlcu) {
        const dis = haliSekli(en + 0.13, boy + 0.13, haliBilgi.sekil), ic = haliSekli(en + 0.03, boy + 0.03, haliBilgi.sekil);
        dis.holes.push(new THREE.Path(ic.getPoints(96))); cerceveM.geometry.dispose(); cerceveM.geometry = new THREE.ShapeGeometry(dis, 48); cerceveOlcu = anahtar;
      }
      cerceveM.visible = true; cerceveM.position.x = haliM.position.x; cerceveM.position.z = haliM.position.z; cerceveM.rotation.y = haliM.rotation.y;
    } else if (secili.tur === "esya") {
      const m = esyalar.find((e) => e.userData.id === secili.id);
      if (m) { halkaM.visible = true; halkaM.position.x = m.position.x; halkaM.position.z = m.position.z; halkaM.scale.setScalar(m.userData.yaricap + 0.04); }
    }
    donDugme();
  }
  // ---- gündüz / akşam
  let sarkit = null, lamba = null;
  function zamanSec(z, hemen) {
    zaman = z; const g = z === "gun";
    kap.querySelectorAll("[data-zaman]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.zaman === z));
    gunes.intensity = g ? 6 : 0; hemi.intensity = g ? 0.1 : 0.05; hemi.color.set(g ? 0xfff7ee : 0x8090b0); pencereIsik.intensity = g ? 2.4 : 0;
    // gündüz: Neutral ton eşleme + biraz doygunluk/karşıtlık (AgX soluk gösteriyordu, 2026-12-15); akşam aynı
    S.environmentIntensity = g ? 0.9 : 0.08; R.toneMapping = g ? THREE.NeutralToneMapping : THREE.ACESFilmicToneMapping; R.toneMappingExposure = g ? 0.98 : 1.15; PARLA.strength = g ? 0 : 0.32;
    RENK.uniforms.doy.value = g ? 1.12 : 1; RENK.uniforms.kars.value = g ? 1.05 : 1;
    // akşamdan gündüze geçerken önce açık görünüp sonra koyulaşıyordu (2026-12-16): yansıma gecikmeyle hesaplanırken
    // akşamın düz ortam ışığı gündüz gücüyle kalıyordu → son gündüz yansıması hemen, yenisi de hemen hesaplanır
    S.environment = g ? (ortamRT ? ortamRT.texture : notrOrtam) : notrOrtam;
    if (sarkit) { sarkit.isik.intensity = g ? 0 : 2.2; sarkit.cam.forEach((m) => { m.emissiveIntensity = g ? 0 : 1.6; }); }
    manzara.material.emissiveMap = g ? manzaraT.gun : manzaraT.gece; manzara.material.emissiveIntensity = g ? 1 : 0.8; manzara.material.needsUpdate = true;
    lambaIsik.intensity = g ? 0 : 6; tavanIsik.forEach((l) => { l.intensity = g ? 0 : 1.5; }); spotMat.emissiveIntensity = g ? 0 : 3;
    if (lamba) lamba.ab.emissiveIntensity = g ? 0 : 0.9;
    if (hemen) { clearTimeout(ortamZaman); ortamYenile(); } else ortamSonra();
  }
  // ---- dokunma: eşya / halı sürükleme, duvar-parke-perde seçme
  const ray = new THREE.Raycaster(), fare = new THREE.Vector2(), zeminDuz = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  let surukle = null, basla = null;
  const isin = (e) => {
    const r = cv.getBoundingClientRect(); fare.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1);
    ray.setFromCamera(fare, K);
  };
  const zeminNokta = () => { const p = new THREE.Vector3(); return ray.ray.intersectPlane(zeminDuz, p) ? p : null; };
  const esyaVur = () => {
    for (const h of ray.intersectObjects([...esyalar, ...(haliM ? [haliM] : [])], true)) {
      let m = h.object; while (m && !m.userData.esya && !m.userData.hali) m = m.parent;
      if (!m || (m.userData.saydam || 1) < 0.6) continue;  // kameranın önünde saydamlaşan eşya dokunuşu engellemez
      return { m, nokta: h.point };
    }
    return null;
  };
  // dokunma (2026-12-15, kullanım kolaylığı): kısa dokunuş seçer; yalnız SEÇİLİ eşya / halı sürüklenir, başka yerden
  // kaydırmak odayı çevirir. Taşıma parmağın ekrandaki hareketine göre, eşyanın uzaklığıyla orantılı (zemine bakış
  // açısı yatıkken bile sıçramaz; abajurdan tutulan lambader karşı köşeye gitmez).
  const seciliMi = (m) => isaretli && (m.userData.hali ? secili.tur === "hali" : secili.tur === "esya" && secili.id === m.userData.id);
  const seciliNesne = () => !isaretli ? null : secili.tur === "hali" ? haliM
    : secili.tur === "esya" ? esyalar.find((e) => e.userData.id === secili.id) || null : null;
  // seçili eşya / halı tutulabilir mi (2026-12-17, iPhone): parmak EKRANDA seçili şeyin üstündeyse tutulur — halının
  // üstünde sehpa olsa da halı, ince ayaklı koltukta boşluğa denk gelse de koltuk. Halıda dört köşesinin ekrandaki
  // dörtgeni (10 cm pay), eşyada kutusunun ekrandaki dikdörtgeni (14 px pay).
  const kutuB = new THREE.Box3(), _v = new THREE.Vector3(), Y_EKSEN = new THREE.Vector3(0, 1, 0);
  const ekranda = (v) => { v.project(K); const r = cv.getBoundingClientRect(); return [r.left + (v.x + 1) / 2 * r.width, r.top + (1 - v.y) / 2 * r.height]; };
  const dortgenIci = (x, y, k) => {  // k: ekranda dışbükey dörtgen köşeleri (sırayla)
    let isaret = 0;
    for (let i = 0; i < k.length; i++) {
      const [x1, y1] = k[i], [x2, y2] = k[(i + 1) % k.length], c = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1);
      if (c !== 0) { if (isaret && Math.sign(c) !== isaret) return false; isaret = Math.sign(c); }
    }
    return true;
  };
  const seciliTut = (e) => {
    const m = seciliNesne(); if (!m) return null;
    const vur = ray.intersectObjects([m], true)[0];
    if (vur) return { m, nokta: vur.point };
    if (m.userData.hali) {
      if (!haliBilgi) return null;
      const yen = haliBilgi.en / 200 + 0.1, yboy = haliBilgi.boy / 200 + 0.1;
      const kose = [[-yen, -yboy], [yen, -yboy], [yen, yboy], [-yen, yboy]].map(([a, c]) =>
        ekranda(_v.set(a, 0, -c).applyAxisAngle(Y_EKSEN, m.rotation.y).add(m.position).setY(0)));
      return dortgenIci(e.clientX, e.clientY, kose) ? { m, nokta: m.position.clone().setY(0) } : null;
    }
    kutuB.setFromObject(m);
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const xx of [kutuB.min.x, kutuB.max.x]) for (const yy of [kutuB.min.y, kutuB.max.y]) for (const zz of [kutuB.min.z, kutuB.max.z]) {
      const [sx, sy] = ekranda(_v.set(xx, yy, zz)); x0 = Math.min(x0, sx); x1 = Math.max(x1, sx); y0 = Math.min(y0, sy); y1 = Math.max(y1, sy);
    }
    const pay = 14;
    return e.clientX >= x0 - pay && e.clientX <= x1 + pay && e.clientY >= y0 - pay && e.clientY <= y1 + pay
      ? { m, nokta: m.position.clone() } : null;
  };
  const sagY = new THREE.Vector3(), ileriY = new THREE.Vector3();
  // ekrandaki parmaklar tek tek izlenir (2026-12-17): eskiden sayaçtı; iPhone'da bir parmağın kalkışı kaçınca sayaç takılı
  // kalıyor, sonraki her dokunuş 'iki parmak' sayılıp taşıma hiç başlamıyordu. İlk parmak (isPrimary) eski kayıtları siler.
  const parmaklar = new Set();
  const parmakBirak = (e) => { if (e) parmaklar.delete(e.pointerId); };
  cv.addEventListener("pointerdown", (e) => {
    if (e.isPrimary) parmaklar.clear();
    parmaklar.add(e.pointerId);
    basla = parmaklar.size === 1 ? { x: e.clientX, y: e.clientY } : null;
    if (parmaklar.size > 1) { if (surukle) { surukle = null; C.enabled = true; } return; }  // iki parmak: yakınlaştırma
    isin(e); const h = seciliTut(e); if (!h) return;
    K.getWorldDirection(ileriY); ileriY.y = 0; ileriY.normalize(); sagY.set(-ileriY.z, 0, ileriY.x);
    // 1 piksel ≈ eşyanın uzaklığında ekranın kapsadığı yükseklik / ekran yüksekliği
    const uzak = K.position.distanceTo(h.nokta), olcek = uzak * 2 * Math.tan(K.fov * Math.PI / 360) / cv.clientHeight;
    surukle = { m: h.m, x0: e.clientX, y0: e.clientY, px: h.m.position.x, pz: h.m.position.z, olcek };
    C.enabled = false;
    try { cv.setPointerCapture(e.pointerId); } catch (_) { /* bazı tarayıcılar dokunmada yakalamayı kendisi yapar */ }
  }, true);
  cv.addEventListener("pointermove", (e) => {
    if (!surukle) return;
    const m = surukle.m, r = m.userData.hali ? 0.3 : m.userData.yaricap * 0.7, s_ = surukle.olcek;
    const sag = (e.clientX - surukle.x0) * s_, ileri = -(e.clientY - surukle.y0) * s_ * 1.3;
    let x = surukle.px + sagY.x * sag + ileriY.x * ileri, z = surukle.pz + sagY.z * sag + ileriY.z * ileri;
    x = Math.max(-W / 2 + r, Math.min(W / 2 - r, x)); z = Math.max(-D / 2 + r, Math.min(D / 2 - r, z));
    m.position.x = x; m.position.z = z; if (m.userData.hali) { haliDur.x = x; haliDur.z = z; } halka();
  });
  const birak = (e) => {
    parmakBirak(e);
    if (surukle) { surukle = null; C.enabled = true; kutulariBoz(); ortamSonra(); }
    else if (basla && e && Math.hypot(e.clientX - basla.x, e.clientY - basla.y) < 8) {
      isin(e); const h = esyaVur();
      if (h) sec(h.m.userData.hali ? { tur: "hali" } : { tur: "esya", id: h.m.userData.id });
      else {
        const b = ray.intersectObjects([...bolgeler.duvar, ...bolgeler.zemin, ...bolgeler.perde], false)[0];
        if (b) sec({ tur: "bolge", id: b.object.userData.bolge });
      }
    }
    basla = null;
  };
  cv.addEventListener("pointerup", birak);
  const iptal = (e) => { parmakBirak(e); if (surukle) { surukle = null; C.enabled = true; kutulariBoz(); } basla = null; };
  cv.addEventListener("pointercancel", iptal);
  cv.addEventListener("lostpointercapture", (e) => { if (surukle) iptal(e); });

  // ---- panel
  const BOLGE = { duvar: { ad: "Duvar", k: DUVAR, ort: 0.716 }, zemin: { ad: "Parke", k: PARKE, ort: ORT }, perde: { ad: "Perde", k: KUMAS, ort: ORT } };
  const renkler = {};
  let secimListesi = [];
  const kartela = (liste, anahtar) => {
    const simdi = renkler[anahtar];
    return `<div class="sln-kartela"><button type="button" class="sln-renk asil" data-r="" data-k="${anahtar}" aria-pressed="${!simdi}"><i></i>Asıl</button>${liste.map(([a, h]) => `<button type="button" class="sln-renk" data-r="${h}" data-k="${anahtar}" aria-pressed="${simdi === h}"><i style="background:${h}"></i>${esc(a)}</button>`).join("")}</div>`;
  };
  function sec(v) {
    const yeni = v.tur !== "bolge" && !(isaretli && secili.tur === v.tur && secili.id === v.id);
    secili = v; isaretli = v.tur !== "bolge"; halka(); panelCiz();
    if (yeni) bilgi("Seçildi · sürükleyerek taşıyın, ↺ ↻ ile döndürün", 2600);
  }
  function haliPaneli() {
    const b = haliBilgi || ilkBilgi || { en: 160, boy: 230 };
    let h = `<h2>Halı</h2><p class="sln-alt-yazi">Halıya bir kez dokunup seçin, sonra sürükleyerek taşıyın; ↺ ↻ ile döndürün.</p>`;
    secimListesi = o.secimler ? (o.secimler() || []) : [];
    secimListesi.forEach((g, gi) => {
      h += `<h3>${esc(g.baslik)}<small>${esc(g.ad || "")}</small></h3>`;
      if (g.tur === "secici") h += `<div class="sln-satir">${g.liste.map((s, i) => `<button type="button" class="sln-cip" data-secim="${gi}:${i}" aria-pressed="${!!s.secili}">${esc(s.ad)}</button>`).join("")}</div>`;
      else if (g.tur === "desen") h += `<div class="sln-desen">${g.liste.map((s, i) => `<button type="button" data-secim="${gi}:${i}" data-desen="${esc(s.ad)}" aria-pressed="${!!s.secili}">${s.resim ? `<img data-src="${esc(s.resim)}" alt="">` : ""}<span>${esc(s.ad)}</span></button>`).join("")}</div>`;
      else h += `<div class="sln-yuvarlak">${g.liste.map((s, i) => `<button type="button" data-secim="${gi}:${i}" aria-pressed="${!!s.secili}" title="${esc(s.ad)}" aria-label="${esc(s.ad)}" style="background-image:${esc(s.arka || "none")}"></button>`).join("")}</div>`;
    });
    if (o.olcuDegisir) {
      const yuvarlak = b.sekil === "oval" && Math.round(b.en) === Math.round(b.boy);
      const liste = (yuvarlak ? YUVARLAK : OLCULER).slice();
      if (!liste.some(([e, y]) => e === Math.round(b.en) && y === Math.round(b.boy))) liste.push([Math.round(b.en), Math.round(b.boy)]);
      liste.sort((a, c) => a[0] * a[1] - c[0] * c[1]);
      h += `<h3>Ölçü<small>${Math.round(b.en)} × ${Math.round(b.boy)} cm</small></h3><div class="sln-satir">${liste.map(([e, y]) => `<button type="button" class="sln-cip" data-olcu="${e}x${y}" aria-pressed="${e === Math.round(b.en) && y === Math.round(b.boy)}">${yuvarlak ? "Ø" + e : `${e} × ${y}`}</button>`).join("")}</div>`;
    } else {
      h += `<h3>Ölçü<small>${Math.round(b.en)} × ${Math.round(b.boy)} cm</small></h3>`;
    }
    h += `<h3>Döndür</h3><div class="sln-satir"><button type="button" class="sln-cip" data-a="-15">↺ 15°</button><button type="button" class="sln-cip" data-a="15">↻ 15°</button><button type="button" class="sln-cip" data-a="90">↻ 90°</button><button type="button" class="sln-cip" data-a="0">Düz</button></div>`;
    return h;
  }
  // desen kutuları sırayla (aynı anda 2) ve halı çizilirken beklerler: halıyla aynı işlemciyi paylaşıp onu
  // geciktiriyorlardı (2026-12-18, 11. iş; sunucuda 12 kutu aynı anda iniyordu)
  let haliMesgul = false, desenKuyruk = [], desenCalisan = 0;
  function desenSirala(im, hedef) {
    im.dataset.hedef = hedef;
    desenKuyruk = desenKuyruk.filter((x) => x.im !== im);
    desenKuyruk.push({ im, hedef });
    desenIlerle();
  }
  function desenIlerle() {
    while (!durdu && !haliMesgul && desenCalisan < 2 && desenKuyruk.length) {
      const { im, hedef } = desenKuyruk.shift();
      if (im.dataset.hedef !== hedef || !im.isConnected) continue;
      desenCalisan++;
      const on = new Image();
      const bitti = (tamam) => { desenCalisan--; if (tamam && im.dataset.hedef === hedef) im.src = hedef; desenIlerle(); };
      on.onload = () => bitti(true); on.onerror = () => bitti(false);
      on.src = hedef;
    }
  }
  function panelCiz() {
    el(".sln-bolumler").innerHTML = [["hali", "Halı"], ...esyalar.map((m) => ["esya:" + m.userData.id, m.userData.ad]), ...Object.entries(BOLGE).map(([k, b]) => ["bolge:" + k, b.ad])]
      .map(([k, a]) => { const [t, id] = k.split(":"); return `<button type="button" class="sln-cip" data-sec="${k}" aria-pressed="${secili.tur === t && (!id || secili.id === id)}">${esc(a)}</button>`; }).join("");
    let h = "";
    const don = `<h3>Döndür</h3><div class="sln-satir"><button type="button" class="sln-cip" data-a="-15">↺ 15°</button><button type="button" class="sln-cip" data-a="15">↻ 15°</button><button type="button" class="sln-cip" data-a="90">↻ 90°</button></div>`;
    if (secili.tur === "hali") h = haliPaneli();
    else if (secili.tur === "esya") {
      const m = esyalar.find((e) => e.userData.id === secili.id), u = m.userData;
      h = `<h2>${esc(u.ad)}</h2><p class="sln-alt-yazi">Bir kez dokunup seçin, sonra sürükleyerek taşıyın; ↺ ↻ ile döndürün.</p>${don}`;
      u.parcalar.forEach((p, i) => { h += `<h3>${esc(p.ad)}</h3>${kartela(p.k, "p:" + u.id + ":" + i)}`; });
      h += `<div class="sln-satir" style="margin-top:12px"><button type="button" class="sln-cip" data-yer="${u.id}">Yerine koy</button></div>`;
    } else { const b = BOLGE[secili.id]; h = `<h2>${esc(b.ad)}</h2><p class="sln-alt-yazi">Rengi seçin; dokusu ve ışığı kalır.</p>${kartela(b.k, "b:" + secili.id)}`; }
    // desen kutuları yeniden kurulurken resimler sıfırdan inmesin (2026-12-18): eski <img> aynı desenin yerine geri
    // konur; renk değiştiyse yeni resim arkada indirilir, hazır olunca yerine geçer (Tasarla'daki gibi)
    const eskiler = {};
    el(".sln-secim").querySelectorAll("[data-desen] img").forEach((im) => { eskiler[im.closest("[data-desen]").dataset.desen] = im; });
    el(".sln-secim").innerHTML = h;
    el(".sln-secim").querySelectorAll("[data-desen] img[data-src]").forEach((yeni) => {
      const hedef = yeni.dataset.src, eski = eskiler[yeni.closest("[data-desen]").dataset.desen];
      if (!eski) { desenSirala(yeni, hedef); return; }
      yeni.replaceWith(eski);
      if (eski.dataset.hedef === hedef || eski.src === hedef) return;
      desenSirala(eski, hedef);
    });
  }
  function renkUygula(anahtar, hex) {
    renkler[anahtar] = hex || null; const p = anahtar.split(":");
    if (p[0] === "b") {
      const b = BOLGE[p[1]];
      for (const m of bolgeler[p[1]]) { m.material.color.copy(ac_(hex || m.material.userData.asil || "#fff").multiplyScalar(ORT / b.ort)); if (m.material.sheen) m.material.sheenColor.copy(m.material.color).multiplyScalar(0.5); }
      ortamSonra(); return;
    }
    const es = esyalar.find((e) => e.userData.id === p[1]), pr = es.userData.parcalar[+p[2]];
    for (const m of pr.mats) {
      if (!m.userData.asil) m.userData.asil = { map: m.map, color: m.color.clone() };
      if (pr.maske !== undefined) { if (!maske) continue; m.userData.renk = m.userData.renk || [null, null]; m.userData.renk[pr.maske] = hex || null; maskeliBoya(m); continue; }
      if (!hex) { m.map = m.userData.asil.map; m.color.copy(m.userData.asil.color); }
      else { if (pr.gltf && m.userData.asil.map) { if (!m.userData.gri) m.userData.gri = griDoku(m.userData.asil.map); m.map = m.userData.gri; } m.color.copy(ac_(hex)); }
      if (m.sheen) m.sheenColor.copy(m.color).multiplyScalar(0.5); m.needsUpdate = true;
    }
    ortamSonra();
  }
  let secimZaman = 0;
  el(".sln-panel").addEventListener("click", (e) => {
    const t = e.target.closest("button"); if (!t) return; const d = t.dataset;
    if (d.zaman) { zamanSec(d.zaman, true); return; }
    if (d.sifirla !== undefined) {
      for (const k of Object.keys(renkler)) renkUygula(k, "");
      for (const m of esyalar) { const b = m.userData.baslangic; m.position.set(b.x, 0, b.z); m.rotation.y = b.ry; }
      Object.assign(haliDur, { x: 0, z: -0.45, a: 0 }); if (haliM) { haliM.position.x = 0; haliM.position.z = -0.45; haliYerlestir(); }
      kutulariBoz(); secili = { tur: "hali" }; isaretli = false; zamanSec("gun"); gorus("karsi"); halka(); panelCiz(); return;
    }
    if (d.siparis !== undefined) { const b = haliBilgi; kapat(); o.siparis(b ? { en: Math.round(b.en), boy: Math.round(b.boy) } : null); return; }
    if (d.sec) { const [a, id] = d.sec.split(":"); sec(id ? { tur: a, id } : { tur: a }); return; }
    if (d.secim) {
      const [gi, i] = d.secim.split(":").map(Number), s = secimListesi[gi] && secimListesi[gi].liste[i];
      if (!s) return;
      s.sec();
      if (secimListesi[gi].yenidenCiz) { panelCiz(); return; }
      haliMesgul = true;  // 300 ms sonra halı çizilecek: desen kutuları o bitince  // ör. Dış / İç bordür: halı değişmez, seçimler o bordüre göre kurulur
      t.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === t));
      clearTimeout(secimZaman); secimZaman = setTimeout(() => { haliYukle(null).catch(() => {}); }, 300);
      return;
    }
    if (d.olcu) { const [en, boy] = d.olcu.split("x").map(Number); t.parentElement.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === t)); haliYukle({ en, boy }).catch(() => {}); return; }
    if (d.a !== undefined) {
      dondur(+d.a); return;
    }
    if (d.yer) { const m = esyalar.find((x) => x.userData.id === d.yer), b = m.userData.baslangic; m.position.set(b.x, 0, b.z); m.rotation.y = b.ry; kutulariBoz(); halka(); ortamSonra(); return; }
    if (d.k) { renkUygula(d.k, d.r); panelCiz(); }
  });
  kap.querySelectorAll("[data-gor]").forEach((b) => b.addEventListener("click", () => {
    const g = b.dataset.gor;
    if (g === "don") { C.autoRotate = !C.autoRotate; b.setAttribute("aria-pressed", C.autoRotate); return; }
    gorus(g); kap.querySelectorAll("[data-gor]").forEach((x) => { if (x.dataset.gor !== "don") x.setAttribute("aria-pressed", x === b); });
  }));
  // ---- bilgi yazısı
  let bilgiZaman = 0;
  function bilgi(y, sure = 2600) {
    const k = el(".sln-bilgi"); k.hidden = false; k.innerHTML = `<span>${esc(y)}</span>`;
    clearTimeout(bilgiZaman); if (sure) bilgiZaman = setTimeout(() => { k.hidden = true; }, sure);
  }
  // ---- 📷 fotoğraf: o anki görüntü büyük boyda → Paylaş / Kaydet
  el("[data-foto]").addEventListener("click", async (e) => {
    const d = e.currentTarget; d.disabled = true;
    const pr = R.getPixelRatio(), w = sahne.clientWidth, h = sahne.clientHeight, g = isaretMat.visible;
    try {
      isaretMat.visible = false;
      R.setPixelRatio(Math.min(3, Math.max(pr, 2400 / Math.max(w, h)))); boyutla();
      KOMP.render();
      const blob = await new Promise((tamam) => cv.toBlob(tamam, "image/jpeg", 0.92));
      R.setPixelRatio(pr); boyutla(); isaretMat.visible = g;
      if (!blob) throw new Error("boş");
      const m = await import("./foto_paylas.js?v=2");
      await m.paylas(blob, "bienna_salon.jpg");
    } catch (h) { bilgi("Fotoğraf alınamadı"); }
    finally { R.setPixelRatio(pr); boyutla(); isaretMat.visible = g; d.disabled = false; }
  });
  // ---- boyut + döngü
  function boyutla() {
    const w = sahne.clientWidth, h = sahne.clientHeight; if (!w || !h) return;
    R.setSize(w, h, false); KOMP.setPixelRatio(R.getPixelRatio()); KOMP.setSize(w, h);
    K.aspect = w / h; K.fov = w / h < 1 ? 80 : 62; K.updateProjectionMatrix();
  }
  const izle = new ResizeObserver(boyutla); izle.observe(sahne); temizlikler.push(() => izle.disconnect());
  // eşya kutuları (kamera çarpışması için); eşya taşınınca / dönünce yeniden hesaplanır
  let kutular = null;
  const kutulariBoz = () => { kutular = null; };
  const isinK = new THREE.Ray(), kNokta = new THREE.Vector3(), kYon = new THREE.Vector3();
  const SAYDAMLASIR = new Set(["kanepe", "koltuk", "dolap"]);
  // eşya saydamlığı: malzemelerin asıl ayarı saklanır, opaklık yumuşakça değişir
  function saydamYap(e, o) {
    if (!e.userData.mats) {
      const mats = new Set(); e.traverse((m) => { if (m.isMesh) (Array.isArray(m.material) ? m.material : [m.material]).forEach((x) => mats.add(x)); });
      e.userData.mats = [...mats].map((x) => ({ x, t: x.transparent, o: x.opacity, d: x.depthWrite }));
    }
    for (const a of e.userData.mats) {
      if (o >= 0.99) { a.x.transparent = a.t; a.x.opacity = a.o; a.x.depthWrite = a.d; }
      else { a.x.transparent = true; a.x.opacity = a.o * o; a.x.depthWrite = false; }
      a.x.needsUpdate = true;
    }
    e.traverse((m) => { if (m.isMesh) m.castShadow = o > 0.6; });
  }
  function kameraCarpisma() {
    // kamera ile bakılan nokta arasındaki (ya da kameranın içinde kaldığı) eşya yarı saydam olur; kamera yerinden oynamaz
    if (!kutular) kutular = esyalar.map((e) => new THREE.Box3().setFromObject(e).expandByScalar(0.06));
    kYon.subVectors(K.position, C.target); const d = kYon.length(); if (d < 0.01) return;
    kYon.divideScalar(d); isinK.set(C.target, kYon);
    esyalar.forEach((e, i) => {
      // 2026-12-17 (kullanıcı): yalnız büyük eşyalar (kanepe, deri koltuk, dolap) saydamlaşır; sehpa, bitki, lambader… hep görünür
      if (!SAYDAMLASIR.has(e.userData.id)) return;
      const b = kutular[i];
      const engel = !b.containsPoint(C.target) && (b.containsPoint(K.position)
        || (isinK.intersectBox(b, kNokta) && kNokta.distanceTo(C.target) < d));
      const hedef = engel ? 0.22 : 1, simdi = e.userData.saydam || 1;
      if (Math.abs(hedef - simdi) < 0.01) return;
      const yeni = Math.abs(hedef - simdi) < 0.04 ? hedef : simdi + (hedef - simdi) * 0.2;
      e.userData.saydam = yeni; saydamYap(e, yeni);
    });
  }
  function dongu() {
    if (durdu) return; kare = requestAnimationFrame(dongu);
    C.update(); const p = K.position;
    p.x = Math.max(-W / 2 + 0.15, Math.min(W / 2 - 0.15, p.x)); p.z = Math.max(-D / 2 + 0.15, Math.min(D / 2 - 0.15, p.z)); p.y = Math.max(0.55, Math.min(YUK - 0.15, p.y));
    kameraCarpisma();
    // tavandan sarkan lamba: kamera onun hizasına / üstüne çıkınca gizlenir (ekranı kaplamasın; ışığı yanmaya devam eder)
    if (sarkit) sarkit.model.visible = !(p.y > sarkit.alt && Math.hypot(p.x - sarkit.model.position.x, p.z - sarkit.model.position.z) < 0.9);
    KOMP.render();
  }

  // ---- açılış
  try {
    let n = 0; const adim = () => { if (!durdu) bekle.textContent = `Salon hazırlanıyor… ${++n}/12`; };
    const haliHazir = haliYukle(null);
    await maskeYukle();
    const kn = kanepe(); esya("kanepe", "Kanepe", kn.g, 0, -D / 2 + 0.53, 0, kn.parcalar); adim();
    lamba = lambader(); esya("lamba", "Lambader", lamba.g, 1.85, -2.05, 0, lamba.parcalar);
    const [koltuk, sehpa, bitki, dolap, yan, vazo, lmb, v2, v3, cerc] = await Promise.all([
      model("mid_century_lounge_chair", 0.86), model("coffee_table_round_01", 0.72), model("potted_plant_02", 1.45), model("modern_wooden_cabinet", 0.85),
      model("side_table_01", 0.95), model("ceramic_vase_01", 0.9), model("modern_ceiling_lamp_01", 0.9), model("ceramic_vase_02", 0.85),
      model("ceramic_vase_03", 1), model("standing_picture_frame_01", 1.3)].map((p) => p.then((g) => { adim(); return g; })));
    if (durdu) return;
    {  // tavandan sarkan küre lamba (sehpanın üstünde)
      const lb = new THREE.Box3().setFromObject(lmb); lmb.position.set(0, YUK - lb.max.y, -0.6);
      lmb.traverse((m) => { if (m.isMesh) { m.castShadow = false; m.receiveShadow = true; } }); S.add(lmb);
      const cm = parcaBul(lmb, ["globe", "glass"]); cm.forEach((m) => { m.emissive = new THREE.Color(0xffd9a8); m.emissiveIntensity = 0; m.transparent = false; });
      const isik = new THREE.PointLight(0xffc890, 0, 6, 1.7); isik.position.set(0, YUK - lb.max.y + lb.getSize(new THREE.Vector3()).y * 0.25, -0.6); S.add(isik);
      sarkit = { cam: cm, isik, model: lmb, alt: YUK - lb.getSize(new THREE.Vector3()).y - 0.15 };
    }
    {
      const sb = new THREE.Box3().setFromObject(sehpa); const ki = kitaplar(); ki.position.set(-0.12, sb.max.y, 0.05); ki.rotation.y = 0.3; sehpa.add(ki);
      const te = tepsi(); te.position.set(0.17, sb.max.y, -0.08); sehpa.add(te);
      const mm = new THREE.MeshStandardMaterial({ color: 0xf1ead9, roughness: 0.6 });
      for (const [dx, dz, h] of [[0.05, 0.03, 0.12], [-0.04, -0.05, 0.08]]) { const m = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, h, 24), mm); m.position.set(0.17 + dx, sb.max.y + 0.012 + h / 2, -0.08 + dz); m.castShadow = true; sehpa.add(m); }
    }
    {
      const db = new THREE.Box3().setFromObject(dolap); v2.position.set(-0.62, db.max.y, 0); dolap.add(v2); v3.position.set(-0.45, db.max.y, 0.03); dolap.add(v3);
      cerc.position.set(0.5, db.max.y, 0.02); cerc.rotation.y = Math.PI + 0.2; dolap.add(cerc);
    }
    const koltukMat = parcaBul(koltuk, ["mid_century_lounge_chair"]);
    esya("koltuk", "Deri koltuk", koltuk, 1.85, 0.2, -Math.PI / 2 - 0.4, [{ ad: "Deri", mats: koltukMat, k: DERI, maske: 0 }, { ad: "Ahşap kabuk", mats: koltukMat, k: AHSAP, maske: 1 }]);
    esya("sehpa", "Sehpa", sehpa, 0, -0.6, 0, [{ ad: "Sehpa rengi", mats: parcaBul(sehpa, ["coffee_table"]), k: MASA, gltf: true }]);
    esya("bitki", "Bitki", bitki, -2.45, -1.95, 0.6, [{ ad: "Saksı", mats: parcaBul(bitki, ["potted_plant_02_pot"], true), k: SAKSI, gltf: true }]);
    esya("dolap", "Dolap", dolap, 0, D / 2 - 0.25, Math.PI, [{ ad: "Ahşap", mats: parcaBul(dolap, ["modern_wooden_cabinet"]), k: AHSAP, gltf: true }]);
    { const yb = new THREE.Box3().setFromObject(yan); vazo.position.y = yb.max.y; vazo.rotation.y = 0.4; yan.add(vazo); }
    esya("yan", "Yan sehpa", yan, -1.55, -2.1, 0, [{ ad: "Ahşap", mats: parcaBul(yan, ["side_table_01"]), k: AHSAP, gltf: true }, { ad: "Vazo", mats: parcaBul(yan, ["ceramic_vase_01"]), k: SAKSI, gltf: true }]);
    await haliHazir; adim();
    if (durdu) return;
    zamanSec("gun"); gorus("karsi"); boyutla(); ortamYenile(); panelCiz(); bekle.remove(); dongu();
    window.SALON_HAZIR = true;
    window.SALON_HALI = () => [haliDur.x, haliDur.z];  // denemeler için
    window.SALON_ESYA = (id) => { const m = esyalar.find((e) => e.userData.id === id); return m ? [m.position.x, m.position.z] : null; };  // denemeler için
    window.SALON_EKRAN = (id, y) => {  // denemeler için: eşyanın y yüksekliğindeki noktasının ekrandaki yeri
      const m = esyalar.find((e) => e.userData.id === id), v = new THREE.Vector3(m.position.x, y, m.position.z).project(K), r = cv.getBoundingClientRect();
      return [r.left + (v.x + 1) / 2 * r.width, r.top + (1 - v.y) / 2 * r.height];
    };
  } catch (h) {
    if (!durdu) bekle.textContent = "Salon açılamadı. Bağlantıyı kontrol edip yeniden deneyin.";
    console.error(h);
  }
}
