"""Drive 'Yeni Eklenecek' (2026-12-15, kullanıcı kararı): 20 yeni model. Rono RNO-014…024, Bienca BNA-029/030,
Deniz aslanı FDA-636…639 (patchwork), yeni seri Süet SUE-001…003. Fotoğraf `katalog_tohum/model/KOD.jpg`;
medyaya ekran boyunda kopya `katalog/model/y/`."""

import io
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import migrations

TOHUM = Path(__file__).resolve().parent.parent / "katalog_tohum"
MODELLER = {
    "RNO-014": ("Rono", "Bej · kahve yıldız şeritli"), "RNO-015": ("Rono", "Taş grisi · antrasit çerçeveli"),
    "RNO-016": ("Rono", "Krem · bronz lazer kesim bordürlü"), "RNO-017": ("Rono", "Krem · çift koyu kahve bordürlü"),
    "RNO-018": ("Rono", "Krem · altın örgü bordürlü"), "RNO-019": ("Rono", "Krem · siyah çerçeveli lazer bordürlü"),
    "RNO-020": ("Rono", "Krem · çift koyu kahve lazer bordürlü"), "RNO-021": ("Rono", "Krem · bej lazer kesim bordürlü"),
    "RNO-022": ("Rono", "Siyah · krem çift çerçeveli"), "RNO-023": ("Rono", "Açık gri · siyah geometrik köşeli"),
    "RNO-024": ("Rono", "Bej · gümüş bronz varak çerçeveli"),
    "BNA-029": ("Bienca", "Açık gri · altın varak barok"), "BNA-030": ("Bienca", "Altın varak · geometrik bordürlü"),
    "FDA-636": ("Deniz Aslanı", "Yuvarlak patchwork"), "FDA-637": ("Deniz Aslanı", "Kahve · gümüş kare patchwork"),
    "FDA-638": ("Deniz Aslanı", "Zikzak degrade patchwork"), "FDA-639": ("Deniz Aslanı", "Lacivert · kahve şerit patchwork"),
    "SUE-001": ("Süet", "Asimetrik modern çok renkli"), "SUE-002": ("Süet", "Krem · lacivert çerçeveli"),
    "SUE-003": ("Süet", "Hardal · gümüş varak çerçeveli"),
}
EN_COK = 1100


def ekran_boyu(yol):
    from PIL import Image

    resim = Image.open(yol).convert("RGB")
    resim.thumbnail((EN_COK, EN_COK), Image.LANCZOS)
    tampon = io.BytesIO()
    resim.save(tampon, "JPEG", quality=85, optimize=True, progressive=True)
    return tampon.getvalue()


def yukle(apps, schema_editor):
    Seri = apps.get_model("uretim", "KatalogSerisi")
    Model = apps.get_model("uretim", "KatalogModeli")
    sira = {"Rono": 110, "Bienca": 100, "Deniz Aslanı": 70, "Süet": 115}
    kartela = {"Rono": "rono", "Bienca": "bienca"}
    for kod, (seri_ad, aciklama) in MODELLER.items():
        if Model.objects.filter(kod=kod).exists():
            continue
        seri = Seri.objects.filter(ad__iexact=seri_ad).first()
        if seri is None:
            seri = Seri.objects.create(ad=seri_ad, sira=sira[seri_ad], kartela=kartela.get(seri_ad, ""))
        kayit = Model(kod=kod, seri=seri, notlar=aciklama)
        kaynak = TOHUM / "model" / f"{kod}.jpg"
        if kaynak.exists():
            yol = f"katalog/model/y/{kod}.jpg"
            if default_storage.exists(yol):
                default_storage.delete(yol)
            kayit.resim.name = default_storage.save(yol, ContentFile(ekran_boyu(kaynak)))
        kayit.save()


def geri(apps, schema_editor):
    apps.get_model("uretim", "KatalogModeli").objects.filter(kod__in=MODELLER, siparis__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("uretim", "0064_yeni_katalog_resimleri")]
    operations = [migrations.RunPython(yukle, geri)]
