k=$1; [ -n "$2" ] && curl -sSL -m 60 -o $k.mp4 "$2"
ffmpeg -nostdin -v error -y -i $k.mp4 -vf "fps=1,scale=240:-1,tile=12x1" -frames:v 1 bak_$k.jpg
ffmpeg -nostdin -v error -y -i $k.mp4 -vn -ac 1 -ar 16000 $k.wav; ffmpeg -nostdin -v error -y -i $k.mp4 -vn -ac 1 -ar 48000 -c:a pcm_f32le h_$k.wav
W=$PWD; SP=/tmp/claude-0/s/390887117506/scratchpad; export HF_HUB_OFFLINE=1
timeout 90 $SP/fw/bin/python dinle.py $k.wav &
cd ../fonem; for m in tr ipa ipa53; do timeout 90 $SP/fw/bin/python fonem.py $m $W/$k.wav,0,15 | sed 's/.*wav //' > $W/f_${k}_$m.txt & done; wait; for m in tr ipa ipa53; do echo "-- $m"; cat $W/f_${k}_$m.txt; done
