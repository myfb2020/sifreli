#!/bin/bash
f=$1; b=$(basename $f); d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 $f); a=$(ffprobe -v error -select_streams a -show_entries stream=bit_rate -of csv=p=0 $f | head -1); [ -z "$a" ] && ab=0 || ab=128
v=$(python3 -c "print(int(6.55e6*8/$d/1000-$ab-6))"); m=$(ffprobe -v error -select_streams v:0 -show_entries stream=color_space -of csv=p=0 $f); c=""; [ "$m" = bt709 ] && c="-colorspace bt709 -color_trc bt709 -color_primaries bt709"
o="-c:v libx264 -preset slow -b:v ${v}k -maxrate $((v*2))k -bufsize $((v*3))k -pix_fmt yuv420p $c"
ffmpeg -nostdin -v error -y -i $f $o -pass 1 -passlogfile pas/$b -an -f mp4 /dev/null && ffmpeg -nostdin -v error -y -i $f $o -pass 2 -passlogfile pas/$b -map 0:v -map 0:a? -c:a aac -b:a 128k -movflags +faststart kucuk/$b
s=$(ffmpeg -nostdin -i kucuk/$b -i $f -lavfi "[0:v]fps=4[a];[1:v]fps=4[b];[a][b]ssim" -f null - 2>&1 | grep -o 'All:[0-9.]*'); echo "$b $(stat -c %s kucuk/$b) ${v}k $s"
