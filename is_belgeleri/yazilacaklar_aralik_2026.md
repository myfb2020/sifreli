# Birlikte yazılacaklar – Aralık 2026 (ana liste)

Hazırlandı: 2026-12-01. Kullanıcı: "hepsini birlikte yazıp bitirelim", "program yazma şu an".
Durum: **A, B, C (mağazaya göndermeden), D YAZILDI 2026-12-01** (kullanıcı: "1+2+3+4 hepsini yazalım … google android ve Apple göndermeden şimdi yaz"). E, F, G bekliyor.

## A. Showroom (Tasarla) – kararlar tamam
- Vizon zemin, Cormorant + Plus Jakarta Sans (yerel dosya), "Evinize özel zanaat".
- Alt menü: Vitrin · Stüdyo · Odamda Gör · Kartela; üstte Seçimim + kilit (PIN YOK, yalnız onay).
- Stüdyo: sade seçimler (zemin, bordür rengi, desen, ölçü) + "＋ Daha fazla seçenek"; sabit çubuk Odamda gör + Seçimime ekle; ışık kaydırıcısı (tarayıcıda, açılış gün ışığı, sipariş resmi nötr, "benzetimdir" notu, 3B ışığı da).
- Seçimim SUNUCUDA, 30 gün sonra kendiliğinden silinir; isteğe bağlı kısa not (o da 30 günde silinir); müşteri gönderemez, bayi "Siparişe çevir".
- Halı resimleri: beyaz kutu kesilir (foto_kutu.json, oval elips), çizimler saydam/vizon zemin.
- Uydurma özellik yazısı yok; fiyat yok.

## B. Bayi ekranlarının yeni görünüşü (Gemini B tasarımı) – Showroom ile BİRLİKTE
- Ana sayfa (siyah vitrin kartı, 4 kısayol, özet şeridi, aktif siparişler), katalog (2 sütun, seçim düğmeleri), Siparişlerim (en yakın teslim kartı, 5 adımlı ince çizgi, atölye notu), alt menü ortada Tasarla.
- 2026-12-01 (4) kararları: bekleme göstergesi = dönen logo; model adları seri + bordür deseninden kendiliğinden.
- Yeni özellikler (2026-12-01 (4) "hepsi"): arama (kamerayla arama YOK), favori (Seçimim ile ortak liste önerisi), son bakılanlar, mesaj kutusu / atölye notu, müşteri sayfasında "Bayime yaz", vitrin QR kalıcı bağlantı.
- Kamera ile görsel arama, uydurma özellikler alınmaz.

## C. Mağaza yayını için gerekenler (iOS en geç ~15–16 Aralık)
- Yazıldı: gizlilik/KVKK, hesap silme, kampanya onayı; 2026-12-01 (16) aşağıdakilerin hepsi (`mobil/README.md`, `mobil/magaza/metinler.md`). GÖNDERİLMEDİ.
- Yazılanlar: inceleme için demo bayi hesabı, assetlinks.json (Android TWA), çevrimdışı ekranı, Android TWA paketi, iOS kabuk (Capacitor + Codemagic; yerel QR + AR Quick Look; push sonraki sürüm), izin metinleri (kamera, fotoğraf, bildirim), mağaza yazıları/ekran görüntüleri.
- Kullanıcıda: Play Console + Apple Developer şirket kaydı (D-U-N-S 751179488; e-postada Türkçe harfler '?' — ad kontrolü), anahtarlar request_credential ile.

## D. Peluş bordür (2026-11-30 / 12-01 kararları)
- Peluşta (IPS) bordürde "Desen rengi" + "Bordür zemini (desen altı)" seçimi ("olabilir").
- Peluş KREM dokusu = kullanıcının 1. fotoğrafı (açık gri-bej), BEYAZ = 2. fotoğraf (kare kare). YAZILDI: bordür zemini = zemindeki 5 peluş rengi (krem, beyaz, gri, vizon, siyah), varsayılan krem peluş.

## E. Türkiye sunucusuna taşıma (kod hazır)
- Kullanıcı Yalnız Net VDS-4 alır (Ubuntu 24.04!), Ticimax'te `yeni` A kaydı → kur.sh → kapı anahtarı → yükle → deneme taşıma → paralel → son taşıma → DNS → PA kapanır.
- İsteğe bağlı: Yalnız Net için veri işleme taahhütnamesi (taslak teklif edildi).

## F. Bilgi / dosya bekleyenler (gelince yazılır)
- WhatsApp'tan sipariş: yapıştır-ayrıştır sayfası ya da ayrı numara + Meta API (cevap bekleniyor).
- Patchwork: Dana Patchwork (DPT) + Deniz Aslanı (FDA) modelleri, patchwork düzenleyici (bilgi istendi).
- Nakış 81.02 / 85.03 / 86.03 için DST dosyaları.
- Madde 17 kalanı: bir hesabın birden çok istasyonda çalışması / ortak tablette PIN (kilit 2026-11-05'te kalktı; çoklu istasyon cevabı bekleniyor).
- Seri → halı türü bağlantısı (Rono/Bienca/IPS/PCH'de boş; ofis onayda seçiyor) – onay sorulmalı.
- Ürün kodları Excel'i (kullanıcı dolduruyor).

## G. Sonraya (Ocak 2027+)
- Atölye paneli yeni görünüşü (Gemini C): istasyon tableti görünüşü + kronometre, ofiste göz atma kanbanı + özet şeridi, iş emri çekmecesi (kesim çizimi + DXF), kritik stok sınırı.
- Lazer yerleşimi (nesting, tabla 140×300, rulo 140 cm), kesim listesinden otomatik stok düşümü (%10 fire), nakış paralel rota.
- Desen yapıları: 45° gönye köşe, Grek karo şerit, ovalde ışınsal çubuklar.
- Işıkta metal parlaması (2. aşama), lazer çizgi animasyonu.
- Etiket: iş/halı + sevk etiketi, yazdırma köprüsü. Çevrimdışı kuyruk. Raporlar (fire nedeni, kapasite). Paraşüt. Çok müşterili sürüm.
- Yerel (Flutter) bayi uygulaması: `yerel_uygulama_promptu.md` (gerekirse).

## Denenmesi gerekenler (kullanıcıyla)
- Odamda gör gerçek iPhone + Android'de hiç denenmedi.
- Katalog fotoğraflarını aynı düzende yeniden çektirmek (öneri).
