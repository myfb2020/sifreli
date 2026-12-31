# Yardım videoları (2026-12-25) — istasyon, bayi, ofis

Programdaki ❓ Yardım sayfasının videoları. Program değişince yalnız ilgili `adim(...)` düzeltilir, o video yeniden çekilir.
Ekranlar ayrı bir deneme veritabanından gelir; müşteri ve çalışan adları uydurmadır (`veri.py`).

1. Hazırlık (bir kez): `export YARDIM_KLASORU=<geçici klasör> PYTHONPATH=$PWD NODE_PATH=$(npm root -g)`; `uretim_takip` içinde
   `manage.py migrate --settings ayar_yardim`, sonra `cp $YARDIM_KLASORU/db.sqlite3 $YARDIM_KLASORU/bos.sqlite3`;
   `ornek_foto.jpg` (Kolay Sipariş'e eklenen halı fotoğrafı, katalog RNO-012) aynı klasöre.
2. `./hazirla.sh istasyon 8771 && YARDIM_ADRES=http://127.0.0.1:8771 node istasyon.js` (bayi 8772, ofis 8773; ~1–2 dk).
   Bayi videosundaki salon karesi: `S=$YARDIM_KLASORU node salon_cek.js` (8772 açıkken, ~1,5 dk).
3. Kontrol: `python tabaka.py $YARDIM_KLASORU/film_istasyon.json tabaka` (her adımın kareleri tek resimde).
4. `python birlestir.py istasyon CIKTI` → mp4 + kapak + bölüm saniyeleri; üçü `uretim/static/uretim/yardim/` altına kopyalanır.
   Anlatım: `$YARDIM_KLASORU/ses/istasyon_01.wav` … (cümle sırasıyla) varsa kendiliğinden eklenir ve süre sese göre uzar.
   Windows'ta: `hazirla.sh` yerine elle; veri `manage.py shell --settings ayar_yardim -c "exec(open(r'../is_belgeleri/yardim_video/veri.py',encoding='utf-8').read(),globals())"`,
   çekim playwright-core + Edge (`ortak.js` kendisi seçer), birleştirmede `FFMPEG=<ffmpeg.exe>` (imageio_ffmpeg içindeki) ve `PYTHONUTF8=1`.
5. `ayar_yardim_canli.py`: sayfayı sunucudaki gibi (WhiteNoise, parça parça video) denemek için.

Süre/harf: istasyon 143 sn / 1.396, bayi 134 sn / 1.243, ofis 192 sn / 1.942 harf (2026-12-31 yeniden çekildi: Yeni sipariş ve ödeme; eski cümlelerin sesi eski videodan kesildi, 11. ve 13. cümle sessiz, yalnız altyazı; ses anahtarı olan yerde üretilebilir).
SES: Gemini gemini-3.8-flash-tts, 'Iapetus'. `seslendirme/betik/`: hepsi.py (cümle cümle üretir, eksikleri tamamlar) → dinle.py + denetle.py (yazıya geri çevirip kontrol) → kirp.py (sessizlik kırpma + ses düzeyi → `$YARDIM_KLASORU/ses/`); 'Bienna Fur' metne 'Biyenna För' yazılarak okutuldu.
Seslendirme metinleri: `seslendirme/` (film_*.json ile aynı cümle sırası; yalnız 'pin kodunuzu' ve 'Üç boyutlu' okunuşa göre yazıldı).
