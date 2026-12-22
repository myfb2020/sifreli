# Fuar videosu düzeltmesi (2026-12-22)

Kullanıcının videosu `Bienna_Fur_Salon_V4_WhatsApp.MP4` (60 sn, 720×1280) paket halı sayılarını
18 / 31 / 45 diyordu; doğrusu program ve broşürdeki **21 / 32 / 48**. Sonuç: `Bienna_Fur_Salon_V5.mp4`.

1. **Yazılar** – `rakam_duzelt.py GIRDI CIKTI.mp4 [--dene t1,t2]`: 6 şablon (alt yazı 18/31/45 + özet sayfası),
   her karede şablon eşleme (çapraz geçişte birden çok tepe), oturmuş yazı ≥0,72, geçiş izi ≥0,55 yalnız
   ±20 karede aynı yerde güçlü eşleşme varsa; silme OpenCV inpaint, yeni rakam Plus Jakarta Sans 600
   aynı renk + solmada aynı saydamlık. 1500 karenin 621'i düzeltildi, geçişler kare kare kontrol edildi.
2. **Müzik** – `umx_ayir.py`: Open-Unmix UMX-L (ONNX) ile konuşma / müzik ayrıldı, müzik aynen kaldı.
3. **Anlatım** – eski ses ElevenLabs'te yok; bütün anlatım tek sesle yeniden okundu (Erkan Demirel,
   eleven_multilingual_v2, metin aynı, yalnız sayılar 21/32/48), cümleler eski videodaki başlangıç
   saniyelerine konuldu (0,3 · 4,8 · 10,3 · 17,3 · 24,3 · 34,9 · 43,5 · 50,3 · 56,2), konuşma düzeyi eskisine
   eşit, sonra loudnorm −14 LUFS. Whisper ile kontrol: '21 seçkin ürün', '32 parçalık', '48 seçkin ürün'.
