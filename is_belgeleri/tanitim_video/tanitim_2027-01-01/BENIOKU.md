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

## 2. sürüm (2027-01-01, kullanıcı düzeltmeleri) → `Bienna_Fur_Tanitim_2027_2dk_v2.mp4`, 24 kare, 2880 kare
- 'Seri' sözcüğü bütün yazılardan kalktı (ad duruyor; 'RONO SERİSİ' gömülü başlığı `rono_baslik.py` ile 'RONO'). Duvardaki gerçek tabelalarda 'SERIES' duruyor; anlatımdaki 'Rono / Mariana serisinde' durdu (istek yalnız yazıydı).
- DUDAK UYUMU, üç neden: (1) `cizim.py kare()` ilk okumada 8 kare atlıyordu (`son` -9 → -99; sahne kaynağın 0. karesinden başlayınca görüntü 8 kare ileri gidiyordu); (2) 30 kareye minterpolate dudağı bozuyordu → bütün video 24 kare, B/C/K kendi kareleriyle, A'nın tekrar eden kareleri atıldı (her 5'te bir); (3) B ve C'nin kendi sesi 0,08–0,12 sn geç → öne alındı. Sunuculu sahnelere geçişte çapraz geçiş yok (iki yüz üst üste biniyordu).
- Ölçüm: `dudak_olcum/` (SyncNet, ByteDance/LatentSync `auxiliary/syncnet_v2.model` → `model_kur.py` ONNX; yüz: opencv YuNet; `olc.py VIDEO,SES,T0,T1`). Sonuç her sahnede kayma 0–0,04 sn, güven 6,2–7,5 (1. sürümde C 2,1, A 3,5, B 4,5). Sunuculu her videoda gönderilmeden ÖNCE çalıştır.
- Koleksiyon adlarının yedisi de okunuyor (yeni çekim K10 VAHfZO7-ZTE); 97–104 yeni sözler K9 VAHfYxwHnVY: 'Kendi halınızı uygulamamızda siz tasarlayın. Ölçüyü, rengi ve deseni siz seçin.'
- Çalışma klasörü scratchpad `t52`.

## 3. sürüm (2027-01-01) → `Bienna_Fur_Tanitim_2027_2dk_v3.mp4`
- 12. sn: sunucunun ağzı çekimdeki SONRAKİ cümleye açılıyordu → `KUYRUK` (cümle bitince kapalı ağız yavaşlatılarak tutulur). Sunuculu her sahnenin son 12 karesine bak.
- 97–101: yeni çekim K11 (VAHfZBGccgk) 'Uygulamamızı açın, kendi halınızı tasarlayın.' 0,88 hızda (görüntü + ses birlikte; `Y1.mp4`, `h_Y1.wav`), 'kendi halınızı' sesi K9'dan (`soz_birlestir.py`; K11 'halnızı' diyordu). 101–104,6: K9'un 2. cümlesi 0,92 hızda (`h_Y3.wav`).
- 17–20: kavisli kenarlı krem halı kamera yana kaydığı için dalgalanıyor gibiydi (ölçüldü: halı kıpırdamıyor, <1 px) → tek kare + yavaş yaklaşma.
- DERS: kurgu değişince sahnenin kapladığı BÜTÜN `_p_` parçalarını sil (97–101 üç parça); logo adımının bittiğini (`v52_l.mp4` 2880 kare) görmeden birleştirme; bitmiş dosyayı da `olc.py` ile ölç. Canva çekim hakkı K11'den sonra geçici durdu.

## 4. sürüm (2027-01-01) → `Bienna_Fur_Tanitim_2027_2dk_v4.mp4` (görüntü v3 ile aynı, yalnız ses)
- 1:37–1:44 yankılı çıkıyordu: ffmpeg `rubberband` ile uzatma faz yankısı ekliyor. Artık PSOLA (`uzat.py`, praat-parselmouth 'Lengthen (overlap-add)'), sözler `soz4.py` → `h_Z1.wav`, `h_Z3.wav`; 'kendi halınızı' parçası işlemsiz. Yankı ölçümü `uzat.olc` (LPC artığı basıklığı, orta değer): v3 13,9 / 9,5 → v4 26,3 / 19,1; ham çekim 21,3 / 17,5. KONUŞMAYI RUBBERBAND İLE UZATMA.

## 5. sürüm (2027-01-01) → `Bienna_Fur_Tanitim_2027_2dk_v5.mp4`
- 1:37–1:41 kullanıcıya hâlâ kötü geldi → birleştirme/uzatma bırakıldı, yeni çekim K13 (VAHfZT2nEc8), 2. okunuş 'Uygulamamızda, kendi halınızı tasarlayın.' ses ve görüntü İŞLEMSİZ. Yedek okunuşlar aynı çekimde: 0,9–4,25 'Telefonunuzdan, kendi halınızı tasarlayın', 10,8–14,3 'Kendi halınızı, telefonunuzdan tasarlayın'.
- DERS: sunucu acele etmesin diye cümle başına 5 sn'lik sahne ver (15 sn'de 3 cümle); 3,7 sn'de heceleri yutuyor. Kötü sözü düzeltmek için sesi işleme, yeniden çek. Hız/ton karşılaştırması `dudak_olcum/hiz.py`.

## 6. sürüm (2027-01-01) → `Bienna_Fur_Tanitim_2027_2dk_v6.mp4`
- Kullanıcı: 1:37 'yankılanıyor, halinizde diyor'. NEDEN: sunucunun sesi (Canva H3 Max) **'halınızı' kelimesini söyleyemiyor** ('haylınızı / halnuzı'; K5, K9, K11, K13 hepsinde; 48. işte de aynı kelime 'halını'ya çevrilmişti). 'halıyı' da bozuk (K14: 'haliye'). Ses karışımında çift kat yok, oda yankısı ölçülmedi (SRMR öteki çekimlerle aynı). Çözüm: kelimesiz cümle 'Uygulamamızı açın, tasarlamaya başlayın.' (K15 VAHfZY0J2T4, 4,9–8,1; işlemsiz; yedek K14 VAHfZckE-vw 5,45–8,6).
- 'Mariana' → **'Marina'** (kullanıcı 2027-01-01): üç yazı, söz (K15 0,26–3,6 'Marina serisinde, doğanın kendi deseni.') ve duvardaki tabela (`tabela.py` duvarı izler, `tabela_yaz.py` 5. harfi silip iki yanı kaydırır → `st_4380m.mp4`, yalnız 44–47. sn).
- DERS: sunucuya 'halınızı / halıyı' YAZDIRMA. Kısa söze iki ses modeliyle (ipa53 + tr) bak; yalnız tr 'doğru' diyorsa yetmez, ipa53'ün duyduğu harfleri oku.
