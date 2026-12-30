# al.sh AD ADRES : indir, dinle, yuz sayfasi
k=$1; curl -sSL -m 60 -o $k.mp4 "$2"
(timeout 80 python3 dinle.py $k; ) & (timeout 80 ../../fw/bin/python soz.py $k) &
ffmpeg -nostdin -v error -y -i $k.mp4 -vf "fps=1,crop=400:440:184:100,scale=300:-1,tile=8x1" -frames:v 1 yuz_$k.png
ffmpeg -nostdin -v error -y -i $k.mp4 -vf "fps=1/2.2,scale=300:-1,tile=4x1" -frames:v 1 boy_$k.png
ffprobe -v error -count_packets -select_streams v -show_entries stream=nb_read_packets -of csv=p=0 $k.mp4; wait
../../cvenv/bin/python -c "
import cv2,numpy as np
a=cv2.imread('yuz_$k.png');b=cv2.imread('boy_$k.png');w=max(a.shape[1],b.shape[1])
f=lambda x:cv2.copyMakeBorder(x,0,0,0,w-x.shape[1],cv2.BORDER_CONSTANT)
cv2.imwrite('bak_$k.jpg',np.vstack([f(a),f(b)]))"
