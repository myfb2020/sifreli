# Program kontrolü (2026-12-23)
Ayrı bir veritabanı kopyasında çalışır (`ayar_tarama.py`, gerçek veriye dokunmaz).
1. `tarama_veri.py`: her durumda tekli / toplu sipariş + ofis, tablet, ortak tablet hesapları (Ofis grubunu ayrıca bağla).
2. `tarama.py` (KUL, BAS, CIK, TARAMA_DB ortam değişkenleri): bütün bağlantıları gezer, bütün formları (geri alınan işlemde) gönderir; 4xx/5xx, şablon artığı, aynı yere giden düğmeler.
3. `ekran_tara.js KUL /adres,/adres`: iPhone boyunda taşma, kırık resim, tarayıcı hatası.
4. `mantik.py`, `mantik2.py`: ödeme, iptal, sevk, düzenleme mantığı.
