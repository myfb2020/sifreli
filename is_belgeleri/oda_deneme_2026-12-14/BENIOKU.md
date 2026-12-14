# Odada gör — 1 odalık deneme (2026-12-14)

Kullanıcının gönderdiği videodaki gibi (odada gezinme, renk değiştirme, gece) halıyı odada göstermenin denemesi. **Programa konmadı.**

- Oda: Canva yapay zekâsı (Gemini ön ödeme kredisi bitmişti). Önce yerde **düz yeşil yer tutucu halı** olan oda, sonra aynı odanın halısız, akşam, halısız akşam ve yeşil duvarlı hâlleri (Canva medya MAHdsFvDamA, MAHdsPFw_Xc, MAHdsDFOFNE, MAHdsBr9Sm8, MAHdsDB54IQ; tam boy için tasarım DAHdsGN6x9s / DAHdsO0wt6w → PNG 1856×2402). Hepsi SIFT ile ilk resme oturtulur.
- Halı: programın kendi çizimi (`foto_temel.bilesik`, BNA-002 200×300 ve zemini BN02 olanı) — desen yapay zekâdan değil.
- `betikler/hazirla.py`: yeşil bölge → zemin dörtgeni (köşeler), önde kalan eşya maskesi (masa ayakları), yeşilin parlaklığı = odanın ışığı/gölgesi.
- `betikler/yerlestir.py`: halı perspektifle (2× çizip küçültme), odanın ışığı, akşamda zeminin akşam/gündüz renk oranı, temas gölgesi, ~1 cm kalınlık, önde kalan eşya üstte.
- `betikler/duvar.py`: Canva'nın yeşil duvarlı resmiyle fark → duvar maskesi; `video.py` duvarı istenen renge çarparak boyar (gündüz ve akşamda aynı maske), resimler + 20 sn video (1080×1350).
- Çıktı: `odada_gor_deneme.mp4`, `odada_gor_4_resim.jpg`, `oda/` (kaynak oda resimleri, duvar maskesi).
- Programda olursa: her oda için bu hazırlık bir kez yapılır; halı/renk/ölçü değişince yalnız `olustur` çalışır (yerelde ~1 sn).

## Deneme sayfası (2026-12-14, 2. adım) — https://claude.ai/artifact/EgsfxY8dJ7cvbSP6fCX527
Kullanıcı: eşyaya dokunup yerini değiştirmek + her eşyayı kartela ile boyamak. Tek HTML sayfası (`sayfa/odada_gor.html` + dosyaları), programa konmadı.
- Halı: dokun-sürükle (zemin homografisi, cm), ↺/↻ 15°, 90°, 3 ölçü × 4 model (`betikler/halilar.py`, programın çizimi), ışık haritasıyla çarpılır, kanepenin altına girer.
- Taşınan eşyalar: sehpa, koltuk, bitki, lambader (kesik PNG; zeminde sürüklenir, uzaklığa göre büyür/küçülür, yapay gölge; dönmez). Boyanan: duvar, parke, kanepe, yastık, perde + sehpa ahşabı, koltuk kumaşı/ahşabı, saksı, abajur (renk = hedef × piksel / bölgenin gündüz ortalaması: doku ve ışık kalır).
- Hazırlık `betikler/hazirla_sayfa.py`: Canva'da tek tek kaldırılmış resimler (gündüz r_sehpa2, r_sag (koltuk+lambader), r_bitki; akşam ra_*) ile boş oda, renk kodlu iki resim (b8: kanepe kırmızı/yastık mavi/koltuk sarı/perde pembe/saksı camgöbeği/abajur turuncu; b10: sehpa yeşil, koltuk ahşabı mavi, lambader kırmızı, yaprak pembe) ve mor zemin (b9) ile maskeler. Hepsini bir kerede kaldırınca Canva odayı değiştirdi (kanepe uzadı) — tek tek kaldırmak gerekli. Canva create-design birden çok resimde sayfaları karıştırıyor: her resim ayrı tek sayfalık tasarımla dışa aktarılır.
- Bilinen sınırlar: eşyalar dönmez, ışıkları yerine göre değişmez, lambader taşınınca ışığı eski yerde kalır.

## 3. adım (2026-12-14): düzeltmeler + 3B oda
Kullanıcı: bitki/koltuk/lambader taşınınca eksik, duvar boyanınca kanepe bozuluyor, 360° dönüş, geniş oda, halı büyüt/küçült; 'beraber yapalım'.
- Fotoğraflı sayfa (aynı adres): her eşya öbürünün kaldırıldığı resimden kesilir (`hazirla_sayfa.py` TAM: koltuk r_lamba'dan, lambader r_koltuk'tan, boş hâli r_sag; bitki yaprak arası boş, kenar 1 px aşındırılır); duvar maskesinden kanepe/yastık/perde çıkarıldı; halı 6 ölçü (80×150…300×400, kaydırıcı, resim gerektiğinde yüklenir); koltuk SABİT (fotoğrafta sağ yanı kadraj dışında), yalnız rengi değişir.
- 3B oda https://claude.ai/artifact/5mfM9oUMQAryn3jjjRSBk9 (`oda_3b/oda_3b.html`): three.js 0.170 (jsdelivr), 6×5 m oda, 360° dönüş (OrbitControls, kamera odada kalır), Karşıdan/Kanepeden/Üstten/Dön, kanepe + lambader + pencere/perde/tablo kendi çizimimiz, koltuk (modern_arm_chair_01), sehpa (coffee_table_round_01), bitki (potted_plant_01), dolap (modern_wooden_cabinet) Poly Haven CC0; eşya/halı sürükle + ↺↻ 15°/90°, halı 6 ölçü + 4 model, kartela (renk = gri doku × renk; GLTF dokusu tarayıcıda griye çevrilir), gündüz/akşam (güneş gölgeli / lambader + tavan ışığı). Dosyalar: `betikler/indir_polyhaven.py` (curl ile; ortam izinli adreslerine api.polyhaven.com + dl.polyhaven.org eklendi), `hazirla_3b.py`, `model_json.py` (.bin yayınlanmadığı için gömülü JSON, sayfa GLB'ye çevirir), deneme `oda_3b_dene.js` (yerelde jsdelivr isteği npm three@0.170.0 paketine yönlendirilir).

## 4. adım (2026-12-14): 3B oda daha gerçekçi
Kullanıcı: 3B odayı çok beğendi (özellikle akşam), gündüz eşyalar çizim gibi; kararlar: herkes görecek (bayi, Showroom, müşteri bağlantısı), tek oda. Aynı adres https://claude.ai/artifact/5mfM9oUMQAryn3jjjRSBk9 (`oda_3b/oda_3b.html`, önce/sonra `3b_once_sonra.jpg`, `3b_sonra_diger.jpg`).
- Işık: duvar/tavan/pencere doğraması gölge düşürür → güneş pencereden girip parke ve halıya doğrama gölgesiyle düşer; pencereden yumuşak gök ışığı (RectAreaLight); odanın kendi yansıması (CubeCamera → PMREM, renk/eşya değişince 0,35 sn sonra yenilenir); eşya dipleri ve köşelerde ortam kapanması (GTAOPass, telefonda hafif); AgX ton eşleme; akşam tavanda 4 gömme spot.
- Oda: balıksırtı parke (Poly Haven herringbone_parquet, gri × kartela rengi, pürüz 0,5–0,82), kartonpiyer, pencere girintisi, pencere dışında gerçek bahçe fotoğrafı (garden_nook 360° fotoğrafından düz görünüm `betikler/manzara.py`, gece hâli koyu/lacivert).
- Eşya: kanepe minderleri kabarık (`minder()`), keten + kumaş parlaklığı (sheen); koltuk = deri lounge koltuk (mid_century_lounge_chair; tek dokulu, `koltuk_maske.png` deri/ahşap maskesi `betikler/koltuk_maske.py`, kartela yalnız o bölgeyi boyar); bitki potted_plant_02; yeni yan sehpa + vazo (side_table_01, ceramic_vase_01).
- 📷 Fotoğraf kaydet: o anki görüntü ~2400 px JPEG (artifact `downloads` izni). Işın izlemeli 'gerçekçi görüntü' (three-gpu-pathtracer 0.0.23) DENENDİ, BIRAKILDI: telefonda 90 örnekte karıncalı ve bulanık, canlı görüntüden kötü.
- Denemeler: `betikler/resim.js` (gündüz/akşam/köşe/kanepe/üst resimleri), `tel.js` (400 px: sürükle, koltuk deri/ahşap, kanepe, duvar, halı 300×400, akşam, fotoğraf indirme), `koltuk.js`; hata yok. Gerçek telefonda denenmedi.

## 5. adım (2026-12-14): eski akşam + malzeme gerçekçiliği
Kullanıcı: gündüz iyileşti ama önceki gece daha güzeldi; oda malzemeleri daha gerçekçi olsun ('planın hepsini yap'). Aynı adres (sürüm 5), resim `3b_5adim.jpg` (üstte eski akşam / yeni akşam, altta halı yakın, kanepe yakın).
- Akşam: eski ayarlar (ACES ton eşleme, pozlama 1,15, nötr RoomEnvironment 0,08, lambader 6, spotlar 1,5) — oda yansıması yalnız gündüz (akşam her yeri turuncuya boyuyordu); abajur/spot/sarkıt çevresine hafif parlama (UnrealBloomPass, yalnız akşam).
- Halı: desenin parlaklığından tarayıcıda yüzey kabartması (`normalYap`: 1,6 px yumuşatma + Sobel, normalScale 0,45), 1,4 cm kalınlık, hafif deri parlaklığı.
- Duvar: lekeli sıva yerine düz ince dokulu boya (`doku/boya.jpg`, büyük lekeler alınmış); pencerede tül (ışık geçer), yanlarda opak kalın perde.
- Kanepe: bel yastığı (kiremit), katlanmış örtü (iki kat, kartela ile boyanır).
- Süsler: tavandan küre sarkıt lamba (modern_ceiling_lamp_01, akşam yanar), sehpada kitaplar + ahşap tepsi + mumlar, dolapta iki vazo (ceramic_vase_02/03) + çerçeve (standing_picture_frame_01).
- Kenar yumuşatma: son işleme 4× MSAA (önceden kenarlar tırtıklıydı).
- Denemeler `betikler/yakin.js`, `kanepe_y.js`, `tel.js`: hata yok. Gerçek telefonda denenmedi.

## 6. adım (2026-12-14): '✨ Fotoğrafı güzelleştir' denemesi (yapay zekâ, programa konmadı)
Gemini ön ödeme kredisi bitik (402) → Canva generate-image (görüntü referansıyla düzenleme) kullanıldı. `ai_deneme/once_sonra.jpg` (sol 3B oda, sağ sonuç; üst gündüz, alt akşam), `hali_yakin.jpg`, `gunduz_gercekci.jpg`, `aksam_gercekci.jpg`.
- `betikler/ai_kare.js`: 3B odadan 1536×1024 görüntü + halı maskesi (bütün malzemeler siyah, halı beyaz; deneme kopyasında `window.__oda`).
- Canva: yükleme (create-upload-url + POST), generate-image (LANDSCAPE_3_2, 'aynı kamera, aynı eşya, halıya dokunma'), tam boy için tek sayfa tasarım 'Postcard (Landscape)' + PNG 1536 (en-boy 1,294'e geriliyor).
- `betikler/ai_birlestir.py`: yapay zekâ resmi çizim boyuna getirilir, ECC homografi (kenar haritası, halı dışı) ile oturtulur; halı ÇİZİMDEN aynen konur, yalnız büyük ölçek ışığı (Lab L oranı σ18) + yarım renk farkı yapay zekâdan; geçerli bölgeye kırpılır, sağ duvar kıyısı atılır.
- Gündüz ilk denemede iyi; akşam ilk denemede yapay zekâ kamerayı kaydırdı (çift halı kenarı) → 'bu resmi rötuşla, her piksel yerinde' komutuyla 2. deneme temiz. Programda kullanılacaksa: hizalama ölçülüp kötü çıkarsa kendiliğinden yeniden denenmeli; Canva programdan çağrılamaz → Gemini (kredi) ya da başka görüntü servisi gerekir.
