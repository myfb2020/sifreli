# 48. iş: showroom çekimlerinden 3 × 20 sn tanıtım videosu (2026-12-30)
Kullanıcı 5 video gönderdi (IMG_4379 Bienca + Rono, 4380 Mariana, 4381 Toskana, 4382 Dana Patchwork; `Bienna_Fur_Fuar_2027_V5` 512×910, kadın sunuculu fuar videosu): 'Bu videolardan 20'şer saniyelik iki ya da üç tane tanıtım videosu'.
1. **Fuar daveti** (sunucu + müzik), 2. **Deri ve kürk koleksiyonu** (sunucu + müzik), 3. **Showroom turu** (yalnız müzik + yazı). Hepsi 1080×1920, 30 kare, 20 sn, −14,5 LUFS. Fuar bilgisi V5'ten: International Carpet and Flooring Expo, 6–9 Ocak 2027, İstanbul Fuar Merkezi, 2. Hol.
- Çekimler iPhone HDR (HLG / BT.2020): `lut.py` → `hlg.cube` (ton aynı, yalnız renk uzayı; hazır tonemap duvarı turuncu/mavi yapıyordu), vidstab ile sabitleme → `st_*.mp4`.
- Sunucu V5'ten ALINMADI (düşük çözünürlük, duvarda bozuk yazı): aynı uydurma kadın yeşil duvarda yeniden çekildi (Canva H3 Max, referans MAHfL70rVlc; K1 VAHfNE7NoAY, K2 VAHfOEK5tBA, K3 VAHfOSlr-zo, K4 VAHfOUPR_nI), `cizim.py` gerçek showroomun bulanık görüntüsü önüne koyar.
- Okunuş: çekimlerde 'Fur' → 'för/fyur', 'doğal' → 'dayal', 'ölçüde' → 'öcude', 'holde' → 'hulde' çıktı; `ses.py` PARCA doğru okunanları birleştirir ('Bienna Fur' 45. işin A3 ve D4'ünden; 'hol' yalnız yazıyla). Denetim `dinlet.sh` (3 ses modeli), sunucu yalnız dudağı tutan yerlerde ekranda.
- Müzik kendi üretimimiz (`reklam/muzik.py`, `rono/muzik_zarif.py`). Kurgu `kurgu.py`; logo `logo2.py` (sağ üst; ortada duvardaki seri adını kapatıyordu).
- Sıra: lut → sabitleme → `python cizim.py v1` → logo2 → `python ses.py v1` → birleştir.
