// Bienna Fur — Fuar Paketleri 2027 sunumu (16:9). Fiyatlar ve paket içerikleri programdan: veri.json (veri_al.py).
// Çalıştırma: NODE_PATH=<node_modules> node sunum_yap.js   →  Bienna_Fur_Fuar_Sunumu_2027.pptx
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const K = __dirname;
const R = (ad) => path.join(K, "resim", ad);
const ESKI = (ad) => path.join(K, "..", "resim", ad);
const veri = JSON.parse(fs.readFileSync(path.join(K, "veri.json"), "utf8"));
const P = Object.fromEntries(veri.paketler.map((p) => [p.ad, p]));
const FIYAT = Object.fromEntries(veri.fiyatlar.map((f) => [f.ad, f]));

// 2.683,96 $ (Türkçe yazım); tam sayıysa kuruşsuz
function usd(x) {
  const yuvar = Math.round(x * 100) / 100;
  const tam = Math.abs(yuvar - Math.round(yuvar)) < 0.001;
  const [a, b] = yuvar.toFixed(2).split(".");
  const binli = a.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return (tam ? binli : binli + "," + b) + " $";
}
const fuar = (p) => Math.round(p.liste * (1 - p.indirim / 100) * 100) / 100;
const kazanc = (p) => Math.round((p.liste - fuar(p)) * 100) / 100;

const THEME = {
  name: "Bienna Fur",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1E1B18", lt1: "FFFFFF", dk2: "4A4038", lt2: "F3ECE4",
    accent1: "B8924A", accent2: "8C6B3F", accent3: "D5C7B8", accent4: "2E7D4F", accent5: "A5481F", accent6: "6E6259",
    hlink: "8C6B3F", folHlink: "6E6259",
  },
};
const HEX = THEME.colors;

async function ikon(Bilesen, renk, boyut = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Bilesen, { color: "#" + renk, size: boyut }));
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 × 7.5
  pres.title = "Bienna Fur Fuar Paketleri 2027";
  pres.author = "Bienna Fur";
  pres.company = "Bienna Fur";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const W = 13.333, H = 7.5;

  // --- düzenler ---
  const altyazi = { text: "Bienna Fur · Fuar Paketleri 2027", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.text2, margin: 0 } };
  pres.defineSlideMaster({
    title: "ACIK",
    background: { color: C.background1 },
    objects: [
      { text: altyazi },
      { image: { path: ESKI("logo.png"), x: 12.25, y: 6.85, w: 0.5, h: 0.5 } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.4, w: 12.1, h: 0.9, fontFace: THEME.headFontFace, fontSize: 36, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 11.55, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.text2, align: "right" },
  });
  pres.defineSlideMaster({
    title: "KAPAK",
    background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 2.8, w: 6.6, h: 1.3, fontFace: THEME.headFontFace, fontSize: 54, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "KAPANIS",
    background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 5.8, y: 0.6, w: 6.9, h: 0.9, fontFace: THEME.headFontFace, fontSize: 40, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    ],
  });
  // paket sayfası: solda tam boy resim, sağda başlık
  pres.defineSlideMaster({
    title: "PAKET",
    background: { color: C.background1 },
    objects: [
      { text: { text: "Bienna Fur · Fuar Paketleri 2027", options: { x: 5.4, y: 7.0, w: 5, h: 0.3, fontSize: 10, color: C.text2, margin: 0 } } },
      { image: { path: ESKI("logo.png"), x: 12.25, y: 6.85, w: 0.5, h: 0.5 } },
      { placeholder: { options: { name: "title", type: "title", x: 5.4, y: 0.45, w: 7.3, h: 0.8, fontFace: THEME.headFontFace, fontSize: 36, bold: true, color: C.text1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 11.55, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.text2, align: "right" },
  });

  const golge = () => ({ type: "outer", color: "000000", opacity: 0.12, blur: 8, offset: 2, angle: 90 });
  const ALTIN = C.accent1;

  // ================= 1 Kapak =================
  pres.addSection({ title: "Giriş" });
  let s = pres.addSlide({ masterName: "KAPAK", sectionTitle: "Giriş" });
  s.addImage({ path: ESKI("kapak.jpg"), x: 7.6, y: 0, w: 5.733, h: 7.5, sizing: { type: "cover", w: 5.733, h: 7.5 }, objectName: "kapak resmi", altText: "Bienna Fur halısı döşenmiş salon" });
  s.addImage({ path: ESKI("logo.png"), x: 0.6, y: 0.6, w: 1.3, h: 1.3, objectName: "logo", altText: "Bienna Fur logosu" });
  s.addText("Fuar 2027 · bayilere özel", { x: 0.6, y: 2.35, w: 6.6, h: 0.4, fontSize: 16, color: ALTIN, bold: true, charSpacing: 2, margin: 0, isTextBox: true, objectName: "ust yazi" });
  s.addText("Fuar Paketleri", { placeholder: "title" });
  s.addText("Mağazanıza değer katan üç hazır koleksiyon: Eko, Premium, Exclusive", { x: 0.6, y: 4.15, w: 6.6, h: 0.9, fontSize: 20, color: C.background2, margin: 0, isTextBox: true, objectName: "alt baslik" });
  const kapakRozet = [["%15", "fuar indirimi"], ["3 taksit", "vade farksız"], ["6–9 Ocak", "2027"]];
  kapakRozet.forEach(([b, k], i) => {
    const x = 0.6 + i * 2.25;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 5.45, w: 2.05, h: 1.15, rectRadius: 0.12, fill: { color: C.text2 }, line: { color: ALTIN, width: 1 }, objectName: `rozet ${i + 1}` });
    s.addText([{ text: b, options: { fontSize: 24, bold: true, color: ALTIN, breakLine: true } }, { text: k, options: { fontSize: 13, color: C.background1 } }],
      { x, y: 5.45, w: 2.05, h: 1.15, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: `rozet yazi ${i + 1}` });
  });
  s.addNotes("Hoş geldiniz. Fuara özel üç hazır paket hazırladık: Eko, Premium ve Exclusive. Paket fiyatlarında yüzde 15 fuar indirimi var, ödemede 3 taksite vade farkı yok. Fiyatlar dolar, KDV hariç ve bayilerimize özeldir.");

  // ================= 2 Üç paket bir bakışta =================
  pres.addSection({ title: "Paketler" });
  s = pres.addSlide({ masterName: "ACIK", sectionTitle: "Paketler" });
  s.addText("Üç paket, tek sipariş", { placeholder: "title" });
  s.addText("Liste fiyatı yerine fuar fiyatı · KDV hariç · ABD doları", { x: 0.6, y: 1.3, w: 12.1, h: 0.4, fontSize: 16, color: C.text2, margin: 0, isTextBox: true, objectName: "alt baslik" });
  const kartlar = [
    { p: P.Eko, no: "Paket 1", yazi: "Rono, Bienca, peluş ve Etali: vitrinin en çok dönen ölçüleri" },
    { p: P.Premium, no: "Paket 2", yazi: "Eko'nun tamamı + Toskana, dana patchwork, dana post" },
    { p: P.Exclusive, no: "Paket 3", yazi: "Premium'un tamamı + deniz aslanı, SPC, nakışlı Rono, cam kırığı" },
  ];
  kartlar.forEach(({ p, no, yazi }, i) => {
    const x = 0.6 + i * 4.1, y = 1.95, w = 3.85, h = 4.75;
    const koyu = i === 2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.15, fill: { color: koyu ? C.text1 : C.background2 }, line: { color: koyu ? ALTIN : C.accent3, width: 1 }, shadow: golge(), objectName: `kart ${p.ad}` });
    const yazR = koyu ? C.background1 : C.text1, solukR = koyu ? C.accent3 : C.text2;
    s.addText(no.toUpperCase(), { x: x + 0.35, y: y + 0.3, w: w - 0.7, h: 0.3, fontSize: 12, bold: true, color: ALTIN, charSpacing: 2, margin: 0, isTextBox: true });
    s.addText(p.ad, { x: x + 0.35, y: y + 0.6, w: w - 0.7, h: 0.7, fontFace: THEME.headFontFace, fontSize: 34, bold: true, color: yazR, margin: 0, isTextBox: true });
    s.addText(`${p.hali} halı`, { x: x + 0.35, y: y + 1.3, w: w - 0.7, h: 0.4, fontSize: 18, bold: true, color: yazR, margin: 0, isTextBox: true });
    s.addText(yazi, { x: x + 0.35, y: y + 1.72, w: w - 0.7, h: 0.9, fontSize: 14, color: solukR, margin: 0, valign: "top", isTextBox: true });
    s.addText([{ text: "Liste ", options: { color: solukR } }, { text: usd(p.liste), options: { strike: "sngStrike", color: solukR } }],
      { x: x + 0.35, y: y + 2.75, w: w - 0.7, h: 0.35, fontSize: 15, margin: 0, isTextBox: true });
    s.addText(usd(fuar(p)), { x: x + 0.35, y: y + 3.1, w: w - 0.7, h: 0.7, fontFace: THEME.headFontFace, fontSize: 36, bold: true, color: ALTIN, margin: 0, isTextBox: true, objectName: `fiyat ${p.ad}` });
    s.addText(`Kazancınız ${usd(kazanc(p))}`, { x: x + 0.35, y: y + 3.9, w: w - 0.7, h: 0.4, fontSize: 15, bold: true, color: koyu ? C.accent3 : C.accent4, margin: 0, isTextBox: true });
  });
  s.addNotes(`Üç paket var. Eko ${P.Eko.hali} halı: liste ${usd(P.Eko.liste)}, fuar fiyatı ${usd(fuar(P.Eko))}. Premium ${P.Premium.hali} halı: ${usd(fuar(P.Premium))}. Exclusive ${P.Exclusive.hali} halı: ${usd(fuar(P.Exclusive))}. Her pakette yüzde 15 indirim zaten fiyata yansıtılmış; kazanç satırı bayinin cebine kalan farkı gösteriyor. Her paket tek siparişle verilir, tek sipariş formu ve tek ödeme.`);

  // ================= 3–5 Paket sayfaları =================
  function kalemSatiri(k, onEk = "") {
    const renk = k.renkler.length ? k.renkler.join(", ") : (k.adetle ? "karışık" : "renkler sonra seçilecek");
    const olcu = k.olcu ? k.olcu + " cm" : "adet";
    return [
      { text: [{ text: `${onEk}${k.adet} × ${k.urun}`, options: { bold: true, breakLine: true } }, { text: renk, options: { fontSize: 12, color: C.text2 } }] },
      { text: olcu, options: { valign: "middle" } },
      { text: usd(k.tutar), options: { align: "right", valign: "middle", bold: true } },
    ];
  }
  function fiyatKutusu(sl, p, y) {
    sl.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 5.4, y, w: 7.3, h: 1.1, rectRadius: 0.12, fill: { color: C.text1 }, line: { color: C.text1 }, objectName: "fiyat kutusu" });
    sl.addText([{ text: "Liste ", options: { color: C.accent3 } }, { text: usd(p.liste), options: { strike: "sngStrike", color: C.accent3, breakLine: true } },
      { text: `%${p.indirim} fuar indirimi · KDV hariç`, options: { color: C.accent3, fontSize: 13 } }],
      { x: 5.7, y, w: 3.3, h: 1.1, fontSize: 15, valign: "middle", margin: 0, isTextBox: true });
    sl.addText([{ text: usd(fuar(p)), options: { fontFace: THEME.headFontFace, fontSize: 32, bold: true, color: ALTIN, breakLine: true } },
      { text: `Kazancınız ${usd(kazanc(p))}`, options: { fontSize: 13, color: C.background1, bold: true } }],
      { x: 8.9, y, w: 3.55, h: 1.1, align: "right", valign: "middle", margin: 0, isTextBox: true, objectName: "fuar fiyati" });
  }
  const tabloSecenek = (y, h) => ({
    x: 5.4, y, w: 7.3, colW: [3.9, 1.7, 1.7], fontSize: 15, color: C.text1, fontFace: THEME.bodyFontFace,
    border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: HEX.accent3 }, { type: "none" }], valign: "middle", margin: [0.04, 0.08, 0.04, 0.08], rowH: h,
  });

  // Eko
  pres.addSection({ title: "Paket ayrıntıları" });
  s = pres.addSlide({ masterName: "PAKET", sectionTitle: "Paket ayrıntıları" });
  s.addImage({ path: ESKI("eko1.jpg"), x: 0, y: 0, w: 4.9, h: 7.5, sizing: { type: "cover", w: 4.9, h: 7.5 }, objectName: "eko resmi", altText: "Açık renk Bienca halı döşenmiş salon" });
  s.addText(`Eko · ${P.Eko.hali} halı`, { placeholder: "title" });
  s.addText("Rono'nun simli dokuması, Bienca'nın varakları ve peluşun yumuşaklığı", { x: 5.4, y: 1.25, w: 7.3, h: 0.45, fontSize: 16, color: C.text2, margin: 0, isTextBox: true });
  s.addTable(P.Eko.kalemler.map((k) => kalemSatiri(k)), tabloSecenek(1.85, 0.6));
  fiyatKutusu(s, P.Eko, 5.65);
  s.addNotes(`Eko paketinde ${P.Eko.hali} halı var: 4 büyük ve 3 yolluk Rono, 4 büyük ve 3 yolluk Bienca, 4 peluş ve 3 Etali. Renkler paketteki renkler arasından halı halı seçilir; Etali yeni seri, renkleri sonra belirlenecek. Liste ${usd(P.Eko.liste)}, fuar fiyatı ${usd(fuar(P.Eko))}.`);

  // Premium: Eko + ekler
  const ekler = (paket, onceki) => {
    const once = new Map(onceki.kalemler.map((k) => [k.urun + "|" + k.olcu, k.adet]));
    const sonuc = [];
    paket.kalemler.forEach((k) => {
      const a = once.get(k.urun + "|" + k.olcu);
      if (a === undefined) sonuc.push({ ...k, on: "+" });
      else if (k.adet > a) sonuc.push({ ...k, adet: k.adet - a, tutar: (k.tutar / k.adet) * (k.adet - a), on: "+", toplam: k.adet });
    });
    return sonuc;
  };
  function ekPaket(p, onceki, resim, alt, aciklama, not) {
    const sl = pres.addSlide({ masterName: "PAKET", sectionTitle: "Paket ayrıntıları" });
    sl.addImage({ path: ESKI(resim), x: 0, y: 0, w: 4.9, h: 7.5, sizing: { type: "cover", w: 4.9, h: 7.5 }, objectName: `${p.ad} resmi`, altText: alt });
    sl.addText(`${p.ad} · ${p.hali} halı`, { placeholder: "title" });
    sl.addText(aciklama, { x: 5.4, y: 1.25, w: 7.3, h: 0.45, fontSize: 16, color: C.text2, margin: 0, isTextBox: true });
    const ilk = [
      { text: [{ text: `${onceki.ad} paketinin tamamı`, options: { bold: true, breakLine: true } }, { text: `${onceki.hali} halı`, options: { fontSize: 12, color: C.text2 } }], options: { fill: { color: HEX.lt2 } } },
      { text: "", options: { fill: { color: HEX.lt2 } } },
      { text: usd(onceki.liste), options: { align: "right", bold: true, fill: { color: HEX.lt2 } } },
    ];
    const satirlar = [ilk, ...ekler(p, onceki).map((k) => {
      const sat = kalemSatiri(k, "+");
      if (k.toplam) sat[0].text[1].text = `karışık · toplam ${k.toplam} adet`;
      return sat;
    })];
    const yuk = satirlar.length > 5 ? 0.56 : 0.62;
    sl.addTable(satirlar, tabloSecenek(1.85, yuk));
    fiyatKutusu(sl, p, 5.65);
    sl.addNotes(not);
    return sl;
  }
  ekPaket(P.Premium, P.Eko, "premium2.jpg", "Dana patchwork halı döşenmiş salon",
    "Eko'nun tamamına Toskana, dana patchwork ve dana post eklenir",
    `Premium, Eko paketinin ${P.Eko.hali} halısının hepsini içerir; üstüne 3 Toskana, 3 dana patchwork ve 5 dana post eklenir, toplam ${P.Premium.hali} parça. Dana post doğal deridir, her parça tektir ve renkler karışık gönderilir. Fuar fiyatı ${usd(fuar(P.Premium))}.`);
  ekPaket(P.Exclusive, P.Premium, "exclusive1.jpg", "Koyu deniz aslanı halı döşenmiş salon",
    "Premium'un üzerine deniz aslanı, SPC, nakışlı Rono ve cam kırığı",
    `Exclusive, Premium paketinin ${P.Premium.hali} parçasının hepsini içerir; üstüne 3 SPC, 2 nakışlı Rono, 2 Bienca cam kırığı, 4 deniz aslanı ve 5 dana post daha eklenir. Toplam ${P.Exclusive.hali} parça, mağazanın en seçkin köşesi. Fuar fiyatı ${usd(fuar(P.Exclusive))}, kazanç ${usd(kazanc(P.Exclusive))}.`);

  // ================= 6 Karşılaştırma =================
  s = pres.addSlide({ masterName: "ACIK", sectionTitle: "Paket ayrıntıları" });
  s.addText("Paketler yan yana", { placeholder: "title" });
  const grup = (p, urun) => p.kalemler.filter((k) => k.urun === urun).reduce((t, k) => t + k.adet, 0);
  const urunler = ["Rono", "Bienca", "Peluş", "Etali", "Toskana", "Dana patchwork", "Dana post", "SPC", "Rono nakışlı", "Bienca cam kırığı", "Deniz aslanı"];
  const bas = (t, a = "center") => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk1 }, align: a } });
  const satirlar = [[bas("Ürün", "left"), bas("Eko"), bas("Premium"), bas("Exclusive")]];
  urunler.forEach((u) => {
    satirlar.push([{ text: u + (u === "Dana post" ? " (adet)" : "") }, ...["Eko", "Premium", "Exclusive"].map((a) => {
      const n = grup(P[a], u);
      return { text: n ? String(n) : "–", options: { align: "center", color: n ? HEX.dk1 : HEX.accent3, bold: !!n } };
    })]);
  });
  const vurgu = (t, opt = {}) => ({ text: t, options: { bold: true, fill: { color: HEX.lt2 }, ...opt } });
  satirlar.push([vurgu("Toplam halı"), ...["Eko", "Premium", "Exclusive"].map((a) => vurgu(String(P[a].hali), { align: "center" }))]);
  satirlar.push([vurgu("Fuar fiyatı (KDV hariç)"), ...["Eko", "Premium", "Exclusive"].map((a) => vurgu(usd(fuar(P[a])), { align: "center", color: HEX.accent2 }))]);
  s.addTable(satirlar, { x: 0.6, y: 1.45, w: 8.3, colW: [3.2, 1.7, 1.7, 1.7], rowH: 0.36, fontSize: 14, color: HEX.dk1,
    border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: HEX.accent3 }, { type: "none" }], valign: "middle", margin: [0.02, 0.1, 0.02, 0.1] });
  // sağda kazanç
  s.addText("Paketle kazancınız", { x: 9.4, y: 1.45, w: 3.3, h: 0.4, fontSize: 16, bold: true, color: C.text2, margin: 0, isTextBox: true });
  ["Eko", "Premium", "Exclusive"].forEach((a, i) => {
    const y = 1.95 + i * 1.55;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 9.4, y, w: 3.3, h: 1.35, rectRadius: 0.12, fill: { color: i === 2 ? C.text1 : C.background2 }, line: { color: C.accent3, width: 0.75 }, objectName: `kazanc ${a}` });
    s.addText([{ text: usd(kazanc(P[a])), options: { fontFace: THEME.headFontFace, fontSize: 30, bold: true, color: i === 2 ? ALTIN : C.accent4, breakLine: true } },
      { text: `${a} · liste fiyatından`, options: { fontSize: 13, color: i === 2 ? C.background2 : C.text2 } }],
      { x: 9.6, y, w: 2.9, h: 1.35, valign: "middle", margin: 0, isTextBox: true });
  });
  s.addNotes("Bu tablo üç paketi yan yana gösteriyor. Her üst paket bir alttakinin hepsini içerir. Sağdaki kutular, liste fiyatına göre bayinin kazancını gösteriyor; paket büyüdükçe kazanç da büyüyor.");

  // ================= 7–8 Fiyat listesi =================
  pres.addSection({ title: "Fiyat listesi" });
  function fiyatSayfasi(baslik, alt, kalemler, resimler, not) {
    const sl = pres.addSlide({ masterName: "ACIK", sectionTitle: "Fiyat listesi" });
    sl.addText(baslik, { placeholder: "title" });
    sl.addText(alt, { x: 0.6, y: 1.3, w: 12.1, h: 0.4, fontSize: 16, color: C.text2, margin: 0, isTextBox: true });
    const satir = kalemler.map(([ad, ek]) => {
      const f = FIYAT[ad];
      return [{ text: [{ text: ad, options: { bold: true } }, ...(ek ? [{ text: "  " + ek, options: { fontSize: 12, color: HEX.dk2 } }] : [])] },
        { text: usd(f.fiyat) + (f.birim === "adet" ? " / adet" : " / m²"), options: { align: "right", bold: true, color: HEX.accent2 } }];
    });
    const rowH = Math.min(0.5, 4.9 / satir.length);
    sl.addTable(satir, { x: 0.6, y: 1.9, w: 5.4, colW: [3.5, 1.9], rowH, fontSize: 16, color: HEX.dk1,
      border: [{ type: "none" }, { type: "none" }, { pt: 0.75, color: HEX.accent3 }, { type: "none" }], valign: "middle", margin: [0.02, 0.08, 0.02, 0.08] });
    const n = resimler.length, gx = 6.5, gw = 6.2, aralik = 0.25;
    const kw = (gw - aralik * (n - 1)) / n;
    resimler.forEach(([dosya, ad], i) => {
      const x = gx + i * (kw + aralik);
      sl.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.9, w: kw, h: 4.6, rectRadius: 0.1, fill: { color: C.background2 }, line: { color: C.accent3, width: 0.5 }, objectName: `kart ${ad}` });
      sl.addImage({ path: R(dosya), x: x + 0.12, y: 2.02, w: kw - 0.24, h: 3.8, sizing: { type: "contain", w: kw - 0.24, h: 3.8 }, objectName: `resim ${ad}`, altText: `${ad} halı örneği` });
      sl.addText(ad, { x, y: 5.9, w: kw, h: 0.45, fontSize: 14, bold: true, color: C.text1, align: "center", margin: 0, isTextBox: true });
    });
    sl.addNotes(not);
  }
  fiyatSayfasi("Suni deri serisi m² fiyatları", "ABD doları / m² · KDV hariç · paketlerde %15 fuar indirimi uygulanır",
    [["Rono"], ["Rono nakışlı"], ["Rono simli"], ["Bienca"], ["Bienca nakışlı"], ["Bienca simli"], ["Bienca cam kırığı"], ["Peluş"], ["Etali", "yeni seri"]],
    [["RNO-012.jpg", "Rono"], ["BNA-019.jpg", "Bienca"], ["IPS-476.jpg", "Peluş"]],
    "Suni deri serimizin metrekare fiyatları. Nakışlı ve simli Rono ile Bienca 70 dolar. Etali yeni serimiz, metrekaresi 50 dolar. Bu fiyatlar paket dışı siparişler içindir; paketlerde yüzde 15 indirim ayrıca uygulanır.");
  fiyatSayfasi("Deri serisi fiyatları", "ABD doları / m² (dana post adet) · KDV hariç · paketlerde %15 fuar indirimi uygulanır",
    [["Toskana"], ["Hamteks"], ["Dana patchwork"], ["SPC"], ["Deniz aslanı"], ["Dana post", "doğal, her parça tek"]],
    [["TOS-035.jpg", "Toskana"], ["DPT-539.jpg", "Dana patchwork"], ["FDA-635.jpg", "Deniz aslanı"], ["SPC-734.jpg", "SPC"]],
    "Deri serimiz: Toskana ve Hamteks metrekaresi 80 dolar, dana patchwork 100, SPC 110, deniz aslanı 150 dolar. Dana post adetle satılır, 130 dolar; doğal deri olduğu için her parça tektir.");

  // ================= 9 Koşullar =================
  pres.addSection({ title: "Koşullar ve sipariş" });
  s = pres.addSlide({ masterName: "ACIK", sectionTitle: "Koşullar ve sipariş" });
  s.addText("Ödeme ve sipariş koşulları", { placeholder: "title" });
  const kosullar = [
    [fa.FaPercent, "%15 fuar indirimi", "Paket fiyatlarında liste fiyatından düşülmüş olarak"],
    [fa.FaCreditCard, "Vade farksız 3 taksit", "4–6 taksitte vade farkı müşteriye aittir"],
    [fa.FaMoneyBillWave, "Ödeme şekli size uygun", "Nakit, kredi kartı, havale / EFT ya da çek"],
    [fa.FaPalette, "Renkleri siz seçersiniz", "Paketteki renkler arasından halı halı"],
    [fa.FaFileInvoiceDollar, "Tek sipariş formu", "Paket tek sipariş: tek form, tek ödeme"],
    [fa.FaTags, "Bayilere özel fiyat", "ABD doları, KDV hariç"],
  ];
  for (let i = 0; i < kosullar.length; i++) {
    const [Ik, b, a] = kosullar[i];
    const kol = i % 2, sat = Math.floor(i / 2);
    const x = 0.6 + kol * 6.2, y = 1.65 + sat * 1.65;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 5.9, h: 1.4, rectRadius: 0.12, fill: { color: C.background2 }, line: { color: C.accent3, width: 0.5 }, objectName: `kosul ${i + 1}` });
    s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: y + 0.3, w: 0.8, h: 0.8, fill: { color: C.text1 }, line: { color: C.text1 }, objectName: `ikon zemini ${i + 1}` });
    s.addImage({ data: await ikon(Ik, HEX.accent1), x: x + 0.5, y: y + 0.5, w: 0.4, h: 0.4, objectName: `ikon ${i + 1}`, altText: b });
    s.addText([{ text: b, options: { bold: true, fontSize: 18, color: C.text1, breakLine: true } }, { text: a, options: { fontSize: 14, color: C.text2 } }],
      { x: x + 1.35, y, w: 4.35, h: 1.4, valign: "middle", margin: 0, isTextBox: true });
  }
  s.addNotes("Koşullar: paket fiyatlarında yüzde 15 indirim zaten düşülmüş. 3 taksite kadar vade farkı yok; 4 ile 6 taksit arasında vade farkı müşteriye ait. Ödeme nakit, kredi kartı, havale ya da çekle yapılabilir. Paketteki halıların renklerini bayi, paketteki renkler arasından halı halı seçer. Paket tek sipariştir: tek sipariş formu, tek ödeme.");

  // ================= 10 Uygulamadan sipariş =================
  s = pres.addSlide({ masterName: "ACIK", sectionTitle: "Koşullar ve sipariş" });
  s.addText("Siparişiniz dört dokunuşta", { placeholder: "title" });
  const adimlar = [
    ["ekran1_siparis_ver.png", "Sipariş ver → Fuar paketleri"],
    ["ekran2_paketler.png", "Paketi seçin, içeriği görün"],
    ["ekran3_renk.png", "Halı halı renkleri seçin"],
    ["ekran4_toplu.png", "Gönderin; form ve ödeme uygulamada"],
  ];
  adimlar.forEach(([dosya, yazi], i) => {
    const x = 0.6 + i * 3.1, tw = 2.55, th = tw / 0.5874;
    const ty = 1.45;
    const h = Math.min(th, 4.55);
    const w = h * 0.5874;
    const ix = x + (2.85 - w) / 2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: ix - 0.08, y: ty - 0.08, w: w + 0.16, h: h + 0.16, rectRadius: 0.18, fill: { color: C.text1 }, line: { color: C.text1 }, shadow: golge(), objectName: `telefon ${i + 1}` });
    s.addImage({ path: ESKI(dosya), x: ix, y: ty, w, h, objectName: `ekran ${i + 1}`, altText: yazi });
    s.addShape(pres.shapes.OVAL, { x: x, y: 6.2, w: 0.55, h: 0.55, fill: { color: ALTIN }, line: { color: ALTIN }, objectName: `adim ${i + 1}` });
    s.addText(String(i + 1), { x: x, y: 6.2, w: 0.55, h: 0.55, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle", margin: 0, isTextBox: true });
    s.addText(yazi, { x: x + 0.65, y: 6.12, w: 2.4, h: 0.72, fontSize: 14, bold: true, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
  });
  s.addNotes("Bayi uygulamadan dört adımda sipariş verir: Sipariş ver, Fuar paketleri; paketi seçer; halı halı renkleri seçer; gönderir. Sipariş formu, ödeme ve üretimdeki her aşama uygulamada görünür.");

  // ================= 11 Uygulamanın gücü =================
  s = pres.addSlide({ masterName: "ACIK", sectionTitle: "Koşullar ve sipariş" });
  s.addText("Satışınızı kolaylaştıran uygulama", { placeholder: "title" });
  s.addImage({ path: ESKI("premium1.jpg"), x: 8.9, y: 1.45, w: 3.8, h: 5.25, sizing: { type: "cover", w: 3.8, h: 5.25 }, rounding: false, objectName: "salon resmi", altText: "Siyah Bienca halı döşenmiş salon" });
  const ozellik = [
    [fa.FaPaintBrush, "Tasarla", "Zemin, bordür, desen ve ölçüyü müşteriyle birlikte seçin"],
    [fa.FaCube, "3B görünüm", "Halıyı parmakla çevirin, dokusunu yakından görün"],
    [fa.FaCouch, "Salonda gör", "Hazır bir salonda halıyı ve eşyaları yerleştirin"],
    [fa.FaCameraRetro, "Odamda gör", "Müşterinin kendi odasında gerçek ölçüde, kamerayla"],
    [fa.FaWhatsapp, "Müşteriye gönder", "Tasarımı WhatsApp'tan bir bağlantıyla paylaşın"],
    [fa.FaTruck, "Sipariş takibi", "Ödeme, üretim ve sevk her aşamada uygulamada"],
  ];
  for (let i = 0; i < ozellik.length; i++) {
    const [Ik, b, a] = ozellik[i];
    const kol = i % 2, sat = Math.floor(i / 2);
    const x = 0.6 + kol * 4.1, y = 1.5 + sat * 1.75;
    s.addShape(pres.shapes.OVAL, { x, y, w: 0.75, h: 0.75, fill: { color: C.text1 }, line: { color: C.text1 }, objectName: `ozellik ikon zemini ${i + 1}` });
    s.addImage({ data: await ikon(Ik, HEX.accent1), x: x + 0.19, y: y + 0.19, w: 0.37, h: 0.37, objectName: `ozellik ikon ${i + 1}`, altText: b });
    s.addText([{ text: b, options: { bold: true, fontSize: 18, color: C.text1, breakLine: true } }, { text: a, options: { fontSize: 14, color: C.text2 } }],
      { x: x + 0.95, y: y - 0.1, w: 2.95, h: 1.5, valign: "top", margin: 0, isTextBox: true });
  }
  s.addNotes("Uygulama sadece sipariş için değil, satış için de var. Bayi müşterisiyle halıyı birlikte tasarlar, 3B görünümde çevirir, hazır salonda ya da müşterinin kendi odasında kamerayla gerçek ölçüde gösterir ve tasarımı WhatsApp'tan bir bağlantıyla gönderir. Ödeme, üretim ve sevk de uygulamadan takip edilir.");

  // ================= 12 Kapanış =================
  pres.addSection({ title: "Kapanış" });
  s = pres.addSlide({ masterName: "KAPANIS", sectionTitle: "Kapanış" });
  s.addImage({ path: ESKI("son.jpg"), x: 0, y: 0, w: 5.2, h: 7.5, sizing: { type: "cover", w: 5.2, h: 7.5 }, objectName: "kapanis resmi", altText: "Lacivert Bienca yolluk döşenmiş salon" });
  s.addText("Standımıza bekliyoruz", { placeholder: "title" });
  s.addText("6–9 Ocak 2027 · fuar standımızda", { x: 5.8, y: 1.5, w: 6.9, h: 0.45, fontSize: 18, color: ALTIN, bold: true, margin: 0, isTextBox: true });
  [["qr_ios.png", "App Store"], ["qr_android.png", "Google Play"]].forEach(([d, ad], i) => {
    const x = 5.8 + i * 2.35;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.35, w: 2.05, h: 2.45, rectRadius: 0.12, fill: { color: C.background1 }, line: { color: ALTIN, width: 1 }, objectName: `qr kutu ${ad}` });
    s.addImage({ path: R(d), x: x + 0.2, y: 2.5, w: 1.65, h: 1.65, objectName: `qr ${ad}`, altText: `${ad} indirme bağlantısı kare kodu` });
    s.addText(ad, { x, y: 4.22, w: 2.05, h: 0.45, fontSize: 15, bold: true, color: C.text1, align: "center", margin: 0, isTextBox: true });
  });
  s.addText([{ text: "Bienna Fur uygulamasını indirin", options: { bold: true, fontSize: 18, color: C.background1, breakLine: true } },
    { text: "Bayi hesabınızla girin, paketi seçin, renkleri belirleyin.", options: { fontSize: 14, color: C.accent3 } }],
    { x: 10.6, y: 2.35, w: 2.4, h: 2.45, valign: "middle", margin: 0, isTextBox: true });
  s.addText([
    { text: "0530 716 91 95 · 0530 876 91 95", options: { bold: true, fontSize: 18, color: C.background1, breakLine: true } },
    { text: "www.biennafur.com · info@biennafur.com", options: { fontSize: 15, color: C.accent3, breakLine: true } },
    { text: "15 Temmuz Mah. 1506. Sk. No: 7/31 Bağcılar / İstanbul", options: { fontSize: 15, color: C.accent3 } },
  ], { x: 5.8, y: 5.2, w: 7.0, h: 1.4, valign: "top", margin: 0, isTextBox: true, objectName: "iletisim" });
  s.addImage({ path: ESKI("logo.png"), x: 12.0, y: 6.45, w: 0.8, h: 0.8, objectName: "logo", altText: "Bienna Fur logosu" });
  s.addNotes("Fuarda 6–9 Ocak arasında standımızdayız. Bayi uygulamayı kare kodla indirir, kendi hesabıyla girer ve paketi oradan sipariş eder. Sorular için iki telefon numaramız ve e-posta adresimiz burada.");

  const dosya = path.join(K, "Bienna_Fur_Fuar_Sunumu_2027.pptx");
  await pres.writeFile({ fileName: dosya });
  await applyTheme(dosya, THEME);
  console.log("yazıldı", dosya);
})();
