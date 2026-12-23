"""2026-12-23 (kullanıcı): 29) dana post stokta 'Dana / inek' adıyla duruyor → ürün o türden düşer, kullanılmamış 'Dana
post' türü kalkar; 31) deri hattındaki halı türlerinin sonuna Kenar dikişi (suni deri hattıyla aynı istasyon)."""
from django.db import migrations


def postu_bagla(apps, schema_editor):
    DeriTuru = apps.get_model("uretim", "DeriTuru")
    UrunFiyati = apps.get_model("uretim", "UrunFiyati")
    eski = DeriTuru.objects.filter(ad="Dana post").first()
    tur, _ = DeriTuru.objects.get_or_create(ad="Dana / inek")
    UrunFiyati.objects.filter(ad="Dana post").update(stok_turu=tur)
    if eski is None:
        return
    for bag in eski._meta.related_objects:  # stok, sipariş, fason… hiçbiri kullanmıyorsa kalkar
        if bag.related_model._default_manager.filter(**{bag.field.name: eski}).exists():
            return
    eski.delete()


def kenar_dikisi_ekle(apps, schema_editor):
    Asama = apps.get_model("uretim", "Asama")
    RotaAdimi = apps.get_model("uretim", "RotaAdimi")
    HaliTuru = apps.get_model("uretim", "HaliTuru")
    kenar = Asama.objects.filter(ad="Kenar dikişi").first()
    if kenar is None:
        return
    for tur in HaliTuru.objects.all():
        adimlar = list(RotaAdimi.objects.filter(hali_turu=tur).select_related("asama").order_by("sira", "asama__sira"))
        if not adimlar or adimlar[0].asama.hat != "deri" or any(a.asama_id == kenar.pk for a in adimlar):
            continue
        RotaAdimi.objects.create(hali_turu=tur, sira=adimlar[-1].sira + 1, asama=kenar)


class Migration(migrations.Migration):

    dependencies = [("uretim", "0081_dana_post_kalite")]

    operations = [
        migrations.RunPython(postu_bagla, migrations.RunPython.noop),
        migrations.RunPython(kenar_dikisi_ekle, migrations.RunPython.noop),
    ]
