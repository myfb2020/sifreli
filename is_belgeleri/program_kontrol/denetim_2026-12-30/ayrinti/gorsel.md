# Görsel kısımlar denetimi (stüdyo, 3B, Salonda gör, Odamda gör, kesim listesi) — 2026-12-30
Betikler bu klasörde (x1–x4.py: test Client; e*.js: tarayıcı). Deneme veritabanı kopyası; canlıya dokunulmadı.
Satır numaraları `C:/Project/uretim_takip/uretim/` altındaki dosyalar içindir.

## Bulgular

### 0 · HATA · YÜKSEK · Tasarla'da 163×235 gibi ölçüyle sipariş gönderilemiyor; düğme sessiz kalıyor
- Nerede: `templates/uretim/tasarim_parcali.html:188-189` (en/boy kutusu `min/max/step="5"`; bölüm kapanınca gizli; form'da novalidate yok).
- Nasıl (iPhone 13, bayi): Tasarla → BNA-019 → Şekil · ölçü → En 163, Boy 235 → Zemin sekmesine dön → Siparişe geç (özet "163 × 235 cm", altta "✓ Üretilebilir") → 📤 Siparişi gönder.
- Olan: hiçbir şey olmuyor, yazı da çıkmıyor (konsol: "An invalid form control with name='en' is not focusable"). Ölçü sekmesi açık bırakılmışsa kutudan uzakta "En yakın iki geçerli değer 160 ve 165" balonu çıkıyor. 500×700'de de aynı, o da "✓ Üretilebilir" diyor.
- Yani 5'in katı olmayan ölçü ANA ölçü olarak hiç sipariş edilemiyor; oysa "+ Başka ölçü" kutuları 1 cm adımla kabul ediyor.
- Boş en: gönderiliyor, 120×230 sipariş oluyor (başlık "×230 cm · ✓ Üretilebilir", SP-2026-0055).
- Kanıt: e1.js, e2.js, res/s1.jpg, res/s2.jpg.
- En küçük düzeltme: iki kutuda `step="1"` + `required`; "Siparişe geç"te ölçü geçersizse özet açılmasın, Şekil · ölçü sekmesi açılıp "Ölçü: en 60–400, boy 60–600 cm" yazsın.

### 1 · HATA · YÜKSEK · Kesim listesi ve lazer dosyası ek ölçüleri görmüyor, adedi yanlış toplıyor
- Nerede: siparişte "Kesim listesi" / DXF — `parcali_views.py` `kesim_listesi` ve `tasarim_views.py` `lazer_dosyasi` (yalnız `tasarim.veri` + `tasarim.adet`).
- Nasıl: bayi, Tasarla (BNA-018): 160×230 ×1, "+ Başka ölçü ekle" 200×300 ×2 ve 60×90 ×1 → gönder.
- Beklenen: her ölçü için ayrı kesim listesi. Olan: tek liste "160×230 cm · 4 adet"; 200×300 ve 60×90 hiç yok, DXF yalnız 160×230.
- Kanıt: x1.py (SP-2026-0048).
- En küçük düzeltme: listeyi sipariş ölçü satırlarına göre döndür (her satır için `veri`de en/boy değiştirip yeniden kur); hiç yapılmayacaksa listenin başına "Bu siparişte başka ölçüler de var" uyarısı.

### 2 · HATA · YÜKSEK · Ofis siparişte ölçüyü değiştirince kesim listesi eski ölçüde kalıyor
- Nerede: ✏️ Düzenle (`siparis_views.py` siparis_duzenle) → kesim listesi / DXF / sipariş adı.
- Nasıl: tasarımdan gelen 175×240 ×1 siparişi ofis 250×350 ×3 yapıyor.
- Olan: sipariş 250×350, 3 adet, 26,25 m²; kesim listesi ve DXF hâlâ 175×240, 1 adet, 4,08 m²; ürün adı da "Suni deri halı 175×240 cm…". Yanlış ölçüde kesim riski.
- Kanıt: x3.py.
- En küçük düzeltme: 1 ile aynı (liste ölçüyü siparişten alsın); ürün adından ölçüyü çıkar.

### 3 · HATA · ORTA-YÜKSEK · Yuvarlak / oval bilgisi atölyeye yazıyla geçmiyor
- Nerede: `parcali_views/tasarim_views` siparişin `urun` yazısı; iş sayfası, istasyon ekranı, sipariş formu.
- Nasıl: Tasarla → Yuvarlak Ø185 → gönder → ofis onaylar.
- Beklenen: istasyonda "yuvarlak Ø185". Olan: "Suni deri halı 185×185 cm (BNA-019 esinli)"; iş, istasyon ve sipariş formunda "yuvarlak"/"oval" sözcüğü yok (yalnız resimde ve ofisin sipariş özetinde). Ovalde de aynı.
- Kanıt: x3.py.
- En küçük düzeltme: `urun` yazısına şekli ekle ("yuvarlak Ø185 cm" / "oval 160×230 cm").

### 4 · HATA · ORTA · Boş ya da sınır dışı ölçü sunucuda sessizce değiştirilip sipariş oluyor
- Nerede: `parcali.py:435 _sayi`, `parcali.py:710 _halkali_temizle`.
- Olan: en boş + boy 230 → 120×230; ikisi boş → 120×180; 0 → 60; −160 → 60; 1600×2300 → 400×600. Hiçbirinde uyarı yok.
- Kanıt: x1.py (sunucuya doğrudan gönderim). Ekrandaki hâli için aşağıda ekran denemesi bulgusuna bakın.
- En küçük düzeltme: `tasarim_gonder` ham en/boy boş ya da sınır dışıysa "Ölçüyü yazın (en 60–400, boy 60–600)" deyip geri dönsün.

### 5 · HATA · DÜŞÜK-ORTA · 400×600'den büyük ölçüde resim, 3B ve Odamda gör başka ölçü gösteriyor
- Nerede: model sayfası (`bayi_views.py:748, 767`), `parcali.temizle`.
- Nasıl: BNA-018 "olduğu gibi", 500×700 → form kabul ediyor, yazı "500 × 700"; çizim, 3B ve GLB 400×600. (TOS-035 aynı ölçüde doğru.)
- Kanıt: x2.py. Düzeltme: 400×600 üstünde fotoğraftan çiz ya da "görünüm 400×600'e kadar" yaz.

### 6 · HATA · DÜŞÜK · Ek ölçüye "NaN" yazılırsa sayfa çöküyor (500)
- `tasarim_views.py:140`; karşılaştırma try dışında. Normal kullanıcı yazmaz. Kanıt: x1.py. Düzeltme: `is_finite()` denetimi.

### 7 · MANTIKSIZ · DÜŞÜK · Ek ölçülerde bordür/madalyon sığma denetimi yok
- 28 cm bordürlü tasarıma ek ölçü 60×90 uyarısız kabul (x1.py, SP-0048); ana ölçüde aynı durum engellenir. Düzeltme: aynı denetimi her ek ölçü için çalıştır.

### 8 · HATA · ORTA · Oval halı 3B / Salonda gör / Odamda gör'de kesilecek halıdan farklı şekilde
- Nerede: `parcali.py:1439 dis_hat` (uçları yuvarlak, yanları düz "stadyum") ↔ `ucboyut.js`, `salon.js haliSekli`, `ar.py` (tam elips).
- Nasıl: Tasarla → Oval 80×300 → kesim listesi ve resim 2,26 m² düz kenarlı oval; 3B, salon ve müşterinin telefonunda 1,89 m² elips. Fark: 160×230'da %8, 160×300'de %13, 80×300'de %20. Müşteri sivri bir oval görür, düz kenarlı gelir; kenar biyesi de 3B'de köşelerde kesilir.
- (CLAUDE.md yalnız fotoğraflı ovallerde küçük kusur diye anıyor; tasarımda ve dar ovalde belirgin.)
- Kanıt: x5.py (alan hesabı). Düzeltme: üç görünüm de `dis_hat`ın şeklini kullansın (en küçük kenarın yarısı yarıçaplı stadyum).

### 9 · HATA · DÜŞÜK-ORTA · Müşteriye gönderilen eski bağlantı birkaç gün sonra çıplak "Not Found" sayfası
- Nerede: `ar_views.py:26-29 _temizlik`, `:144 _baglanti`.
- Nasıl: bağlantının süresi 1 saat önce bitmişse güzel Türkçe sayfa ("süresi doldu, bayinizden isteyin"). 2 günden eskisi, başka biri yeni bağlantı açınca siliniyor → aynı müşteri 404 (programda Türkçe 404 sayfası yok). Model bu arada pasif yapılırsa da 404.
- Kanıt: x5.py. Düzeltme: `/gor/` bulunamayınca da aynı "süresi doldu" sayfası (`bitti=True`).

### 10 · HATA · DÜŞÜK · ETL-002'de Odamda gör bağlantısı açılıyor ama sayfası 404
- Ekranda düğme gizli olduğu için normal kullanıcı düşmez (x6.py). RNO-006/008 düzgün reddediliyor. Düzeltme: `gor_baglantisi` `uc3_var` denetlesin.

### 11 · MANTIKSIZ · ORTA · Telefonda geri tuşu alttan açılan pencereyi değil bütün tasarımı kapatıyor
- Nerede: `tasarim_parcali.html` `sayfaAc` (geçmişe kayıt eklemiyor), `_odamda_gor.html` (Müşteriye gönder paneli). 3B, Salonda gör ve büyük resim doğru yapıyor.
- Nasıl: Tasarla'da renk seç → Siparişe geç (özet açık) → telefonun geri tuşu / iPhone'da kenardan çekme → ana sayfaya düşüyor. "Model değiştir" ve "Müşteriye gönder" pencerelerinde de aynı. Uygulamada "ileri" olmadığı için yapılan tasarım gider.
- Kanıt: e2.js. Düzeltme: bu üç pencere açılırken de `history.pushState`, geri gelince yalnız pencere kapansın.

### 12 · HATA · DÜŞÜK · Telefonda ☀ Işık düğmesi "✓ Üretilebilir" rozetinin altında kalıyor
- Tasarla, iPhone 13: Işık düğmesi 346–388. pikselde, alt kısmı ve yazısı rozetin altında (res/s1.jpg, s2.jpg; e2.js elementFromPoint). Beş düğme sığmıyor. Düzeltme: rozeti ölçü yazısının yanına/altına al (alt çubukta zaten "✓ Üretilebilir" yazıyor → buradaki rozet FAZLA).

### 13 · YORUCU · DÜŞÜK · Yuvarlaktan dikdörtgene dönünce boy kayboluyor
- 160×230 → Yuvarlak → Dikdörtgen: 160×160 kalıyor, uyarı yok (e2.js). Düzeltme: yuvarlağa geçerken eski boyu sakla, dönünce geri koy.

### 14 · MANTIKSIZ · ORTA · Kesim listesini lazer istasyonu göremiyor
- `parcali_views.py:273` yalnız ofis/yönetici; lazer hesabı 403 (x6.py). Bayiye "kesim listesini atölye hazırlar" deniyor ama parçaları kesecek kişi listeyi ancak ofis yazdırırsa görür. Bilinçli olabilir; koordinatör sahibine sorsun. Düzeltme: lazer/nakış hesabına salt okunur aç, iş sayfasına bağlantı.

### 15 · HATA · DÜŞÜK · 3B'de 📷 Fotoğraf açıkken geri tuşu fotoğrafı değil arkadaki 3B'yi kapatıyor
- `static/uretim/foto_paylas.js` (geçmişe kayıt yok) + `ucboyut.js:109`. Fotoğraf penceresi ekranda kalıyor, altında 3B kapanmış oluyor; Salonda gör'de de aynı yapı (`salon.js` geri).
- Kanıt: e3.js (açık pencereler: önce ucb + fp, geri sonrası yalnız fp). Düzeltme: foto_paylas kendi kaydını eklesin.

### 16 · FAZLA · DÜŞÜK · Yöneticide "Siparişe geç / Siparişi gönder" var ama gönderilemiyor; eski kürk stüdyosu boşta
- Yönetici 🎨 Stüdyo'da tasarlar → Siparişe geç → not yazar → Siparişi gönder → "Yönetici önizlemesi: tasarım buradan gönderilemez." ve sayfa modelsiz `/tasarim/parcali/`ye döner (e5.js). Düzeltme: yöneticide bu düğme yerine baştan "Sipariş için 👁 Bayi gözüyle açın" yazısı.
- `/tasarim/` (kürk stüdyosu) menüde yok, yalnız yönetici adresini yazarsa açılıyor, bayiye kapalı; ekranda "Bitince Siparişi gönder'e basın" diyor ama gönderilemez (kod: STUDYO_BAYIYE_ACIK kapalı). Kullanılmayacaksa kaldırılabilir (eski kayıt resimleri için çizim kodu kalmalı).

### 17 · MANTIKSIZ · DÜŞÜK · Aynı bordürün iki adı var
- Seçimlerde "Dış / İç bordür", özet yazısında, uyarılarda ve kesim listesinde "1. bordür / 2. bordür" (res/s5.jpg, `parcali.py` _halkali_ozet, halkali_uyari_listesi). Düzeltme: özet ve uyarı da "dış/iç" desin.

## Öncelik önerisi
Önce 0 + 4 (aynı iki satır), 1 + 2 (kesim listesi ölçüyü siparişten alsın), 3 (şekil yazısı); sonra 8 (oval), 11 (geri tuşu), 14 (soru).

## SAĞLAM çıkanlar
- Bütün 203 etkin model: ölçüye göre resim 203/203; 3B 200/203 (kalan 3'ü 3B'si bilerek kapalı model); bayi model sayfası ve Showroom sayfası 170/170; hiç 500 yok (x4.py).
- Odamda gör dosyasının (GLB) metre ölçüsü seçilen cm ile birebir: 160×230, 60×90, 80×400, 400×300, Ø150, oval 160×230, TOS-035 200×300, DPT-546 80×400 (x2.py). Boş / harf / eksi ölçüde katalog ölçüsüne düşüyor.
- Lazer dosyası: 6 tasarımda (dikdörtgen, oval, yuvarlak, 300×400) parçalar kapalı, sayı liste ile aynı, alan toplamı = halı alanı, hiçbir parça 140×300 tablayı aşmıyor (x6.py).
- Salonda gör: açılıyor (yavaş yazılım çizicide 21 sn), 200×300 seçilince form ve sipariş özeti de 200×300, renkler aynı (e4.js).
- Sabitle / A-B karşılaştırma, 6 fikir, yuvarlakta Ø gösterimi, Müşteriye gönder paneli çalışıyor (e2.js).
- 3B ve Salonda gör'de geri tuşu yalnız pencereyi kapatıyor (3B: e3.js; salon: kod).
- Süresi yeni dolmuş bağlantı: anlaşılır Türkçe sayfa. Müşteri sayfasında kamera yoksa açık açıklama.
- Yetki: bayi başka bayinin tasarım resmi / planı / kesim listesini açamıyor (403); girişsiz yönlendiriliyor (x6.py).
- Telefonda yatay taşma yok (Tasarla, müşteri sayfası); sayfalarda JS hatası çıkmadı (yalnız 0. bulgudaki uyarı). Logo filigranı resim, 3B ve müşteri sayfasında var.

## BAKILAMAYANLAR
- Gerçek telefonda kamera ile Odamda gör (Android/iPhone), iPhone uygulamasındaki kenardan geri çekme, gerçek ekran kartında hız.
- 3B/salon hızının canlı sunucudaki hâli; Salonda gör'de parmakla taşıma/döndürme (bu turda denenmedi); akşam görünümü.
- Eski düzenli (çerçeve, ızgara, elmas) kayıtların kesim listesi: deneme verisinde yok. DXF dosyası gerçek lazer programında açılmadı.
