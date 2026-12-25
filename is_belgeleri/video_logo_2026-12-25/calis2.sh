#!/bin/bash
# calis2.sh HAM CIKTI PYTHON : bütün videolar (AD → dosya adı), aynı anda 4
D=$(dirname "$(readlink -f "$0")"); mkdir -p "$2"
printf '%s\n' altin_v_bordur:01_Altin_V_Bordur demo:02_Rono_Renkleri_Siz_Secin mavi_salon_v2:03_Mavi_Salon sesli:04_Kirmizi_Salon_Sesli v4141:05_Sahil_Mavi_Hali v50b2:06_Sahil_Yesil_Hali_dikey v1391:07_Sahil_Yesil_Hali_yatay v3d72:08_Siyah_Hardal_Hali v7926:09_Bordo_Hali vdc1b:10_Kirmizi_Hali_Yakin flamenco_v6:11_Flamenko_yatay vfc9c:12_Kirmizi_Hali_Isikli_yatay v6d82:13_Flamenko_Kirmizi_Hali flamenco_reels:14_Flamenko_Reels halilar_2x3:15_Halilar_Sirayla rono_uyum:16_Rono_Renk_Uyumu altin_v2:17_Altin_Seri gumus_v2:18_Gumus_Seri bayi_tanitim:19_Bayi_Tanitim bayi_uygulama:20_Bayi_Uygulamasi |
xargs -P4 -I{} bash -c 'a={}; "$1" "$0/logo2.py" "${a%%:*}" "$2/${a%%:*}.mp4" "$3/${a##*:}_logolu.mp4" < /dev/null 2>&1 | tail -3' "$D" "$3" "$1" "$2"
