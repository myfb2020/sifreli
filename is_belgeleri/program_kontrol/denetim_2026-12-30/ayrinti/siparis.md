# Denetim: ofisin sipariş işleri (siparis)

Kanıt betikleri bu klasörde: `t1.py … t6.py` (çalıştırma: `bash kos.sh t1`), ekran: `ekran*.png`. Kod sürümü c507235. Dosya yolları `uretim_takip/uretim/` altındadır.

## Bulgular

### 1 · HATA · YÜKSEK · "Sipariş formu bayiye gönderildi" yazıyor ama hiçbir şey gitmiyor
- **Nerede:** sipariş ve toplu sipariş sayfası, "Sipariş formunu gönder, ödeme bekle"; `tasarim_views.py:463`, `toplu_views.py:872`, `post_views.py:250`; sessiz çıkış `bayi_views.py:151-156`.
- **Nasıl:** Bayi hesabı OLMAYAN müşteri (Deniz Dekorasyon) → yeni sipariş, Onaylamadan kaydet → 50 $/m² → formu gönder.
- **Olan:** "sipariş formu bayiye gönderildi; ödeme bekleniyor" yazıyor; oluşan mesaj sayısı 0, WhatsApp bağlantısı da çıkmıyor. Aynı yanlış söz: "bayiye teşekkür mesajı gitti" (`odeme_views.py:278,365`, `toplu_views.py:904,934`), "bayiye bildirildi" (`tasarim_views.py:410,470`, `toplu_views.py:819`).
- **Beklenen:** Gitmediyse söylemeli ve yolu göstermeli.
- **Kanıt:** t1 (SP-2026-0040, mesaj sayısı 0).
- **Düzeltme:** `bayiye_haber` gitti/gitmedi döndürsün; gitmediyse yazı "Müşterinin uygulama hesabı yok: formu WhatsApp'tan gönderin" olsun, yanında PDF/Paylaş düğmesi. Sahibinin "formu nasıl göndereceğimi bulamıyorum" sorusunun bir nedeni bu.

### 2 · HATA · YÜKSEK · Ödeme bekleyen siparişte tutar boşaltılınca ödeme girişi çöküyor, ama ödeme kaydediliyor
- **Nerede:** `odeme_views.py:281` (`istenen_odeme - odenen`), boş tutara izin: `tutar_kaydet` `odeme_views.py:326`.
- **Nasıl:** formu gönder (durum: ödeme bekleniyor) → Tutarı değiştir, kutuyu boş kaydet → Ödeme al 10 $.
- **Olan:** 500 hata sayfası; 10 $ yine de kayıtlı. Kullanıcı hatayı görüp yeniden basarsa ödeme iki kez yazılır.
- **Kanıt:** t3 A3 (SP pk 71, TypeError, odenen=10).
- **Düzeltme:** ödeme beklenirken boş tutar kabul edilmesin; 281. satırda tutar yoksa kalan hesaplanmasın.

### 3 · HATA · YÜKSEK · Onaydan sonra ölçü/adet değişince tutar eski kalıyor
- **Nerede:** `siparis_views.py:198-207` (yalnız "onay" durumunda ve ofis siparişinde yeniliyor).
- **Nasıl:** 2 × 160×230, 50 $/m² = 368 $; onaylandı; Düzenle → 3 × 200×300.
- **Olan:** satır 900 $, sipariş tutarı 368 $, kalan 268 $; hiçbir uyarı yok. Müşteri formunda satır 900,00, TOPLAM 368,00. Ödeme beklenirken de aynı: adet 1→2, 184 $ ödenince "borç yok" sayılıp üretime geçiyor.
- **Kanıt:** t1 bölüm 5, `form_eski_tutar.png`; t3 A4.
- **Düzeltme:** m² fiyatıyla yazılmış tutar iptal/sevk dışındaki her durumda yenilensin ve "tutar 368 → 900" yazısı çıksın (toplu siparişte bu zaten yapılıyor).

### 4 · HATA · YÜKSEK · Noktalı para yazımı toplu siparişte ve fiyat listesinde yanlış okunuyor
- **Nerede:** `toplu_views.py:82` `_ondalik`; tekli m² fiyatı `odeme_views.py:112`.
- **Nasıl / olan:**
  - Toplu ön ödeme "1.000" → 1 $ kaydedildi (9.000 $'lık siparişte 1 $ gelince üretim başlar).
  - Toplu ön ödeme "1.250,50" → sessizce yok sayıldı, form ön ödemesiz gitti. "99999" (tutardan büyük) da sessizce silindi.
  - Toplu satır fiyatı "1.250" → 1,25 $; 9.000 $'lık sipariş 75 $ oldu.
  - Fiyat listesi "1.000" → 1,00 $ kaydedildi.
  - Tekli m² fiyatı "2.500" TL → 2,50 TL.
- Aynı ekrandaki "şu kadarı ödendi" kutusu ve dana post fiyatı aynı yazımı doğru (1.500 = 1500) okuyor.
- **Kanıt:** t2 bölüm 6, t1 bölüm 6/7.
- **Düzeltme:** hepsi `_para_oku` kullansın; okunamayan ya da tutarı aşan ön ödeme hata versin.

### 5 · HATA · ORTA · Toplu siparişte bir halının sevki geri alınınca sipariş "Sevk edildi"de takılıyor
- **Nerede:** `models.py:1395` `durumu_yenile` (sevk → açık yolu yok), `toplu_views.py:981`.
- **Nasıl:** iki halılı toplu sevk edildi → bir halının sayfasında sevki geri al.
- **Olan:** halı "Üretimde", toplu "Sevk edildi"; toplu sayfada sevk kartı yok, sevk adresi 404. Yalnız halının kendi sayfasından yeniden sevk edilebiliyor.
- **Kanıt:** t2 bölüm 3 (TS-2026-0008). **Düzeltme:** sevk olmayan halı varsa toplu "açık"a dönsün.

### 6 · HATA · ORTA · Sevki geri alınan bitmiş halı "Üretimde" görünüyor
- **Nerede:** `siparis_views.py:345`. Bütün işleri tamamlanmış sipariş geri alınınca "Üretimde" oluyor, hiçbir istasyonda işi yok. Toplu "Hazır olanları sevk et" listesine de girmez. Beklenen: "Tamamlandı" (dana postta öyle).
- **Kanıt:** t2 3b (SP pk 56). **Düzeltme:** bitmemiş iş yoksa "tamamlandi".

### 7 · HATA · ORTA · Para birimi değişince alınmış ödemenin birimi de değişiyor
- **Nerede:** ödemede birim tutulmuyor (`models.py:1060`), `tutar_kaydet`.
- **Nasıl:** 100 $ ödeme alındı → tutar 9.000 TL yapıldı. **Olan:** Alınan ödemeler raporunda "100 TL", kalan 8.900 TL.
- **Kanıt:** t5 (SP-2026-0088). **Düzeltme:** ödeme varken para birimi değiştirilemesin.

### 8 · HATA · ORTA · Tekli siparişte fazla ödeme uyarısı yok
- 100 $ alınmışken tutar 60 $ yapıldı → "tutar kaydedildi", kalan 0; 40 $ fazlalık hiçbir yerde yazmıyor. Toplu siparişte ve dana postta uyarı var. `odeme_views.py:341-351`. **Kanıt:** t1 bölüm 9. **Düzeltme:** aynı uyarı buraya da.

### 9 · HATA · ORTA · Aramada Türkçe büyük/küçük harf tutmuyor, aynı müşteri iki kez açılıyor
- **Nerede:** `siparis_views.py:53`, `toplu_views.py:635`; müşteri `forms.py:497`, `post_views.py:85`, `toplu_views.py:400` (`iexact`).
- "çınar" → 0 sonuç, "Çınar mob" → bulunuyor. "DENİZ DEKORASYON" ve çift boşluklu "Deniz  Dekorasyon", kayıtlı "Deniz Dekorasyon" varken yeni müşteri açtı (borç, form ve fiş eşleşmesi bölünür).
- **Kanıt:** t5. **Düzeltme:** Türkçe küçük harfe çevirip karşılaştıran ortak yardımcı (`stok_birlestir.kucuk` var).

### 10 · HATA · ORTA · Uzun duyuruda düğme ve PDF bağlantısı kesiliyor
- **Nerede:** `duyuru_views.py:62` (`metin[:1000]`, bağlantılar en sonda; kutu 1500 harf kabul ediyor). 1200 harflik duyuruda bayinin mesajında paketler ve PDF bağlantısı yok. Havale bilgisi çok uzunsa sipariş formu mesajında da aynı risk (OLASI, `bayi_views.py:157`).
- Ayrıca "son gün" geçmiş tarih kabul ediliyor, yine de "ana sayfada bant" diyor.
- **Kanıt:** t5. **Düzeltme:** yazı kesilsin, bağlantılar korunsun; geçmiş gün reddedilsin.

### 11 · HATA · ORTA · Toplu siparişin halısında müşteri tek başına değiştirilebiliyor
- **Nerede:** halının Düzenle sayfası, `siparis_views._siparis_kaydet`. TS-2026-0025 Deniz Dekorasyon'da kaldı, halısı Örnek Halı'ya geçti. Örnek Halı'nın bayi ana sayfasında halı görünmedi, form adresi yönlendirdi (sızıntı kanıtlanmadı).
- **Kanıt:** t4, t6. **Düzeltme:** toplu satırda müşteri alanı kapalı olsun.

### 12 · HATA · ORTA · "Onaylanmadı" denen sipariş geri açılamıyor
- **Nerede:** `tasarim_views.py:410`, `toplu_views.py:819`. Yanlışlıkla "Onaylanmadı, iptal et"e basılınca sipariş iptal oluyor ama Düzeltmeler'e kayıt düşmüyor; normal iptal oradan geri açılıyor, bu açılamıyor.
- **Kanıt:** t1 bölüm 10, t4. **Düzeltme:** ret de `siparis_iptal` / `toplu_iptal` üzerinden geçsin.

### 13 · MANTIKSIZ · ORTA · Toplu siparişin halısı tek başına sevk edilirken ödeme eksik uyarısı yok
- 272,40 $ borçlu toplunun halısı kendi sayfasından uyarısız sevk edildi; toplu sayfası aynı durumda kutu istiyor. `siparis_views.py:327`. **Kanıt:** t2 bölüm 3. **Düzeltme:** halı topluysa toplunun kalanına bakılsın.

### 14 · HATA · DÜŞÜK · Ofisin kendi toplu siparişi "yeni bayi siparişi" sesi çalıyor
- `bayi_views.py:1170-1173`. Ofis toplu siparişi onaylamadan kaydedince sayaç 0 → 1; tekli siparişte bu ayıklanmış. **Kanıt:** t4.

### 15 · YORUCU · DÜŞÜK · Teslimi yaklaşan toplu sipariş için halı başına ayrı mesaj
- 5 satırlık toplu → ofise 5 ayrı "Termin hatırlatması"; Exclusive pakette onlarca olur. `odeme_views.py:465`. **Kanıt:** t4. **Düzeltme:** toplu başına tek mesaj.

### 16 · HATA · DÜŞÜK · Ölçü ve adette üst sınır yok (tekli)
- 99999 × 230 cm ve 1.000.000 adet kabul edildi (toplu siparişte 20–1500 cm, 999 adet sınırı var). **Kanıt:** t5.

### 17 · HATA · DÜŞÜK · Bozuk sayı ("nan", "Infinity") sayfayı çökertiyor
- `toplu_views.py:123,129,832,835,841,1175`. Elle yazılması beklenmez; 4. bulgunun düzeltmesiyle birlikte kapanır. **Kanıt:** t2.

### 18 · DÜŞÜK · Küçükler
- HATA: sevk edilmiş sipariş iptal edilip geri açılınca sevk tarihi boş kalıyor (t4).
- HATA: çek vadesi 2020, ödeme tarihi 1999 kabul ediliyor (t3 A).
- MANTIKSIZ: son sipariş tamamen silinince numarası sonraki siparişe veriliyor (SP-2026-0076 iki ayrı siparişte kullanıldı, t4); gönderilmiş eski formla karışabilir.
- MANTIKSIZ: aynı ödeme arka arkaya iki kez kaydedilirse sunucu uyarmıyor (t5; tarayıcıda çift dokunuş kilidi var).

## Ekran turu (iPhone 13 + 1366×900, `ekran.js`, `ekran2.js`)

### 19 · MANTIKSIZ · YÜKSEK · Sipariş formunun yolu zor bulunuyor (sahibinin bugünkü sorusu)
- **Normal "Kaydet"ten sonra:** sayfada form düğmesi yok, nedeni de yazmıyor; önce Ödeme kartında kapalı duran "Tutar yaz" açılıp fiyat kaydedilmeli. `_odeme_karti.html:25`. Form adresi elle açılınca çalışıyor. **Kanıt:** t8.
- **Fiyat yazılıysa:** form düğmesi Ödeme kartında; onay bekleyen siparişte telefonda sayfanın ~1.980. pikselinde (2–3 ekran aşağıda). Toplu siparişte ise en üstte.
- **"Onaylamadan kaydet"ten sonra** Siparişler'e dönünce sipariş varsayılan listede yok; yalnız "2 sipariş onay bekliyor, Göster" yazısı var.
- **İki benzer düğme:** "Fiyatı kaydet, sipariş formunu aç" ve "Sipariş formunu gönder, ödeme bekle". Hesabı olmayan müşteride ikincisi hiçbir şey göndermiyor (bulgu 1); doğru yol birincisi → 📤 Paylaş.
- **Düzeltme (yeni düğme eklemeden):** "📄 Sipariş formu" tekli sayfada da en üste, Ödeme al'ın yanına taşınsın, karttaki kalksın; tutar yoksa dokununca fiyat kutusuna götürsün. Uygulama hesabı olmayan müşteride "gönder, ödeme bekle" yerine "Ödeme bekle" yazsın.

### 20 · MANTIKSIZ · ORTA · Telefonda toplu sipariş onaylanırken toplam ve fiyat kutusu ekran dışında
- 390 px ekranda satır fiyatı 344–424, toplam 461–519 pikselde; tabloyu yana kaydırmadan görünmüyor. "Ödeme ve onay" kartında da toplam yazmıyor: ofis tutarı görmeden "Ödendi, onayla"ya basabiliyor. **Kanıt:** `ekran_tel_tonay.png`, ekran2. **Düzeltme:** onay kartının başına "Toplam $…" yazılsın.

### 21 · YORUCU · ORTA · Tekli sipariş girişi ve onay ekranı uzun
- Yeni sipariş telefonda 2.457 piksel (yaklaşık 3–4 ekran), 17 kadar alan; çoğu isteğe bağlı (lazer deseni, deri türü, iki ayrı renk alanı, kenar, acil). Öneri: müşteri, fotoğraf/model, halı türü, ölçü, teslim üstte; ötekiler "Diğer ayrıntılar" altında.
- Onay ekranında "Tutar" kutusu üstte, asıl doldurulacak "m² fiyatı" dört alan aşağıda. m² fiyatı öne alınmalı.
- Yazı eski: "her ölçü satırı için ayrı iş açılır" (`siparis_yeni.html:10`); bütün ölçüler tek işte.

### 22 · FAZLA · DÜŞÜK · Tekrarlanan düğmeler
- Siparişler listesinde her kartta "Ödeme al" (telefonda liste sayfasında 39 düğme/bağlantı, üstte 6 düğme). Bilinçli karar (2026-12-23), yalnız kalabalık olarak not edildi.
- Onay bekleyen siparişte "Öne al" çalışıyor ama iş henüz istasyonda değil; onaydan sonra gösterilmesi yeter.
- Ofis kullanıcısının onay kartlarında "Bayiye not", "bayiye tutar gider" yazıyor; müşteri bayi olmayabilir.

## Sağlam çıkanlar
- Ödeme: fazla, eksi, sıfır, harf reddediliyor; çekte vade zorunlu; ileri tarih reddediliyor; tarayıcıda çift dokunuş tek kayıt; ödemeyi yalnız yönetici siliyor, kalan doğru dönüyor.
- Ön ödeme gelince üretime geçiş; bayi hesabı olan müşteride mesaj + WhatsApp bağlantısı; bayi formunu açabiliyor.
- Toplu: ara toplam, %10 indirim, kısmi/tam/ödemesiz onay, satır iptalinde yeni tutar + fazla ödeme uyarısı, satır iptal → toplu iptal → geri açma sırası, iptal etmeden silinememe, silince satırların da gitmesi.
- Eko paket + ek ürün 3.235,96 $ (indirim yalnız pakete); paket satırı iptalinde 3.063,92 $; form 2 sayfa.
- Dana post: tekli ve toplu, stoktan düşme, kısmi ödeme sınırı, sevk ve geri alma, iptalde stoğa dönüş.
- Aynı sipariş uyarısı (tekli, toplu), ikinci onayla kayıt.
- İptal edilmiş siparişte onay, tutar, ödeme, sevk, düzenleme kapalı; tamirdeki siparişte sevk/iptal kapalı.
- Fiş okuma sonrası ekran (taklit cevapla): ölçü/m² ve toplam uyarıları, paket açılması, bozuk dosya mesajı.
- Yetki: lazer hesabı 17 ofis sayfasının hepsinde 403; bayi yönlendiriliyor, başkasının formu 404; ofis fiyat değiştiremez, Ödeme ayarları ve Düzeltmeler'e giremez.
- Bozuk süzgeç adresleri ve ters tarih aralığı çökmüyor; Excel çıktısı açılıyor. 16 ekranda telefonda sayfa taşması yok, sayfa betiği hatası yok.

## Bakılamayanlar
- Gerçek Gemini fiş okuması, gerçek WhatsApp / telefon bildirimi / iPhone'da PDF paylaşımı (dış bağlantı yasak).
- Toplu siparişte tamirdeki halıyla sevk; Excel içeriğinin hücre hücre denetimi; Bayiler sayfasında davet kodu / hesap kapatma işlemleri; duyuruda resim; istasyona ilet.
- Bütün test takımı çalıştırılmadı.
- Not: bu klasördeki veritabanı denemelerle değişti (yeni müşteriler, siparişler); canlıya ve c:/Project'e dokunulmadı.
