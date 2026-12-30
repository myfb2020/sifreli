// Fotoğrafı paylaş / kaydet (2026-12-14): 3B görünüm ve 🏠 Odamda gör sayfasındaki 📷 düğmesi.
// Telefon paylaşma penceresini (WhatsApp vb.) açabiliyorsa onu açar; açamıyorsa fotoğrafı büyük gösterir:
// "⤓ Kaydet" + "resme uzun basıp kaydedin ya da paylaşın" (iPhone uygulaması dahil her yerde çalışır).

let stilVar = false;
function stil() {
  if (stilVar) return;
  stilVar = true;
  const s = document.createElement("style");
  s.textContent = `
    .fp-kap { position:fixed; inset:0; z-index:1100; background:rgba(20,17,14,.94); color:#f3ead7; display:flex;
      flex-direction:column; align-items:center; justify-content:center; gap:12px;
      padding:calc(14px + env(safe-area-inset-top)) 14px calc(14px + env(safe-area-inset-bottom)); }
    .fp-kap img { max-width:100%; max-height:68vh; border-radius:10px; box-shadow:0 8px 30px rgba(0,0,0,.5);
      -webkit-touch-callout:default; user-select:auto; }
    .fp-kap p { margin:0; text-align:center; font-size:15px; color:#d8c9ad; max-width:520px; }
    .fp-dug { display:flex; gap:10px; flex-wrap:wrap; justify-content:center; }
    .fp-dug a, .fp-dug button { border:0; border-radius:22px; padding:11px 18px; font-size:16px; font-weight:600;
      cursor:pointer; text-decoration:none; background:#f6efe4; color:#1d1915; font-family:inherit; }
    .fp-dug .fp-ana { background:#b8924a; color:#fff; }`;
  document.head.appendChild(s);
}

function goster(blob, ad, paylasilir) {
  stil();
  const url = URL.createObjectURL(blob);
  const kap = document.createElement("div");
  kap.className = "fp-kap";
  kap.innerHTML = `<img alt="Fotoğraf"><p>Fotoğraf hazır. Resme <b>uzun basıp</b> kaydedebilir ya da paylaşabilirsiniz.</p>
    <div class="fp-dug">${paylasilir ? '<button type="button" class="fp-ana" data-paylas>📤 Paylaş</button>' : ""}
      <a class="${paylasilir ? "" : "fp-ana"}" download="${ad}">⤓ Kaydet</a><button type="button" data-kapat>✕ Kapat</button></div>`;
  kap.querySelector("img").src = url;
  kap.querySelector("a").href = url;
  // geri tuşu önce fotoğrafı kapatır, arkadaki 3B / salon açık kalır (2026-12-30)
  history.pushState({ foto: 1 }, "");
  const geri = (e) => { e.stopImmediatePropagation(); window.removeEventListener("popstate", geri, true); kap.remove(); URL.revokeObjectURL(url); };
  window.addEventListener("popstate", geri, true);
  const kapat = () => history.back();
  kap.querySelector("[data-kapat]").addEventListener("click", kapat);
  kap.addEventListener("click", (e) => { if (e.target === kap) kapat(); });
  const p = kap.querySelector("[data-paylas]");
  if (p) p.addEventListener("click", () => paylasPenceresi(blob, ad).catch(() => {}));
  document.body.appendChild(kap);
}

async function paylasPenceresi(blob, ad) {
  const dosya = new File([blob], ad, { type: blob.type || "image/jpeg" });
  await navigator.share({ files: [dosya], title: "Bienna Fur" });
}

// blob: JPEG; ad: dosya adı. Paylaşma penceresi açılırsa onu kullanır, yoksa (ya da hata olursa) fotoğrafı gösterir.
export async function paylas(blob, ad = "bienna_hali.jpg") {
  let paylasilir = false;
  try {
    const dosya = new File([blob], ad, { type: blob.type || "image/jpeg" });
    paylasilir = !!(navigator.canShare && navigator.canShare({ files: [dosya] }));
  } catch (e) { paylasilir = false; }
  // önce fotoğraf görünür (ne çekildiği belli olsun); Paylaş düğmesi telefonun penceresini açar
  goster(blob, ad, paylasilir);
}
