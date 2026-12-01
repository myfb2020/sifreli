#!/usr/bin/env bash
# Güncellemeyi Türkiye sunucusuna yükler (kapı: /_kapi/yukle). Kapı anahtarı oturum ortamının ağ sırrıdır:
# proxy bu alan adına giden isteklere "Authorization: Bearer …" ekler (burada yazılmaz, görülmez).
# Kullanım (/home/user/sifreli içinde):  bash araclar/sunucu_yukle.sh [alan]   (varsayılan: $SUNUCU ya da yeni.biennafur.com)
set -euo pipefail
cd "$(dirname "$0")/.."
ALAN="${1:-${SUNUCU:-yeni.biennafur.com}}"
K="https://$ALAN/_kapi"

echo "==> zip"
rm -f uretim_takip.zip
zip -qr uretim_takip.zip uretim_takip -x 'uretim_takip/db.sqlite3' 'uretim_takip/.env' 'uretim_takip/staticfiles/*' \
  'uretim_takip/yedekler/*' 'uretim_takip/medya/*' '*/__pycache__/*' '*.pyc' 'uretim_takip/sunucu.log' 'uretim_takip/file:*'
ls -la uretim_takip.zip

echo "==> durum (önce)"
curl -sS -m 60 -f "$K/durum" | head -c 600; echo

echo "==> yükleme + kurulum ($ALAN, birkaç dakika)"
kod=$(curl -sS -m 1800 -o /tmp/sunucu_yanit -w "%{http_code}" -X POST --data-binary @uretim_takip.zip "$K/yukle")
tail -n 25 /tmp/sunucu_yanit
[ "$kod" = 200 ] || { echo "!!! kurulum olmadı: HTTP $kod (eski sürüm çalışmaya devam ediyor)"; exit 1; }

echo "==> sağlık"
curl -sS -m 30 -w "  HTTP %{http_code}\n" "https://$ALAN/saglik/"
