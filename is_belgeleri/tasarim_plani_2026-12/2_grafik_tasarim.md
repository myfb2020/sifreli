# Bienna Fur — Bayi ve müşteri ekranları için grafik tasarım önerisi

*Taslak, 2026-12-01. Program kodu değişmedi; yalnız plan ve taslak ekranlar (mockup/).*

## 0. Kısaca

- **Fikir:** Trendyol ve Hepsiburada uygulamalarının iskeleti (üstte arama, kategori hapları, büyük vitrin, kısayol kutuları, yatay ürün sıraları, alt sekme çubuğu, ürün sayfasında sabit "gönder" çubuğu) Bienna Fur'un **siyah + altın, beyaz zemin** kimliğiyle kurulur. Onların renkleri, turuncu/pembe havası ya da fiyat/indirim dili alınmaz; yerine **lüks deri/kürk atölyesi** havası gelir: ince altın çizgiler, serif başlıklar, ürün fotoğrafının ön planda olması.
- **Zemin beyaz**, logo **ortada sabit, saydam filigran** (%7,5), tıklamayı engellemez.
- **Sipariş durum adımları** kartın **sağında, küçük, alt alta** (Onay → Lazer → Dikiş → Kenar → Sevk).
- Hepsi **mevcut Django şablonları + tek ortak CSS** ile yapılır; React vb. yeniden yazım yok.
- Yeni CSS **yalnız bayi ekranlarında (`body.bayili`) ve müşteri sayfasında (gor.html)** devreye girer; ofis ve istasyon tabletleri bugünkü gibi kalır.

Taslak ekranlar (390 px telefon, 2× çözünürlük):

| Ekran | Tam sayfa | İlk ekran (telefonda görülen) |
|---|---|---|
| Bayi ana sayfa | `mockup/bayi_ana.png` | `mockup/bayi_ana_ekran.png` |
| Katalog (Sipariş ver) | `mockup/katalog.png` | `mockup/katalog_ekran.png` |
| Model sayfası / sipariş | `mockup/model_detay.png` | `mockup/model_detay_ekran.png` |
| Siparişlerim | `mockup/siparislerim.png` | `mockup/siparislerim_ekran.png` |
| Müşteri "Odamda gör" sayfası | `mockup/musteri_ar.png` | `mockup/musteri_ar_ekran.png` |
| Şimdi / öneri yan yana | `mockup/karsilastirma_bayi_ana.png`, `mockup/karsilastirma_katalog.png` | |

Taslakların kaynağı: `uret.py` (HTML üretir), `mockup/bienna.css` (önerilen ortak CSS'in ilk hâli), `ciz.js` (PNG basar).

---

## 1. Renkler (tasarım değişkenleri)

Hepsi `:root` altında CSS değişkeni olur. Altın **yazı** olarak beyaz üstünde yalnız koyu tonuyla kullanılır (okunurluk).

| Değişken | Hex | Nerede | Okunurluk |
|---|---|---|---|
| `--z` | `#FFFFFF` | Sayfa zemini (beyaz) | — |
| `--z-fildisi` | `#FAF7F1` | Ürün resmi zemini, arama kutusu, bölüm zemini | — |
| `--kart` | `rgba(255,255,255,.90)` | Kartlar (filigran çok hafif sezilsin diye %90) | — |
| `--murekkep` | `#15120F` | Ana koyu: düğme, seçili hap, şerit, vitrin | — |
| `--murekkep-2` | `#26211C` | Koyu yüzey üstü ikinci ton | — |
| `--metin` | `#1E1A16` | Gövde yazısı | 16:1 |
| `--metin-2` | `#6E655C` | Açıklama yazısı | 5,7:1 |
| `--metin-3` | `#7A746C` | En soluk okunur yazı (etiket, sekme) | 4,6:1 |
| `--cizgi` / `--cizgi-2` | `#EEE8DF` / `#E0D6C8` | Kart kenarı, ayraç | — |
| `--altin` | `#B8893B` | Süs: ikon, çizgi, seçim halkası, büyük başlık | beyazda 3,1:1 → küçük yazıda KULLANILMAZ |
| `--altin-koyu` | `#8C6A2A` | Beyaz üstünde altın yazı ("Tümü ›", seri adı) | 5,0:1 |
| `--altin-parlak` | `#E7C46F` | Siyah üstünde altın yazı | 11:1 |
| `--altin-sis` | `#F7F0E1` | Altın tonlu açık zemin (etiket, kısayol kutusu) | — |
| `--altin-grad` | `#F0D48A → #C9A04E → #9C7633` (135°) | Ana eylem düğmesi ("Siparişi gönder"), altın şerit | siyah yazı 7,7:1 |

Durum renkleri (rozet: yazı rengi + açık zemin):

| Durum | Yazı | Zemin |
|---|---|---|
| Onay bekliyor | `#9A5F00` | `#FFF3DC` |
| Üretimde | `#1F5A8C` | `#E7F0F9` |
| Sevke hazır | `#23784A` | `#E2F3E8` |
| Sevk edildi | `#15120F` | `#EFEAE3` |
| Reddedildi / gecikme / bildirim sayısı | `#B3362B` | `#FCE8E5` |

**Koyu tema:** şimdilik önerilmiyor. Sahip beyaz zemin istedi; halı fotoğrafları beyaz paylı ve ışıklı zeminde en doğru renkte görünür. Koyu his, vitrin, "Kendi tasarımını yap" kartı ve alt sekmedeki orta düğme gibi **siyah adalarla** verilir. İleride gerekirse aynı değişkenler `prefers-color-scheme: dark` altında yeniden tanımlanır (yapı buna hazır).

## 2. Yazı tipleri

- **Başlık:** *Cormorant Garamond* 600/700 (Google Fonts) — lüks, deri/moda havası. Yalnız **20 px ve üstü** başlıklarda ("Aktif siparişlerim", "Halını kendin tasarla").
- **Arayüz:** *Manrope* 500–800 — sade, telefonda çok okunur, kalın hâli düğme/etikette güçlü.
- Türkçe harfler (ğ ş ı İ ç ö ü) iki yazı tipinde de var; taslakta denendi.
- **Kural:** Cormorant'ın rakamları eski biçimli (RNO-010 "o1o" gibi görünür) → **model kodu, sipariş no, ölçü ve sayılar her zaman Manrope** ile (`.kod` sınıfı).
- Ölçek: 11 · 12 · 13,5 · 15 (gövde) · 17 · 20 · 24 · 30 px. Büyük harfli küçük üst yazılar 10–11 px, harf arası 0,16–0,2 em (ör. "RONO · SUNİ DERİ HALI").
- **Uygulamada:** yazı tipleri Google'dan çekilmez, `static/uretim/font/` içine woff2 olarak konur (PWA çevrimdışı çalışsın, sunucu dışına istek gitmesin). Yalnız `latin` + `latin-ext` alt kümesi (~120 KB).

## 3. Ölçüler: boşluk, köşe, gölge

- **Boşluk:** 4 px tabanlı — 4 · 8 · 12 · 16 (kenar payı) · 22 (bölümler arası) · 32.
- **Köşe:** 6 (küçük etiket) · 10 (giriş kutusu, ölçü düğmesi) · 14 (kart) · 20 (vitrin, büyük kart) · 999 (hap, düğme).
- **Gölge:** `g1` çok hafif (kartlar), `g2` orta (kısayol, tür kartı), `g3` derin (vitrin, siyah kartlar). Seçim halkası: `0 0 0 3px rgba(184,137,59,.25)`.
- **Dokunma alanı:** her düğme/hap en az **44 px** (ikon düğmeleri 44×44, ölçü düğmeleri 44 yükseklik, ana düğme 52).

## 4. Bileşenler

1. **Üst çubuk + arama** — beyaz, yarı saydam buzlu cam (`backdrop-filter`), yapışkan. Solda logo (38 px, altın ince halka), "BIENNA FUR" + bayi adı; sağda zil (kırmızı sayı) ve isteğe bağlı mesaj zarfı. Altında yuvarlak arama kutusu, sağında **kamera** (→ "Fotoğrafla sipariş": bugünkü fotoğraf paylaşma akışı). Siparişlerim'de kamera yerine QR.
2. **Kategori hapları** — yana kayan; seçili olan **siyah zemin + altın yazı**. Ana sayfada: Sana özel · Suni deri · Deri/kürk · Bienca · Rono · İpek Peluş · Peluche · Toskana. Katalogda seri sekmeleri aynı hap olur (bugünkü `.seri-sekme` düğmeleri).
3. **Vitrin (büyük kayan afiş)** — siyah, sağ üstte ince altın halka (logodan), eğik duran 1–2 halı fotoğrafı, serif başlık ("Halını *kendin* tasarla"), altın düğme, sağ altta **"1 / 3" sayacı** + altta noktalar. JS gerekmez (CSS `scroll-snap`); sayaç için 10 satır JS.
4. **Kısayol kutuları** — 74 px yuvarlatılmış kare, ikon ya da resim + alt etiket: **Tasarla** (siyah), **Odamda gör**, **Kartela** (doku resmi + "11 RENK" şeridi), **Siparişlerim** ("3 ONAY" şeridi), **Yeni modeller** ("YENİ"), **Fotoğrafla sipariş**.
5. **Özet şeridi** — 4 küçük kutu: Onay bekleyen (siyah, vurgulu) · Üretimde · Sevke hazır · En yakın teslim (bugünkü `ozet` verisi aynen).
6. **Ürün kartı** (Trendyol kartının Bienna hâli):
   - Fildişi zeminde halı resmi (`mix-blend-mode: multiply` ile katalog resminin beyaz payı zemine karışır, kutu görünmez).
   - Sol üstte rozet: **Yeni** (beyaz, kırmızı yazı); sağ üstte **♡ favori** yuvarlağı; sağ altta **3B** etiketi.
   - Resmin hemen altında tam genişlik **şerit** ("Kargo Bedava" yerine): **🎨 Tasarlanabilir** (siyah/altın) · **🏠 Odamda gör** (altın) · **Fotoğraftaki gibi** (açık) · **Hızlı üretim** (yeşil; veri kaynağı yok, ileride).
   - Altında: `KOD · SERİ` (küçük altın üst yazı), 2 satır başlık, **renk benekleri** (gerçek kartela dokuları, "+4"), en altta kalın "Ölçüye göre · 8 renk". **Fiyat yerine** ölçü/kartela bilgisi.
   - Tasarlanabilir kartın kenarı ince altın + hafif ışık.
7. **Renk seçimi (kartela)** — 58 px yuvarlak, gerçek doku resmi; ilk seçenek **"Fotoğraftaki"** (modelin kendi resminden kesit); seçili olan iki halka altın + gölge. Altında kod (RN01…).
8. **Ölçü** — hazır ölçü düğmeleri (80×150 … 250×350, Özel ölçü; seçili siyah), altında En / Boy kutusu (17 px kalın) + Adet sayacı (− 1 +), "+ Başka ölçü ekle", sağda m².
9. **Sabit alt eylem çubuğu** (ürün sayfası) — solda özet ("160 × 230 cm · 1 adet / 3,68 m² · fotoğraftaki renk"), sağda altın **"Siparişi gönder"**. Bu sayfada alt sekme çubuğu gizlenir.
10. **Sipariş kartı + sağda dikey mini adım çizgisi** — üç sütun: resim (70 px) · bilgi (SP no, durum rozeti, ürün + ölçü 2 satır, teslim tarihi, varsa "4 halıdan 2'si hazır" ilerleme çubuğu ya da "Bienna Fur: …" notu) · **sağda 74 px, kesik çizgiyle ayrılmış 5 adım alt alta**: 9 px nokta, 11 px yazı; geçilen adım altın dolu nokta + altın çizgi, bulunulan adım kalın siyah yazı + altın halka, gelecek adım içi boş gri; sevk edilince hepsi yeşil. Gecikmede kartın solunda ince kırmızı çizgi.
11. **Alt sekme çubuğu** — 5 öğe: Ana sayfa · Katalog · **Tasarla (ortada yükseltilmiş siyah yuvarlak, altın ikon)** · Siparişlerim (altın sayı rozeti) · Hesabım (çıkış burada). Seçili: siyah yazı + üstte kısa altın çizgi.
12. **Boş durum** — altın sis zeminli yuvarlak ikon, serif başlık ("Henüz siparişiniz yok"), tek cümle, siyah düğme ("Katalogdan sipariş ver").
13. **İskelet yükleme** — resim çizilirken (ölçüye göre resim, 3B) gri kutu yerine fildişi–beyaz akan parıltı; `prefers-reduced-motion`'da durur.
14. **İkonlar** — emoji yerine ince çizgili SVG ikonlar (tek dosya `_ikon.html` ya da `static/uretim/ikon.svg` sprite). Emojiler (🎨 🏠) telefona göre farklı çizildiği için lüks havayı bozuyor; metin içinde istenirse kalabilir.

## 5. Logo filigranı

- Mevcut siyah daire logodan **yalnız altın çizgiler** çıkarıldı → `mockup/img/filigran.png` (800 px, saydam, altın `#8A6A2C`). Siyah daire filigran olursa gri leke gibi durur; çizgi hâli kabartma gibi görünür.
- CSS:
  ```css
  body.bayili::before { content:""; position:fixed; inset:0; z-index:0; pointer-events:none;
    background:url(filigran.png) center 58% / min(86vw,440px) no-repeat; opacity:.075; }
  main { position:relative; z-index:1; }
  ```
- Kartlar %90 beyaz → filigran kartların altında **çok hafif** sezilir, yazıyı bozmaz; boşluklarda net görünür. Yazı yoğun yerlerde (sipariş formu) gerekirse `.kutu` tam beyaz yapılır. Opaklık %6–8 arası denenip telefonda karar verilir.
- Müşteri sayfasında (gor.html) da aynı filigran.

## 6. Ekran ekran plan

Efor: **küçük** = yarım gün içi, **orta** = 1–2 gün, **büyük** = 3+ gün (deneme dahil).

| # | Ekran | Ne değişir | Dosya | Efor |
|---|---|---|---|---|
| 0 | **Ortak temel** | `static/uretim/bienna.css` (değişkenler, bileşenler), font dosyaları, filigran, SVG ikonlar; `base.html` bayi için yeni üst çubuk + 5'li alt sekme (bugünkü menü linkleri; Çıkış → Hesabım). Kurulum ipucu kartı ("Ana Ekrana Ekle") içerik üstünde değil, ilk girişte alttan açılan ince bant olur. | `templates/base.html`, yeni `static/uretim/bienna.css`, `static/uretim/font/`, `static/uretim/marka/filigran.png` | orta |
| 1 | **Bayi ana sayfa** | Arama + haplar + vitrin + kısayollar + özet + "Aktif siparişlerim" (ilk 2–3, **sağda dikey adımlar**) + "Tasarlanabilir modeller" yatay sıra + halı türleri + "Son baktığın modeller" (tarayıcıda hatırlanır). Tüm sipariş listesi ana sayfadan çıkar, Siparişlerim'e gider (bugün 150 sipariş ana sayfayı çok uzatıyor). | `bayi_ana.html`, `bayi_views.bayi_ana` (vitrin modelleri + ilk 3 sipariş bağlamı) | orta |
| 2 | **Katalog (Sipariş ver)** | Seri sekmeleri → haplar; ızgara 2 sütun büyük kart (isteğe bağlı 3 sütun sıkı görünüm düğmesi); şeritler, renk benekleri, ♡; üstte arama (sayfadaki kartları tarayıcıda süzer, sunucuya yük yok); "Fotoğraftaki gibi sipariş" ayracı korunur. Tür seçim sayfası (`bayi_siparis_tur.html`) iki büyük görselli karta döner. | `bayi_siparis.html`, `_bayi_model_kart.html`, `bayi_siparis_tur.html` | orta |
| 3 | **Model sayfası / sipariş** | Bugün katalog + renk + ölçü + teslim **tek uzun formda**. Öneri iki adım: **(a)** önce yalnız görünüş: model seçilince form bölümleri yeni bileşenlerle (büyük galeri, 3B/Odamda gör yüzen düğmeler, "Kendi tasarımını yap" siyah kartı, yuvarlak kartela, hazır ölçü düğmeleri, sabit alt "Siparişi gönder" çubuğu) — mevcut JS aynen; **(b)** sonra ayrı adres `/bayi/model/KOD/` (geri tuşu çalışır, bağlantı paylaşılır, "Benzer modeller"). | (a) `bayi_siparis.html` CSS + küçük işaretleme; (b) yeni şablon + `bayi_views` görünüm + adres | (a) orta, (b) büyük |
| 4 | **Tasarım stüdyosu** | Hafif dokunuş: yeni renk/yazı tipi/düğmeler, 5 adım sekmesi haplara, alt sabit çubukta "Önizle · Gönder", malzeme kartları yuvarlak kartela biçimi. Çizim, adımlar ve JS'e dokunulmaz (760 satır, en riskli sayfa). | `tasarim_parcali.html` (yalnız `<style>` + sınıf adları) | orta |
| 5 | **Siparişlerim + sipariş ayrıntısı** | Ayrı sayfa: arama (SP no / model), durum hapları (Tümü · Onay bekleyen · Üretimde · Sevke hazır · Sevk edildi, sayılı), ay ay gruplama, "En yakın teslim" siyah bant + "Yeni sipariş"; kartlar **sağda dikey mini adımlarla**; karta dokununca ayrıntı: büyük resim, ölçü satırları, notlar, fotoğraflar, dikey büyük adım çizgisi ve tarihleri. Adım verisi bugünkü `_asama_cizgisi` ile aynı, yalnız görünüş değişir. | `bayi_ana.html`'den ayrılan yeni `bayi_siparislerim.html` (+ `bayi_siparis_detay.html`), `bayi_views`, `urls.py` | liste orta, ayrıntı orta |
| 6 | **Müşteri "Odamda gör" (gor.html)** | Beyaz zemin + filigran, ortada logo, "Halınızı *odanızda* görün", 3B görüntüleyici yuvarlak köşeli büyük kutuda ("3B / Odada" hapları, "gerçek ölçü" etiketi), tam genişlik altın **Odamda gör**, ölçü/malzeme/kenar 3 kutu, numaralı 3 adım, "Bu halıyı size bayiniz gönderdi — Bayime yaz" (WhatsApp) siyah kartı, alt not + süre. Müşteri ilk kez markayı burada görür → satış için en etkili sayfa. | `gor.html` (kendi CSS'i var, tek dosya), `ar_views` (bayi telefonu, varsa) | küçük–orta |
| 7 | **Giriş ekranı** | Beyaz zemin, ortada büyük logo (filigran değil, tam), "Bayi girişi" serif başlık, iki büyük kutu (kullanıcı adı, şifre + göster/gizle), siyah tam genişlik "Giriş yap", altta "Şifremi unuttum → Bienna Fur'u ara / WhatsApp". `form.dikey button[type=submit]` seçicisi korunur (denemeler bozulmasın). | `uretim_takip/templates/registration/login.html` | küçük |

**Önerilen sıra:** 0 → 1 → 5 (liste) → 2 → 6 → 7 → 3a → 4 → 3b. İlk üç adım tek güncellemede çıkabilir; sahip telefonda bakıp onaylar.

## 7. Satılabilirlik (başka atölyelere)

- Bütün renkler değişkenlerde → başka firmada yalnız `--murekkep`, `--altin*` ve logo/filigran değişir. Program zaten `marka_adi`, `marka_logo` taşıyor; `SistemAyari`'na "ana renk / vurgu rengi / filigran" eklenirse **beyaz etiketli** satış hazır olur (orta efor, sonraya).
- Tanıtım için bu 5 taslak ekran + gerçek ekran görüntüleri mağaza sayfasında (App Store / Google Play) ve satış sunumunda doğrudan kullanılabilir.

## 8. Riskler ve dikkat edilecekler

1. **Ofis ve tabletler etkilenmesin:** yeni CSS yalnız `body.bayili` ve gor.html altında; ofis/istasyon (yanli, tabletli) bugünkü stilde kalır. Ortak sınıf adları (`.btn`, `.kart`, `.rozet`) çakışır → bayi kuralları `body.bayili .btn` gibi kapsamlı yazılır.
2. **Model adları yok:** veritabanında yalnız kod var. Taslaktaki "Baklava kafes bordürlü peluş halı" gibi başlıklar öneri; ya `KatalogModeli`'ne kısa ad alanı eklenir (göç + 192 model için ad yazımı, sahip/ofis yazar) ya da başlık seri + desen adından üretilir. Karar gerekli.
3. **Yeni özellikler** (yalnız görünüş değil): favori ♡ (tarayıcıda saklanırsa küçük, hesaba bağlanırsa orta), arama (katalogda tarayıcıda küçük; ana sayfadan bütün modellerde orta), "Son baktığın modeller" (tarayıcıda küçük), vitrin içeriğini ofisin değiştirmesi (yönetim ekranı gerekir, büyük — başta sabit), mesaj zarfı (mesajlaşma yok; ilk sürümde yalnız zil), "Hızlı üretim" şeridi (veri yok). Bunlar tek tek onaylanmalı; ilk sürüm onlarsız da güzel görünür.
4. **Tek uzun sipariş formu** (`bayi_siparis.html`, 300 satır + JS): ayrı ürün sayfasına bölmek (3b) en büyük iş; bayi denemesi (`bayi_siparis_denemesi.js`, `BayiSecimDenetimi` testi) sayfa yapısına bağlı → seçiciler değişirse testler ve deneme betiği de güncellenir.
5. **Tasarım stüdyosu:** telefon yerleşimi (önizleme yanda küçük, `@media 760px`) yakın zamanda zorla oturtuldu; yalnız renk/yazı tipi değişmeli, ölçüler değil.
6. **Teknik:** `backdrop-filter` eski Android'de yavaş olabilir (yoksa düz beyaz kalır); `mix-blend-mode: multiply` resim beyaz payını gizler ama gölgeyi kutuya uygular — gölge resme değil zemine verilir; yazı tipi dosyaları sunucudan (woff2, ~120 KB) — ilk açılışta bir kez iner; service worker sürümü (SW) artırılmalı ki telefonlar yeni CSS'i alsın.
7. **Sağdaki dikey adımlar** 74 px yer alır; çok dar telefonda (≤340 px) ürün yazısı 2 satıra iner — taslakta 390 px'te sorun yok; 320 px'te adım yazıları gizlenip yalnız noktalar kalır.
8. **Gerçek telefonda deneme:** taslaklar Chromium iPhone öykünmesiyle basıldı; iOS Safari'de filigran (`position:fixed` + `::before`) ve buzlu cam ayrıca denenmeli.
