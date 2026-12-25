#!/bin/bash
# Deneme veritabanını yeniden kurar (bos.sqlite3 = yalnız migrate edilmiş kopya) ve videoya özel bir kopya sunucu açar.
# Kullanım: hazirla.sh <video adı> <port>
set -e; K=$YARDIM_KLASORU/$1; mkdir -p $K; [ -e $K/medya ] || ln -s $YARDIM_KLASORU/medya $K/medya
[ -f $K/sunucu.pid ] && kill $(cat $K/sunucu.pid) 2>/dev/null || true
cp $YARDIM_KLASORU/bos.sqlite3 $K/db.sqlite3; cd /home/user/sifreli/uretim_takip
YARDIM_KLASORU=$K ../.venv/bin/python manage.py shell --settings ayar_yardim < $PYTHONPATH/veri.py 2>&1 | tail -1
YARDIM_KLASORU=$K GEMINI_ANAHTARI=dummy nohup ../.venv/bin/python manage.py runserver 127.0.0.1:$2 --noreload --settings ayar_yardim > $K/sunucu.log 2>&1 &
echo $! > $K/sunucu.pid; for i in $(seq 40); do curl -s -o /dev/null http://127.0.0.1:$2/giris/ && break; sleep 0.5; done
