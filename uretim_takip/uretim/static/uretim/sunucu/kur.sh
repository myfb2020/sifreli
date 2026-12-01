#!/usr/bin/env bash
# Bienna Fur Üretim Takip – Türkiye'deki sunucunun ilk kurulumu (BİR KEZ, root olarak, Ubuntu 24.04 / 22.04).
#
#   curl -fsSL https://uretim.biennafur.com/static/uretim/sunucu/kur.sh -o kur.sh && bash kur.sh yeni.biennafur.com
#
# Önce alan adı (ör. yeni.biennafur.com) bu sunucunun IP adresini göstermeli (DNS'te A kaydı).
# Kurar: Python + program servisi (gunicorn), nginx + Let's Encrypt sertifikası, güvenlik duvarı (yalnız 22/80/443),
# fail2ban, otomatik güvenlik güncellemeleri, gece yedeği, güncelleme/taşıma kapısı.
# Program ve veri bu betikle GELMEZ: kurulum bitince kapı anahtarını Claude'a güvenli formla verirsiniz,
# program ve veri kapıdan yüklenir. Betik tekrar çalıştırılabilir (var olana dokunmaz, anahtarı değiştirmez).
set -euo pipefail
ALAN="${1:-}"
[ -n "$ALAN" ] || { echo "Kullanım: bash kur.sh alan.adi   (ör. bash kur.sh yeni.biennafur.com)"; exit 1; }
TABAN="${TABAN:-https://uretim.biennafur.com/static/uretim/sunucu}"
[ "$(id -u)" = 0 ] || { echo "root olarak çalıştırın:  sudo bash kur.sh $ALAN"; exit 1; }
. /etc/os-release
[ "${ID:-}" = ubuntu ] || echo "UYARI: Ubuntu değil ($PRETTY_NAME); yine de deneniyor."
export DEBIAN_FRONTEND=noninteractive

echo "==> 1/8 Paketler (birkaç dakika sürer)"
apt-get update -q
apt-get install -y -q python3 python3-venv python3-dev build-essential libjpeg-dev zlib1g-dev \
  nginx certbot python3-certbot-nginx sqlite3 unzip zip curl rsync ufw fail2ban unattended-upgrades
timedatectl set-timezone Europe/Istanbul 2>/dev/null || true

echo "==> 2/8 Kullanıcı ve klasörler"
id uretim >/dev/null 2>&1 || useradd --system --create-home --home-dir /srv/uretim --shell /bin/bash uretim
install -d -o uretim -g uretim -m 750 /srv/uretim /srv/uretim/uretim_takip /srv/uretim/gelen
install -d -m 700 /etc/uretim
[ -f /etc/uretim/alan ] || echo "$ALAN" > /etc/uretim/alan
[ -f /etc/uretim/alanlar ] || echo "$ALAN" > /etc/uretim/alanlar
ALANLAR="$(tr '\n' ' ' < /etc/uretim/alanlar | xargs)"
# Sanal ortam şimdiden (kurulum.sh aynı yeri kullanır)
[ -d /srv/uretim/.venv-uretim ] || runuser -u uretim -- python3 -m venv /srv/uretim/.venv-uretim
runuser -u uretim -- /srv/uretim/.venv-uretim/bin/pip install --quiet --no-cache-dir --upgrade pip gunicorn

echo "==> 3/8 Kapı (güncelleme ve taşıma servisi)"
install -d -m 755 /opt/uretim-kapi
curl -fsSL "$TABAN/kapi.py" -o /opt/uretim-kapi/kapi.py
curl -fsSL "$TABAN/yedek.sh" -o /opt/uretim-kapi/yedek.sh
chmod 755 /opt/uretim-kapi/kapi.py /opt/uretim-kapi/yedek.sh
python3 -m py_compile /opt/uretim-kapi/kapi.py
if [ ! -s /etc/uretim/kapi_anahtari ]; then
  python3 -c 'import secrets; a="abcdefghjkmnpqrstuvwxyz23456789"; print("-".join("".join(secrets.choice(a) for _ in range(5)) for _ in range(6)))' \
    > /etc/uretim/kapi_anahtari
  chmod 600 /etc/uretim/kapi_anahtari
fi

echo "==> 4/8 Servisler"
cat > /etc/systemd/system/uretim.service <<'BIRIM'
[Unit]
Description=Bienna Fur Üretim Takip (gunicorn)
After=network.target

[Service]
User=uretim
Group=uretim
WorkingDirectory=/srv/uretim/uretim_takip
Environment=HOME=/srv/uretim
ExecStart=/srv/uretim/.venv-uretim/bin/gunicorn fabrika.wsgi --workers 3 --threads 2 --bind 127.0.0.1:8000 --timeout 120 --max-requests 2000 --max-requests-jitter 200
Restart=always
RestartSec=3
PrivateTmp=true
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
BIRIM
cat > /etc/systemd/system/uretim-kapi.service <<'BIRIM'
[Unit]
Description=Bienna Fur sunucu kapısı (güncelleme, taşıma)
After=network.target

[Service]
ExecStart=/usr/bin/python3 /opt/uretim-kapi/kapi.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
BIRIM
systemctl daemon-reload
systemctl enable -q uretim uretim-kapi
systemctl restart uretim-kapi
# Program henüz yoksa uretim servisi açılmaz; ilk yüklemede kapı başlatır.
[ -f /srv/uretim/uretim_takip/manage.py ] && systemctl restart uretim || true

echo "==> 5/8 nginx"
if [ ! -f /etc/nginx/sites-available/uretim ]; then
  cat > /etc/nginx/sites-available/uretim <<NGINX
server {
    listen 80;
    listen [::]:80;
    server_name $ALANLAR;
    client_max_body_size 40m;
    server_tokens off;

    location /_kapi/ {
        client_max_body_size 4g;
        client_body_timeout 1800s;
        proxy_read_timeout 1800s;
        proxy_send_timeout 1800s;
        proxy_pass http://127.0.0.1:8090;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 180s;
    }
}
NGINX
fi
ln -sf /etc/nginx/sites-available/uretim /etc/nginx/sites-enabled/uretim
rm -f /etc/nginx/sites-enabled/default
# IPv6'sız sunucuda [::] satırı nginx'i durdurur: o zaman yalnız IPv4
nginx -t 2>/dev/null || { sed -i '/listen \[::\]/d' /etc/nginx/sites-available/uretim; nginx -t; }
systemctl enable -q nginx
systemctl reload nginx || systemctl restart nginx

echo "==> 6/8 Güvenlik duvarı, fail2ban, otomatik güvenlik güncellemeleri"
ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null
systemctl enable -q --now fail2ban
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT

echo "==> 7/8 Gece yedeği (00:15)"
echo '15 0 * * * root /opt/uretim-kapi/yedek.sh >> /var/log/uretim-yedek.log 2>&1' > /etc/cron.d/uretim-yedek
chmod 644 /etc/cron.d/uretim-yedek

echo "==> 8/8 HTTPS sertifikası (Let's Encrypt)"
SERTIFIKA=tamam
# shellcheck disable=SC2086
certbot --nginx --cert-name uretim --non-interactive --agree-tos --register-unsafely-without-email --redirect \
  $(for a in $ALANLAR; do printf -- '-d %s ' "$a"; done) || SERTIFIKA=yok

echo
echo "=================================================================="
if [ "$SERTIFIKA" = yok ]; then
  echo " !!! Sertifika alınamadı. $ALAN bu sunucunun IP adresini gösteriyor mu?"
  echo "     DNS kaydını kontrol edip birkaç dakika sonra aynı komutu yeniden çalıştırın."
  echo "     (Kapı HTTPS olmadan çalışmaz; anahtarı henüz vermeyin.)"
else
  echo " Kurulum tamam. Sunucu: https://$ALAN"
  echo
  echo " KAPI ANAHTARI (Claude güvenli form açınca oraya yazın; sohbete YAZMAYIN):"
  echo
  echo "     $(cat /etc/uretim/kapi_anahtari)"
  echo
  echo " Anahtarı yeniden görmek için:  cat /etc/uretim/kapi_anahtari"
fi
echo "=================================================================="
