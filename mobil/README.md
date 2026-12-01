# Bienna Fur mağaza uygulamaları (2026-12-01)

İki uygulama da ekranları **https://uretim.biennafur.com**'dan alır; program güncellenince uygulamalar mağaza
incelemesi beklemeden yenilenir. Durum: **derlemeye hazır, Apple ve Google'a GÖNDERİLMEDİ** (kullanıcı kararı).

| | iPhone / iPad | Android |
|---|---|---|
| Klasör | `capacitor/` (Capacitor 8, CocoaPods) | `android-twa/` (Bubblewrap TWA, Chrome ile açılır) |
| Kimlik | com.biennafur.uygulama | com.biennafur.uygulama |
| Yerel özellikler | telefonun QR okuyucusu (ML Kit), Odamda gör uygulama içi Safari'de (AR Quick Look), paylaşım, titreşim | Chrome'un kamera AR'si (Scene Viewer), bildirim |
| Derleme | Codemagic `ios-uygulama` (bulut Mac) | Codemagic `android-uygulama` |
| İmza | App Store Connect API anahtarı (Codemagic kasasında) | Android anahtar dosyası (Codemagic kasasında) |

Derleme tarifi: depo kökünde `codemagic.yaml` (yayın bölümleri yorumda = gönderim kapalı).

## Sizin yapacaklarınız (sırayla)
1. Apple Developer Program + Google Play Console şirket kaydı (D-U-N-S 751179488; adın Türkçe harfleri kontrol).
2. App Store Connect'te uygulama kaydı: ad "Bienna Fur", paket com.biennafur.uygulama, birincil dil Türkçe.
3. App Store Connect → Kullanıcılar ve Erişim → Tümleşimler → API anahtarı (.p8) oluşturup Codemagic'e girin
   (sohbete yapıştırmayın; Codemagic'in kendi formuna).
4. Codemagic'te depo bağlanır; Android için "Code signing identities"e yeni anahtar oluşturulur (adı `bienna_fur_android`).
5. Google Play Console → Uygulama imzalama → SHA-256 parmak izi → sunucuda `.env`: `ANDROID_SHA256=AA:BB:…` (adres
   çubuğunun kaybolması için `https://uretim.biennafur.com/.well-known/assetlinks.json`).
6. Demo hesap: sunucuda `python manage.py demo_bayi --sifre '…'`; şifre mağaza inceleme notuna yazılır.
7. "Gönder" kararı verilince `codemagic.yaml`'daki `publishing` yorumları açılır.

## Burada denenenler / denenemeyenler
- Denendi: Capacitor iOS projesi üretildi (`npx cap add ios`), Info.plist izin metinleri, simge ve açılış ekranı;
  Bubblewrap Android projesi üretildi (`bubblewrap update`); mağaza ekran görüntüleri (`magaza/ekran_cek.js`).
- Denenemedi: gerçek derleme (bu makinede Mac/Xcode yok, Android SDK indirilemiyor) ve gerçek telefonda deneme.
  İlk Codemagic derlemesinde çıkacak küçük ayarlar orada düzeltilir.
