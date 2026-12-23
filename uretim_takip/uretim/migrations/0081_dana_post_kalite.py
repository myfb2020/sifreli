"""2026-12-23 (28. iş): dana post kalite + renk ile düşülür; bir satır için birden çok satış fişi (A'dan, B'den) olabilir."""
import django.db.models.deletion
from django.db import migrations, models


def fisleri_bagla(apps, schema_editor):
    """Eski tek fiş bağı + açıklamasında satırın sipariş numarası geçen fişler (TS-… · SP-… · Dana post)."""
    Satir = apps.get_model("uretim", "TopluSatir")
    Satis = apps.get_model("uretim", "DeriSatisi")
    for satir in Satir.objects.filter(urun__birim="adet").select_related("siparis", "toplu"):
        if satir.stok_satisi_id:
            Satis.objects.filter(pk=satir.stok_satisi_id).update(toplu_satir=satir)
        if satir.siparis_id:
            Satis.objects.filter(toplu_satir=None, aciklama__startswith=satir.toplu.no,
                                 aciklama__contains=satir.siparis.siparis_no).update(toplu_satir=satir)


class Migration(migrations.Migration):

    dependencies = [("uretim", "0080_toplu_odeme_sekli")]

    operations = [
        migrations.AddField("toplusatir", "kalite", models.CharField(
            blank=True, choices=[("A", "A kalite"), ("B", "B kalite"), ("C", "C kalite")], max_length=1)),
        migrations.AddField("derisatisi", "toplu_satir", models.ForeignKey(
            blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="stok_satislari",
            to="uretim.toplusatir", verbose_name="toplu sipariş satırı")),
        migrations.RunPython(fisleri_bagla, migrations.RunPython.noop),
        migrations.RemoveField("toplusatir", "stok_satisi"),
        migrations.RemoveField("toplusatir", "stok_eksik"),
    ]
