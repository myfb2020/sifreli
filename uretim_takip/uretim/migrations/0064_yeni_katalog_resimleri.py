"""Drive 'Yeni Katalog Resimleri' (kullanıcının Gemini ile düzelttiği resimler, 2026-12-15 kullanıcı kararı):
158 model; resimler programdaki ölçüye oturtuldu (`katalog_tohum/model` + `foto_kutu.json`), BNA-001…010 ahşap zeminli
'gerçek görünüm' yerine beyaz zemin (katalog bütünlüğü). Medyaya ekran boyunda kopya (≤1100 px) `katalog/model/y/`.
Ayrıca yeni kartela adları: Rono RN01–07 simli, Bienca BN01–04 varak (BN05 aynı)."""

import io
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import migrations

TOHUM = Path(__file__).resolve().parent.parent / "katalog_tohum"
YENI = ["BNA-001", "BNA-002", "BNA-003", "BNA-004", "BNA-005", "BNA-006", "BNA-007", "BNA-008", "BNA-009", "BNA-010",
       "BNA-011", "BNA-013", "BNA-014", "BNA-015", "BNA-016", "BNA-017", "BNA-018", "BNA-019", "BNA-020", "BNA-022",
       "BNA-023", "BNA-024", "BNA-026", "DPT-536", "DPT-537", "DPT-538", "DPT-539", "DPT-540", "DPT-541", "DPT-542",
       "DPT-543", "DPT-544", "DPT-546", "DPT-547", "DPT-548", "DPT-551", "DPT-552", "DPT-553", "FDA-634", "FDA-635",
       "HMK-162", "HMK-163", "HMK-164", "HMK-165", "HMK-166", "HMK-167", "HMK-168", "HMK-169", "HMK-170", "HMK-171",
       "HMK-172", "HMK-173", "IPS-434", "IPS-435", "IPS-436", "IPS-437", "IPS-439", "IPS-441", "IPS-442", "IPS-443",
       "IPS-444", "IPS-445", "IPS-446", "IPS-447", "IPS-448", "IPS-449", "IPS-450", "IPS-452", "IPS-453", "IPS-454",
       "IPS-455", "IPS-456", "IPS-459", "IPS-460", "IPS-461", "IPS-462", "IPS-464", "IPS-465", "IPS-466", "IPS-467",
       "IPS-468", "IPS-469", "IPS-471", "IPS-472", "IPS-473", "IPS-474", "IPS-475", "IPS-476", "IPS-477", "IPS-480",
       "IPS-482", "IPS-483", "LTS-003", "LTS-004", "LTS-005", "LTS-006", "PCH-001", "PCH-002", "PCH-003", "PCH-004",
       "PCH-005", "PCH-006", "PCH-007", "PCH-008", "PCH-009", "PCH-010", "PCH-011", "PCH-012", "PCH-013", "PCH-014",
       "PCH-016", "RNO-001", "RNO-002", "RNO-003", "RNO-004", "RNO-005", "RXT-834", "SPC-734", "SPC-736", "SPC-737",
       "TKA-334", "TKA-335", "TKA-336", "TKA-337", "TKA-339", "TKA-340", "TKA-341", "TKK-234", "TKK-235", "TKK-237",
       "TKK-238", "TOS-034", "TOS-035", "TOS-036", "TOS-037", "TOS-038", "TOS-039", "TOS-040", "TOS-041", "TOS-042",
       "TOS-043", "TOS-045", "TOS-046", "TOS-047", "TOS-049", "TOS-050", "TOS-051", "TOS-052", "TOS-053", "TOS-055",
       "TOS-056", "TOS-058", "TOS-059", "TOS-062", "TOS-066", "TOS-067", "TOS-068", "TOS-069"]
EN_COK = 1100
ADLAR = {"RN01": "Taş grisi simli", "RN02": "Antrasit simli", "RN03": "Açık bej simli", "RN04": "Siyah simli",
         "RN05": "Bronz simli", "RN06": "Koyu kahve simli", "RN07": "Ekru simli",
         "BN01": "Krem & altın varak", "BN02": "Füme & gümüş varak", "BN03": "Açık gri & altın varak",
         "BN04": "Koyu kahve & krem varak"}


def ekran_boyu(yol):
    from PIL import Image

    resim = Image.open(yol).convert("RGB")
    resim.thumbnail((EN_COK, EN_COK), Image.LANCZOS)
    tampon = io.BytesIO()
    resim.save(tampon, "JPEG", quality=85, optimize=True, progressive=True)
    return tampon.getvalue()


def uygula(apps, schema_editor):
    Renk = apps.get_model("uretim", "Renk")
    for kod, ad in ADLAR.items():
        Renk.objects.filter(kod=kod).update(ad=ad)
    Model = apps.get_model("uretim", "KatalogModeli")
    for kod in YENI:
        kaynak = TOHUM / "model" / f"{kod}.jpg"
        m = Model.objects.filter(kod=kod).first()
        if m is None or not kaynak.exists() or m.resim.name not in (
                "", f"katalog/model/{kod}.jpg", f"katalog/model/b/{kod}.jpg", f"katalog/model/g/{kod}.jpg",
                f"katalog/model/y/{kod}.jpg"):
            continue  # elle değiştirilmiş fotoğrafa dokunulmaz
        yeni = f"katalog/model/y/{kod}.jpg"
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
    dependencies = [("uretim", "0063_bayi_davet_kodu")]
    operations = [migrations.RunPython(uygula, migrations.RunPython.noop)]
