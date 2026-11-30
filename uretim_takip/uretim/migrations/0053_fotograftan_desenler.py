"""Katalog fotoğrafından çizilen bordür desenleri (2026-11-30): FD01 Yıldız kafes (BNA-019), FD02 Baklava kafes
(IPS-442), FD03 Klasik Grek (IPS-457), FD04 Klasik Grek ince (IPS-476). Lazer dosyası programda yok (atölyede)."""

from pathlib import Path

from django.core.files import File
from django.db import migrations

VARLIK = Path(__file__).resolve().parent.parent / "tasarim_varlik"
YENI = ["FD01", "FD02", "FD03", "FD04"]


def yukle(apps, schema_editor):
    Desen = apps.get_model("uretim", "LazerDeseni")
    for kod in YENI:
        if Desen.objects.filter(kod=kod).exists():
            continue
        kayit = Desen(kod=kod)
        with open(VARLIK / "desen_onizleme" / f"{kod}.jpg", "rb") as f:
            kayit.resim.save(f"{kod}_foto.jpg", File(f), save=False)
        kayit.save()


class Migration(migrations.Migration):
    dependencies = [("uretim", "0052_siparis_bayide_gizli")]
    operations = [migrations.RunPython(yukle, migrations.RunPython.noop)]
