"""Tasarlanabilir 9 vitrin modelinin katalog fotoğrafı Gemini ile yenilendi (2026-12-10, kullanıcı onayı;
`is_belgeleri/gemini_katalog_2026-12-10/`). Yeni fotoğraflar eskisine oturtulmuştur (bordür yerleri aynı).
Medyaya yeni adla (katalog/model/g/KOD.jpg) kopyalanır; ofisin elle değiştirdiği fotoğraflara dokunulmaz."""

from pathlib import Path

from django.core.files import File
from django.core.files.storage import default_storage
from django.db import migrations

TOHUM = Path(__file__).resolve().parent.parent / "katalog_tohum"
MODELLER = ["BNA-018", "BNA-019", "IPS-442", "IPS-457", "IPS-476", "RNO-004", "RNO-010", "RNO-011", "RNO-012"]


def uygula(apps, schema_editor):
    Model = apps.get_model("uretim", "KatalogModeli")
    for kod in MODELLER:
        kaynak = TOHUM / "gemini" / f"{kod}.jpg"
        if not kaynak.exists():
            kaynak = TOHUM / "model" / f"{kod}.jpg"
        m = Model.objects.filter(kod=kod).first()
        if m is None or not kaynak.exists() or m.resim.name not in (
                "", f"katalog/model/{kod}.jpg", f"katalog/model/b/{kod}.jpg"):
            continue
        yeni = f"katalog/model/g/{kod}.jpg"
        if default_storage.exists(yeni):
            default_storage.delete(yeni)
        with open(kaynak, "rb") as f:
            default_storage.save(yeni, File(f))
        eski = m.resim.name
        m.resim.name = yeni
        m.save(update_fields=["resim"])
        if eski:
            try:
                default_storage.delete(eski)
            except OSError:
                pass


class Migration(migrations.Migration):
    dependencies = [("uretim", "0059_mesaj_kaldirma")]
    operations = [migrations.RunPython(uygula, migrations.RunPython.noop)]
