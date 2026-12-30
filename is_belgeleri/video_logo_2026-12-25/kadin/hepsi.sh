P=../../cvenv/bin/python; export OMP_NUM_THREADS=1 OPENCV_FOR_THREADS_NUM=1; v=bayi_tanitim
( echo "bayi_uygulama 0 115 pa.mp4"; echo "bayi_uygulama 115 230 pb.mp4"; for a in 0 230 460 690; do echo "$v $a $((a==690?917:a+230)) par_${v}_$a.mp4"; done ) | xargs -P4 -L1 $P yap.py || echo HATA
printf 'file pa.mp4\nfile pb.mp4\nfile par_bayi_uygulama_230.mp4\nfile par_bayi_uygulama_460.mp4\nfile par_bayi_uygulama_690.mp4\n' > l_bayi_uygulama
for v in bayi_tanitim bayi_uygulama; do ffmpeg -nostdin -v error -y -f concat -i l_$v -i ses_$v.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest yeni_$v.mp4; ffprobe -v error -count_packets -select_streams v -show_entries stream=nb_read_packets,duration -of csv=p=0 yeni_$v.mp4; done
echo CIZIM; cd ..; L=/home/user/sifreli/is_belgeleri/video_logo_2026-12-25/logo2.py; P=../cvenv/bin/python; unset OMP_NUM_THREADS OPENCV_FOR_THREADS_NUM
$P $L bayi_tanitim kadin/yeni_bayi_tanitim.mp4 gonder5/19_Bayi_Tanitim_kadin_logolu.mp4 </dev/null & $P $L bayi_uygulama kadin/yeni_bayi_uygulama.mp4 gonder5/20_Bayi_Uygulamasi_kadin_logolu.mp4 </dev/null & wait
echo LOGO; bash kucult.sh gonder5/19_Bayi_Tanitim_kadin_logolu.mp4 & bash kucult.sh gonder5/20_Bayi_Uygulamasi_kadin_logolu.mp4 & wait
sha256sum kucuk/*kadin*; echo BITTI
