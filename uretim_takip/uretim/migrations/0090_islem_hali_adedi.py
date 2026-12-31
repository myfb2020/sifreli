from django.db import migrations, models


def doldur(apps, schema_editor=None):
    """Bitmiş işlemlere o anda bitirilen halı sayısı yazılır. İş sonradan bölündüyse (IS-…/2) ayrılan halılar,
    bölünmeden önceki işlemlere geri eklenir: lazerde birlikte biten 5 halı 5 görünür."""
    Lot, Islem = apps.get_model("uretim", "UretimLotu"), apps.get_model("uretim", "IslemKaydi")
    Islem.objects.filter(bitis__isnull=False, hali_adedi__isnull=True).update(
        hali_adedi=models.Subquery(Lot.objects.filter(pk=models.OuterRef("lot")).values("adet")[:1]))
    for kok in Lot.objects.filter(pk__in=Lot.objects.filter(ana_lot__isnull=False).values("ana_lot")):
        aile = [kok, *Lot.objects.filter(ana_lot=kok).order_by("pk")]
        islemler = {lot.pk: list(Islem.objects.filter(lot=lot).order_by("baslangic", "pk")) for lot in aile}
        ayrilanlar = {lot.pk: [] for lot in aile}  # iş → [(bölündüğü işlemin başlangıcı, ayrılan iş)]
        for lot in aile[1:]:
            if not islemler[lot.pk]:
                continue
            ilk = islemler[lot.pk][0]  # bölünürken açık işlemin kopyası: aynı istasyon, aynı başlangıç, kalanlardan önce biter
            ana = next((a for a in aile if a.pk < lot.pk and any(
                i.asama_id == ilk.asama_id and i.baslangic == ilk.baslangic
                and (i.bitis is None or ilk.bitis is None or i.bitis > ilk.bitis) for i in islemler[a.pk])), kok)
            ayrilanlar[ana.pk].append((ilk.baslangic, lot))

        def toplam(lot):
            return lot.adet + sum(toplam(k) for _, k in ayrilanlar[lot.pk])

        for lot in aile:
            for i in islemler[lot.pk]:
                sonradan = sum(toplam(k) for bas, k in ayrilanlar[lot.pk] if bas > i.baslangic)
                if i.bitis is not None and sonradan:
                    Islem.objects.filter(pk=i.pk).update(hali_adedi=lot.adet + sonradan)


class Migration(migrations.Migration):
    dependencies = [("uretim", "0089_siparis_odeme_sekli")]

    operations = [
        migrations.AddField(
            model_name="islemkaydi", name="hali_adedi",
            field=models.PositiveIntegerField("bitirilen halı", null=True, blank=True,
                                              help_text="İş bitirilirken yazılır; iş sonra bölünse de değişmez (raporlar)."),
        ),
        migrations.RunPython(doldur, migrations.RunPython.noop),
    ]
