a=$1; shift; case $a in flamenco*) export ORAN=0.165 UST=0.025;; v1391|vfc9c) export ORAN=0.2 UST=0.035;; esac
../cvenv/bin/python /home/user/sifreli/is_belgeleri/video_logo_2026-12-25/logo_koy.py ham/$a.mp4 "$@"
