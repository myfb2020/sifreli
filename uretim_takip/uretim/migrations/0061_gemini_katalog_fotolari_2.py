"""Gemini ile yenilenen 37 katalog fotoğrafı daha (2026-12-10, kullanıcı onayı; `is_belgeleri/gemini_katalog_2026-12-10/toplu/`):
32 suni deri + 5 deri/kürk. Yeni fotoğraflar eskisine oturtulmuştur (bordür yerleri aynı).

Medyaya (katalog/model/g/KOD.jpg) EKRAN BOYUNDA kopya konur (uzun kenar ≤ 1100 px): liste, istasyon ve bayi
sayfaları bu dosyayı doğrudan gösterir. Çizim, 3B ve saydam resim büyük asıl dosyayı katalog_tohum'dan okur.
0060'ın 9 vitrin modeli de küçültülür (orada tam boy kopyalanmıştı). Ofisin elle değiştirdiği fotoğraflara dokunulmaz."""

import io
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import migrations

TOHUM = Path(__file__).resolve().parent.parent / "katalog_tohum"
VITRIN = ["BNA-018", "BNA-019", "IPS-442", "IPS-457", "IPS-476", "RNO-004", "RNO-010", "RNO-011", "RNO-012"]
YENI = ["BNA-001", "BNA-002", "BNA-003", "BNA-004", "BNA-005", "BNA-006", "BNA-007", "BNA-008", "BNA-009", "BNA-010",
        "BNA-011", "BNA-013", "BNA-014", "BNA-015", "BNA-016", "BNA-026", "IPS-448", "IPS-449", "IPS-455", "IPS-459",
        "IPS-463", "IPS-465", "IPS-478", "PCH-003", "PCH-006", "PCH-011", "PCH-012", "RNO-001", "RNO-003", "RNO-005",
        "RNO-007", "RNO-009", "TOS-035", "TOS-050", "DPT-539", "DPT-546", "TKA-335"]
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
    for kod in VITRIN + YENI:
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
    dependencies = [("uretim", "0060_gemini_katalog_fotolari")]
    operations = [migrations.RunPython(uygula, migrations.RunPython.noop)]
