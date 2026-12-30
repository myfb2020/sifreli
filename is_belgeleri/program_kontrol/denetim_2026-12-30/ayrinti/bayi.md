# BAYİ ve MÜŞTERİ TARAFI – denetim raporu (ajan: bayi)

Deneme: kopya veritabanı, iki bayi (bayi = Örnek Halı, bayi2 = İkinci Bayi) + davetle açılan üçüncü (sukru).
Betikler: t1–t7.py (`bash kos.sh t1`), ekran: tur.js (iPhone 13), resimler `r/`.

## Bulgular

### 1 · HATA · YÜKSEK · Bayi, adrese bir eğik çizgi fazla koyunca BAŞKASININ fotoğrafını ve kâğıt fişini görüyor
- Nerede: `uretim/katalog_views.py` `medya()` (18–42). Sınır `yol.startswith("siparis/")` diye bakıyor.
- Nasıl: bayi2 girişli → `/medya/siparis/2026/12/SP-2026-0014.jpg` = 404 (doğru); `/medya//siparis/2026/12/SP-2026-0014.jpg` = 200, başka bayinin fotoğrafı açılıyor. Aynısı `bmesaj/` (bayi mesaj fotoğrafı), `istek/` (müşteri isteği), `mesaj/` (atölye içi mesaj), `fis/` (kâğıt fiş: firma, fiyat) için de oluyor. Dosya adı sipariş numarası olduğu için tahmin edilir. Tablet hesabı da fişi böyle açıyor. Girişsiz kişi açamıyor.
- Beklenen: 404. Kanıt: t1.py, t2.py. (Sunucudaki nginx ayarı `location /` adresi aynen iletiyor; canlıda denenmedi.)
- Düzeltme: `medya()` başında `yol = posixpath.normpath(yol).lstrip("/")`; `..` ile başlıyorsa 404.

### 2 · HATA · YÜKSEK · Bayinin telefon bildirimi hiç kaydedilmiyor ama ekranda "Bildirimler açık" yazıyor
- Nerede: `uretim/bayi_siniri.py` IZINLI listesi (`/bildirim/` yok) + `templates/base.html` `bildirimleriAc`.
- Nasıl: bayi POST `/bildirim/abone/` → 302 `/bayi/`, kayıt sayısı 0. Tablet ve ofis hesabında aynı istek 200, kayıt 1. Tarayıcı yönlendirmeyi izleyip 200 gördüğü için "açık" yazıyor. Sonuç: onay, sevk, ödeme, duyuru, müşteri isteği bildirimlerinin hiçbiri bayinin telefonuna gitmez.
- Kanıt: t2.py + son.js (tarayıcıda düğmeye basıldı: yanıt 302 → /bayi/, düğme "🔔 Bildirimler açık" oldu; tarayıcının abonelik adımı taklit edildi). App Store uygulaması zaten bildirim desteklemiyor; etkilenen Android uygulaması ve tarayıcı.
- Düzeltme: IZINLI'ye `/bildirim/abone/` ekle; base.html'de `r.redirected` ise hata say.

### 3 · HATA · ORTA · "Onaylanmadı" denen sipariş bayinin ekranından tamamen kayboluyor
- Nerede: `bayi_views.bayi_ana` (iptal → `continue`), `toplu_views.bayi_topluleri` (`exclude(durum="iptal")`).
- Nasıl: katalogdan gelen SP-2026-0040'ı ofis nedenle reddetti → Siparişlerim'de kart yok; mesaj "bu siparişin altından yazabilirsiniz" diyor ama altı yok. Ana sayfa açılınca mesaj okundu sayılıyor, zil sönüyor; neden yalnız Mesajlarım'da kalıyor. Toplu siparişte de aynı (TS-2026-0011); üstelik mesaj metninde TS numarası yok ("Toplu siparişiniz onaylanmadı"), yanında SP-2026-0081 yazıyor. Yalnız Tasarla siparişi "Reddedildi" kartı gösteriyor.
- Kanıt: t2.py, t7.py. Düzeltme: iptal/ret kartı 14 gün "Onaylanmadı · neden" diye görünsün; metne TS no eklensin.

### 4 · HATA · ORTA · Tekli siparişte ve Kolay Sipariş'te ölçü/adet sınırı yok
- Nerede: `bayi_views.BayiSiparisForm` / ölçü formseti. Toplu siparişte 20–1500 cm ve 1–999 adet sınırı var, burada yok.
- Nasıl: 99999 × 99999 → 999.980 m² sipariş; adet 100000 → 368.000 m²; metre yazan "1.60 × 2.30" → 0,00 m² sipariş; 16 × 23 cm kabul. Hepsi kaydoldu (SP-2026-0043…0046).
- Kanıt: t3.py. Düzeltme: aynı 20–1500 / 1–999 sınırı + "Ölçüyü santimetre yazın (160 × 230)".

### 5 · HATA · ORTA · Aynı bayi büyük/küçük Türkçe harfle iki kez açılabiliyor
- Nerede: `bayi_views.YeniBayiForm.clean` (`ad__iexact`; SQLite Ş/ş, Ü/ü, Ç/ç ayırır).
- Nasıl: "Şükrü Çelik Halı" varken "şükrü çelik halı" yazılınca ikinci müşteri + ikinci hesap açıldı. Beklenen: "zaten bayi hesabı var".
- Kanıt: t5.py. Düzeltme: karşılaştırmayı Python'da Türkçe harf çevirerek yap (`tekrar.py`/`kullanici_adi_duzelt` yöntemi).

### 6 · HATA · ORTA · Hesabını silen bayinin herkese açık vitrini ve QR'ı açık kalıyor, müşteri istekleri boşa gidiyor
- Nerede: `kvkk.hesap_sil` (117) `vitrin_anahtari`'nı silmiyor.
- Nasıl: sukru hesabını sildi → `/v/<anahtar>/` hâlâ 200, firma adıyla; müşteri ad + telefonunu gönderdi, "isteğiniz bayinize ulaştı" gördü, okuyacak hesap yok. Ayrıca bayi yeniden çalışmak isterse ofis "zaten bayi hesabı var" alıyor; yönetici hesabı açıp kod verince kullanıcı adı `silinen-12` olarak geliyor.
- Kanıt: t6.py. Düzeltme: silmede `vitrin_anahtari=""`; davette `silinen-` ad yerine firmadan yeni ad üret.

### 7 · HATA · DÜŞÜK · Tamir fotoğrafları bayiye açık
- `medya()` `tamir/` klasörünü hiç sınırlamıyor; bayi düz adresle 200 alıyor (t2). Kural: bayi tamiri görmez. Adres tahmini zor. Düzeltme: aynı listeye `tamir/` ekle.

### 8 · HATA · DÜŞÜK · Adet 0 yazılınca sayfa hiçbir şey söylemeden geri geliyor
- `bayi_siparis.html`, `bayi_foto_siparis.html` ölçü satırında yalnız genel hata yazılıyor, adet hatası yazılmıyor. Adet 0 ya da −2 → sayfa döner, hata yok (t3). Tarayıcıda (son.js) "1'den büyük olmalı" uyarısı çıkıp göndermeyi durdurdu; yani normal kullanımda görülmez. Adet boşsa 1 sayılıyor, sorun yok. Düzeltme: satıra `adet.errors` ekle.

### 9 · YORUCU · ORTA · Kolay Sipariş'te ölçü unutulunca seçilen fotoğraf düşüyor, ekran bunu söylemiyor
- Fotoğraf + açıklama, ölçü boş → "En az bir ölçü yazın"; ölçü yazılıp yeniden gönderilince sipariş FOTOĞRAFSIZ kaydoldu (t4: fotoğraf sayısı 0; ekranda son.js → `r/kolay2.jpg`: açıklama duruyor, fotoğraf kutusu boş, uyarı yok). Toplu ekranda "fotoğrafları yeniden seçin" uyarısı var, burada yok. Düzeltme: aynı uyarı + ölçü boşken göndermeyi tarayıcıda durdur.

### 10 · MANTIKSIZ · ORTA · Müşteri isteği siparişe çevrilince listede aynen kalıyor
- Üç istek siparişe çevrildi; hiçbiri "çevrildi" diye işaretlenmedi, düğmesi duruyor (t6). Aynı istek iki kez siparişe dönebilir. Düzeltme: istekte `siparis` alanı → "✓ SP-… verildi".

### 11 · MANTIKSIZ · ORTA · Bayi gözündeyken "Hesabım" / vitrin düğmesi bayiden çıkarıp ofis hesabına götürüyor
- `/hesabim/` göz yolu değil: sarı şerit kaybolur, ofisin KENDİ hesabı görünür. Bayi adına vitrin bağlantısı açılınca (kaydı bayiye yazılıyor) yönlendirme yine ofis Hesabım'a, bağlantı orada görünmez (t4; `r/g_hesap.jpg`: ofis menüsü, t_ofis hesabı, şerit ve dönüş yok; göz modu ise açık kalıyor). Düzeltme: gözde Hesabım'ı gizle, vitrin düğmesi `/bayi/`'ye dönsün.

### 12 · MANTIKSIZ · DÜŞÜK · Bayi onay bekleyen siparişini kendisi iptal edemiyor / düzeltemiyor
- Yanlış ölçü gönderen bayinin tek yolu mesaj yazmak (koddan + ekrandan). Kullanıcı kararı gerekir.

### 13 · HATA · DÜŞÜK · Seçim silmede dönüş adresi denetlenmiyor
- `showroom_views.secim_sil` (304): `geri=https://…` verilince o siteye yönleniyor (t5). Kendi formundan gönderildiği için riski düşük. Düzeltme: `/` ile başlayıp `//` ile başlamayanı kabul et.

### 14 · YORUCU · DÜŞÜK · Şifre değiştirme hatası "parola" ve iki hata birleşik tek satır ("Eski parolanız yanlış girildi… İki parola alanı eşleşmedi."); ekranda her yerde "şifre" yazıyor (t5)

## SAĞLAM çıkanlar
- bayi2 → başka bayinin sipariş formu/PDF'i, toplu formu, mesajı, seçimi (sil/not/siparişe çevir), müşteri isteği (sil, `?istek=`): hepsi 404 ya da gizli.
- Ofis, istasyon, stok, rapor adreslerinin hepsi bayiyi `/bayi/`'ye çeviriyor; kesim/lazer dosyası 403; 500 hatası yok. Bayi stoktakileri görmüyor.
- Toplu sipariş: bayi fiyat gönderirse yok sayılıyor; "ödendi" gönderirse onaylanmıyor; sıfır adet, metre ölçü, boş ürün reddediliyor; aynı sipariş uyarısı çalışıyor; paket tutarı doğru ($3.088,76'da ek ürün dahil).
- Davet kodu: tek kullanım, 10 yanlışta kilit, zayıf şifre, alınmış ad, Türkçe harfli ad (ŞÜKRÜ → sukru, üç yazılışla giriş) doğru.
- Müşteri isteği: boş, fotoğrafsız, bozuk telefon, tuzak alan, günde 10 sınırı doğru; not, ad, telefon siparişe geçiyor. Süresi geçmiş Odamda gör bağlantısı 410 + sade yazı. Pasif model vitrinde 404, Seçimim'den siparişe çevrilince anlaşılır uyarı.
- Bayi gözü: sipariş ve toplu sipariş doğru bayiye, "Ofis bayi adına girdi: t_ofis" notuyla yazılıyor; mesaj atölye cevabı sayılıyor; başka müşterinin formu gözdeyken kapalı; çıkınca `/bayi/` kapanıyor.
- iPhone 13'te 33 sayfanın (bayi, Showroom, girişsiz, Bayiler) hiçbirinde yatay taşma, hiçbirinde JavaScript hatası yok. Bayi gözünde sarı şerit panelde ve Showroom'da görünüyor.

## Ekran turundan eklenenler (iPhone 13)
### 15 · YORUCU · ORTA · Ana sayfada aynı işe çok fazla kapı var (`r/ana.jpg`)
- Sipariş vermek için 7 yol: Kolay Sipariş, arama kutusu, Suni deri kartı, Deri/kürk kartı, Toplu sipariş, + Yeni sipariş, alt menü Katalog. Tasarla/Showroom için 4 yol: üstte Showroom, "Showroom'u aç" kartı, Tasarla kutusu, alt menü Tasarla (ikisi Showroom'a, ikisi kataloğa gider; adı aynı, yeri farklı). Siparişlerim başlığı ekranın 2. boyunda, sayfada 93 düğme/bağlantı, 8.500 piksel.
- Öneri: üstte Kolay Sipariş + Katalogdan seç + Toplu sipariş (üç yol, tek satır açıklama); kutulardaki Tasarla ve Siparişler ile "+ Yeni sipariş" kalksın (alt menüde var).
### 16 · MANTIKSIZ · ORTA · Fuar paketlerinde her satırda "Resim yüklenecek" yazıyor (`r/paket.jpg`)
- Bayi satış sayfasında yarım kalmış iş gibi görünüyor. Canlıda resim yüklendiyse çıkmaz (canlıya bakılmadı). Öneri: resim yoksa kutu hiç çizilmesin ya da seriden bir katalog resmi gelsin.
### 17 · YORUCU · ORTA · Tekli siparişte ve Kolay Sipariş'te hazır ölçü düğmesi yok
- Toplu ekranda 80×150 … 200×300 düğmeleri, Showroom'da ölçü düğmeleri var; tekli siparişte en, boy, adet elle yazılıyor (`r/model.jpg`, `r/kolay.jpg`). 4. bulgudaki metre/santimetre hatasını da azaltır.
### 18 · YORUCU · DÜŞÜK · Müşterinin açtığı vitrin tek sayfada 170 halı, 32.600 piksel; iki yüzen düğme sağdaki halının "Bayime gönder" düğmesini örtüyor (`r/v.jpg`)
- Öneri: seri düğmeleri (katalogdaki gibi) + iki yüzen düğme tek satır.
### 19 · FAZLA/YAZI · DÜŞÜK · Eskimiş yazılar (`r/deri.jpg`)
- "3. Teslim ve not" başlığında teslim alanı yok (kaldırılmıştı). Toskana'da "aşağıdan kartela rengi seçin" diyor, kartela yok, yalnız yazı kutusu var. Mesaj kutusunun yazı tipi daktilo (`r/mesaj.jpg`).

## BAKILAMAYANLAR
- Gerçek iPhone/Android ve App Store uygulaması; kamerada Odamda gör; gerçek telefon bildirimi.
- Canlı site (yasak): 1. bulgu canlıda denenmedi, paket resimlerinin canlıda yüklü olup olmadığı bilinmiyor.
- Masaüstü (1366 px) görünüşü bayi sayfalarında ölçülmedi; yalnız iPhone 13.
- Tasarla / 3B / Salonda gör içi (başka ajan). Bayi gözünde Tasarla'dan sipariş gönderme denenmedi (yalnız açılışı).
- Yardım videosunun içeriği izlenmedi, sayfa açılıyor.
- Not: resimlerdeki boş halı kutuları, ekrana gelmeden yüklenmeyen resimlerdir; hata değil.
