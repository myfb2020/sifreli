"""Türkiye sunucusu gunicorn ek ayarı (2026-12-17, hız): sunucu servis satırında --workers 3 yazılı (kök yetkisi
olmadan değiştirilemez); gunicorn bu dosyayı çalışma klasöründen kendiliğinden okur ve başlarken işçi sayısını
URETIM_ISCI'ye (varsayılan 5) çıkarır. Bir halı resmi çizilirken öteki sayfalar sırada beklemesin diye.
PythonAnywhere'de kullanılmaz."""
import os

ISCI = int(os.environ.get("URETIM_ISCI", "5"))


def _isci_ayarla(server):
    if server.num_workers < ISCI:
        server.log.info("İşçi sayısı %s → %s (gunicorn.conf.py)", server.num_workers, ISCI)
        server.num_workers = ISCI


def on_starting(server):
    _isci_ayarla(server)


def on_reload(server):
    _isci_ayarla(server)
