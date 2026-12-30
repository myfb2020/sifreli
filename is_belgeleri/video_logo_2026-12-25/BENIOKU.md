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

## 4. tur (kullanıcı: "Küçültüp sen yükle; 19 ve 20 için kişiyi konuşan olarak sen yap")
- Drive 'Logolu' klasörü (1rwt0eAlP3m-BUH6vzEJou8cA_Y1gO39g): bağlayıcı dosya başına ~7 MB alıyor → `kucult.sh` (iki geçişli H.264, ~6,5 MB, SSIM 0,985–0,997); tam kalite kopyalar sohbette gönderildi.
- 19 + 20: HeyGen'in kişisi, sesi ve damgası tamamen çıktı. Yeni sunucu GERÇEK BİRİ DEĞİL (yapay zekâ ile uydurma yüz, `sunucu/yuz.py`, `sunucu_referans.jpg`), konuşan görüntü + ses kullanıcının Canva'sında H3 Max (ücretsiz motor) ile 4 parça: A2 10 sn, B 8 sn, C 8 sn, D5 11 sn (yeşil perde, 768×1344, 24 kare).
- `sunucu/`: `ince.py` (eski kişinin maskesi, u2net_human_seg), `plaka.py` (durağan zemin), `ortak.py` (yeşil perde kesimi), `yap.py` (yeni kişi + zemin onarımı + parça geçişleri; `--kare`, `--gecis` deneme), `sesyap.py` (ses −15 LUFS, 25/24 hız), `hepsi.sh`. Söz ve zamanlar eskisiyle aynı. Sonra `logo2.py` (bayi_tanitim / bayi_uygulama).
- DİKKAT: ses motoru 'eğitim'i 'eğitilim' okudu (ilk D parçaları) → söz metninde 'ey itim' yazınca doğru (D5); marka 'Biyenna Fur' yazılır. Her parça hem Whisper hem Gemini ile (sözcük sözcük) dinletilmeli.

## 5. tur, 45. iş (kullanıcı 2026-12-30: "erkeği bu kadın ile değiştirelim", "sen yaptın bu bayan")
- Kadın sunucu UYDURMA (kullanıcı söyledi: bizim yaptığımız). Kendi videosundan (kiremit tüvit ceket, atkuyruğu) Gemini ile yeşil duvarda temiz referans: `kadin/referans_yap.py` (mat ten, yumuşak önden ışık), `kadin/mikrofon_sil.py` (yaka mikrofonu parçadan parçaya yer değiştiriyordu, silindi) → `kadin/kadin_referans.jpg`, Canva'da MAHfL70rVlc.
- Konuşan parçalar Canva H3 Max (768×1344, 24 kare): A3 10 sn VAHfL-egkCA, C3 8 sn VAHfMMOso_I (+ B3 8 sn, D3 11 sn). İstemde 'chroma studio', 'key light upper left' yazınca yüz parlak ve sert, perde koyu çıkıyor; 'plain bright green wall', 'large soft frontal daylight, matte skin' iyi. Canva ~7 dakikada bir parça kabul ediyor.
