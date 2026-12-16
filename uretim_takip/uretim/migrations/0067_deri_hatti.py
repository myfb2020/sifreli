"""Deri hattı (2026-12-16, kullanıcı): istasyonlar Kesim ve dikim → Kaplama ve çakım; halı türleri Deri halı ve
Deniz aslanı halı (ayrı, raporlar için); deri serileri bu türlere bağlanır. Henüz işlemi başlamamış, türü boş
deri siparişleri de bağlanır."""

from django.db import migrations, models

DERI_SERILERI = ["Toskana", "Hamteks", "Dana Patchwork", "Tilki Kafa", "Tilki Karınaltı", "Rex Tavşan", "SPC"]
DENIZ_SERILERI = ["Deniz Aslanı"]


def ileri(apps, schema_editor):
    Asama = apps.get_model("uretim", "Asama")
    HaliTuru = apps.get_model("uretim", "HaliTuru")
    RotaAdimi = apps.get_model("uretim", "RotaAdimi")
    KatalogSerisi = apps.get_model("uretim", "KatalogSerisi")
    Siparis = apps.get_model("uretim", "Siparis")
    IslemKaydi = apps.get_model("uretim", "IslemKaydi")
    son = max(Asama.objects.values_list("sira", flat=True), default=0)
    istasyonlar = []
    for i, ad in enumerate(["Kesim ve dikim", "Kaplama ve çakım"]):
        a, yeni = Asama.objects.get_or_create(ad=ad, defaults={"sira": max(son, 290) + 10 * (i + 1), "hat": "deri"})
        if not yeni and a.hat != "deri":
            a.hat = "deri"
            a.aktif = True
            a.save(update_fields=["hat", "aktif"])
        istasyonlar.append(a)
    for tur_ad, seriler in (("Deri halı", DERI_SERILERI), ("Deniz aslanı halı", DENIZ_SERILERI)):
        tur, _ = HaliTuru.objects.get_or_create(ad=tur_ad)
        for sira, a in enumerate(istasyonlar, 1):
            RotaAdimi.objects.get_or_create(hali_turu=tur, asama=a, defaults={"sira": sira})
        KatalogSerisi.objects.filter(ad__in=seriler, hali_turu__isnull=True).update(hali_turu=tur)
        baslamis = IslemKaydi.objects.values("lot__siparis_id")
        (Siparis.objects.filter(hali_turu__isnull=True, katalog_modeli__seri__ad__in=seriler)
         .exclude(durum__in=["iptal", "sevk", "tamamlandi"]).exclude(pk__in=baslamis).update(hali_turu=tur))


class Migration(migrations.Migration):

    dependencies = [
        ("uretim", "0066_bn05_sirasi"),
    ]

    operations = [
        migrations.AddField(
            model_name="asama",
            name="hat",
            field=models.CharField(
                choices=[("suni", "Suni deri hattı"), ("deri", "Deri hattı")],
                default="suni",
                help_text="Panoda ve listelerde istasyon bu hattın altında görünür.",
                max_length=5,
                verbose_name="üretim hattı",
            ),
        ),
        migrations.RunPython(ileri, migrations.RunPython.noop),
    ]
