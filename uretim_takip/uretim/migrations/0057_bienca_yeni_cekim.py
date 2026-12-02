"""Bienca yeni çekim (2026-12-02, kullanıcı): eski BN05 resmi aslında BN01; BN05 = siyah & gümüş varak."""
from django.db import migrations


def ileri(apps, schema_editor):
    Renk = apps.get_model("uretim", "Renk")
    Renk.objects.filter(kod="BN05", ad="Gri & siyah-gümüş varak").update(ad="Siyah & gümüş varak")


def geri(apps, schema_editor):
    Renk = apps.get_model("uretim", "Renk")
    Renk.objects.filter(kod="BN05", ad="Siyah & gümüş varak").update(ad="Gri & siyah-gümüş varak")


class Migration(migrations.Migration):
    dependencies = [("uretim", "0056_showroom")]
    operations = [migrations.RunPython(ileri, geri)]
