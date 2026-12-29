"""El kataloğu 2027 (21 × 15 cm + 3 mm taşma): katalog.html + resim/ → Edge ile PDF (bas.sh).
python katalog_yap.py   (cv2, numpy, segno)"""
import html
import cv2, numpy as np, segno
from pathlib import Path
from yerlestir import hali, KOK
B = Path(__file__).resolve().parent; (B/"resim").mkdir(exist_ok=True)
def yaz(ad, im, *p): cv2.imencode(Path(ad).suffix, im, list(p))[1].tofile(B/"resim"/ad)
def oku(f, k=1): return cv2.imdecode(np.fromfile(f, np.uint8), k)

# --- deri dokulu siyah zemin (kendi üretimimiz) ---
def deri(W=2551, H=1843):
    r = np.random.default_rng(7); n = 26000; P = np.stack([r.uniform(-20, W+20, n), r.uniform(-20, H+20, n)], 1)
    m = np.full((H, W), 255, np.uint8); m[P[:, 1].clip(0, H-1).astype(int), P[:, 0].clip(0, W-1).astype(int)] = 0
    d, l = cv2.distanceTransformWithLabels(m, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    k = cv2.morphologyEx(l.astype(np.float32), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    y = cv2.GaussianBlur((~k).astype(np.float32), (0, 0), 1.6); g = cv2.GaussianBlur(r.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 90); g /= np.abs(g).max()
    isik = y - np.roll(np.roll(y, 2, 0), 2, 1); v = 33 + 15*isik + 5*g + 2*(y-.8); yy, xx = np.mgrid[0:H, 0:W]
    v += 10*np.exp(-(((xx-W*.5)/(W*.55))**2+((yy-H*.4)/(H*.6))**2)); return np.dstack([v*1.0, v*.985, v*.98]).clip(0, 255).astype(np.uint8)
yaz("deri.jpg", deri(), 1, 90)
# --- logo: siyah zemini at, altını saydam PNG yap (2x büyütülüp keskinleştirilir) ---
l = oku(KOK.parents[1]/"mobil/magaza/ikon/ios_1024.png").astype(np.float32); l = cv2.resize(l, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
v = l.max(2); a = np.clip((v-70)/70, 0, 1); ys, xs = np.where(a > .5); p = 6; k = (slice(max(0, ys.min()-p), ys.max()+p), slice(max(0, xs.min()-p), xs.max()+p))
logo = np.dstack([np.full_like(a, 62), np.full_like(a, 185), np.full_like(a, 236), a*255])[k].astype(np.uint8); yaz("logo.png", logo); print("logo", logo.shape)

SERI = [  # sahne, kod, ad, alt ad, özellikler, gerçek deri mi
 ("toskana", "TOS-050", "TOSKANA", "Kuzu derisinin en yumuşak hâli", ["Orijinal kuzu derisi", "Uzun tüylü, dolgun doku", "Altın renkli Grek bordür", "Her parça elde eşlenir"], 1),
 ("lazerli", "LTS-005", "LAZERLİ TOSKANA", "Kürk ile lazer kesimin buluşması", ["Kürk zemin", "Lazer kesim desenli bordür", "Zengin renk seçenekleri", "İstediğiniz ölçüde üretilir"], 0),
 ("hamteks", "HMK-165", "HAMTEKS", "Doğanın çizdiği desen", ["Orijinal koyun derisi", "Kısa tüylü, canlı renkler", "Parça parça birleştirilir", "Her halının deseni farklıdır"], 1),
 ("fox", "TKK-234", "FOX", "Gösterişli ve sıcak", ["Orijinal tilki kürkü", "Yoğun ve parlak tüy", "Çok renkli kürk parçaları", "İstediğiniz ölçüde üretilir"], 0),
 ("danapatchwork_k", "DPT-539", "DANA PATCHWORK", "Ustalıkla dizilen kareler", ["Orijinal dana derisi", "Geometrik desenler", "Doğal renk geçişleri", "Yolluktan salona her ölçü"], 1),
 ("denizaslani", "FDA-653", "DENİZ ASLANI", "Yeni koleksiyon", ["Yeni patchwork desenler", "Derin ve sıra dışı renkler", "Altın renkli ince çerçeve", "Her halı tek ve özeldir"], 0),
 ("spc", "SPC-736", "SPC", "Yuvarlak halıda zarafet", ["Daire kesim deri parçalar", "Merkezden kenara renk geçişi", "Tek tek elde dizilir", "İstediğiniz çapta üretilir"], 1),
 ("rono_k", "RNO-025", "RONO", "Sade zemin, zarif bordür", ["Üç katlı, dolgun yapı", "Lazer kesim desenli bordür", "Kartelada 7 renk", "Dikdörtgen, oval, yuvarlak, yolluk"], 0),
 ("bienca", "BNA-030", "BIENCA", "Varak ışıltısı", ["Altın ve gümüş varak desenler", "Lazer kesim bordür", "Kartelada 5 renk", "İstediğiniz ölçüde üretilir"], 0),
 ("ipekpelus", "IPS-465", "İPEK PELUŞ", "Yumuşacık bir dokunuş", ["İpek dokulu peluş", "Altın Grek desenli bordür", "Yatak odası ve salon için", "İstediğiniz ölçüde üretilir"], 0),
 ("peluche", "PCH-005", "PELUCHE", "Aydınlık mekânlara", ["Yumuşak peluş zemin", "Lazer kesim gümüş bordür", "Orta motif seçenekleri", "İstediğiniz ölçüde üretilir"], 0),
 ("etali", "ETL-001", "ETALİ", "Yeni seri", ["Kadife görünümlü zemin", "Altın lazer kesim süsleme", "Klasik salonlara uygun", "2027'nin yeni serisi"], 0),
]
for ad, u in (("ios", "https://apps.apple.com/app/bienna-fur/id6844920841"), ("android", "https://play.google.com/store/apps/details?id=com.biennafur.uygulama")):
    segno.make(u, error="m").save(str(B/f"resim/qr_{ad}.svg"), scale=4, border=2, dark="#1a1613", light="#ffffff")

e = html.escape; S = []; no = 0
def sayfa(cls, ic, num=True):
    global no; no += 1; yan = "sol" if no % 2 == 0 else "sag"
    S.append(f'<section class="s {cls} {yan}">{ic}{f"<b class=no>{no}</b>" if num else ""}</section>')
logo_img = '<img class="logo" src="resim/logo.png">'
sayfa("deri kapak", f'{logo_img}<div class="alt">2027 KOLEKSİYONU</div>', False)
sayfa("deri firma", """<i class="serit"></i><div class="yazi">Şıklık Emek İster</div><div class="met">
<p>Şirketimiz “Bienna Fur”, 1969 yılında İstanbul’da kürk üretimi ve toptan satışı ile faaliyetlerine başlamıştır. Kısa bir süre sonra, şirket ürün yelpazesini hızla genişletmiştir.</p>
<p>Günümüzde deri halının çok tercih edilme sebeplerinden biri de, dokusunun doğadan olmasıdır.</p>
<p>Bugün deri ve kürk halılarımızın yanında Rono, Bienca, Peluş ve yeni Etali serilerimizi de İstanbul’daki atölyemizde üretiyoruz.</p></div>
<div class="slogan"><span>“</span>DERİ HALIYI DÜNYAYA, TÜRKİYE’DEN GÖNDERECEĞİZ<span>”</span></div>""")
V = {x[2]: x for x in SERI}
ROZ = '<svg class="roz" viewBox="0 0 100 92"><path d="M18 6Q34 14 50 6Q66 14 82 6L95 20Q82 32 86 50Q90 64 97 72L82 86Q66 76 57 78L50 90L43 78Q34 76 18 86L3 72Q10 64 14 50Q18 32 5 20Z"/><text x="50" y="44">%100</text><text x="50" y="61" class="k">Leather</text></svg>'
def ad_kutu(ad): return f'<div class="ad{" uzun" if len(ad) > 11 else ""}"><h2>{e(ad)}</h2><em>serisi</em></div>'
li = lambda oz: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in oz) + "</ul>"
def tek(ad, y):
    sahne, kod, _, alt, oz, gercek = V[ad]
    sayfa("tek", f'<div class="foto"><img src="sahne/{sahne}.jpg" style="object-position:50% {y}%"></div><i class="serit"></i>{ad_kutu(ad)}<div class="yan"><h3>{e(alt)}</h3>{li(oz)}</div><div class="kod">{kod}</div>{ROZ if gercek else ""}')
def cift(a, b):
    ic = ""
    for n, ad in enumerate((a, b)):
        sahne, kod, _, alt, oz, gercek = V[ad]
        ic += f'<div class="yari y{n}"><img src="sahne/{sahne}.jpg"><div class="met">{ad_kutu(ad)}<h3>{e(alt)}</h3>{li(oz[:3])}<div class="kod">{kod}</div>{ROZ if gercek else ""}</div></div>'
    sayfa("cift", ic)
tek("TOSKANA", 75); cift("HAMTEKS", "DANA PATCHWORK"); tek("DENİZ ASLANI", 66); cift("FOX", "LAZERLİ TOSKANA")
tek("RONO", 2); cift("BIENCA", "SPC"); cift("İPEK PELUŞ", "PELUCHE"); tek("ETALİ", 82)
IC = ["ADANA ADIYAMAN AFYON ANKARA ANTALYA AYDIN BALIKESİR BURSA DENİZLİ DİYARBAKIR ELAZIĞ ERZURUM HATAY".split(), "ISPARTA|İSTANBUL|İZMİR|İZMİT|KAHRAMANMARAŞ|KAYSERİ|KONYA|MERSİN|NEVŞEHİR|SAMSUN|ŞANLIURFA|VAN".split("|")]
DIS = ["ALMANYA|AMERİKA|ARNAVUTLUK|AZERBAYCAN|BELÇİKA|FAS|FİLİSTİN|GÜNEY AFRİKA|GÜRCİSTAN|HOLLANDA|IRAK".split("|"), "KANADA|KATAR|LÜBNAN|MISIR|ROMANYA|RUSYA|SUUDİ ARABİSTAN|SURİYE|UKRAYNA|ÜRDÜN".split("|")]
sut = lambda L: "".join("<div>" + "".join(f"<span>{x}</span>" for x in s) + "</div>" for s in L)
sayfa("deri bayi", f'<i class="serit"></i><div class="g"><section><h2>YURT İÇİ BAYİLERİMİZ</h2><div class="l">{sut(IC)}</div></section><section><h2>YURT DIŞI BAYİLERİMİZ</h2><div class="l">{sut(DIS)}</div></section></div><div class="uyg"><p><b>Kataloğun tamamı cebinizde</b><br>Bütün modelleri görün, halıyı kendi odanızda deneyin.<br>Bayi hesabınız için bizi arayınız.<small>Katalogdaki odalar temsilîdir.</small></p><div><img src="resim/qr_ios.svg"><span>iPhone</span></div><div><img src="resim/qr_android.svg"><span>Android</span></div></div>')
ik = {"tel": '<path d="M7 4l3 0 2 5-2.5 1.5a11 11 0 0 0 4 4L15 12l5 2 0 3a2 2 0 0 1-2 2A14 14 0 0 1 5 6a2 2 0 0 1 2-2z"/>', "yer": '<path d="M12 21s7-6.5 7-11.5a7 7 0 0 0-14 0C5 14.500 12 21 12 21z"/><circle cx="12" cy="9.500" r="2.500"/>', "web": '<circle cx="12" cy="12" r="8.500"/><path d="M3.500 12h17M12 3.500c5 5 5 12 0 17c-5-5-5-12 0-17"/>', "pos": '<rect x="3.500" y="6" width="17" height="12" rx="1.500"/><path d="M4 7l8 6 8-6"/>', "ins": '<rect x="4" y="4" width="16" height="16" rx="4.500"/><circle cx="12" cy="12" r="3.600"/><circle cx="16.600" cy="7.400" r=".6"/>'}
IL = [("tel", "0530 716 91 95<br>0530 876 91 95"), ("yer", "<b>MERKEZ</b><br>15 Temmuz Mah. 1506. Sokak No: 7/31<br>Yılteks Topluluğu, Bağcılar / İstanbul"), ("web", "www.biennafur.com"), ("pos", "info@biennafur.com"), ("ins", "@bienna.fur")]
sayfa("deri arka", f'<i class="serit"></i>{logo_img}<div class="il">{"".join(f"<div><p>{t}</p><svg viewBox=\'0 0 24 24\'>{ik[i]}</svg></div>" for i, t in IL)}</div>', False)

CSS = """
@font-face{font-family:M;font-weight:300;src:url(yazi/Mukta-Light.ttf)}@font-face{font-family:M;font-weight:500;src:url(yazi/Mukta-Medium.ttf)}@font-face{font-family:M;font-weight:700;src:url(yazi/Mukta-Bold.ttf)}
@font-face{font-family:St;src:url(yazi/SairaStencilOne-Regular.ttf)}@font-face{font-family:Gv;src:url(yazi/GreatVibes-Regular.ttf)}
@page{size:216mm 156mm;margin:0}*{box-sizing:border-box;margin:0;padding:0}html,body{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font-family:M;font-weight:300;color:#231f1b;background:#fff}
.s{width:216mm;height:156mm;position:relative;overflow:hidden;break-after:page;--al:#efb91f;--altin:linear-gradient(135deg,#8a5a22,#c9932f 25%,#f1d264 48%,#b9812a 70%,#7f501e)}.s:last-child{break-after:auto}
.deri{background:#24211f url(resim/deri.jpg) center/cover;color:#f0c24a}
.serit{position:absolute;bottom:0;height:9mm;width:138mm;background:var(--al)}.sol .serit{left:0}.sag .serit{left:0}
.no{position:absolute;right:0;bottom:0;width:14mm;height:9mm;background:var(--al);color:#231f1b;font:500 9pt/6mm M;text-align:center;padding-right:3mm}.sol .no{right:0}
.kapak .logo{position:absolute;width:82mm;left:67mm;top:32mm}.kapak .alt{position:absolute;left:0;right:0;top:125mm;text-align:center;letter-spacing:.42em;font-size:11pt;font-weight:300}
.firma .yazi{position:absolute;left:0;right:0;top:17mm;text-align:center;font:43pt/1.2 Gv}
.firma .met{position:absolute;left:24mm;right:24mm;top:50mm;text-align:center;font-size:12pt;line-height:1.45}.firma .met p{margin-bottom:4mm}
.firma .slogan{position:absolute;left:0;right:0;bottom:19mm;text-align:center;font-weight:700;font-size:14.500pt;letter-spacing:.02em}.slogan span{font:700 34pt/0 M;vertical-align:-3.500mm;margin:0 2mm}
.ad{background:var(--altin);display:flex;flex-direction:column;align-items:center;justify-content:center;isolation:isolate}.ad:before{content:"";position:absolute;inset:1.100mm;background:#fff;z-index:-1}
.ad h2{font:400 29pt/1 St;letter-spacing:.01em;text-align:center;white-space:nowrap}.ad em{font:normal 23pt/1 Gv;align-self:flex-end;margin:0 8mm -1mm 0;color:#231f1b}.ad.uzun h2{font-size:19pt}
h3{font-weight:500;color:#9a6a1f;font-size:13pt;line-height:1.25}ul{list-style:none}li:before{content:"";display:inline-block;width:1.400mm;height:1.400mm;background:var(--al);margin-right:2.500mm;vertical-align:.7mm}
.kod{font-weight:500;letter-spacing:.14em;color:#7d5a1e;font-size:10pt}.roz path{fill:none;stroke:#b98425;stroke-width:1.800}.roz text{font:500 16px M;fill:#7d5a1e;text-anchor:middle}.roz .k{font-size:13px}
.tek .foto{position:absolute;left:0;right:0;top:0;height:116mm;overflow:hidden}.foto img{width:100%;height:100%;object-fit:cover;display:block}
.tek .ad{position:absolute;right:14mm;top:110.500mm;width:78mm;height:32mm}.tek .yan{position:absolute;left:14mm;top:120mm;width:104mm}.tek ul{display:grid;grid-template-columns:auto auto;gap:0 4mm;justify-content:start;font-size:10.500pt;line-height:1.62;margin-top:1.500mm;white-space:nowrap}
.tek .kod{position:absolute;right:16mm;top:6mm;color:#fff;background:rgba(28,22,17,.62);padding:.6mm 3mm .2mm 3.500mm;font-size:9.500pt}.tek .roz{position:absolute;left:14mm;top:9mm;width:19mm}.tek .roz path{fill:rgba(28,22,17,.62);stroke:#f0c24a}.tek .roz text{fill:#f0c24a}
.yari{position:absolute;left:0;right:0;height:78mm}.y0{top:0}.y1{top:78mm}.yari img{position:absolute;top:0;width:108mm;height:78mm;object-fit:cover}.y0 img{left:0}.y1 img{right:0}
.yari .met{position:absolute;width:108mm;height:78mm;top:0;padding:0 13mm}.y0 .met{right:0}.y1 .met{left:0}.yari .ad{position:absolute;left:12mm;right:12mm;top:12mm;height:29mm}.y1 .ad{top:7mm}.yari h3{position:absolute;left:13mm;top:45mm;font-size:12pt}.y1 h3{top:40mm}.yari ul{position:absolute;left:13mm;top:51.500mm;font-size:10.300pt;line-height:1.55}.y1 ul{top:46.500mm}.yari .kod{position:absolute;right:13mm;top:46mm;font-size:9.500pt}.y1 .kod{top:41mm}.yari .roz{position:absolute;right:13mm;top:54mm;width:17mm}.y1 .roz{top:49mm}
.cift .no{right:auto;left:0;padding:0 0 0 3mm}
.bayi .g{position:absolute;left:15mm;right:15mm;top:14mm;display:grid;grid-template-columns:1fr 1fr;gap:0}.bayi .g section{padding:0 6mm}.bayi .g section+section{border-left:.35mm solid var(--al)}.bayi h2{font-weight:300;font-size:15.500pt;text-align:center;border-bottom:.35mm solid var(--al);padding-bottom:2.500mm;margin-bottom:4.500mm}.bayi .l{display:grid;grid-template-columns:1fr 1fr}.bayi .l span{display:block;text-align:center;font-size:9.500pt;line-height:6mm}
.bayi .uyg{position:absolute;left:21mm;right:21mm;bottom:14mm;display:flex;align-items:center;gap:7mm;border-top:.35mm solid var(--al);padding-top:4mm}.bayi .uyg p{flex:1;font-size:10.500pt;line-height:1.4}.uyg small{display:block;font-size:8pt;opacity:.75}.uyg p b{font-weight:500;font-size:13pt}.uyg div{text-align:center;font-size:9pt;line-height:1.3}.uyg img{width:22mm;height:22mm;display:block;margin-bottom:.8mm}
.arka .logo{position:absolute;left:21mm;top:35mm;width:70mm}.arka .il{position:absolute;right:16mm;top:24mm;display:flex;flex-direction:column;gap:6.500mm}.il div{display:flex;justify-content:flex-end;align-items:center;gap:5mm;text-align:right;font-size:11pt;line-height:1.32}.il svg{width:10.500mm;height:10.500mm;padding:2mm;border-radius:50%;background:#f0c24a;fill:none;stroke:#24211f;stroke-width:1.700;flex:none}
"""
(B/"katalog.html").write_text(f'<!doctype html><html lang="tr"><meta charset="utf-8"><title>Bienna Fur 2027</title><style>{CSS}</style><body>{"".join(S)}</body></html>', encoding="utf-8"); print(no, "sayfa")
