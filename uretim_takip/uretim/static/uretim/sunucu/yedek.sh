#!/usr/bin/env bash
# Gece yedeği (cron 00:15): veritabanı (son 14) + medya, yani fotoğraflar (son 7).
# Önizleme önbelleği (medya/onizleme) yedeğe girmez: program onu kendisi yeniden çizer.
# İkinci yer: /etc/uretim/ikinci_yer dosyasında bir rsync hedefi varsa (ör. kullanici@yedek.ornek.com.tr:/yedek/)
# o günün yedekleri oraya da kopyalanır. Bu hedef de Türkiye'de olmalı (KVKK).
set -euo pipefail
EV="${URETIM_EV:-/srv/uretim}"  # değişken yalnız denemede
P="$EV/uretim_takip"
[ -f "$P/db.sqlite3" ] || { echo "$(date -Is) veri yok, yedek alınmadı"; exit 0; }
echo "$(date -Is) yedek başladı"
runuser -u uretim -- env HOME="$EV" bash -c "cd '$P' && '$EV/.venv-uretim/bin/python' manage.py yedekle --onek gunluk --tut 14"
# Saklama süresi dolan veriler (KVKK) yedekten SONRA silinir
runuser -u uretim -- env HOME="$EV" bash -c "cd '$P' && '$EV/.venv-uretim/bin/python' manage.py imha" || echo "!!! imha çalışmadı"
MEDYA="$P/yedekler/medya_$(date +%Y-%m-%d).tar.gz"
if [ -d "$P/medya" ]; then
  tar -czf "$MEDYA.tmp" -C "$P" --exclude=medya/onizleme medya && mv "$MEDYA.tmp" "$MEDYA"
  chown uretim:uretim "$MEDYA"
  ls -1t "$P"/yedekler/medya_*.tar.gz | tail -n +8 | xargs -r rm -f
else
  MEDYA=""
fi
if [ -s /etc/uretim/ikinci_yer ]; then
  HEDEF="$(head -n1 /etc/uretim/ikinci_yer)"
  SON_DB="$(ls -1t "$P"/yedekler/gunluk_*.sqlite3 | head -n1)"
  rsync -a --timeout=600 "$SON_DB" ${MEDYA:+"$MEDYA"} "$HEDEF" && echo "$(date -Is) ikinci yere kopyalandı" \
    || echo "$(date -Is) !!! ikinci yere kopyalanamadı"
fi
echo "$(date -Is) yedek bitti: $(du -sh "$P/yedekler" | cut -f1)"
