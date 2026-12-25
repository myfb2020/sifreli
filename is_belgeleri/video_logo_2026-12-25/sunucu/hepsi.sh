P=../../cvenv/bin/python; export OMP_NUM_THREADS=1 OPENCV_FOR_THREADS_NUM=1
rm -f par_*.mp4
for v in bayi_tanitim bayi_uygulama; do for a in 0 230 460 690; do echo "$v $a $((a==690?917:a+230)) par_${v}_$a.mp4"; done; done | xargs -P4 -L1 $P yap.py || echo HATA
for v in bayi_tanitim bayi_uygulama; do for a in 0 230 460 690; do echo "file par_${v}_$a.mp4"; done > l_$v; ffmpeg -nostdin -v error -y -f concat -i l_$v -i ses_$v.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest yeni_$v.mp4; ffprobe -v error -count_packets -select_streams v -show_entries stream=nb_read_packets,duration -of csv=p=0 yeni_$v.mp4; done; echo BITTI
