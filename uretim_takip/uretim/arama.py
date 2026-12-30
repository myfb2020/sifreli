"""Türkçe arama ve ad eşleştirme (2026-12-30): SQLite Ç/ç, Ş/ş, İ/i farkını bilmez; "çınar" yazınca "Çınar Mobilya"
bulunmuyor, "DENİZ HALI" yazınca aynı müşteri ikinci kez açılıyordu.

- `icerir("çınar", "musteri__ad", "urun")` → süzgeç (Q); büyük/küçük harf ve ı/i, ş/s, ğ/g… farkı aranmaz.
- `ayni_ad(Musteri.objects.all(), "DENİZ  Halı")` → kayıtlı olan ya da None (harf büyüklüğü ve fazla boşluk aranmaz)."""

from django.db.backends.signals import connection_created
from django.db.models import CharField, Lookup, Q, TextField

_HARF = str.maketrans({"ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "I": "i", "İ": "i", "ö": "o", "Ö": "o",
                       "ş": "s", "Ş": "s", "ü": "u", "Ü": "u", "â": "a", "Â": "a", "î": "i", "û": "u"})
_AD_HARF = str.maketrans({"ı": "i", "I": "i", "İ": "i"})


def sade(metin):
    """'Yıldız HALI' → 'yildiz hali' (aramada iki taraf da böyle karşılaştırılır)."""
    return "" if metin is None else str(metin).translate(_HARF).lower()


def ad_anahtari(ad):
    """Aynı firma sayılanlar: büyük/küçük harf ve boşluk farkı yok ('ş' ile 's' ayrı kalır)."""
    return " ".join((ad or "").translate(_AD_HARF).lower().split())


def ayni_ad(sorgu, ad, alan="ad"):
    hedef = ad_anahtari(ad)
    if not hedef:
        return None
    return next((k for k in sorgu.order_by("pk") if ad_anahtari(getattr(k, alan)) == hedef), None)


@CharField.register_lookup
@TextField.register_lookup
class TrIcerir(Lookup):
    lookup_name = "tr_icerir"
    prepare_rhs = False

    def as_sql(self, compiler, connection):
        sol, p1 = self.process_lhs(compiler, connection)
        return f"INSTR(tr_sade({sol}), %s) > 0", [*p1, sade(self.rhs)]


def icerir(aranan, *alanlar):
    q = Q()
    for alan in alanlar:
        q |= Q(**{f"{alan}__tr_icerir": aranan})
    return q


def _islev_ekle(connection, **kwargs):
    if connection.vendor == "sqlite":
        connection.connection.create_function("tr_sade", 1, sade, deterministic=True)


def bagla():
    connection_created.connect(_islev_ekle, dispatch_uid="tr_sade")
