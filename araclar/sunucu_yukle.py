"""Güncellemeyi Türkiye sunucusuna yükler (Windows bilgisayardan; yalnız standart Python). Kapı: /_kapi/yukle.

Kullanım (C:\\Project içinde):
  .venv\\Scripts\\python.exe araclar\\sunucu_yukle.py --anahtar   # kapı anahtarını bir kez kaydeder (yazarken görünmez)
  .venv\\Scripts\\python.exe araclar\\sunucu_yukle.py --durum     # yalnız sunucu durumu, hiçbir şey değişmez
  .venv\\Scripts\\python.exe araclar\\sunucu_yukle.py --paket     # yalnız paketi hazırlar ve denetler, yüklemez
  .venv\\Scripts\\python.exe araclar\\sunucu_yukle.py             # paket + yükleme + kurulum + sağlık

Paket git'teki SON KAYITTAN üretilir: dosyalar Linux satır sonuyla (LF) gider, yerel veri / .env pakete giremez.
Anahtar depoda değil, kullanıcı klasöründe Windows ile şifreli durur (yalnız bu Windows hesabı açabilir).
"""

import ctypes
import getpass
import http.client
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
ALAN = "uretim.biennafur.com"
ANAHTAR_YOLU = Path.home() / ".uretim" / "kapi_anahtari.bin"
YASAK = ("uretim_takip/db.sqlite3", "uretim_takip/.env", "uretim_takip/medya/", "uretim_takip/yedekler/",
         "uretim_takip/staticfiles/")


class Hata(Exception):
    pass


# --- anahtar (Windows DPAPI) ---------------------------------------------------------------------------------------
class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _dpapi(islev, veri):
    tampon = ctypes.create_string_buffer(veri, len(veri))
    giren, cikan = _Blob(len(veri), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), _Blob()
    if not getattr(ctypes.windll.crypt32, islev)(ctypes.byref(giren), None, None, None, None, 1, ctypes.byref(cikan)):
        raise Hata("Anahtar açılamadı / şifrelenemedi (başka Windows hesabı mı?). --anahtar ile yeniden kaydedin.")
    try:
        return ctypes.string_at(cikan.p, cikan.n)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(cikan.p, ctypes.c_void_p))


def anahtar_yaz(anahtar, yol=None):
    yol = yol or ANAHTAR_YOLU
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_bytes(_dpapi("CryptProtectData", anahtar.encode()))


def anahtar_oku(yol=None):
    yol = yol or ANAHTAR_YOLU
    if not yol.exists():
        raise Hata("Kapı anahtarı bu bilgisayarda kayıtlı değil. Önce: sunucu_yukle.py --anahtar")
    return _dpapi("CryptUnprotectData", yol.read_bytes()).decode()


# --- paket ---------------------------------------------------------------------------------------------------------
def _git(*a):
    s = subprocess.run(["git", "-c", "core.autocrlf=false", *a], cwd=KOK, capture_output=True, text=True, encoding="utf-8")
    if s.returncode:
        raise Hata(f"git {a[0]}: {s.stderr.strip()}")
    return s.stdout.strip()


def paketle(zip_yolu):
    degisen = subprocess.run(["git", "status", "--porcelain", "--", "uretim_takip"], cwd=KOK, capture_output=True,
                             text=True, encoding="utf-8", check=True).stdout.strip()
    if degisen:
        raise Hata("Kaydedilmemiş değişiklik var, pakete girmezdi. Önce commit:\n" + degisen)
    _git("archive", "--format=zip", "-o", str(zip_yolu), "HEAD", "--", "uretim_takip",
         ":(exclude)uretim_takip/sunucu.log")
    with zipfile.ZipFile(zip_yolu) as z:
        adlar = z.namelist()
        for ad in adlar:
            if ad.startswith(YASAK) and ad != "uretim_takip/.env.ornek":
                raise Hata(f"Pakette olmaması gereken dosya: {ad}")
            if ad.endswith(".sh") and b"\r" in z.read(ad):
                raise Hata(f"Windows satır sonu: {ad}")
        for gerekli in ("uretim_takip/manage.py", "uretim_takip/kurulum.sh"):
            if gerekli not in adlar:
                raise Hata(f"Pakette yok: {gerekli}")
    return len(adlar)


# --- sunucu --------------------------------------------------------------------------------------------------------
def istek(yontem, yol, anahtar=None, dosya=None, zaman=60):
    """(HTTP kodu, metin). Yönlendirme izlenmez: anahtar yalnız ALAN'a gider."""
    bag = http.client.HTTPSConnection(ALAN, timeout=zaman)
    try:
        bag.putrequest(yontem, yol)
        if anahtar:
            bag.putheader("Authorization", f"Bearer {anahtar}")
        boy = dosya.stat().st_size if dosya else 0
        if dosya:
            bag.putheader("Content-Type", "application/zip")
            bag.putheader("Content-Length", str(boy))
        bag.endheaders()
        if dosya:
            giden, yazilan = 0, -1
            with open(dosya, "rb") as f:
                while parca := f.read(1 << 18):
                    bag.send(parca)
                    giden += len(parca)
                    if (yuzde := giden * 100 // boy // 10 * 10) != yazilan:
                        yazilan = yuzde
                        print(f"    gönderildi %{yuzde}", flush=True)
            print("    sunucuda kuruluyor…", flush=True)
        yanit = bag.getresponse()
        return yanit.status, yanit.read().decode("utf-8", "replace")
    finally:
        bag.close()


def durum(anahtar):
    kod, govde = istek("GET", "/_kapi/durum", anahtar)
    if kod == 401:
        raise Hata("Sunucu anahtarı kabul etmedi (401). Anahtarı --anahtar ile yeniden kaydedin.")
    if kod != 200:
        raise Hata(f"Sunucu durumu alınamadı: HTTP {kod}")
    return json.loads(govde)


def durum_yaz(d):
    print(f"    sağlık {d['saglik']} | servisler {d['servisler']} | boş disk {d['disk_bos_gb']} GB | "
          f"son yedekler {d['son_yedekler'][-2:]}")


def yukle():
    anahtar = anahtar_oku()
    print("==> durum (önce)")
    durum_yaz(durum(anahtar))
    with tempfile.TemporaryDirectory() as klasor:
        zip_yolu = Path(klasor) / "uretim_takip.zip"
        print(f"==> paket ({_git('log', '-1', '--format=%h %s')})")
        n = paketle(zip_yolu)
        print(f"    {n} dosya, {zip_yolu.stat().st_size / 1e6:.0f} MB")
        print(f"==> yükleme + kurulum ({ALAN})")
        try:
            kod, govde = istek("POST", "/_kapi/yukle", anahtar, zip_yolu, zaman=1800)
        except OSError as h:
            raise Hata(f"Bağlantı yarıda kesildi ({h}). Kurulum sunucuda sürüyor olabilir: yeniden yüklemeden önce "
                       "--durum ile bakın.") from h
    print("\n".join(govde.splitlines()[-25:]))
    if kod != 200:
        raise Hata(f"Kurulum olmadı: HTTP {kod}")
    kod, govde = istek("GET", "/saglik/")
    print(f"==> sağlık: {kod} {govde.strip()[:60]}")
    if kod != 200:
        raise Hata("Sağlık kontrolü geçmedi.")


def main(a):
    if a == ["--anahtar"]:
        anahtar = getpass.getpass("Kapı anahtarı (yapıştırıp Enter; ekranda görünmez): ").strip()
        if not anahtar or not anahtar.isascii() or not anahtar.isprintable():
            raise Hata("Anahtar boş ya da geçersiz, kaydedilmedi.")
        durum_yaz(durum(anahtar))  # sunucu kabul etmezse kaydedilmez
        anahtar_yaz(anahtar)
        print("Anahtar kabul edildi ve kaydedildi.")
    elif a == ["--durum"]:
        durum_yaz(durum(anahtar_oku()))
    elif a == ["--paket"]:
        with tempfile.TemporaryDirectory() as klasor:
            yol = Path(klasor) / "uretim_takip.zip"
            print(f"Paket sağlam: {paketle(yol)} dosya, {yol.stat().st_size / 1e6:.0f} MB (yüklenmedi).")
    elif not a:
        yukle()
    else:
        raise Hata(__doc__)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    try:
        main(sys.argv[1:])
    except (Hata, OSError) as h:
        sys.exit(f"!!! {h}")
