a=$1; W=$(ffprobe -v error -select_streams v -show_entries stream=height -of csv=p=0 ham/$a.mp4)
p=$(ffmpeg -nostdin -v info -i ham/$a.mp4 -i son/$a.mp4 -lavfi "[0:v]crop=iw:ih*0.6:0:ih*0.4[a];[1:v]crop=iw:ih*0.6:0:ih*0.4[b];[a][b]psnr" -f null - 2>&1 | grep -o "average:[0-9.a-z]* min:[0-9.a-z]*")
h(){ ffmpeg -nostdin -v error -i $1 -map 0:a? -c copy -f md5 - 2>/dev/null; }
i(){ ffprobe -v error -select_streams v -show_entries stream=width,height,r_frame_rate,nb_frames,color_space -of csv=p=0 $1; }
echo "$a $p ses=$([ "$(h ham/$a.mp4)" = "$(h son/$a.mp4)" ] && echo ayni || echo FARKLI) $(i ham/$a.mp4) | $(i son/$a.mp4) $(stat -c %s son/$a.mp4)"
