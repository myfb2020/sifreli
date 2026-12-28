"""Yavaş istek ölçümü (2026-11-24): eşikten uzun süren her istek sunucu hata günlüğüne tek satır yazılır.

Satır: YAVAŞ <yöntem> <yol> <durum> toplam X sn | bağlantı Y sn | veritabanı Z sn / N sorgu | işlemci C sn | kalan W sn
'bağlantı' = veritabanı dosyasının açılması, 'işlemci' = bu isteğin harcadığı işlemci süresi (2026-12-17),
'kalan' = toplamdan bağlantı + veritabanı çıkınca kalan (Python, şablon, çizim; işlemciden çok büyükse istek
işlemci / disk beklemiş demektir). Veriye dokunmaz.

ÖZET (2026-12-17, hız ölçümü): her işçi OLCUM_OZET_SN'de (15 dk) bir, o arada gördüğü istekleri özetler:
ÖZET <süre> dk: N istek | orta X sn, %90 Y sn, en Z sn | 1 sn üstü K | yük l1/l5 | çalınan %S, disk bekleme %W |
baskı işlemci A, disk B (Linux /proc; 'çalınan' = sanal sunucuda başka müşterilere giden işlemci payı).
"""

import os
import sys
import threading
import time

from django.conf import settings
from django.db import connection

_kilit = threading.Lock()
_sureler = []
_ozet = {"zaman": time.monotonic(), "stat": None}


def _stat():
    """/proc/stat ilk satırı: (toplam, iowait, steal) jiffy; yoksa None."""
    try:
        with open("/proc/stat") as d:
            alan = [int(x) for x in d.readline().split()[1:]]
        return sum(alan), alan[4], alan[7] if len(alan) > 7 else 0
    except (OSError, ValueError, IndexError):
        return None


def _baski(ad):
    try:
        with open(f"/proc/pressure/{ad}") as d:
            for satir in d:
                if satir.startswith("some"):
                    return satir.split()[2].split("=")[1]  # avg60
    except (OSError, IndexError):
        pass
    return "-"


def _ozet_yaz(sureler, gecen):
    s = sorted(sureler)
    n = len(s)
    yuzde = lambda p: s[min(n - 1, int(n * p))]  # noqa: E731
    try:
        y1, y5, _ = os.getloadavg()
        yuk = f"{y1:.2f}/{y5:.2f}"
    except (OSError, AttributeError):  # Windows'ta getloadavg yok
        yuk = "-"
    simdi, once = _stat(), _ozet["stat"]
    if simdi and once and simdi[0] > once[0]:
        fark = simdi[0] - once[0]
        calinan, bekleme = 100 * (simdi[2] - once[2]) / fark, 100 * (simdi[1] - once[1]) / fark
        sistem = f"çalınan %{calinan:.1f}, disk bekleme %{bekleme:.1f}"
    else:
        sistem = "çalınan -, disk bekleme -"
    _ozet["stat"] = simdi
    print(f"ÖZET {gecen / 60:.0f} dk: {n} istek | orta {yuzde(0.5):.2f} sn, %90 {yuzde(0.9):.2f} sn, en {s[-1]:.2f} sn | "
          f"1 sn üstü {sum(1 for x in s if x >= 1)} | yük {yuk} | {sistem} | "
          f"baskı işlemci {_baski('cpu')}, disk {_baski('io')}", file=sys.stderr, flush=True)


class YavasIstek:
    def __init__(self, get_response):
        self.get_response = get_response
        if _ozet["stat"] is None:
            _ozet["stat"] = _stat()

    def __call__(self, request):
        esik = getattr(settings, "YAVAS_ISTEK_ESIGI", 0.3)
        t0, c0 = time.perf_counter(), time.thread_time()
        baglanti = 0.0
        if connection.connection is None:
            try:
                connection.ensure_connection()
            except Exception:  # noqa: BLE001 - bağlantı hatası sayfanın kendi hatası olarak görünsün
                pass
            baglanti = time.perf_counter() - t0
        sayac = {"n": 0, "sure": 0.0}

        def sarici(execute, sql, params, many, context):
            t = time.perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                sayac["n"] += 1
                sayac["sure"] += time.perf_counter() - t

        with connection.execute_wrapper(sarici):
            yanit = self.get_response(request)
        toplam = time.perf_counter() - t0
        islemci = time.thread_time() - c0
        if toplam >= esik:
            kalan = toplam - baglanti - sayac["sure"]
            print(f"YAVAŞ {request.method} {request.path} {yanit.status_code} toplam {toplam:.2f} sn | "
                  f"bağlantı {baglanti:.2f} sn | veritabanı {sayac['sure']:.2f} sn / {sayac['n']} sorgu | "
                  f"işlemci {islemci:.2f} sn | kalan {kalan:.2f} sn", file=sys.stderr, flush=True)
        self._ozet(toplam)
        return yanit

    @staticmethod
    def _ozet(toplam):
        aralik = getattr(settings, "OLCUM_OZET_SN", 900)
        with _kilit:
            _sureler.append(toplam)
            gecen = time.monotonic() - _ozet["zaman"]
            if gecen < aralik:
                return
            sureler = _sureler[:]
            _sureler.clear()
            _ozet["zaman"] = time.monotonic()
        _ozet_yaz(sureler, gecen)
