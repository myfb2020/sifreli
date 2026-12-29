#!/bin/bash
# ilk_odalar.sh PYTHON : ilk taslağın odaları, yeni halılar (kullanıcı 2026-12-29: odalar DEĞİŞMESİN, yalnız halı)
y(){ "$1" yerlestir.py $2 oda/$3.jpg "$4" $5; }; P="$1"
y "$P" TKK-234 toskana2 sahne/fox.jpg & y "$P" LTS-005 koyu sahne/lazerli.jpg --notr & y "$P" BNA-030 klasik2 sahne/bienca.jpg & wait
y "$P" RNO-025 gunduz sahne/rono.jpg & y "$P" ${PELUCHE:-PCH-005} aydinlik2 sahne/peluche.jpg & "$P" spc_oda.py SPC-736 & y "$P" IPS-465 aydinlik sahne/ipekpelus.jpg & wait
"$P" -c "import cv2,numpy as np; x=cv2.imdecode(np.fromfile('sahne/rono.jpg',np.uint8),1); cv2.imencode('.jpg',x[860:2200],[1,94])[1].tofile('sahne/rono_k.jpg')"
