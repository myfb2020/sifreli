# Gemini ile katalog kalitesi denemesi — 2026-12-10

Kullanıcı onayıyla yapılan deneme. **Programa KONMADI**; kullanıcının kararı bekleniyor.

Model: gemini-3.1-flash-image, 2K. Girdi, programın bugün kullandığı fotoğraf:
- kutulu modellerde `katalog_tohum/model/KOD.jpg`, `foto_kutu.json` kutusundan kesilmiş hali;
- RNO-010/011/012'de `tasarim_varlik/foto_duz/KOD.jpg`.

Çıktı SIFT + RANSAC homografi ile eskisinin çerçevesine oturtuldu (1600 px en; `betikler/hizala.py`).
Böylece `foto_halka.json` ölçüleri geçerli kalır. Ardından optik akışla kalan kayma ölçüldü.

## Sonuç

| Model | Kayma (orta / %95) | Durum |
|---|---|---|
| BNA-018 | 0,04 / 0,13 cm | iyi |
| BNA-019 | 0,03 / 0,09 cm | iyi |
| IPS-442 (2. deneme) | 0,04 / 0,25 cm | iyi |
| IPS-457 | 0,06 / 0,26 cm | Peluş biraz deri gibi taneli. 2. denemede oran değişti, REDDEDİLDİ. |
| IPS-476 (2. deneme) | 0,09 / 0,21 cm | iyi |
| RNO-004 (2. deneme) | 0,06 / 0,25 cm | 1. denemede biye hardal renkteydi; 2. denemede altın oldu. |
| RNO-010 / 011 / 012 | 0,06–0,17 cm | iyi |

Bulgular:
- Desen ve bordür yerleri korunuyor.
- Keskinlik çok arttı: eski fotoğraflar 400–800 px, yenileri 1600 px.
- Peluş komutta "velvet plush, NOT leather" yazılmazsa deri gibi taneli çıkıyor.

## Kartela (RN03, RN06, krem peluş)

- Gemini dokuyu neredeyse aynen kopyaladı.
- Renk kartelaya göre düzeltildi; fark çok küçük (dE ≤ 2,7).
- Döşeme çizgileri gitmedi.
- **Kazanç yok.** Bienca zaten gerçek fotoğrafta kalmalı.

## Programa konursa (onay gerekir)

`yeni_foto/KOD.jpg` dosyaları, eski fotoğrafın yerine aynı kutu oranında konur. İki yol var:
- kutulu modellerde fotoğraf büyütülür ve `foto_kutu.json` aynı oranla çarpılır; ya da
- `foto_duz` klasörüne konur. Bu yolda köşe yarıçapı değişir, bu yüzden tercih edilen birinci yoldur.

Ayrıca:
- `ONIZLEME_SURUM` artırılır.
- Katalog kartı / büyük resim için de yeni fotoğraf kullanılabilir.

## Dosyalar

- `1_katalog_once_sonra_1/2.jpg`
- `2_programda.jpg` (programın çizimi: model ve zemin değişmiş hali, eski ve yeni fotoğrafla)
- `3_kartela_once_sonra.jpg`
- `betikler/`

Harcama: 16 resim, yaklaşık 15–20 TL.
