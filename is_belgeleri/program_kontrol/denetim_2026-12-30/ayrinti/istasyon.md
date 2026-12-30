# ATÖLYE / İSTASYON DENETİMİ
Sürüm c507235, ayrı veritabanı kopyası. Kanıt betikleri bu klasörde (`t1.py`…; `kos.sh` ile koşar). Yollar `uretim_takip/uretim/` altında.
"HATA" = betikle ya da ekranla gösterildi. "OLASI" = yalnız koddan.

## A. Sipariş / halı takılıp kalıyor (en önemliler)

### 1 · HATA · yüksek — Üretimdeyken tamir açılan sipariş hiç "tamamlandı" olmuyor
- Nerede: `servisler.py:415` (islem_bitir sonu) ve `servisler.py:707` (tamir_bitti)
- Adımlar: üretimdeki siparişe Zig-zag'dan 🔧 Tamir → üretim işi tamirden ÖNCE biter → sonra tamir biter.
- Beklenen: sipariş "Tamamlandı". Olan: bütün işler bitti, hiçbir istasyonda iş yok, sipariş sonsuza dek "Üretimde". (Tersi sıra doğru çalışıyor.)
- Neden: 415. satır açık tamir işini de "bitmemiş iş" sayıyor; tamir bitince kimse siparişi yeniden denetlemiyor.
- Kanıt: t2.py S1; t8.py K (tamir bitişi geri alınınca da aynı).
- Düzeltme: 415'te `tur="tamir"` hariç tutulsun; tamir_bitti sonunda da "bütün üretim işleri bitti mi" denetimi yapılsın.

### 2 · HATA · yüksek — Biten siparişte iki tamir, eskiden üretimde de tamir olduysa sipariş "Üretimde"ye dönüyor
- Nerede: `servisler.py:583-584`
- Adımlar: üretimdeyken bir tamir açılıp bitti → sipariş tamamlandı → sonradan iki tamir daha açıldı, ikisi de bitti.
- Beklenen: "Tamamlandı" (ya da "Sevk edildi"). Olan: "Üretimde", hiçbir istasyonda iş yok.
- Neden: ikinci açık tamir, "önceki durum"u siparişin İLK tamirinden (o zaman üretimdeydi) alıyor.
- Kanıt: t8.py N. Düzeltme: hâlâ AÇIK olan tamirin (`bitis` boş) önceki durumu alınsın.

### 3 · HATA · yüksek — Yanlış açılan tamir iptal edilince sipariş "Tamirde" kilitleniyor
- Nerede: `servisler.py:816/842` (iş iptali TamirKaydi'nı kapatmıyor), `siparis_views.py:312` (izinli geçişlerde "tamirde" yok)
- Adımlar: sevk edilmiş siparişe tamir aç → iş sayfasından tamir işini iptal et.
- Olan: sipariş "Tamirde" kalıyor, tamir Tamirler'de "Açık" görünüyor, istasyonda iş yok; yönetici bile sevk / iptal edemiyor ("Bu durum değişikliği yapılamaz."). Tek dolambaç: yeni tamir açıp bitirmek.
- Kanıt: t2.py S3, t3.py S3b. Düzeltme: iş iptalinde tamir işiyse `tamir_bitti(lot)` çağrılsın.

### 4 · HATA · yüksek — İş iptal edilince halı kayboluyor, sipariş "Üretimde" hayalet kalıyor
- Nerede: `servisler.py:842` (is_iptal), `servisler.py:74` (siparis_islerini_ac)
- Adımlar: (a) tek işli siparişte iş iptal; (b) 2 halılık siparişte biri bitmiş, öteki iptal.
- Olan: (a) sipariş üretimde ama hiçbir istasyonda yok, yeni iş de açılmıyor; (b) kalan her şey bitmiş ama sipariş tamamlanmıyor. Hiç uyarı yok.
- Kanıt: t2.py S4, S5. Tek çıkış: 🛠 Düzeltmeler'den iptali geri açmak.
- Düzeltme: iptalden sonra kullanıcıya "Bu siparişte 1 halı işsiz kaldı" uyarısı + "Yeniden iş aç"; kalan işlerin hepsi bittiyse sipariş tamamlansın.

### 5 · HATA · orta — Sipariş iptal edilince tamir kaydı "Açık" kalıyor
- Nerede: `servisler.py:875` (siparis_iptal). Tamirler "Açık" listesinde sonsuza dek duruyor. Kanıt: t3.py S22. Düzeltme: 3 ile aynı yerde kapanır.

## B. İş yanlış istasyona gidiyor

### 6 · HATA · orta-yüksek — Başlat sayfası, basılan ekranın istasyonunu bilmiyor
- Nerede: `templates/uretim/_ist_satir_gelen.html:24` (bağlantıda istasyon yok), `views.py:161-165`
- Adımlar: Lazer 1 tableti Lazer 2 ekranını açar → Bekleyen'de ▶ Başlat. "Lazer kesim 1" seçili gelir; usta fark etmeden Başlat derse iş Lazer 1'e yazılır (makine raporu yanlış). Zig-zag tableti Biye ekranında ya da ortak tablet Lazer 2 / Kenar dikişi ekranında ise kutu boş gelir (her seferinde fazladan seçim).
- Kanıt: t7.py G. Düzeltme: bağlantıya `&asama=<ekranın istasyonu>`, sayfada onu seçili getir.

### 7 · HATA · orta — Yanlış başlatma geri alınınca kenar istasyonu yanlış kalıyor
- Nerede: `servisler.py:153` (kenar_belirle), `:733` (islem_geri_al)
- Adımlar: kenarı belli olmayan iş Biye'de yanlışlıkla başlatılır, geri alınır.
- Olan: siparişin kenarı "Biye" kalır; iş, asıl yapacak olan Kenar dikişi ekranından kaybolur. Kanıt: t3.py S6.
- Düzeltme: başlatma geri alınınca, kenarı bu başlatma yazdıysa boşaltılsın.

### 8 · HATA · orta — Kenar dikişindeki TAMİR, yeni halının kenarını da belirliyor
- Nerede: `servisler.py:153`. Kenarı belirsiz siparişte Kenar dikişi'nde tamir başlatılınca üretim işi de Kenar dikişi'ne bağlanıyor, "Sonra nereye?" hiç sorulmuyor. Kanıt: t3.py S7.
- Düzeltme: tamir işinde kenar_belirle çağrılmasın.

### 9 · MANTIKSIZ · orta — Rota atlanabiliyor
- Nerede: `forms.py:137` IslemBaslatForm. Hiç lazere girmemiş iş Biye'de başlatılıp bitirildi → iş ve sipariş "Tamamlandı", uyarı yok. Kanıt: t3.py S8.
- Düzeltme: sıradaki istasyon değilse bir kez "Bu iş daha Lazer'den geçmedi, yine de başlat?" sorusu.

## C. Metrekare ve fire

### 10 · HATA · orta-yüksek — Bölünen işte fire çok yüksek çıkıyor
- Nerede: `servisler.py:368-384`
- Adımlar: 3 halılık (160×230) iş; ilk halı biterken 3 halının malzemesi (12,60 m²) girilir (program "malzeme işe bir kez girilir" der), kalan 2'si sonra biter.
- Beklenen fire 1,56 m² (%12,4). Raporda 8,92 m² (%44,7). Kanıt: t6.py A.
- Düzeltme: işin fire'ı, işin bütün halılarının net m²'sine göre bir kez hesaplansın.

### 11 · HATA · orta — Rulo boyu metre yazılınca uyarı yok, halı 0,04 m² oluyor
- Nerede: `forms.py:169`, `servisler.py:368-384`
- Adımlar: kesim en 160, boy "2,6" (metre) → 0,04 m² stoktan düşer, halı 0,04 m² sayılır. Kullanılan < halının net m²'si olan her durumda sessizce kabul (1,96 < 3,68). Kanıt: t7.py E, t6.py D, t5.py.
- Düzeltme: kullanılan < net ise "Halı 3,68 m² ama 0,04 m² yazdınız, boyu cm mi?" uyarısı; halının m²'si her zaman ölçüden.

### 12 · HATA · orta — Malzemeli bitirme geri alınınca m² eski hâline dönmüyor
- Nerede: `servisler.py:372` (giris_m2 üzerine yazılıyor), `:777` (geri alma oradan okuyor)
- Olan: stok doğru dönüyor ama halı 3,68 yerine 4,20 / 12,60 m² kalıyor; malzemesiz yeniden bitirilirse fire −8,92 çıkıyor. Kanıt: t6.py B, t7.py F.

### 13 · HATA · düşük — Çirkin sayı ve saçma fire kabulü
- "37.80000000000000 m² var" iletisi; fire kutusuna 99 yazılınca kabul, çıkan 0,00. Kanıt: t6.py C.

## D. Akış

### 14 · MANTIKSIZ · orta — Açık tamiri olan sipariş uyarısız sevk ediliyor
- Nerede: `models.py:935` (bitmemis_isler tamiri saymıyor), `siparis_views.py:309`. Tamir işi istasyonda beklemeye devam ediyor. Kanıt: t3.py S9b. Düzeltme: sevk uyarısına açık tamir de girsin.

### 15 · MANTIKSIZ · düşük-orta — Tek halılık tamir "160 × 230 cm × 3" yazıyor
- 3 halılık siparişin bir halısı tamirdeyken satırda 3 halı görünüyor; usta kaç halı arayacağını bilmiyor. Kanıt: t3.py S23. Düzeltme: tamir satırında "1 halı (siparişte 3)".

### 16 · YORUCU · düşük-orta — Tamirin ilk istasyonunda "✓ Bitti" yok
- Tamir, düğmenin olduğu istasyonlarda bile ilk adımda Başlat + Bitir ister (ikinci adımda ✓ Bitti var). Kanıt: t8.py J. Nerede: `servisler.hizli_bitirilir_mi` (son istasyon yoksa hayır). Düzeltme: tamir işinde lazer dışında serbest.

### 17 · HATA · düşük — Sevk edilmiş siparişin yarım işi "İşlem başlat" listesinde duruyor
- Kanıt: t3.py S9.

### 18 · YORUCU · düşük — Aynı hataya iki yazı / çift Bitir
- Sayı yanlışken iki hata birden çıkıyor (t5.py). Bitir'e iki kez basılınca usta istasyon ekranına değil iş sayfasına düşüyor (t3.py S11).

## E. Ekran kolaylığı (usta gözüyle)

### 19 · YORUCU · orta — Telefonda istasyon ekranında ilk iş görünmüyor
- iPhone 13'te (görünen yükseklik 664) ilk ▶ Başlat 711. noktada: üstte 4 düğme, 3 sekme, 4 süzgeç kutusu. Mağaza uygulamasında indirme bandı olmadığı için ~90 nokta yukarı gelir, yine ancak ilk iş görünür. iPad'de sorun yok.
- Kanıt: r7_tel_lazer.png, r20_bant.png, e2.js. Nerede: `templates/uretim/istasyon_ekrani.html`.
- Düzeltme: telefonda 4 süzgeç "🔍 Ara / süz" tek düğmesinin altında kapalı dursun; "Sesli uyarıyı aç" bir kez açılınca küçülsün. (Mesajlar zaten üst menüde de var.)

### 20 · YORUCU · orta — Lazer "İşlem Bitir" sayfası çok uzun
- Tek halı için 14 kutu, telefonda 2,7 ekran boyu; hepsi "isteğe bağlı". Bitir düğmesi en altta. Kanıt: r8_tel_bitir.png.
- "Lazer çıkışı" (çıkan en, boy, fire) ve 3 satır "Yardımcı malzemeler" çoğu işte boş kalıyor.
- Düzeltme: ikisi "＋ Ayrıntı" altında kapalı gelsin; Bitir düğmesi malzemeden hemen sonra.

### 21 · YORUCU · orta — Tamirde sipariş numarasının tamamı istenir
- 🔧 Tamir'de "88" ya da "0088" yazınca "bulunamadı"; yalnız tam "SP-2026-0088" kabul. Tablette harf + tire + yıl yazmak zor. Kanıt: t8.py P, t10.py D. Nerede: `forms.py:855` (ofiste `siparis_views.py:484`).
- Düzeltme: yalnız rakam yazılınca bu yılın SP numarası aransın. Aynı ekranda "Sipariş numarası yok mu?" bağlantısı Tamiri aç düğmesine bitişik (21 nokta boy, r3_ipad_tamir.png); eldivenle yanlış basılır, araya boşluk.

### 22 · MANTIKSIZ · orta — Panoda birbiriyle çelişen iki ayar cümlesi
- "Geçiş dönemi KAPALI: İşler yalnızca etiketli stok lotlarından başlatılır." hemen altında "Stok okutma İSTEĞE BAĞLI: İş yalnızca sipariş seçilerek açılabilir." İkincisi doğru (`servisler.py:513-520`). Kanıt: r11_pano.png; `templates/uretim/pano.html:138-150`.
- Düzeltme: geçiş dönemi satırı yalnız açıkken görünsün; iki ayar panodan ayarlar sayfasına taşınsın (her gün bakılan ekranda gerek yok).

### 23 · FAZLA · düşük — Pano üstündeki QR Okut ve İşlem Başlat soldaki menüde de var
- Yönetici/ofis işe kendisi başlamıyor. Kanıt: r11_pano.png (`pano.html:8-9`, `base.html:385-387`). Düzeltme: ofis/yöneticide kaldır, tablette kalsın.

### 24 · FAZLA · düşük — İş sayfasında kg tablosu ve "Islatma ve tabaklamada kg artabilir" notu
- Bu atölyede kg girilmiyor, hep 0,00. Kanıt: r10_tel_is.png (`lot_detay.html:54-57`). Düzeltme: kg sütunu ve not kalksın.

### 25 · MANTIKSIZ · düşük — "Tamirde" sayıları tutmuyor
- Pano "Tamirde 4 halı", Tamirler "Açık 7". 3 ve 5 numaralı hataların sonucu. Kanıt: r11_pano.png, r13_tamirler (e1.js çıktısı "Açık 7").

### 26 · YORUCU · düşük — Panoda Lazer 1 ve Lazer 2 aynı işleri ayrı ayrı sayıyor
- İkisi de "13 gelen" yazıyor; 26 iş sanılır, oysa aynı 13 iş (alternatif makine). Kanıt: r11_pano.png. Düzeltme: "13 gelen (ortak)".

### 27 · YORUCU · düşük — Süzgeçte "yildiz" yazınca "Yıldız" bulunmuyor
- Kanıt: e2.js (Yıldız → 2 iş, yildiz → 0). `istasyon_ekrani.html:148`. Düzeltme: ı/i, ş/s, ğ/g… eşit sayılsın.

## SAĞLAM ÇIKANLAR
- 7 halı türünün hepsi 3 adetle, her istasyonda 1'er 1'er bölünerek baştan sona yürüdü: sıra doğru, halı kaybolmuyor, iki yerde görünmüyor (t1).
- Çok ölçülü sipariş (160×230 ×2 + 80×150 ×3) ölçü ölçü bölünüp tamamlanıyor (t9 C).
- Tamir: istasyondan, ofisten (kaynak halı + 3 istasyon), kayıtsız halı, iki açık tamir bir arada (hiç üretimde tamir olmadıysa), sevk edilmişin "sevk"e dönmesi, bitişi geri alma (t8 J, L, M, O).
- İş iptali ve Düzeltmeler'den geri açma, tamir işi dahil (t10 B, C).
- "Sonra nereye?" bir kez soruluyor; toplu kart "Hepsi bitti" tek cevapla; başka istasyonun işi numarayla gönderilse de bitmiyor (t10 G).
- Yetki: tablet hesapları sipariş, ödeme, fiyat, bayi, rapor, tamirler, düzeltmeler, hesaplar, stok girişi/satışa giremiyor; öncelik yalnız ofis + lazer; kalan istasyonları tamamlama tablete kapalı; hiçbir adreste 500 yok (t4, t5, t9, t10).
- PIN: yanlış, boş, kısa reddediliyor (t5). Stoktan fazla / eksi / harf / bilinmeyen etiket reddediliyor, bir satır yetmezse hiçbiri düşmüyor (t6).
- Otomatik yenileme (değişiklik yoksa 204, yeni iş gelince gelir); bağlantı yok bandı 19 sn'de çıktı, internet gelince kalktı; süzgeç yenilemede kalıyor (t9 B, e2).
- Mesajlar: boş / 501 harf / yanlış iş no reddediliyor; "Getirildi" yalnız ofis; açık talebi kimse silemiyor. İş notunda ortak tablet ad + PIN istiyor (t9).
- iPad, iPhone, 1366×900: 13 ekranda yana taşma yok, asıl düğmeler ≥ 40 nokta. Ortak iPad'de Başlat: iş ve istasyon dolu geliyor, yalnız ad + PIN.
- ✓ Bitti tek dokunuş + onay sorusu.

## BAKILAMAYANLAR
- Gerçek tablet/telefon, eldivenle dokunma, kamerayla QR, sesli uyarı, telefon bildirimi.
- Aynı anda iki tabletin aynı işi bitirmesi (gerçek eşzamanlılık); yalnız arka arkaya iki kez denendi.
- "Stok okutma zorunlu" açıkken uçtan uca akış; tablet giriş kaydı sayfasının içeriği (/rapor/tablet/); yardım videosunun kendisi izlenmedi.
- Not: ekranlardaki "60 gün bekliyor" yazısı kendi denememin (t6) tarihleri geri almasından, hata değil.
