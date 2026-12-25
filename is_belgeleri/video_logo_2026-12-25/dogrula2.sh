#!/bin/bash
# dogrula2.sh HAM CIKTI : süre, kare sayısı, ses aynı mı; logonun olmadığı alanda (boyun %42–88'i) görüntü farkı (PSNR)
export H=$1 C=$2; grep -o '[a-z0-9_]*:[0-9][0-9]_[A-Za-z_]*' "$(dirname "$0")/calis2.sh" | xargs -P4 -I{} bash -c 'x={}; g=$H/${x%%:*}.mp4; c=$C/${x##*:}_logolu.mp4
n(){ ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=width,height,r_frame_rate,nb_read_packets -of csv=p=0 "$1"; }; s(){ ffmpeg -nostdin -v error -i "$1" -map 0:a? -c copy -f md5 - 2>/dev/null; }
w=$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "$g")
p=$(ffmpeg -nostdin -i "$c" -i "$g" -lavfi "[0:v]fps=3,scale=$w:-2:flags=area,format=gray,crop=iw:trunc(ih*0.23)*2:0:trunc(ih*0.21)*2[a];[1:v]fps=3,format=gray,crop=iw:trunc(ih*0.23)*2:0:trunc(ih*0.21)*2[b];[a][b]psnr" -f null - 2>&1 | grep -o "average:[0-9.a-z]*")
[ "$(s "$g")" = "$(s "$c")" ] && z=ses-ayni || z=SES-FARKLI; echo "${x##*:} $(n "$g") -> $(n "$c") $z $p"'
