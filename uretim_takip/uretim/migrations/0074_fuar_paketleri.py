"""Fuar paketleri (kullanıcının defter sayfaları, 2026-12-22): Eko 21 halı, Premium 32, Exclusive 48; %15 indirim.
Renk boş olanlar sonra belirlenir; resimler yönetim panelinden yüklenir."""
from decimal import Decimal

from django.db import migrations

ACIKLAMA = "KDV hariç · 3 taksit bizden, üstü müşteriye"
EKO = [  # ürün, en, boy, adet, renkler
    ("Rono", 160, 230, 4, "Beyaz, Vizon, Kiremit, Gri"),
    ("Rono", 80, 150, 3, "Siyah, Antrasit, Kahve"),
    ("Bienca", 160, 230, 4, "Gold, Gümüş, Açık altın, Bakır"),
    ("Bienca", 80, 150, 3, "Siyah gold, Siyah bakır, Siyah gümüş"),
    ("Peluş", 160, 230, 4, "Beyaz, Gri, Vizon, Siyah"),
    ("Etali", 160, 230, 3, ""),
]
PREMIUM = EKO + [
    ("Toskana", 160, 230, 3, ""),
    ("Dana patchwork", 160, 230, 3, ""),
    ("Dana post", None, None, 5, "karışık"),
]
EXCLUSIVE = PREMIUM[:-1] + [
    ("SPC", 160, 230, 3, "Kahveli, Siyah-beyazlı, Multi colour"),
    ("Rono nakışlı", 160, 230, 2, "Su yolu, Dört kenar"),
    ("Bienca cam kırığı", 160, 230, 2, "Gold, Gümüş"),
    ("Deniz aslanı", 160, 230, 4, "Siyah, Orenj, Multi, Naturel brown"),
    ("Dana post", None, None, 10, "karışık"),  # Premium'un 5'i + 5
]


def ileri(apps, schema_editor):
    Paket = apps.get_model("uretim", "Paket")
    PaketKalemi = apps.get_model("uretim", "PaketKalemi")
    UrunFiyati = apps.get_model("uretim", "UrunFiyati")
    urunler = {u.ad: u for u in UrunFiyati.objects.all()}
    for sira, (ad, kalemler) in enumerate((("Eko", EKO), ("Premium", PREMIUM), ("Exclusive", EXCLUSIVE)), 1):
        paket, yeni = Paket.objects.get_or_create(ad=ad, defaults={"sira": sira, "indirim": Decimal("15"),
                                                                   "aciklama": ACIKLAMA})
        if not yeni:
            continue
        for i, (urun, en, boy, adet, renkler) in enumerate(kalemler, 1):
            if urun not in urunler:
                continue
            PaketKalemi.objects.create(paket=paket, sira=i, urun=urunler[urun], adet=adet, renkler=renkler,
                                       en_cm=Decimal(en) if en else None, boy_cm=Decimal(boy) if boy else None)


class Migration(migrations.Migration):
    dependencies = [("uretim", "0073_paketler")]
    operations = [migrations.RunPython(ileri, migrations.RunPython.noop)]
