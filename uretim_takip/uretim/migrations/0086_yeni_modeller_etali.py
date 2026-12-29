"""Drive 'Yeni Eklenecek' 18–24 Aralık (2026-12-29, kullanıcı kararı): 26 yeni model. Deniz aslanı FDA-640…654,
Rono RNO-025…033, İpek peluş IPS-486, Etali ETL-001. Süet serisi kalktı: SUE-001…003 → Etali ETL-002…004
(siparişler modele bağlı kalır). Fotoğraf `katalog_tohum/model/KOD.jpg`; medyaya ekran boyunda kopya `katalog/model/y/`."""

import io
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import migrations

TOHUM = Path(__file__).resolve().parent.parent / "katalog_tohum"
FDA, RNO = "Deniz Aslanı", "Rono"
MODELLER = {
    "FDA-640": (FDA, "Petrol mavi patchwork · altın çerçeveli"), "FDA-641": (FDA, "Benekli patchwork · siyah mozaik bordürlü"),
    "FDA-642": (FDA, "Baklava patchwork · altın lacivert"), "FDA-643": (FDA, "Turuncu patchwork · siyah örgü bordürlü"),
    "FDA-644": (FDA, "Zümrüt yeşil · altın çerçeveli"), "FDA-645": (FDA, "Kırmızı siyah · altın çerçeveli"),
    "FDA-646": (FDA, "Dalga · çok renkli"), "FDA-647": (FDA, "Bej benekli · kahve bordürlü"),
    "FDA-648": (FDA, "Antrasit patchwork"), "FDA-649": (FDA, "Mavi şerit patchwork"),
    "FDA-650": (FDA, "Kare patchwork · gri çerçeveli"), "FDA-651": (FDA, "Çapraz patchwork · gri çerçeveli"),
    "FDA-652": (FDA, "Mavi · baklava bordürlü"), "FDA-653": (FDA, "Mavi patchwork · altın çerçeveli"),
    "FDA-654": (FDA, "Bordo patchwork · zikzak bordürlü"),
    "RNO-025": (RNO, "Krem · lazer kesim bordürlü, altın kenarlı"), "RNO-026": (RNO, "Beyaz · altın Grek bordürlü"),
    "RNO-027": (RNO, "Krem · altın lazer kesim bordürlü"), "RNO-028": (RNO, "Krem · gümüş lazer kesim bordürlü"),
    "RNO-029": (RNO, "Bej · Grek şeritli"), "RNO-030": (RNO, "Bej · Grek şeritli, yuvarlak"),
    "RNO-031": (RNO, "Bej · Grek şeritli yolluk"), "RNO-032": (RNO, "Gri · Grek şeritli, yuvarlak"),
    "RNO-033": (RNO, "Beyaz · Grek desenli yolluk"),
    "IPS-486": ("İpek Peluş", "Vizon · gümüş patchwork"),
    "ETL-001": ("Etali", "Bordo · altın lazer kesim bordürlü"),
}
TASINAN = {"SUE-001": "ETL-002", "SUE-002": "ETL-003", "SUE-003": "ETL-004"}
EN_COK = 1100


def ekran_boyu(yol):
    from PIL import Image

    resim = Image.open(yol).convert("RGB")
    resim.thumbnail((EN_COK, EN_COK), Image.LANCZOS)
    tampon = io.BytesIO()
    resim.save(tampon, "JPEG", quality=85, optimize=True, progressive=True)
    return tampon.getvalue()


def resmini_koy(kayit):
    kaynak = TOHUM / "model" / f"{kayit.kod}.jpg"
    if kaynak.exists():
        yol = f"katalog/model/y/{kayit.kod}.jpg"
        if default_storage.exists(yol):
            default_storage.delete(yol)
        kayit.resim.name = default_storage.save(yol, ContentFile(ekran_boyu(kaynak)))


def kod_yazilarini_degistir(apps, eski, yeni):
    """Modele bağlı olmayan, kodu yazı olarak tutan kayıtlar (Showroom seçimi, Odamda gör, müşteri isteği)."""
    for tablo, alan in (("ShowroomSecimi", "kod"), ("GorBaglantisi", "kod"), ("MusteriIstegi", "model_kod")):
        apps.get_model("uretim", tablo).objects.filter(**{alan: eski}).update(**{alan: yeni})


def yukle(apps, schema_editor):
    Seri = apps.get_model("uretim", "KatalogSerisi")
    Model = apps.get_model("uretim", "KatalogModeli")

    def seri_bul(ad):
        # iexact SQLite'ta Türkçe İ/ı eşlemez: önce aynen
        return Seri.objects.filter(ad=ad).first() or Seri.objects.filter(ad__iexact=ad).first() or Seri.objects.create(
            ad=ad, sira=(Seri.objects.order_by("-sira").values_list("sira", flat=True).first() or 0) + 1)

    etali = seri_bul("Etali")
    for eski, yeni in TASINAN.items():
        kayit = Model.objects.filter(kod=eski).first()
        if kayit is None or Model.objects.filter(kod=yeni).exists():
            continue
        kendi_resmi = not kayit.resim.name or Path(kayit.resim.name).name == f"{eski}.jpg"  # elle değiştirilen foto kalır
        kayit.kod, kayit.seri = yeni, etali
        if kendi_resmi:
            resmini_koy(kayit)
        kayit.save()
        kod_yazilarini_degistir(apps, eski, yeni)
    suet = Seri.objects.filter(ad="Süet").first()
    if suet and not Model.objects.filter(seri=suet).exists() \
            and not apps.get_model("uretim", "UrunFiyati").objects.filter(seri=suet).exists():
        suet.delete()
    for kod, (seri_ad, aciklama) in MODELLER.items():
        if Model.objects.filter(kod=kod).exists():
            continue
        kayit = Model(kod=kod, seri=seri_bul(seri_ad), notlar=aciklama)
        resmini_koy(kayit)
        kayit.save()


class Migration(migrations.Migration):
    dependencies = [("uretim", "0085_pelus_rotasi")]
    operations = [migrations.RunPython(yukle, migrations.RunPython.noop)]
