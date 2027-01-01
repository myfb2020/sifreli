# 48. iş: showroom çekimlerinden 3 × 20 sn tanıtım videosu (2026-12-30)
Kullanıcı 5 video gönderdi (IMG_4379 Bienca + Rono, 4380 Mariana, 4381 Toskana, 4382 Dana Patchwork; `Bienna_Fur_Fuar_2027_V5` 512×910, kadın sunuculu fuar videosu): 'Bu videolardan 20'şer saniyelik iki ya da üç tane tanıtım videosu'.
1. **Fuar daveti** (sunucu + müzik), 2. **Deri ve kürk koleksiyonu** (sunucu + müzik), 3. **Showroom turu** (yalnız müzik + yazı). Hepsi 1080×1920, 30 kare, 20 sn, −14,5 LUFS. Fuar bilgisi V5'ten: International Carpet and Flooring Expo, 6–9 Ocak 2027, İstanbul Fuar Merkezi, 2. Hol.
- Çekimler iPhone HDR (HLG / BT.2020): `lut.py` → `hlg.cube` (ton aynı, yalnız renk uzayı; hazır tonemap duvarı turuncu/mavi yapıyordu), vidstab ile sabitleme → `st_*.mp4`.
- Sunucu V5'ten ALINMADI (düşük çözünürlük, duvarda bozuk yazı): aynı uydurma kadın yeşil duvarda yeniden çekildi (Canva H3 Max, referans MAHfL70rVlc; K1 VAHfNE7NoAY, K2 VAHfOEK5tBA, K3 VAHfOSlr-zo, K4 VAHfOUPR_nI), `cizim.py` gerçek showroomun bulanık görüntüsü önüne koyar.
- Okunuş: çekimlerde 'Fur' → 'för/fyur', 'doğal' → 'dayal', 'ölçüde' → 'öcude', 'holde' → 'hulde' çıktı; `ses.py` PARCA doğru okunanları birleştirir ('Bienna Fur' 45. işin A3 ve D4'ünden; 'hol' yalnız yazıyla). Denetim `dinlet.sh` (3 ses modeli), sunucu yalnız dudağı tutan yerlerde ekranda.
- Müzik kendi üretimimiz (`reklam/muzik.py`, `rono/muzik_zarif.py`). Kurgu `kurgu.py`; logo `logo2.py` (sağ üst; ortada duvardaki seri adını kapatıyordu).
- Sıra: lut → sabitleme → `python cizim.py v1` → logo2 → `python ses.py v1` → birleştir.

## Düzeltme (kullanıcı 2026-12-31: '1 tamam; 2'de son sözlerde kekeleme; 3'te Rono için Drive'daki halı örnekleri; üçünün sonuna uygulama reklamı')
- 2: kekeleme = `d_yeni.wav`'dan alınan 'Bienna Fur'un ardındaki yarım 'a' ('artık'ın başı) → 'Bienna Fur' artık ek yeri olmayan A3 kaydından (1. videodakiyle aynı). DERS: başka cümleden kesilen parçanın SONUNU da ses düzeyiyle kontrol et.
- 3: Rono bölümü 4–8,5 sn: showroom + 7 katalog halısı (RNO-016/019/025/021/023/027/018, Drive 'Rono Serisi' / 'Yeni Eklenecek' resimlerinin programdaki hâli, `foto_kutu.json` ile kesilir; `cizim.serit`).
- Üçü de 23 sn: 16–19 kapanış kartı, 19–23 uygulama (`cizim.uygulama`: `mobil/magaza/ekran/iphone_69` gerçek ekranları telefonda, App Store / Google Play). 1 ve 2'de sunucunun sesi: 'Uygulamamız yayında. Halınızı tasarlayın, odanızda görün.' (K5 VAHfRtWcS9I); 3 yalnız müzik. 1'in gövdesi aynı.

## 2. düzeltme (kullanıcı 2026-12-31: '1 ve 2'nin sonunda 'halını tasarla odanızda görün' yanlış telaffuz ediyor')
- K5'te 'halınızı' → 'halinzı' (ı yutulmuş), 'tasarlayın' → 'tasalayın' (r yutulmuş). Cümle ekrandaki yazıyla aynı yapıldı: 'Halını tasarla, odanda gör.' (yeni çekim K6 VAHfRpBoRks, aynı söz 4 kez; 2. okuma). 'Uygulamamız yayında.' K5'ten kaldı.
- 'gör'ün son r'si hışırtılıydı (iki model 'ş' duyuyordu) → `gor.py` kuyruğu 8 dB kısar, üç model de 'gör' okuyor. Görüntü aynı (video akışı kopya); 3. videoda ses yok, değişmedi.
- DERS: kısa sözü tek çekimde 4 kez okut, en iyisini seç; `dinlet.sh`te tek modelin bile duyduğu eksik sese 'temiz' deme.

## 3. düzeltme (kullanıcı 2026-12-31: '1. videoda International Carpet and Flooring Expo yazısını silelim, iki yerde var, yerine IFCE 2027')
- İki yerde (9,6–10,5 sn ve kapanış kartı) uzun ad → 'ICFE 2027'. Kullanıcı 'IFCE' yazdı; resmî kısaltma ICFE (icfexpo.com; 6–9 Ocak 2027 de oradan doğrulandı) → kullanıcıya söylendi. Başka ad gerekirse `FUAR=… python cizim.py v1` → logo2 → ses kopya. Kare karşılaştırması: yalnız bu iki yer değişti, ses aynı.

## 4. düzeltme (kullanıcı 2027-01-01: 'Mariana değil Marina serisi olacak, arkadaki yazı da' → 'Kısaları da düzelt')
- Yazı (2 ve 3), duvar tabelası (üçü: 1'de 0–2 ve 13–14,5; 2'de 7,5–9,5; 3'te 11,5–13,5 ve 14,5–15,25) ve 2'deki söz 'Marina' (yeni çekim K16 VAHfZufuhsc, 8,845–9,44). Tabela: `../tanitim_2027-01-01/tabela2.py` + `tabela_yaz2.py` → `st_4380m.mp4` (çekimin tamamı; kadrajdan taşan kareler de). Yalnız bu kareler yeniden çizildi (`degis.py v1 0-67,390-435` …), gerisi eski görüntü; 1 ve 3'ün sesi aynen.
