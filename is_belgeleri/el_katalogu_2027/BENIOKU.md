# El kataloğu 2027 (21 × 15 cm yatay, 12 sayfa, dikişli)
- `Bienna_Fur_El_Katalogu_2027_MATBAA.pdf`: 216 × 156 mm (3 mm taşma, TrimBox/BleedBox tanımlı), yazılar gömülü, RENKLER RGB (CMYK çevirisi matbaada). `..._ekran.pdf`: kesilmiş, küçük.
- `oda/`: halısız odalar, yerde yeşil yer tutucu (toskana, klasik, loft, koyu, aydinlik: Canva 2026-12-29, tasarım DAHfGWOYySI; gunduz/aksam/yesilduvar: oda_deneme_2026-12-14; *2 = aynalı / yastık-kanepe rengi değişmiş).
- `yerlestir.py KOD ODA CIKTI`: halının GERÇEK katalog resmini yer tutucuya perspektif + oda ışığıyla oturtur (OpenCV). `sahne/`: sonuçlar (`_k` = kırpılmış; spc.jpg tanitim_video/oda.jpg üstüne elle hesaplanan perspektifle).
- `katalog_yap.py` → katalog.html, `bas.sh PYTHON` → PDF'ler (Edge; opencv, segno, pymupdf). Yazı tipleri Google Fonts (OFL).
- 3. TASLAK (2026-12-29, kullanıcı): ODALAR İLK TASLAKTAKİ GİBİ KALIR, yalnız halı değişir. `ilk_odalar.sh PYTHON` yeni halıları aynı odalara koyar (`spc_oda.py` yuvarlak SPC; `--notr` açık halının rengini korur; `PELUCHE=PCH-…` ile başka Peluche). 2. taslaktaki Adobe Stock odaları BEĞENİLMEDİ, kaldırıldı (git 8e334ba).
- 4. TASLAK (2026-12-29): SPC yamuktu → `spc_oda.py` perspektifi parke çizgilerinden ölçülen gerçek daire; İpek Peluş IPS-486 → IPS-465, Peluche PCH-013 → PCH-005. `pelus_secenekler.jpg`: öteki adaylar.
- Seri adı FOX yalnız bu katalogda; programda Tilki Kafa / Tilki Karınaltı kalır (kullanıcı kararı).
- Halılar: TOS-050, HMK-165, DPT-539, FDA-653, TKA-335, LTS-005, RNO-025, BNA-030, SPC-734, IPS-465, PCH-005, ETL-001.
- SPC + Fox yeniden (kullanıcı 2026-12-29: 'resimlerini değiştirelim'): `spc_secenekler.jpg` (1 SPC-736, 2 737, 3 734, 4 735; aynı odanın geniş kesimi) + `fox_secenekler.jpg` (5 TKA-336, 6 TKK-236, 7 TKK-234, 8 TKK-238 pasif) gönderildi; seçim gelince `ilk_odalar.sh` + `katalog_yap.py` değişir. PDF henüz 4. taslak.
