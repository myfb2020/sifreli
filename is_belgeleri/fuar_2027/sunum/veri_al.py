"""Sunum verisi programdan: paketler, kalemler, fiyat listesi → sunum/veri.json (manage.py shell < …)."""
import json
from decimal import Decimal
from uretim.models import Paket, UrunFiyati
cik = {"paketler": [], "fiyatlar": []}
for p in Paket.objects.filter(aktif=True).order_by("sira").prefetch_related("kalemler__urun"):
    kal = []
    for k in p.kalemler.all():
        kal.append({"urun": k.urun.ad, "adet": k.adet, "olcu": k.olcu_metni or "", "adetle": k.adetle,
                    "renkler": k.renk_listesi, "tutar": float(k.tutar), "birim": float(k.urun.fiyat)})
    cik["paketler"].append({"ad": p.ad, "hali": p.hali_sayisi, "liste": float(p.liste_tutari if hasattr(p, "liste_tutari") else sum(x["tutar"] for x in kal)),
                            "indirim": float(p.indirim), "aciklama": p.aciklama, "kalemler": kal})
for u in UrunFiyati.objects.filter(aktif=True).order_by("pk"):
    cik["fiyatlar"].append({"ad": u.ad, "birim": u.birim, "fiyat": float(u.fiyat)})
open("/home/user/sifreli/is_belgeleri/fuar_2027/sunum/veri.json", "w").write(json.dumps(cik, ensure_ascii=False, indent=1))
print("ok")
