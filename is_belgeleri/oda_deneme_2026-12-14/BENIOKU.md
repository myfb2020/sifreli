# Odada gör — 1 odalık deneme (2026-12-14)

Kullanıcının gönderdiği videodaki gibi (odada gezinme, renk değiştirme, gece) halıyı odada göstermenin denemesi. **Programa konmadı.**

- Oda: Canva yapay zekâsı (Gemini ön ödeme kredisi bitmişti). Önce yerde **düz yeşil yer tutucu halı** olan oda, sonra aynı odanın halısız, akşam, halısız akşam ve yeşil duvarlı hâlleri (Canva medya MAHdsFvDamA, MAHdsPFw_Xc, MAHdsDFOFNE, MAHdsBr9Sm8, MAHdsDB54IQ; tam boy için tasarım DAHdsGN6x9s / DAHdsO0wt6w → PNG 1856×2402). Hepsi SIFT ile ilk resme oturtulur.
- Halı: programın kendi çizimi (`foto_temel.bilesik`, BNA-002 200×300 ve zemini BN02 olanı) — desen yapay zekâdan değil.
- `betikler/hazirla.py`: yeşil bölge → zemin dörtgeni (köşeler), önde kalan eşya maskesi (masa ayakları), yeşilin parlaklığı = odanın ışığı/gölgesi.
- `betikler/yerlestir.py`: halı perspektifle (2× çizip küçültme), odanın ışığı, akşamda zeminin akşam/gündüz renk oranı, temas gölgesi, ~1 cm kalınlık, önde kalan eşya üstte.
- `betikler/duvar.py`: Canva'nın yeşil duvarlı resmiyle fark → duvar maskesi; `video.py` duvarı istenen renge çarparak boyar (gündüz ve akşamda aynı maske), resimler + 20 sn video (1080×1350).
- Çıktı: `odada_gor_deneme.mp4`, `odada_gor_4_resim.jpg`, `oda/` (kaynak oda resimleri, duvar maskesi).
- Programda olursa: her oda için bu hazırlık bir kez yapılır; halı/renk/ölçü değişince yalnız `olustur` çalışır (yerelde ~1 sn).
