# 52. iş: 2 dakikalık tanıtım videosu (2027-01-01)
Kullanıcı: 3 yeni sunuculu video (A siyah-kahve-hardal zikzak `Ads_z_tasar_m_2`, B lacivert, C krem dalgalı) + fuar tanıtım videoları + yeni eklenecek halılar → '2 dakikalık güzel bir tanıtım videosu'; 'kötü olmuş dediğim halı resimleri ve görüntüler kullanılmayacak'.
Çıktı: `Bienna_Fur_Tanitim_2027_2dk.mp4`, 1080×1920, 30 kare, 120 sn, −14,7 LUFS (depoda yok, sohbette gönderildi).

Sıra (sn): 0 açılış (deniz + halı iner) · 8 sunucu showroom · 12 C · 20 Rono yeni modeller (oda, 8 halı tek tek, 15 halılık duvar) · 36 B · 44 Mariana (showroom, mavi salon, loft, 10 yeni model) · 60 A · 68 flamenko kırmızı · 73 katalog odaları (Etali, Bienca, İpek Peluş, Toskana, Dana Patchwork, Hamteks, Fox) · 89 atölye · 97 ölçü/renk · 101 'Halını sen tasarla' · 105 uygulama · 110 fuar daveti + kapanış.

Kullanılmayanlar: 45 pasif model, SPC'nin beyaz tabanlı resimleri, el kataloğunun beğenilmeyen 2. taslak odaları, kesip oturtulan Bienca resimleri, 3. videodan çıkarılan eski Rono görüntüsü. Halılar yalnız 15–31 Aralık'ta eklenen resimlerden (Drive 'Yeni Eklenecek'; 31 Aralık'ta gelen ikisi = Y1 gümüş dantel kenarlı, Y2 siyah-gri çerçeveli, PROGRAMDA YOK) + onaylı katalog odaları + onaylı videolar.

- A, B, C'deki gömülü logolar: A'nın sunuculu kısmında duvardan silindi (`logosil.py`), ötekiler üstten kırpıldı; yerine tek tip bizim logo (`logo2.py`, `yerler.json`; halı sıralarında küçük, halıyı kapatmasın).
- Ses: A/B/C kendi sesleri; 48. işteki K3–K6 sözleri; yeni iki çekim (Canva H3 Max, aynı uydurma sunucu): K7 VAHfYgy1k1Y ('Yeni koleksiyonumuzla tanışın', 'Atölyemizde her dikiş ustalıkla atılır'), K8 VAHfYg2aiO8 ('Rono serisinde zarif bordürler, sade renkler', 'Mariana serisinde … doğanın kendi deseni'; 'her parça' çıkarıldı: 'parca' okunuyordu).
- Müzik kendi üretimimiz (`muzik52.py`, bölümler kesmelerle aynı yerde). 89–97'de atölyenin kendi sesi.
- Yeniden: `muzik52.py m52.wav` → `cizim52.py` (parçalar `_p_*.mp4` kalır; değişen parçayı sil, yeniden çalıştır) → `logo2.py v52 …` → `ses52.py` → ffmpeg birleştir. Çalışma klasörü scratchpad `t51` (kalıcı değil).
- DERS: çizim sürerken ses modelleri de çalışınca bellek doldu, bir işçi öldü ve yarım parça kaldı → parçaların kare sayısını denetle (hepsi 60).
