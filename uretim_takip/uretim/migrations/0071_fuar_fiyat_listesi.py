"""Fuar güncellemesi (2026-12-22): fiyat listesi, Etali + Dana Post serileri, SPC rotası (Dizilim → Pres → Kesim ve
dikim), stokta 'Dana post' türü."""
from decimal import Decimal

from django.db import migrations

FIYATLAR = [  # ad, birim, fiyat ($), seri, halı türü
    ("Rono", "m2", 55, "Rono", "Suni deri halı"),
    ("Rono nakışlı", "m2", 70, "Rono", "Nakışlı halı"),
    ("Rono simli", "m2", 70, "Rono", "Suni deri halı"),
    ("Bienca", "m2", 35, "Bienca", "Lazerli halı"),
    ("Bienca nakışlı", "m2", 70, "Bienca", "Nakışlı halı"),
    ("Bienca simli", "m2", 70, "Bienca", "Lazerli halı"),
    ("Bienca cam kırığı", "m2", 50, "Bienca", "Lazerli halı"),
    ("Peluş", "m2", 65, "İpek Peluş", "Peluş halı"),
    ("Etali", "m2", 50, "Etali", "Suni deri halı"),
    ("Toskana", "m2", 80, "Toskana", "Deri halı"),
    ("Hamteks", "m2", 80, "Hamteks", "Deri halı"),
    ("Dana patchwork", "m2", 100, "Dana Patchwork", "Deri halı"),
    ("Deniz aslanı", "m2", 150, "Deniz Aslanı", "Deniz aslanı halı"),
    ("SPC", "m2", 110, "SPC", "SPC halı"),
    ("Dana post", "adet", 130, "Dana Post", None),
]


def ileri(apps, schema_editor):
    Asama = apps.get_model("uretim", "Asama")
    HaliTuru = apps.get_model("uretim", "HaliTuru")
    RotaAdimi = apps.get_model("uretim", "RotaAdimi")
    KatalogSerisi = apps.get_model("uretim", "KatalogSerisi")
    UrunFiyati = apps.get_model("uretim", "UrunFiyati")
    DeriTuru = apps.get_model("uretim", "DeriTuru")

    dizilim, _ = Asama.objects.get_or_create(ad="Dizilim", defaults={"hat": "deri", "sira": 280})
    pres, _ = Asama.objects.get_or_create(ad="Pres", defaults={"hat": "deri", "sira": 290})
    dikim = Asama.objects.filter(ad="Kesim ve dikim").first()
    spc, _ = HaliTuru.objects.get_or_create(ad="SPC halı")
    for sira, asama in enumerate([dizilim, pres, dikim], 1):
        if asama is not None:
            RotaAdimi.objects.get_or_create(hali_turu=spc, asama=asama, defaults={"sira": sira})
    son = KatalogSerisi.objects.order_by("-sira").values_list("sira", flat=True).first() or 0
    suni = HaliTuru.objects.filter(ad="Suni deri halı").first()
    KatalogSerisi.objects.get_or_create(ad="Etali", defaults={"sira": son + 1, "hali_turu": suni})
    KatalogSerisi.objects.get_or_create(ad="Dana Post", defaults={"sira": son + 2})
    KatalogSerisi.objects.filter(ad="SPC").update(hali_turu=spc)
    DeriTuru.objects.get_or_create(ad="Dana post")
    for sira, (ad, birim, fiyat, seri, tur) in enumerate(FIYATLAR, 1):
        UrunFiyati.objects.get_or_create(ad=ad, defaults={
            "birim": birim, "fiyat": Decimal(fiyat), "sira": sira,
            "seri": KatalogSerisi.objects.filter(ad=seri).first(),
            "hali_turu": HaliTuru.objects.filter(ad=tur).first() if tur else None})


def geri(apps, schema_editor):
    apps.get_model("uretim", "UrunFiyati").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("uretim", "0070_toplu_siparis")]
    operations = [migrations.RunPython(ileri, geri)]
