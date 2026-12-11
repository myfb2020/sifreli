"""Gemini ile yenilenen 69 deri/kürk katalog fotoğrafı (2026-12-11, kullanıcı onayı; `is_belgeleri/gemini_katalog_2026-12-10/toplu/`
5_dana … 11_tilki). SPC-736 eski kalır. Medyaya ekran boyunda kopya (≤1100 px) — 0061 ile aynı yol."""

import io
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import migrations

TOHUM = Path(__file__).resolve().parent.parent / "katalog_tohum"
YENI = ["DPT-534", "DPT-535", "DPT-536", "DPT-537", "DPT-538", "DPT-540", "DPT-541", "DPT-542", "DPT-543", "DPT-544", "DPT-545", "DPT-547", "DPT-548", "DPT-549", "DPT-550", "DPT-551", "DPT-552", "DPT-553", "FDA-635", "HMK-162", "HMK-163", "HMK-164", "HMK-165", "HMK-166", "HMK-167", "HMK-168", "HMK-169", "HMK-170", "HMK-171", "HMK-172", "HMK-173", "LTS-003", "LTS-004", "LTS-005", "LTS-006", "RXT-834", "RXT-835", "SPC-734", "SPC-735", "SPC-737", "TKA-336", "TKA-337", "TKA-340", "TKA-341", "TKK-234", "TKK-235", "TKK-236", "TKK-237", "TOS-036", "TOS-037", "TOS-038", "TOS-039", "TOS-041", "TOS-042", "TOS-043", "TOS-045", "TOS-046", "TOS-047", "TOS-049", "TOS-051", "TOS-053", "TOS-055", "TOS-056", "TOS-057", "TOS-058", "TOS-059", "TOS-062", "TOS-064", "TOS-069"]
EN_COK = 1100


def ekran_boyu(yol):
    from PIL import Image

    resim = Image.open(yol).convert("RGB")
    resim.thumbnail((EN_COK, EN_COK), Image.LANCZOS)
    tampon = io.BytesIO()
    resim.save(tampon, "JPEG", quality=85, optimize=True, progressive=True)
    return tampon.getvalue()


def uygula(apps, schema_editor):
    Model = apps.get_model("uretim", "KatalogModeli")
    for kod in YENI:
        kaynak = TOHUM / "gemini" / f"{kod}.jpg"
        if not kaynak.exists():
            kaynak = TOHUM / "model" / f"{kod}.jpg"
        m = Model.objects.filter(kod=kod).first()
        if m is None or not kaynak.exists() or m.resim.name not in (
                "", f"katalog/model/{kod}.jpg", f"katalog/model/b/{kod}.jpg", f"katalog/model/g/{kod}.jpg"):
            continue
        yeni = f"katalog/model/g/{kod}.jpg"
        if default_storage.exists(yeni):
            default_storage.delete(yeni)
        default_storage.save(yeni, ContentFile(ekran_boyu(kaynak)))
        eski = m.resim.name
        m.resim.name = yeni
        m.save(update_fields=["resim"])
        if eski and eski != yeni:
            try:
                default_storage.delete(eski)
            except OSError:
                pass


class Migration(migrations.Migration):
    dependencies = [("uretim", "0061_gemini_katalog_fotolari_2")]
    operations = [migrations.RunPython(uygula, migrations.RunPython.noop)]
