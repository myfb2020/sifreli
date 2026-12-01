# Yerel (native) bayi uygulaması – düzeltilmiş prompt

Saklandı: 2026-12-01. **Şimdi kullanılmayacak.** Mağaza yayını (TWA + Capacitor) bittikten sonra,
gerçekten gerekirse (en erken 2027 baharı) kullanılır. Kapsam yalnız bayi + müşteri ekranları;
ofis, tablet ve istasyon ekranları web'de kalır.

Neden düzeltildi: ilk prompt "mevcut API'yi ve JSON şemalarını koru" diyordu. Bizim programda böyle bir
API yok: 111 adresin neredeyse hepsi sunucuda hazır ekran (HTML) üretiyor, yalnız birkaç yardımcı adres
JSON veriyor. Önce API'nin tasarlanması gerekiyor.

---

## Prompt

Bienna Fur üretim takip programı Django 5.2 + SQLite ile yazılmış, ekranları sunucuda üreten (HTML şablon)
bir web uygulamasıdır. Hazır bir REST/JSON API'si **yoktur**. İş mantığı `uretim/servisler.py`,
`uretim/models.py` ve ilgili dosyalardadır ve **korunacaktır**. Görevin, yalnız **bayi ve müşteri**
kısmı için Flutter ile yerel bir mobil uygulama ve onun ihtiyaç duyduğu API'yi aşamalı olarak kurmaktır.

### Kapsam (yalnız bunlar)
- Giriş / çıkış, Hesabım (ileti onayı, Hesabımı sil)
- Katalog ve Sipariş ver (seri sekmeleri, kartela rengi, ölçü satırları, en fazla 3 fotoğraf)
- Tasarlanabilir modeller (bugünkü `BAYI_VITRINI`): canlı önizleme sunucudaki çizimden gelir
  (`/tasarim/parcali/...` resim adresleri). Çizim kuralları uygulamada yeniden yazılmaz.
- Siparişlerim (tek satır durum, aşama çizgisi, fotoğraflar)
- 3B görünüm ve Odamda gör: sunucunun ürettiği GLB dosyası; Android'de ARCore/Scene Viewer,
  iPhone'da AR Quick Look (USDZ)
- Telefon bildirimi: FCM (Android) ve APNs (iPhone)

Kapsam dışı: ofis, pano, istasyon, stok, raporlar, yönetim. Bunlar web'de kalır.

### Kurallar
1. **Önce API tasarımı.** Mevcut adresleri ve modelleri incele, yukarıdaki kapsam için gereken
   uç noktaları **belgele** (yol, yöntem, istek/yanıt JSON örneği, hata kodları). Uygulama yazmadan önce
   bu belgeyi onaya sun.
2. **API ayrı ve sürümlü:** `/api/v1/` altında, Django REST Framework ya da sade JSON görünümleri.
   Mevcut web ekranları ve adresleri **değişmez**; API iş mantığını `servisler.py`'den çağırır,
   kopyalamaz.
3. **Kimlik doğrulama:** telefon için anahtar (token) tabanlı giriş, çıkışta ve hesap silmede anahtar
   geçersiz olur. Bayi yalnız kendi firmasının verisini görür (bugünkü `bayi_siniri.py` kuralları aynen).
4. **Testler:** her yeni uç nokta için Django testi; mevcut testlerin hepsi geçmeye devam eder.
5. **Yerel his:** yerel gezinme, güvenli alan (SafeArea), klavye davranışı, dokunma titreşimi.
   Her ekranda dört durum: yükleniyor (iskelet), dolu, boş, hata (yeniden dene düğmesi).
6. **Mağaza uyumu:** kamera (QR, Odamda gör), fotoğraf seçme ve bildirim için Türkçe izin açıklamaları
   (Info.plist, AndroidManifest.xml); Hesabımı sil uygulama içinde; gizlilik bağlantısı
   (`/gizlilik/`, `/hesap-silme/`); inceleme için demo bayi hesabı.
7. **Gizli anahtar yok:** API adresi ve anahtarlar derleme ayarından gelir, kaynak koda yazılmaz.
8. **Görünüş:** `is_belgeleri/tasarim_plani_2026-12/` taslaklarına uyar (siyah + altın, beyaz zemin,
   yazı tipleri uygulamaya gömülü, internetten yüklenmez).
9. **Türkçe:** arayüz Türkçe; kod adlandırması projedeki gibi Türkçe (`siparis`, `kalem`, `renk`…).

### Teslim aşamaları
1. API belgesi (onay bekler).
2. API + testler (sunucuya yüklenir, web ekranları etkilenmez).
3. Flutter iskeleti: giriş, Hesabım, Siparişlerim.
4. Katalog + Sipariş ver.
5. Tasarlanabilir modeller + 3B + Odamda gör.
6. Bildirimler.
7. Her aşamada: Android'de ve iPhone'da (bulut Mac / Codemagic) nasıl derlenip deneneceği adım adım;
   mağaza incelemesine gönderim listesi.
