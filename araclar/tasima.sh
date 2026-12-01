#!/usr/bin/env bash
# Veriyi (veritabanı + fotoğraflar) PythonAnywhere'den Türkiye sunucusuna taşır.
# Veri BU OTURUMDAN GEÇMEZ: PythonAnywhere'de bir kerelik zamanlanmış görev paketi hazırlar ve doğrudan
# Türkiye sunucusunun kapısına gönderir. Burada yalnız tek kullanımlık taşıma kodu ve sonuç sayıları görünür.
#
#   bash araclar/tasima.sh              deneme taşıması: PythonAnywhere çalışmaya devam eder (tekrarlanabilir)
#   bash araclar/tasima.sh --son        SON taşıma: önce PythonAnywhere'deki program durdurulur (yeni kayıt girilmesin),
#                                       sonra veri taşınır. Ardından DNS değişir ve /_kapi/alanlar çağrılır.
set -euo pipefail
cd "$(dirname "$0")/.."
SUNUCU="${SUNUCU:-yeni.biennafur.com}"
PA="https://www.pythonanywhere.com/api/v0/user/uretim"
PA_ALAN="uretim.biennafur.com"
SON="${1:-}"

echo "==> Türkiye sunucusundan tek kullanımlık taşıma kodu ($SUNUCU)"
KOD=$(curl -sS -m 60 -f -X POST "https://$SUNUCU/_kapi/aktarim-kodu" | python3 -c "import sys,json; print(json.load(sys.stdin)['kod'])")

if [ "$SON" = "--son" ]; then
  echo "==> SON TAŞIMA: PythonAnywhere'deki program durduruluyor"
  curl -sS -m 120 -X POST "$PA/webapps/$PA_ALAN/disable/" -w "    HTTP %{http_code}\n"
fi

G=/home/uretim/tasima_gecici
KOMUT="rm -rf $G && mkdir -p $G && cd /home/uretim/uretim_takip && /home/uretim/.venv-uretim/bin/python manage.py yedekle --klasor $G --onek tasima --tut 1 && mv $G/tasima_*.sqlite3 $G/db.sqlite3 && tar czf $G.tar.gz -C $G db.sqlite3 -C /home/uretim/uretim_takip --exclude=medya/onizleme medya && curl -sS -m 1800 -w ' HTTP %{http_code}' -X PUT --data-binary @$G.tar.gz https://$SUNUCU/_kapi/aktar/$KOD; rm -rf $G $G.tar.gz"

echo "==> PythonAnywhere'de bir kerelik taşıma görevi (2 dk sonra)"
read -r SAAT DAKIKA < <(date -u -d "+2 min" "+%-H %-M")
CEVAP=$(curl -sS -m 60 -X POST "$PA/schedule/" --data-urlencode "command=$KOMUT" -d "enabled=true" -d "interval=daily" \
  -d "hour=$SAAT" -d "minute=$DAKIKA" --data-urlencode "description=Claude taşıma (bir kerelik)")
GOREV=$(echo "$CEVAP" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
KAYITLI=$(echo "$CEVAP" | python3 -c "import sys,json; print(json.load(sys.stdin)['command'])")
if [ "$KAYITLI" != "$KOMUT" ]; then
  echo "!!! görev komutu bozuk kaydedildi"; curl -s -m 30 -X DELETE "$PA/schedule/$GOREV/" -o /dev/null; exit 1
fi
echo "    görev $GOREV, $SAAT:$DAKIKA UTC"
GUNLUK="/var/log/schedule-log-$GOREV.log"
for i in $(seq 1 120); do  # en çok ~30 dk
  sleep 15
  if curl -s -m 30 "$PA/files/path$GUNLUK" | grep -q "Completed task"; then break; fi
done
# Günlükte yalnız kapının raporu var (sayılar, sağlık); kişisel veri yok
curl -s -m 30 "$PA/files/path$GUNLUK" | tail -n 15
curl -s -m 30 -X DELETE "$PA/schedule/$GOREV/" -o /dev/null -w "    görev silindi: HTTP %{http_code}\n"

echo "==> Türkiye sunucusu durumu"
curl -sS -m 60 "https://$SUNUCU/_kapi/durum"
if [ "$SON" = "--son" ]; then
  cat <<SON

==> PythonAnywhere durduruldu, veri taşındı. Sıradaki:
   1) Kullanıcı: Ticimax DNS'te 'uretim' kaydını Türkiye sunucusunun IP'sine çevirir.
   2) DNS yayılınca: curl -X POST https://$SUNUCU/_kapi/alanlar -d '{"alanlar":["uretim.biennafur.com","$SUNUCU"],"birincil":"uretim.biennafur.com"}'
   3) https://uretim.biennafur.com/saglik/ → TAMAM. Sorun olursa: PythonAnywhere'i yeniden aç ($PA/webapps/$PA_ALAN/enable/), DNS'i geri al.
SON
fi
