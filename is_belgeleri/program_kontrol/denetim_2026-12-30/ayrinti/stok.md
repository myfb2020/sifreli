# STOK ve RAPORLAR denetimi (ajan: stok, 2026-12-30)

Deneme kendi veritabanı kopyasında yapıldı. Betikler bu klasörde (`a1.py` … ), çalıştırma: `db_ilk.sqlite3` → `db.sqlite3` kopyala, `bash kos.sh aN.py`.
Dosya yolları `uretim_takip/uretim/` altındadır.

## A. HATALAR (betikle gösterildi)

### 1 · HATA · yüksek · Post / deri tek tek satılınca adet kayıyor, son post satılamıyor
- Nerede: stok detayı, 💰 Sat, dana post düşümü. `models.py` `HamDeriGirisi.kalan_adet` (~575).
- Nasıl: 40 m² / 15 adet post girilir, birer birer satılır.
- Beklenen: 4 satıştan sonra 11 adet. Olan: 10 adet. 120 m² / 44 adet: 4 satıştan sonra 40 yerine 39. 12,5 m² / 7 adet: 3 satıştan sonra 4 yerine 3. Rastgele 60 partinin 23'ünde sayı bir eksik; partinin son postu "stok yetmiyor" diye satılamıyor.
- Neden: kalan adet, satılan adetten değil 2 haneye yuvarlanmış m²'den geri hesaplanıyor.
- Gerçek akışta da görüldü: ofis 15 postluk partiden tekli dana post siparişiyle birer birer onaylarken 5 post düşülünce ekranda 10 yerine 9 kaldı (`a9.py`).
- Kanıt: `a3.py` §1, `a9.py`.
- Öneri: kalan adet = giriş adedi − satılan adet (satırda adet zaten yazılı); son adette kalan m²'nin tamamı düşsün.

### 2 · HATA · yüksek · Sayım düzeltmesinde boş bırakılan kutu "0" sayılıyor
- Nerede: Stok → Düzelt → Sayım. `servisler.py` `deri_duzelt` (1113), `forms.py` `DeriDuzeltmeForm` (790).
- Nasıl: 50 m² / 80 kg stokta yalnız m² yazılır → kg 80'den 0'a iner. Yalnız kg yazılır → m² 50'den 0'a iner. İkisi de boş → bütün stok 0.
- Beklenen: boş kutu = değişmesin; ikisi de boşsa hata. 
- Kanıt: `a3.py` §2.
- Öneri: `None` gelen birim atlansın, en az biri zorunlu olsun.

### 3 · HATA · yüksek · İptal edilen işi "geri aç" stoğu eksiye düşürüyor
- Nerede: 🛠 Düzeltmeler → Geri aç. `servisler.py` `_isleri_geri_ac` (971), `iptali_geri_ac` (990).
- Nasıl: iş iptal (malzeme stoğa döner) → o malzeme satılır → iptal geri açılır. Kalan −3,00 ve −1,20 m².
- Beklenen: "stok yetmiyor" uyarısı. Olan: "Geri açıldı". Eksi kayıt "Stokta olan" listesinde görünmüyor ama üstteki toplamdan düşüyor.
- Kanıt: `a4.py`.
- Öneri: yeniden düşmeden önce kalan denetlensin; yetmezse açmasın ya da açıkça uyarsın.

### 4 · HATA · orta-yüksek · Çok halılı işte fire yanlış
- (a) Bölünen iş: 3 adet 160×230, ilk halı bitince 1,40×9 m girilir (ekran "bu iş için kullandığınız toplam boy" diyor). Beklenen toplam fire 1,56 m². Olan: 8,92 m² fire tek halıya yazılıyor, ötekiler 0; raporda giriş 19,96 (gerçek 12,60). `servisler.py` `_bol` (268), `islem_bitir` (315). Kanıt `a4.py`, `a5.py`.
- (b) "Çıkan en×boy" / "Giren en×boy" adetle çarpılmıyor: 2 halı, 8,40 m² kullanıldı, çıkan 160×230 → çıkış 3,68, fire 4,72 (gerçek 1,04). `forms.py` `IslemBitirForm` (169). Kanıt `a5.py`.
- Öneri: (a) giriş, kalan halılarla m² oranında paylaşılsın; (b) ölçü × biten halı sayısı.

### 5 · HATA · orta · Stok etiketiyle açılan işte "başlatma geri al" malzemeyi iade etmiyor; aynı etiketle yeniden başlatınca 500
- Nerede: `servisler.py` `yeni_is_baslat` (503), `islem_geri_al` (733).
- Nasıl: 5 m² ile iş açılır, başlatma geri alınır → 5 m² stoğa dönmez. Aynı etiketle yeniden başlatınca **500 (IntegrityError, UNIQUE lotkaynagi)**. Başka etiketle başlatılırsa iki stoktan da 5'er düşer, ilki hiç dönmez (sonraki fire 10,52).
- Kanıt: `a5.py`. Öneri: başlatma geri alınınca o işin ilk `LotKaynagi` kaydı da silinsin.

### 6 · HATA · orta (etkisi ağır, olasılığı düşük) · Aşırı büyük ölçü bütün programı kilitliyor
- Nerede: Stok girişi (rulo). `models.py` `m2_hesapla` (469), `forms.py` `StokGirisForm` (647); aynısı Excel aktarımında.
- Nasıl: en 99999 cm × boy 999999 m kaydediliyor. Sonra pano, stok listesi, etiketler, toplu sipariş, dana post siparişi ve lazer bitirme ekranı **500 (InvalidOperation)**; ekrandan düzeltilemiyor. Excel'de "nan", "1e30", "99999999999" da aynı.
- Kanıt: `a1.py`, `a2.py`, `a7.py`. Öneri: m² için üst sınır (ör. 100.000) + okunabilir hata.

### 7 · HATA · orta · Toplu türde (Rono, Süet…) adet yazılınca m² ile satış kapanıyor
- Nasıl: Rono 42 m² var; üstüne 3,68 m² girilir, "Adet / rulo (isteğe bağlı)" kutusuna 2 yazılır → kayıt 45,68 m² / 2 adet. m² ile satış reddediliyor ("satılan adedi yazın"), 1 adet satınca **22,84 m²** düşüyor.
- Nerede: `servisler.py` `deri_sat` (1137), `stok_girisi` (1254). Kanıt `a3.py` §4.
- Öneri: toplu türde satış hep m² ile olsun, adet yalnız bilgi kalsın.

### 8 · MANTIKSIZ · orta · Aynı iş panoda bitirene, raporda başlatana yazılıyor
- Nasıl: Ali başlatır, Ayşe bitirir. Pano: Ayşe 1 iş, fire 0,52. Rapor + Excel: Ali'ye yazılmış, Ayşe hiç yok.
- Nerede: `raporlar.py` `personel_ozeti` (66), `bugun_kim_ne_yapti` (126). Rapor sayfası kuralı yazıyor ("İş, başlatan personelin hanesine yazılır"), yani gizli hata değil; ama iki ekran aynı kişi için farklı sayı veriyor. CLAUDE.md eksikler 4(b) başlatana yazmayı sorun saymış, yalnız pano düzeltilmiş. Kanıt `a7.py`.
- Öneri: raporda da bitiren.

### 9 · HATA · orta · Excel'den stok aktarımı
- Giriş birimi "Rulo", 30 m, en 140 → 42 yerine 30 m²; "Plaka" 5 adet 60×120 → 3,6 yerine 120 m²; "Adet" 15 → 15 m², adet boş.
- Toplu türde var olan kaydın üstüne eklenmiyor (aynı renkten iki kayıt).
- Lot No'suz satırlar ikinci yüklemede çoğalıyor; şablon "çoğalmaz" diyor.
- Var olan lot boş sütunla güncellenince adet ve kg siliniyor, kalan eksiye düşebiliyor (10 → −10), uyarı yok.
- Nerede: `excel_aktar.py` `ham_deri` (~225), `sayi` (~58). Kanıt `a7.py`.
- Öneri: ekrandaki girişle aynı `m2_hesapla` + `stok_girisi` kullanılsın; boş hücre = değiştirme.

### 10 · HATA · orta-düşük · Yardımcı malzeme girişinde 0 yazılınca 500
- Nerede: `malzeme_views.py:58`. Kanıt `a6.py`. Öneri: hata formda gösterilsin.

### 11 · HATA · düşük-orta · İptal edilen açık iş "bitmiş işlem" sayılıyor
- Panoda biten 18 → 19, raporda Ali'ye +3,68 m² giriş. `raporlar.py`. Kanıt `a7.py`. Öneri: iptal işler rapordan çıkarılsın.

### 12 · HATA · düşük · "1.250" satışta 1,25 m² okunuyor
- `satis_views.py` `_sayi` (27); Excel'de de aynı. Toplu siparişte "1.500" = 1500 okunuyor; stok girişi ise reddediyor: üç ekran üç ayrı davranış. Kanıt `a3.py`, `a7.py`.

### 13 · HATA · düşük · Reddedilen satışta yeni müşteri kaydı kalıyor
- `satis_views.py` satis_yeni (~80–125): müşteri satıştan önce açılıyor. Kanıt `a3.py` §5.

### 14 · HATA · düşük · Deri kesimde iki partiden düşerken ilk partinin ortalaması kullanılıyor
- 8 adet × 3 m² + 2 adet × 2 m²: beklenen 28, düşen 30 m²; ikinci partide 2 yerine 1 deri görünüyor. `forms.py` `_deri_m2_hesapla` (338). Kanıt `a6.py`.

## B. MANTIKSIZ / YORUCU

### 15 · MANTIKSIZ · orta · Fason teslimde sınır yok, geri alma yok
- 40 m² gönderilen işe 999 m² teslim yazılabiliyor (fire −958,75, %−2382), uyarı yok; teslim geri alınamıyor/düzeltilemiyor. `servisler.py` `fason_teslim_al` (1289). İptal hatasında bozuk yazı: "i̇ptal". Kanıt fason bölümü `a6.py`.
- Öneri: gönderilenden çoksa onay kutusu; yöneticiye "teslimi geri al".

### 16 · MANTIKSIZ · orta · Yardımcı malzeme eksiye düşüyor
- 10,5 stokta 50 fire → −39,5; 100 kullanım → −93, uyarı yok (ana malzemede engel var). İş iptalinde yardımcı malzeme dönmüyor, geri almada dönüyor. `servisler.py` `malzeme_duzelt` (1096), `_lotu_iptal_et` (816). Kanıt `a6.py`. (Bilinçli olabilir; en azından uyarı.)

### 17 · MANTIKSIZ · orta-düşük · Lazerde ölçü denetimi yok
- 3,68 m² halı için 0,42 m² kullanım kabul; fire 9 > kullanılan 4,20 sessizce kırpılıyor; çıkan > giren olunca raporda fire −1,80, panoda 0. Kanıt `a4.py`. Öneri: bir kez "emin misiniz".

### 18 · YORUCU · orta · Adetli deride sayım adetle yapılamıyor
- Düzeltmede yalnız kg/m² var; postlar sayılınca m²'yi elle hesaplamak gerekiyor. 40 m² / 10 adet stokta 60 m² sayım → 15 adet. Kanıt `a3.py` §3. Öneri: adetli stokta "Kaç adet var?" kutusu.

### 19 · MANTIKSIZ · düşük-orta · Yanlış girilen stok geri alınamıyor
- Aynı giriş iki kez gönderilince toplu türde ikisi de ekleniyor (42 → 84), aynı giriş uyarısı yok; "bu gelişi sil" yok. Yönetim ekranından m² 84 → 42 yapılınca Gelişler toplamı 84, üst yazı 42 kalıyor. Kanıt `a8.py`.

### 20 · MANTIKSIZ · düşük · Anlamsız girişler kabul ediliyor
- 0 m² giriş boş kayıt + etiket açıyor; plaka 1×1 cm → 0,00 m²; 2030 tarihli giriş, 2031 tarihli satış; adet 99999999999. Kanıt `a1.py`, `a3.py`.

### 21 · HATA · düşük · Stok listesi m² sınırının altına düşen türde "⚠️ Azaldı" yazmıyor
- Nasıl: Keçe en az 5.000 m², stokta 70 m². Pano "📉 Azalan stok (1) Keçe 70 m²" diyor, Stok sayfasında "Azaldı" yok. `stok_views.py:102` yalnız `min_kg`'ye bakıyor. Kanıt `a9.py`.
- Öneri: `min_m2` de sayılsın.

### 22 · HATA · düşük · Stok listesi 500 kayıttan sonrasını sessizce göstermiyor
- 527 stokta olan kayıtta sayfada 500 tanesi var, uyarı yok; üstteki toplam hepsini sayıyor. Hiç bulunamayan örnek: BNN-2025-0025…0027 (en eskiler, yani önce kullanılması gerekenler). `stok_views.py` stok_listesi `[:500]`. Kanıt `a10.py` (520 yapay kayıt). Bugünkü kayıt sayısıyla görülmez.
- Öneri: "ilk 500 gösteriliyor, arayın" yazısı.

### 23 · MANTIKSIZ · orta · Panonun altındaki iki ayar birbirini yalanlıyor
- Aynı ekranda: "Geçiş dönemi KAPALI: İşler **yalnızca etiketli stok** lotlarından başlatılır" ve "Stok okutma İSTEĞE BAĞLI: İş **yalnızca sipariş seçilerek** açılabilir". Doğru olan ikincisi: stok isteğe bağlıyken iş etiketsiz açılıyor. `pano.html:144` ve üstündeki kart. Kanıt `tel_pano.png` / `m4.jpg`.
- Öneri: stok okutma isteğe bağlıyken Geçiş dönemi kartı gizlensin (yalnız "zorunlu" iken anlamlı).

### 24 · YORUCU · orta · Hesaplar ve Raporlar tabloları telefonda sağdan kesik
- Hesaplar'da "Son giriş" yarım, satırın düğmesi ekran dışında; tablo yana kaydırılıyor ama bunu gösteren bir işaret yok. Raporlar'da "Toplam süre" sütunu aynı. Sayfanın kendisi taşmıyor. Kanıt `tel_hesap.png`, `tel_rapor.png`.
- Öneri: hesap adı düzenleme bağlantısı olsun ya da telefonda "Son giriş" gizlensin.

### 25 · YORUCU · düşük-orta · Pano telefonda ~7 ekran boyu
- İstasyon kartları tek sütun, çoğu "0 0 0" (13 istasyon ~3 ekran). En üstteki üç büyük düğme (İstasyon ekranım, QR Okut, İşlem Başlat) hemen üstündeki menünün aynısı; tablette işe yarar, ofis/yöneticide fazla. Kanıt `m4.jpg`.
- Öneri: telefonda iki sütun; üç büyük düğme yalnız istasyon hesabında.

### 26 · YORUCU · düşük · Stok girişi ve fason formları uzun
- Ana malzeme girişi telefonda 13 kutu / 2,8 ekran; Kg, Adet, Kalite, Not her girişte açık (Adet kutusu 7. bulgudaki hataya da davet ediyor). Fasonda 4 stok satırı hep açık (16 kutu / 2,5 ekran), oysa Satış'ta "+ Başka stok ekle" var. Kanıt `m1.jpg`, `m2.jpg`.
- Öneri: isteğe bağlılar "＋ Ayrıntı" altında; fasonda bir satır + "Başka stok ekle".

### 27 · FAZLA / belirsiz yazı · düşük
- Rapor açılınca 1–30 Aralık gösteriliyor ama Başlangıç/Bitiş kutuları boş (`tel_rapor.png`): kutular dolu gelsin.
- Yeni hesapta Bayi türü "Yalnızca tasarım stüdyosu" diyor; bayi artık katalogdan, Kolay Sipariş'ten ve toplu siparişten de sipariş veriyor (`tel_hesapyeni.png`).
- kg kullanılmayan stokta her yerde "0.00 kg / …" yazıyor (düzeltme, detay, hata mesajları); düzeltme yazısında ondalık nokta, listede virgül (`tel_duzelt.png`).
- Aynı ekran ailesinde "lot", "stok lotu", "kayıt", "stok no" karışık kullanılıyor.

## SAĞLAM çıkanlar
- Virgül/nokta ondalık; eksi ve yazı reddi; rulo, plaka, ayak, m² hesapları; tam sayı adet.
- Eskiden yeniye düşüm iki partiye yayılıyor; yetmezse hiçbir satır düşmüyor.
- Bitirmeyi geri alma (bölünmüş iş ve yardımcı malzeme dahil) ve iş iptali ana malzemeyi tam iade ediyor.
- Bağımsız muhasebe betiği bütün normal yollarda programla aynı kalanı verdi.
- Fason gönder / fazla gönder / çift satır / iptal / ikinci teslim denetimleri.
- Stoktan fazla satış reddi, satış iptali ve ikinci iptal.
- Stok zorunlu ve geçiş dönemi düğmeleri.
- Halı toplamları pano = rapor = Excel aynı.
- Yetkiler: tablet, ofis, bayi, girişsiz sayfa denemeleri; bozuk tarih değerlerinde 500 yok.
- Dana post: tekli siparişle onayda düşüm; satış fişi iptal edilince sipariş sayfasında "1 adet düşülecek" yeniden açılıyor (adet kayması dışında).
- Hesaplar: aynı ad (büyük/küçük harf farkıyla da) reddediliyor, yönetici kendi yetkisini düşüremiyor. Ödeme ayarları sayfası açılıyor.
- iPhone 13 ve 1366×900'de bakılan 18 sayfanın hiçbirinde sayfa yana taşmıyor, JavaScript hatası yok.

## BAKILAMAYANLAR
- Gerçek kamera ile QR okuma, etiket yazıcısından baskı, iPhone uygulaması içi Excel/PDF indirme.
- Lazer bitirme ekranının telefondaki görünüşü resimle incelenmedi (hesapları betikle denendi); hata mesajlarının ekrandaki görünüşü ve bekleme raporunun süre hesabı elle doğrulanmadı.
- Ödeme ayarlarını kaydetme ve Gemini anahtarı denenmedi (dış bağlantı yasak).
- Canlı veride hangi kayıtların etkilendiği bilinmiyor (canlıya bakılmadı).
