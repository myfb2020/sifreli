#!/usr/bin/env python3
"""Bienna Fur sunucu kapısı: programı güncelleme, veri taşıma ve durum bilgisi (yalnız standart Python).

nginx /_kapi/ isteklerini buraya (127.0.0.1:8090) iletir. Her istek HTTPS ile gelmeli ve
"Authorization: Bearer <anahtar>" taşımalıdır (anahtar /etc/uretim/kapi_anahtari, kur.sh üretir).
Tek istisna /_kapi/aktar/<kod>: tek kullanımlık, süreli taşıma kodu (anahtar yerine).

Uçlar:
  GET  /_kapi/durum                 servisler, disk, veritabanı, son yedekler, alanlar
  GET  /_kapi/gunluk?satir=200      program + kapı + yedek günlüğü (IP ve e-posta adresleri gizlenir)
  POST /_kapi/yukle                 gövde = uretim_takip.zip → unzip + kurulum.sh → yeniden başlat
  POST /_kapi/yeniden-baslat
  POST /_kapi/aktarim-kodu          tek kullanımlık taşıma kodu (3 saat)
  PUT  /_kapi/aktar/<kod>           gövde = tar.gz (db.sqlite3 + medya/) → veriyi yerine koyar
  POST /_kapi/alanlar               {"alanlar": [...], "birincil": "..."} → nginx + sertifika + .env
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import tarfile
import threading
import time
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AYAR = Path(os.environ.get("KAPI_AYAR", "/etc/uretim"))  # değişkenler yalnız denemede değişir
EV = Path(os.environ.get("KAPI_EV", "/srv/uretim"))
PROGRAM = EV / "uretim_takip"
GELEN = EV / "gelen"
VENV_PY = EV / ".venv-uretim" / "bin" / "python"
NGINX = Path(os.environ.get("KAPI_NGINX", "/etc/nginx/sites-available/uretim"))
KOD_SURESI = 3 * 3600
KILIT = threading.Lock()
ALAN_KALIBI = re.compile(r"^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def anahtar():
    return (AYAR / "kapi_anahtari").read_text().strip()


def alanlar():
    yol = AYAR / "alanlar"
    if yol.exists():
        return [a for a in yol.read_text().split() if a]
    return [(AYAR / "alan").read_text().strip()]


def birincil():
    return (AYAR / "alan").read_text().strip()


def calistir(komut, uretim=False, zaman=1800):
    """Komutu çalıştırır; (çıkış kodu, çıktı). uretim=True ise 'uretim' kullanıcısıyla."""
    if uretim:
        komut = ["runuser", "-u", "uretim", "--", "env", f"HOME={EV}", "USER=uretim", "bash", "-c", komut]
    elif isinstance(komut, str):
        komut = ["bash", "-c", komut]
    try:
        s = subprocess.run(komut, capture_output=True, text=True, timeout=zaman)
        return s.returncode, (s.stdout or "") + (s.stderr or "")
    except subprocess.TimeoutExpired as h:
        return 124, f"zaman aşımı: {h}"


def gizle(metin):
    metin = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "x.x.x.x", metin)
    metin = re.sub(r"\b([0-9a-f]{1,4}:){2,7}[0-9a-f]{0,4}\b", "x:x::x", metin, flags=re.I)
    return re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "…@…", metin)


def saglik():
    istek = urllib.request.Request("http://127.0.0.1:8000/saglik/", headers={
        "Host": birincil(), "X-Forwarded-Proto": "https"})
    for _ in range(15):
        try:
            with urllib.request.urlopen(istek, timeout=20) as y:
                return y.status, y.read(200).decode("utf-8", "replace")
        except urllib.error.HTTPError as h:
            return h.code, h.read(200).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 — servis daha açılıyor
            time.sleep(2)
    return 0, "yanıt yok"


# --- taşıma kodları (yalnız özetleri diskte) -------------------------------------------------------------------------
def _kodlar():
    yol = AYAR / "aktarim_kodlari.json"
    try:
        return json.loads(yol.read_text())
    except (OSError, ValueError):
        return {}


def _kodlari_yaz(k):
    yol = AYAR / "aktarim_kodlari.json"
    yol.write_text(json.dumps(k))
    os.chmod(yol, 0o600)


def kod_uret():
    kod = secrets.token_urlsafe(24)
    k = {o: s for o, s in _kodlar().items() if s > time.time()}
    k[hashlib.sha256(kod.encode()).hexdigest()] = time.time() + KOD_SURESI
    _kodlari_yaz(k)
    return kod


def kod_harca(kod):
    k = _kodlar()
    ozet = hashlib.sha256(kod.encode()).hexdigest()
    gecerli = k.pop(ozet, 0) > time.time()
    _kodlari_yaz(k)
    return gecerli


# --- işler ----------------------------------------------------------------------------------------------------------
def durum():
    disk = shutil.disk_usage(EV)
    db = PROGRAM / "db.sqlite3"
    yedekler = sorted((PROGRAM / "yedekler").glob("*.sqlite3"), key=lambda p: p.stat().st_mtime) \
        if (PROGRAM / "yedekler").exists() else []
    surumler = sorted((EV / "uretim_surumler").glob("surum_*.tar.gz")) if (EV / "uretim_surumler").exists() else []
    servis = {s: calistir(["systemctl", "is-active", s])[1].strip() for s in ("uretim", "nginx", "uretim-kapi")}
    kod, govde = saglik() if db.exists() else (0, "program/veri yok")
    return {
        "zaman": datetime.now().isoformat(timespec="seconds"),
        "servisler": servis,
        "saglik": [kod, govde.strip()[:60]],
        "disk_bos_gb": round(disk.free / 1e9, 1), "disk_toplam_gb": round(disk.total / 1e9, 1),
        "veritabani_mb": round(db.stat().st_size / 1e6, 1) if db.exists() else None,
        "medya_mb": round(sum(p.stat().st_size for p in (PROGRAM / "medya").rglob("*") if p.is_file()) / 1e6, 1)
        if (PROGRAM / "medya").exists() else None,
        "son_yedekler": [p.name for p in yedekler[-4:]],
        "son_surum": surumler[-1].name if surumler else None,
        "alanlar": alanlar(), "birincil": birincil(),
    }


def gunluk(satir):
    satir = max(10, min(int(satir), 2000))
    parcalar = []
    for servis in ("uretim", "uretim-kapi"):
        parcalar.append(f"===== {servis} =====\n" + calistir(
            ["journalctl", "-u", servis, "-n", str(satir), "--no-pager", "-o", "short-iso"])[1])
    yedek = Path(os.environ.get("KAPI_YEDEK_GUNLUGU", "/var/log/uretim-yedek.log"))
    if yedek.exists():
        parcalar.append("===== yedek =====\n" + "\n".join(yedek.read_text(errors="replace").splitlines()[-40:]))
    return gizle("\n".join(parcalar))


def yukle(gelen_zip):
    zip_yolu = EV / "uretim_takip.zip"
    shutil.move(str(gelen_zip), zip_yolu)
    shutil.chown(zip_yolu, "uretim", "uretim")
    kod, cikti = calistir(
        f"cd {EV} && unzip -oq uretim_takip.zip && cd uretim_takip && URETIM_SUNUCU=1 bash kurulum.sh {birincil()}", uretim=True)
    if kod != 0 or "Kurulum tamam" not in cikti:
        return False, cikti + "\n!!! Kurulum tamamlanmadı: program yeniden başlatılmadı (eski sürüm çalışıyor)."
    calistir(["systemctl", "restart", "uretim"])
    s_kod, s_govde = saglik()
    return s_kod == 200, cikti + f"\n==> yeniden başlatıldı, sağlık: {s_kod} {s_govde.strip()[:40]}"


def _veri_denetle(db):
    bag = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        if bag.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("veritabanı bozuk (integrity_check)")
        tablolar = {r[0] for r in bag.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"django_migrations", "uretim_siparis", "auth_user"} <= tablolar:
            raise ValueError("bu dosya Üretim Takip veritabanı değil")
        return {t: bag.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                for t in ("uretim_siparis", "uretim_uretimlotu", "uretim_islemkaydi", "auth_user")}
    finally:
        bag.close()


def aktar(govde_yolu):
    if not (PROGRAM / "manage.py").exists():
        return False, "Önce program yüklenmeli (/_kapi/yukle), sonra veri taşınır."
    hedef = GELEN / f"aktarim_{datetime.now():%Y%m%d_%H%M%S}"
    hedef.mkdir(parents=True)
    try:
        with tarfile.open(govde_yolu, "r:gz") as t:
            t.extractall(hedef, filter="data")
        db = hedef / "db.sqlite3"
        if not db.exists():
            return False, "Pakette db.sqlite3 yok."
        sayilar = _veri_denetle(db)
        calistir(["systemctl", "stop", "uretim"])
        rapor = []
        if (PROGRAM / "db.sqlite3").exists():
            calistir(f"cd {PROGRAM} && {VENV_PY} manage.py yedekle --onek tasima_oncesi --tut 5", uretim=True)
            rapor.append("eski veri yedeklendi (yedekler/tasima_oncesi_…)")
        shutil.move(str(db), PROGRAM / "db.sqlite3")
        for ek in ("db.sqlite3-wal", "db.sqlite3-shm"):
            (PROGRAM / ek).unlink(missing_ok=True)
        if (hedef / "medya").is_dir():
            eski = PROGRAM / "medya"
            if eski.exists():
                for onceki in GELEN.glob("medya_eski_*"):
                    shutil.rmtree(onceki, ignore_errors=True)
                shutil.move(str(eski), GELEN / f"medya_eski_{datetime.now():%Y%m%d_%H%M%S}")
            shutil.move(str(hedef / "medya"), eski)
            rapor.append(f"medya: {sum(1 for p in eski.rglob('*') if p.is_file())} dosya")
        calistir(["chown", "-R", "uretim:uretim", str(PROGRAM)])
        kod, cikti = calistir(f"cd {PROGRAM} && {VENV_PY} manage.py migrate --noinput", uretim=True)
        rapor.append("migrate: " + ("tamam" if kod == 0 else "HATA\n" + cikti))
        calistir(["systemctl", "start", "uretim"])
        s_kod, _ = saglik()
        rapor.append(f"sayılar: {sayilar}")
        rapor.append(f"sağlık: {s_kod}")
        return kod == 0 and s_kod == 200, "\n".join(rapor)
    except (ValueError, tarfile.TarError, OSError, sqlite3.Error) as h:
        calistir(["systemctl", "start", "uretim"])
        return False, f"Taşıma yapılmadı: {h}"
    finally:
        shutil.rmtree(hedef, ignore_errors=True)
        Path(govde_yolu).unlink(missing_ok=True)


def alanlari_ayarla(liste, ana):
    liste = [a.strip().lower() for a in liste if a.strip()]
    if not liste or ana not in liste or not all(ALAN_KALIBI.match(a) for a in liste):
        return False, "Geçersiz alan listesi."
    metin = NGINX.read_text()
    metin = re.sub(r"server_name [^;]*;", f"server_name {' '.join(liste)};", metin)
    NGINX.write_text(metin)
    kod, cikti = calistir("nginx -t && systemctl reload nginx")
    if kod != 0:
        return False, cikti
    kod, cikti2 = calistir(["certbot", "--nginx", "--cert-name", "uretim", "--non-interactive", "--agree-tos",
                            "--register-unsafely-without-email", "--redirect", "--expand"]
                           + sum((["-d", a] for a in liste), []))
    cikti += cikti2
    if kod != 0:
        return False, cikti + "\n!!! Sertifika alınamadı (alan adları bu sunucuyu gösteriyor mu?)."
    (AYAR / "alanlar").write_text("\n".join(liste) + "\n")
    (AYAR / "alan").write_text(ana + "\n")
    env = PROGRAM / ".env"
    if env.exists():
        satirlar = [s for s in env.read_text().splitlines()
                    if not s.startswith(("DJANGO_ALLOWED_HOSTS=", "SITE_ADRESI="))]
        satirlar += [f"DJANGO_ALLOWED_HOSTS={','.join(liste)}", f"SITE_ADRESI=https://{ana}"]
        env.write_text("\n".join(satirlar) + "\n")
        calistir(["systemctl", "restart", "uretim"])
    return True, cikti + f"\n==> alanlar: {', '.join(liste)} (birincil {ana})"


# --- HTTP -----------------------------------------------------------------------------------------------------------
class Kapi(BaseHTTPRequestHandler):
    server_version = "uretim-kapi"

    def log_message(self, bicim, *argumanlar):  # IP yazmadan journald'a
        print(f"{self.command} {self.path.split('?')[0][:60]} {argumanlar[1] if len(argumanlar) > 1 else ''}",
              flush=True)

    def _yanit(self, kod, veri):
        govde = (json.dumps(veri, ensure_ascii=False, indent=1) if not isinstance(veri, str) else veri).encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8" if not isinstance(veri, str)
                         else "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(govde)

    def _guvenli_mi(self):
        return self.headers.get("X-Forwarded-Proto") == "https"

    def _yetkili_mi(self):
        gelen = self.headers.get("Authorization", "")
        if gelen.startswith("Bearer ") and hmac.compare_digest(gelen[7:].strip().encode(), anahtar().encode()):
            return True
        time.sleep(1)
        return False

    def _govde_dosyaya(self, yol):
        kalan = int(self.headers.get("Content-Length") or 0)
        if kalan <= 0:
            raise ValueError("boş gövde")
        with open(yol, "wb") as f:
            while kalan:
                parca = self.rfile.read(min(kalan, 1 << 20))
                if not parca:
                    raise ValueError("gövde yarıda kaldı")
                f.write(parca)
                kalan -= len(parca)

    def _yol(self):
        return self.path.split("?")[0].rstrip("/")

    def do_GET(self):
        if not self._guvenli_mi():
            return self._yanit(403, {"hata": "yalnız HTTPS"})
        if not self._yetkili_mi():
            return self._yanit(401, {"hata": "yetki yok"})
        yol = self._yol()
        if yol == "/_kapi/durum":
            return self._yanit(200, durum())
        if yol == "/_kapi/gunluk":
            satir = (re.search(r"satir=(\d+)", self.path) or [None, "200"])[1]
            return self._yanit(200, gunluk(satir))
        return self._yanit(404, {"hata": "yok"})

    def do_PUT(self):
        self.do_POST()

    def do_POST(self):
        if not self._guvenli_mi():
            return self._yanit(403, {"hata": "yalnız HTTPS"})
        yol = self._yol()
        aktarim = re.fullmatch(r"/_kapi/aktar/([A-Za-z0-9_-]{20,64})", yol)
        if aktarim:
            if not kod_harca(aktarim[1]):
                time.sleep(1)
                return self._yanit(403, {"hata": "taşıma kodu geçersiz ya da süresi geçmiş"})
        elif not self._yetkili_mi():
            return self._yanit(401, {"hata": "yetki yok"})
        if not KILIT.acquire(blocking=False):
            return self._yanit(409, {"hata": "başka bir işlem sürüyor"})
        try:
            if aktarim:
                GELEN.mkdir(parents=True, exist_ok=True)
                paket = GELEN / f"paket_{secrets.token_hex(4)}.tar.gz"
                self._govde_dosyaya(paket)
                tamam, rapor = aktar(paket)
                return self._yanit(200 if tamam else 500, rapor)
            if yol == "/_kapi/yukle":
                gecici = GELEN / "yukle.zip"
                GELEN.mkdir(parents=True, exist_ok=True)
                self._govde_dosyaya(gecici)
                tamam, rapor = yukle(gecici)
                return self._yanit(200 if tamam else 500, rapor)
            if yol == "/_kapi/yeniden-baslat":
                calistir(["systemctl", "restart", "uretim"])
                return self._yanit(200, {"saglik": saglik()})
            if yol == "/_kapi/aktarim-kodu":
                return self._yanit(200, {"kod": kod_uret(), "gecerlilik_saat": KOD_SURESI // 3600})
            if yol == "/_kapi/alanlar":
                uzunluk = int(self.headers.get("Content-Length") or 0)
                istek = json.loads(self.rfile.read(min(uzunluk, 10000)) or b"{}")
                tamam, rapor = alanlari_ayarla(istek.get("alanlar") or [], (istek.get("birincil") or "").lower())
                return self._yanit(200 if tamam else 500, rapor)
            return self._yanit(404, {"hata": "yok"})
        except ValueError as h:
            return self._yanit(400, {"hata": str(h)})
        finally:
            KILIT.release()


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("KAPI_PORT", "8090"))), Kapi).serve_forever()
