# Onaylı dikey videolara logo (2026-12-25)
Kaynak: kullanıcının Drive klasörü 'Bienna Fur – Onaylı Dikey Videolar (2x3)' (1oxhJpB2p4HyOkypD5Iuz3hTsN2xd_gxM), 22 dosya = 20 ayrı video (Flamenco_V6 ve Bayi_Tanitim_v4 ikişer kez).
`logo_koy.py`: üst ortada yalnız altın çizgili logo; koyu yerde açık altın, açık yerde koyu bronz. Ses kopyalanır, süre/ölçü/kare hızı aynı. Yatayda küçük (`calis.sh`: ORAN/UST). `dogrula.sh`: logo dışı PSNR + ses karşılaştırması. OpenCV gerekir.
Yapılan 12 (kullanıcıya gönderildi; videolar depoda yok): Altin_V_Bordur, demo, Mavi_Salon_V2, Sesli, Flamenco_V6, authenticated_video 1391/3d72/4141/50b2/7926/dc1b/fc9c.
KALAN 8 (>10 MB, Drive bağlayıcısı indirmiyor; klasör bağlantıyla paylaşılırsa drive.usercontent ile iner): 6D82266A, Flamenco_Reels_V17, Bayi_Tanitim_v4_9x16, Rono_renk_uyumu, Halilar_2x3_Temiz_Final, Bayi_Uygulamasi_Tanitim, Altin_V2, Gumus_V2.
Onaydan sonra: hepsi Drive'da aynı klasörde 'Logolu' alt klasörüne; asıllara dokunulmaz.
2. tur (kullanıcı: 'bazılarında iyi gözükmüyor, siyah mı koysak; sıra sıra değişen halılarda renk değiştirmesi çok güzel'): `TUR=daire` (logonun aslı: siyah daire + altın) 11 videoda; demo.MP4 (Rono, değişen halılar) `TUR=cizgi` kaldı. `Logo_karsilastirma.jpg` A/B/C. Onay bekleniyor.

## 3. tur (kullanıcı: "logo daha güzel ve kaliteli, yapıştırma gibi değil doğal dursun" + büyük 8 video)
- `logo2.py` (kaynak logo `mobil/magaza/ikon/ios_1024.png`, 1024 px): füme cam plaka (arkadaki görüntü hafif yansır), kabartma altın harf/halka, ışıklı kenar, yumuşak gölge, 6,5 sn'de bir geçen ince ışık; altının tonu sahnenin ışığına uyar. 720p videolar 1080p'ye büyütülür (logo keskin olsun). `demo` (Rono renkleri) renk değiştiren çizgi logoyla kaldı (kullanıcı çok beğendi).
- `yerler.json`: video başına yer / zaman (x orta, y üst, çap; oran) ve `sil` (düz zemindeki eski yazı). `calis2.sh HAM CIKTI PYTHON` 20 videoyu işler, `dogrula2.sh HAM CIKTI` süre/ses/görüntü denetler.
- Özel yerler: Altın/Gümüş seri: halı sahnelerinde üstteki küçük "BIENNA FUR" yazısının yerine logo; Bayi tanıtım: üst dolu → sağda, sunucunun başının üstünde; Bayi uygulaması: sağ üst; Rono renk uyumu: "Halını sen tasarla" sahnesinde alt orta, kapanışta zaten logo var → konmadı; Flamenko (13): dansçının yüzü üstten geçerken logo kısa süre söner.
- Asıl videolar Drive'da değişmedi. Bayi tanıtım + Bayi uygulaması videolarında sağ altta yapay zekâ aracının (HeyGen) yazısı var, asıllarında da var.
