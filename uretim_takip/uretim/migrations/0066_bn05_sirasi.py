"""Bienca BN05 kartelada BN04'ün arkasına (2026-12-16): listede başta duruyordu."""

from django.db import migrations


def ileri(apps, schema_editor):
    Renk = apps.get_model("uretim", "Renk")
    son = max((r.sira for r in Renk.objects.filter(grup="bienca").exclude(kod="BN05")), default=0)
    Renk.objects.filter(kod="BN05", sira__lte=son).update(sira=son + 1)


class Migration(migrations.Migration):
    dependencies = [("uretim", "0065_yeni_modeller")]
    operations = [migrations.RunPython(ileri, migrations.RunPython.noop)]
