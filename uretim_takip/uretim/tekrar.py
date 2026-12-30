"""⚠ Aynı sipariş ikinci kez mi giriliyor? (2026-12-25, kullanıcı: 'yanlışlıkla bir sipariş 3 kere girilmiş').

Aynı müşteriye son 24 saatte aynı ürün, renk, ölçü ve adetle girilmiş (iptal edilmemiş) sipariş varsa kaydetmeden uyarı
gösterilir. Yeni düğme yok: gerçekten ikinci kez girilecekse aynı düğmeye bir kez daha basılır ('tekrar_tamam').
"""
import json
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from .models import Siparis, SiparisFotografi, Tasarim, TopluSiparis
from .stok_birlestir import kucuk

SAAT = 24


class Tekrar(Exception):
    """Aynısı girilmiş; kayit: önceki Siparis / TopluSiparis, fotolar: aynı fotoğrafların kayıt numaraları."""

    def __init__(self, kayit, fotolar=()):
        super().__init__(str(kayit))
        self.kayit, self.fotolar = kayit, list(fotolar)


def _duz(yazi):
    return " ".join(kucuk(yazi).split())


def _yakin(model, musteri):
    return (model.objects.filter(musteri=musteri, olusturma__gte=timezone.now() - timedelta(hours=SAAT))
            .exclude(durum="iptal").order_by("-pk"))


def _imza(s):
    olculer = sorted((k.en_cm, k.boy_cm, k.adet) for k in s.kalemler.all()) or [(s.en_cm, s.boy_cm, s.adet)]
    return _duz(s.urun), s.katalog_modeli_id, s.renk_id, _duz(s.renk_notu), s.kalite, olculer


def _icerik(foto):
    try:
        with foto.resim.open("rb") as d:
            return d.read()
    except OSError:
        return b""


def siparis_ara(siparis, icerikler=()):
    """Bu siparişin aynısı: (önceki sipariş, aynı fotoğraflar) ya da None. İkisinde de fotoğraf varsa en az biri aynı
    olmalı (müşteri aynı ölçüde üç ayrı fotoğraf gönderebilir)."""
    imza, icerikler = _imza(siparis), set(icerikler)
    for eski in (_yakin(Siparis, siparis.musteri).filter(toplu=None, tasarim=None, bayide_gizli=False)
                 .exclude(pk=siparis.pk).prefetch_related("kalemler", "fotograflar")):
        if _imza(eski) != imza:
            continue
        fotolar = list(eski.fotograflar.all())
        ayni = [f.pk for f in fotolar if _icerik(f) in icerikler] if icerikler else []
        if icerikler and fotolar and not ayni:
            continue
        return eski, ayni
    return None


def _onayli(request, eski):
    return request.POST.get("tekrar_tamam") == str(eski.pk)


def siparis_denetle(request, siparis, icerikler=()):
    """Sipariş kaydedilirken (atomic içinde) çağrılır; aynısı varsa ve kullanıcı onaylamadıysa Tekrar → geri alınır."""
    sonuc = siparis_ara(siparis, icerikler)
    if sonuc and not _onayli(request, sonuc[0]):
        raise Tekrar(*sonuc)


def toplu_ara(musteri, satirlar, alici="", paket=""):
    """satirlar: toplu_views.satirlari_oku / paket_satirlari sözlükleri."""
    if musteri is None:
        return None
    imza = sorted(repr((v["urun"].pk, v["model"].pk if v["model"] else None, _duz(v["renk"]), _sayi(v["en"]), _sayi(v["boy"]),
                        v["adet"], v.get("kalite") or "", _duz(v.get("not")))) for v in satirlar)
    for eski in _yakin(TopluSiparis, musteri).filter(paket=paket).prefetch_related("satirlar"):
        if _duz(eski.alici) == _duz(alici) and imza == sorted(repr((
                s.urun_id, s.katalog_modeli_id, _duz(s.renk_notu), _sayi(s.en_cm), _sayi(s.boy_cm), s.adet, s.kalite,
                _duz(s.aciklama_notu))) for s in eski.satirlar.all()):
            return eski
    return None


def _sayi(d):
    return float(d) if d is not None else None


def toplu_denetle(request, musteri, satirlar, alici="", paket=""):
    """Toplu sipariş açılmadan önce: aynısı girilmişse ve onaylanmadıysa uyarı bilgisi, yoksa None."""
    eski = toplu_ara(musteri, satirlar, alici, paket)
    return uyari(Tekrar(eski), bayi=getattr(request, "bayi", None)) if eski and not _onayli(request, eski) else None


def tasarim_denetle(request, bayi, veri, adet, ek=()):
    """Tasarla'dan gönderilen aynı tasarım (aynı ölçü ve adet)."""
    veri = json.loads(json.dumps(veri))
    adet += sum(n for _, _, n in ek)
    olculer = sorted((float(e), float(b), n) for e, b, n in ek)
    for t in Tasarim.objects.filter(siparis__in=_yakin(Siparis, bayi)).select_related("siparis").order_by("-pk"):
        if t.veri != veri or t.siparis.adet != adet:
            continue
        kalemler = [(float(k.en_cm), float(k.boy_cm), k.adet) for k in t.siparis.kalemler.order_by("sira")][1:]
        if (not ek or sorted(kalemler) == olculer) and not _onayli(request, t.siparis):
            return uyari(Tekrar(t.siparis), bayi)
    return None


def uyari(tekrar, bayi=None):
    """'_tekrar.html' verisi."""
    k = tekrar.kayit
    toplu = isinstance(k, TopluSiparis)
    an = timezone.localtime(k.olusturma)
    gun = "bugün" if an.date() == timezone.localdate() else "dün"
    icerik = k.ozet_metni if toplu else " · ".join(p for p in (k.urun, k.olcu_metni) if p)
    if callable(icerik):
        icerik = icerik()
    if bayi is not None:
        adres = reverse("bayi_ana") + (f"#ts-{k.pk}" if toplu else f"#sp-{k.pk}")
    else:
        adres = reverse("toplu_detay" if toplu else "siparis_detay", args=[k.pk])
    return {"pk": k.pk, "no": k.no if toplu else k.siparis_no, "zaman": f"{gun} {an:%H:%M}",
            "icerik": " · ".join(p for p in ("" if bayi is not None else str(k.musteri), icerik) if p),
            "adres": adres, "fotolar": tekrar.fotolar}


def onceki_fotolar(request, bayi=None):
    """'Yine de kaydet'te ve hatayla geri gelen formda fotoğraflar yeniden seçilmesin: saklanan taslak ya da önceki
    siparişin aynı fotoğrafları [bayt]."""
    from .fotograf import taslak_oku

    sakli = taslak_oku(request)
    if sakli:
        return sakli
    pk, fotolar = request.POST.get("tekrar_tamam") or "", [p for p in request.POST.getlist("tekrar_foto") if p.isdigit()]
    if not pk.isdigit() or not fotolar:
        return []
    qs = SiparisFotografi.objects.filter(siparis_id=pk, pk__in=fotolar)
    if bayi is not None:
        qs = qs.filter(siparis__musteri=bayi)
    return [i for i in (_icerik(f) for f in qs) if i]
