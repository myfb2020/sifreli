cd /tmp/claude-0/s/390887117506/scratchpad/logo23; P=../cvenv/bin/python; L=/home/user/sifreli/is_belgeleri/video_logo_2026-12-25/logo2.py
until grep -q BITTI sunucu/hepsi.log; do sleep 2; done; mkdir -p gonder4 pas
$P $L bayi_tanitim sunucu/yeni_bayi_tanitim.mp4 gonder4/19_Bayi_Tanitim_logolu.mp4 </dev/null & $P $L bayi_uygulama sunucu/yeni_bayi_uygulama.mp4 gonder4/20_Bayi_Uygulamasi_logolu.mp4 </dev/null & wait
bash kucult.sh gonder4/19_Bayi_Tanitim_logolu.mp4 & bash kucult.sh gonder4/20_Bayi_Uygulamasi_logolu.mp4 & wait
sha256sum kucuk/19* kucuk/20*; echo SON
