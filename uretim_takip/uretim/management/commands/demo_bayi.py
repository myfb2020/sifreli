"""Apple / Google incelemesi için demo bayi hesabı (2026-12-01).

    python manage.py demo_bayi --sifre 'Gizli.Sifre1'     # hesabı açar / şifreyi yeniler
    python manage.py demo_bayi --kapat                    # inceleme bitince hesabı kapatır

Hesap gerçek siparişlere dokunmaz: yalnız kendi 'Demo bayi (mağaza incelemesi)' müşterisini görür. İçinde sevk edilmiş
iki örnek sipariş ve bir Seçimim kaydı olur (inceleyen Siparişlerim / Showroom ekranlarını boş görmesin). İncelemecinin
göndereceği siparişler ofiste 'Onay bekliyor' olarak görünür; adı 'Demo bayi' olduğu için reddedilebilir.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

KULLANICI = "demo"
BAYI_ADI = "Demo bayi (mağaza incelemesi)"
ORNEKLER = [("IPS-442", 160, 230), ("BNA-018", 200, 290)]


class Command(BaseCommand):
    help = "Mağaza incelemesi için demo bayi hesabı açar (ya da --kapat ile kapatır)."

    def add_arguments(self, parser):
        parser.add_argument("--sifre", help="Demo hesabın şifresi (en az 10 karakter)")
        parser.add_argument("--kapat", action="store_true", help="Demo hesabı kapatır")

    @transaction.atomic
    def handle(self, *args, **o):
        from uretim.models import HesapAyari, KatalogModeli, Musteri, ShowroomSecimi, Siparis, SiparisKalemi

        User = get_user_model()
        if o["kapat"]:
            n = User.objects.filter(username=KULLANICI).update(is_active=False)
            self.stdout.write(f"Demo hesap kapatıldı ({n}).")
            return
        sifre = o.get("sifre") or ""
        if len(sifre) < 10:
            raise CommandError("--sifre en az 10 karakter olmalı.")
        musteri, _ = Musteri.objects.get_or_create(ad=BAYI_ADI, defaults={"notlar": "Apple / Google inceleme hesabı."})
        kullanici, yeni = User.objects.get_or_create(username=KULLANICI)
        kullanici.is_active, kullanici.is_staff, kullanici.is_superuser = True, False, False
        kullanici.set_password(sifre)
        kullanici.save()
        HesapAyari.objects.update_or_create(kullanici=kullanici, defaults={"musteri": musteri})
        if not Siparis.objects.filter(musteri=musteri).exists():
            bugun = timezone.localdate()
            for i, (kod, en, boy) in enumerate(ORNEKLER):
                model = KatalogModeli.objects.filter(kod=kod).select_related("seri").first()
                s = Siparis.objects.create(
                    musteri=musteri, durum="sevk", katalog_modeli=model, hali_turu=model.seri.hali_turu if model else None,
                    urun=f"{kod} · Fotoğraftaki renklerle", renk_notu="Fotoğraftaki renklerle",
                    tarih=bugun - timedelta(days=30 + i * 10), teslim_tarihi=bugun - timedelta(days=10 + i * 10),
                    sevk_tarihi=bugun - timedelta(days=10 + i * 10), notlar="Mağaza incelemesi için örnek sipariş.")
                # üretim işi açılmaz (sevk edilmiş örnek): yalnız ölçü satırı
                SiparisKalemi.objects.create(siparis=s, sira=1, en_cm=Decimal(en), boy_cm=Decimal(boy), adet=1)
                s.kalemleri_yansit()
        if not ShowroomSecimi.objects.filter(musteri=musteri).exists():
            ShowroomSecimi.objects.create(musteri=musteri, kullanici=kullanici, tur="model", kod="IPS-476",
                                          veri={"en": 160, "boy": 230, "foto_renk": 1, "renk_ad": "Fotoğraftaki renklerle"},
                                          kisa_not="Örnek: salon")
        self.stdout.write(self.style.SUCCESS(
            f"Demo hesap {'açıldı' if yeni else 'güncellendi'}: kullanıcı adı '{KULLANICI}'. Şifreyi mağaza inceleme notuna yazın."))
