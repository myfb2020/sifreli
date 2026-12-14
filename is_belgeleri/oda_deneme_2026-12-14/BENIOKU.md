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
