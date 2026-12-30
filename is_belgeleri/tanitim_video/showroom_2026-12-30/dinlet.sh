W=$PWD; SP=/tmp/claude-0/s/390887117506/scratchpad; export HF_HUB_OFFLINE=1; cd ../fonem
for k in "$@"; do ffmpeg -nostdin -v error -y -i $W/$k.wav -ac 1 -ar 16000 $W/_16_$k.wav; done
timeout 100 $SP/fw/bin/python $W/dinle.py $(for k in "$@"; do echo $W/_16_$k.wav; done) & 
for m in tr ipa ipa53; do timeout 100 $SP/fw/bin/python fonem.py $m $(for k in "$@"; do echo $W/_16_$k.wav,0,20; done) | sed 's/.*tanitim46\///; s/ | [a-zʔø][a-zːɪ]*0\.[0-9][0-9].*//' > $W/_f_$m.txt & done; wait; cat $W/_f_*.txt
