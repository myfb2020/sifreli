"""KVKK (2026-12): saklama süreleri dolan verilerin silinmesi, Gizlilik sayfası, Hesabım, hesap silme, iletişim onayı.

Saklama süreleri (gizlilik sayfasında da yazılı; değişirse ikisi birlikte değişir):
  sipariş, iş, stok kayıtları      10 yıl (TTK m.82) — program bunları silmez
  sipariş fotoğrafları             sevkten 6 ay sonra küçültülür (fotograf.py), 2 yıl sonra silinir (TBK m.231 ayıp süresi)
  giriş / çıkış kayıtları          2 yıl (5651)
  ayrılan personel                 PIN ayrılınca silinir, ad 5 yıl sonra anonim (işçilik alacaklarında zamanaşımı)
  iletişim (kampanya) onayı        onay geri alınınca 3 yıl (ticari ileti onay kayıtları)
  kapanan hesabın bildirim adresi  hemen
Silme günde bir kez çalışır: pano açılınca ve sunucuda gece yedeğinden sonra (manage.py imha).
"""

from datetime import datetime, time, timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

FOTO_SAKLAMA_GUN = 730
OTURUM_SAKLAMA_GUN = 730
PERSONEL_ANONIM_GUN = 5 * 365 + 1
ONAY_SAKLAMA_GUN = 3 * 365 + 1


# --- periyodik silme ------------------------------------------------------------------------------------------------
ATOLYE_MESAJ_GUN = 365


def imha(bugun=None):
    """Saklama süresi dolan verileri siler / anonimleştirir. {ne: adet} döner."""
    from .models import BildirimAboneligi, IletisimOnayi, OturumKaydi, Personel, SiparisFotografi

    bugun = bugun or timezone.localdate()
    simdi = timezone.make_aware(datetime.combine(bugun, time.min))
    sonuc = {}

    fotolar = SiparisFotografi.objects.filter(siparis__durum="sevk",
                                              siparis__sevk_tarihi__lte=bugun - timedelta(days=FOTO_SAKLAMA_GUN))
    adet = 0
    for foto in fotolar:
        try:
            foto.resim.delete(save=False)
        except OSError:
            pass
        foto.delete()
        adet += 1
    sonuc["sipariş fotoğrafı"] = adet

    from .models import TopluFisi  # 📷 kâğıt sipariş fişi: toplu sipariş sevkinden aynı süre sonra
    adet = 0
    for fis in TopluFisi.objects.filter(toplu__durum="sevk",
                                        toplu__sevk_tarihi__lte=bugun - timedelta(days=FOTO_SAKLAMA_GUN)):
        try:
            fis.resim.delete(save=False)
        except OSError:
            pass
        fis.delete()
        adet += 1
    sonuc["sipariş fişi"] = adet

    sonuc["giriş kaydı"] = OturumKaydi.objects.filter(zaman__lt=simdi - timedelta(days=OTURUM_SAKLAMA_GUN)).delete()[0]

    adet = 0
    for p in Personel.objects.filter(aktif=False, ayrilis__lte=bugun - timedelta(days=PERSONEL_ANONIM_GUN)) \
            .exclude(ad_soyad__startswith="Ayrılan personel"):
        Personel.objects.filter(pk=p.pk).update(ad_soyad=f"Ayrılan personel #{p.pk}", gorev="")
        adet += 1
    sonuc["personel anonim"] = adet
    for p in Personel.objects.filter(aktif=False).exclude(pin__startswith="!"):
        p.save()  # eski kayıtlar: PIN silinir, ayrılış günü yazılır

    sonuc["bildirim adresi"] = BildirimAboneligi.objects.filter(kullanici__is_active=False).delete()[0]

    sinir = simdi - timedelta(days=ONAY_SAKLAMA_GUN)
    sil = []
    for kayit in IletisimOnayi.objects.filter(zaman__lt=sinir).select_related("kullanici"):
        son = IletisimOnayi.objects.filter(kullanici=kayit.kullanici).first()
        if son.pk != kayit.pk or not son.onay:
            sil.append(kayit.pk)
    sonuc["iletişim onayı"] = IletisimOnayi.objects.filter(pk__in=sil).delete()[0]

    from .models import ShowroomSecimi  # Showroom Seçimim (+ kısa not): son değişiklikten 30 gün sonra
    sonuc["showroom seçimi"] = ShowroomSecimi.objects.filter(
        guncelleme__lt=simdi - timedelta(days=ShowroomSecimi.SAKLAMA_GUN)).delete()[0]
    from .models import AtolyeMesaji, MusteriIstegi  # müşteri isteği 30 gün, atölye mesajı 1 yıl (dosyalarıyla)
    eski_istek = MusteriIstegi.objects.filter(zaman__lt=simdi - timedelta(days=MusteriIstegi.SAKLAMA_GUN))
    for istek in eski_istek.prefetch_related("fotograflar"):
        for f in istek.fotograflar.all():
            f.resim.delete(save=False)
    sonuc["müşteri isteği"] = eski_istek.delete()[0]
    eski_mesaj = AtolyeMesaji.objects.filter(zaman__lt=simdi - timedelta(days=ATOLYE_MESAJ_GUN))
    for m in eski_mesaj.exclude(foto=""):
        m.foto.delete(save=False)
    sonuc["atölye mesajı"] = eski_mesaj.delete()[0]
    return sonuc


def gunluk_imha():
    """Günde en çok bir kez (pano açılınca). Bugün çalıştıysa None."""
    from .models import SistemAyari

    bugun = timezone.localdate()
    ayar = SistemAyari.yukle()
    if ayar.son_imha == bugun:
        return None
    SistemAyari.objects.filter(pk=ayar.pk).update(son_imha=bugun)
    return imha(bugun)


# --- hesap silme ----------------------------------------------------------------------------------------------------
@transaction.atomic
def hesap_sil(kullanici):
    """Bayi hesabını kapatır: giriş, ad, e-posta, bildirim adresi silinir; firmanın siparişleri yasal süre kalır."""
    from .models import BildirimAboneligi, HesapAyari, IletisimOnayi

    ayar = HesapAyari.objects.filter(kullanici=kullanici).select_related("musteri").first()
    musteri = ayar.musteri if ayar else None
    BildirimAboneligi.objects.filter(kullanici=kullanici).delete()
    if IletisimOnayi.son(kullanici):
        IletisimOnayi.objects.create(kullanici=kullanici, onay=False)
    eski_ad = kullanici.username
    kullanici.username = f"silinen-{kullanici.pk}"
    kullanici.first_name = kullanici.last_name = kullanici.email = ""
    kullanici.is_active = False
    kullanici.set_unusable_password()
    kullanici.save()
    if musteri is not None:
        baska = HesapAyari.objects.filter(musteri=musteri, kullanici__is_active=True).exists()
        if not baska:
            musteri.telefon = ""
            musteri.vitrin_anahtari = ""  # girişsiz vitrin / QR kapanır: isteği okuyacak kimse yok
        musteri.notlar = (musteri.notlar + "\n" if musteri.notlar else "") + \
            f"{timezone.localdate():%d.%m.%Y}: bayi hesabı ({eski_ad}) kendi isteğiyle silindi."
        musteri.save(update_fields=["telefon", "notlar", "vitrin_anahtari"])
    return musteri


# --- sayfalar -------------------------------------------------------------------------------------------------------
def gizlilik(request):
    from django.conf import settings

    return render(request, "uretim/gizlilik.html", {
        "turkiye": getattr(settings, "BARINDIRMA_TURKIYE", False),
        "foto_yil": FOTO_SAKLAMA_GUN // 365, "oturum_yil": OTURUM_SAKLAMA_GUN // 365})


def hesap_silme_bilgi(request):
    return render(request, "uretim/hesap_silme.html")


class OnayFormu(forms.Form):
    onay = forms.BooleanField(required=False, label="Kampanya ve duyurular için ileti almak istiyorum")


class SilmeFormu(forms.Form):
    sifre = forms.CharField(label="Şifreniz", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    eminim = forms.BooleanField(label="Hesabımın silineceğini ve geri alınamayacağını biliyorum")


@login_required
def hesabim(request):
    from .models import IletisimOnayi, hesap_bayisi

    bayi = hesap_bayisi(request.user)
    simdiki = IletisimOnayi.son(request.user)
    if request.method == "POST" and bayi is not None:
        form = OnayFormu(request.POST)
        if form.is_valid():
            yeni = form.cleaned_data["onay"]
            if yeni != simdiki:
                IletisimOnayi.objects.create(kullanici=request.user, onay=yeni)
            messages.success(request, "Tercihiniz kaydedildi.")
            return redirect("hesabim")
    vitrin = None
    if bayi is not None and bayi.vitrin_anahtari:  # mağazadaki QR: girişsiz vitrin sayfası
        from django.conf import settings
        from django.urls import reverse

        from urllib.parse import quote

        from .qr import qr_svg
        yol = reverse("acik_vitrin", args=[bayi.vitrin_anahtari])
        adres = (settings.SITE_ADRESI.rstrip("/") + yol) if settings.SITE_ADRESI else request.build_absolute_uri(yol)
        vitrin = {"adres": adres, "qr": qr_svg(adres, 6),
                  "whatsapp": "https://wa.me/?text=" + quote(f"Bienna Fur halı vitrinimiz: {adres}")}
    return render(request, "uretim/hesabim.html", {
        "bayi_hesabi": bayi, "onay_formu": OnayFormu(initial={"onay": simdiki}), "onay": simdiki,
        "silme_formu": SilmeFormu(), "vitrin": vitrin})


@login_required
@require_POST
def sifre_degistir(request):
    """Bayi kendi şifresini değiştirir (2026-12-11; davet koduyla koyduğu şifreyi sonra değiştirebilsin)."""
    from django.contrib.auth import update_session_auth_hash
    from django.contrib.auth.forms import PasswordChangeForm

    from .models import hesap_bayisi
    if hesap_bayisi(request.user) is None:
        messages.error(request, "Çalışan şifreleri yönetici tarafından değiştirilir.")
        return redirect("hesabim")
    form = PasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        update_session_auth_hash(request, form.save())  # bu telefon girişte kalır, öteki cihazlar çıkar
        messages.success(request, "Şifreniz değiştirildi.")
    else:
        hatalar = " ".join(e for liste in form.errors.values() for e in liste)
        messages.error(request, f"Şifre değiştirilmedi: {hatalar}")
    return redirect("hesabim")


@login_required
@require_POST
def hesabimi_sil(request):
    from . import bildirim
    from .models import hesap_bayisi

    if hesap_bayisi(request.user) is None:
        messages.error(request, "Çalışan hesapları yönetici tarafından kapatılır.")
        return redirect("hesabim")
    form = SilmeFormu(request.POST)
    if not form.is_valid() or not request.user.check_password(form.cleaned_data["sifre"]):
        messages.error(request, "Şifre yanlış ya da onay kutusu işaretlenmedi. Hesap silinmedi.")
        return redirect("hesabim")
    musteri = hesap_sil(request.user)
    logout(request)
    try:
        bildirim.ofise_bildir("👋 Bayi hesabını sildi", str(musteri or ""), "/bayiler/")
    except Exception:  # noqa: BLE001 — bildirim gitmese de hesap silindi
        pass
    return render(request, "uretim/hesap_silindi.html")
