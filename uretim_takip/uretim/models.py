import math
import re
from decimal import Decimal

from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.functional import cached_property

SIFIR = Decimal("0")
pozitif = [MinValueValidator(SIFIR)]


STOK_ONEK = "BNN"  # stok lot numarası: BNN-2026-0001 (2026-11-17'ye kadar HD-…; eskiler BNN'ye çevrildi)


def stok_no(no):
    """Okutulan / yazılan stok numarası: büyük harf; eski HD-… etiketleri aynı numaralı BNN-…'ye gider."""
    no = (no or "").strip().upper()
    return f"{STOK_ONEK}-{no[3:]}" if no.startswith("HD-") else no


def sonraki_numara(model, alan, onek):
    """ONEK-YIL-0001 biçiminde sıradaki numarayı üretir."""
    yil = timezone.localdate().year
    bas = f"{onek}-{yil}-"
    son = (
        model.objects.filter(**{f"{alan}__startswith": bas})
        .order_by(f"-{alan}")
        .values_list(alan, flat=True)
        .first()
    )
    sira = int(son.rsplit("-", 1)[1].split("/")[0]) + 1 if son else 1  # bölünmüş iş IS-…-0001/2
    return f"{bas}{sira:04d}"


# --- Tanımlar -----------------------------------------------------------------


class Asama(models.Model):
    """Üretim aşaması; her aşama bir istasyondur."""

    HATLAR = [("suni", "Suni deri hattı"), ("deri", "Deri hattı")]

    ad = models.CharField("aşama adı", max_length=60, unique=True)
    hat = models.CharField("üretim hattı", max_length=5, choices=HATLAR, default="suni",
                           help_text="Panoda ve listelerde istasyon bu hattın altında görünür.")
    sira = models.PositiveSmallIntegerField(
        "liste sırası", unique=True, help_text="İstasyonların listelerde hangi sırayla görüneceği (küçük olan önce).",
    )
    aktif = models.BooleanField(default=True)
    azami_sure_saat = models.DecimalField(
        "en fazla çalışma süresi (saat)", max_digits=6, decimal_places=1, null=True, blank=True,
        help_text="İş bu istasyonda bu süreden uzun kalırsa uyarı verilir. Boş: sınır yok.",
    )
    azami_bekleme_saat = models.DecimalField(
        "en fazla bekleme süresi (saat)", max_digits=6, decimal_places=1, null=True, blank=True,
        help_text="İş bu istasyona geldikten sonra bu süre içinde başlanmazsa uyarı verilir. Boş: sınır yok.",
    )

    class Meta:
        ordering = ["sira"]
        verbose_name = "aşama"
        verbose_name_plural = "aşamalar"

    def __str__(self):
        return self.ad

    @property
    def lazer_mi(self):
        """Lazer kesim istasyonu mu? (fire ve giren/çıkan ölçü yalnız lazerde sorulur)"""
        return "lazer" in self.ad.lower()

    def sonraki(self):
        return Asama.objects.filter(aktif=True, sira__gt=self.sira).first()

    @property
    def son_asama_mi(self):
        return self.sonraki() is None


class Makine(models.Model):
    """İstasyondaki bir makine (ör. Zig-zag 1). Çalışan işe başlarken hangi makinede çalıştığını seçer."""

    ad = models.CharField("makine adı", max_length=60, unique=True)
    asama = models.ForeignKey(Asama, on_delete=models.PROTECT, related_name="makineler", verbose_name="istasyon")
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["asama__sira", "ad"]
        verbose_name = "makine"
        verbose_name_plural = "makineler"

    def __str__(self):
        return self.ad


class HaliTuru(models.Model):
    """Halı türü (ör. Lazerli, Nakışlı, Peluş). Her türün istasyon sırası (rotası) vardır."""

    ad = models.CharField("halı türü", max_length=60, unique=True)
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["ad"]
        verbose_name = "halı türü"
        verbose_name_plural = "halı türleri"

    def __str__(self):
        return self.ad

    @property
    def hat(self):
        """Rotanın ilk istasyonunun hattı ('suni' / 'deri'); rotasız tür suni deri hattında sayılır."""
        if not hasattr(self, "_hat"):
            ilk = self.adimlar.select_related("asama").order_by("sira", "asama__sira").first()
            self._hat = ilk.asama.hat if ilk else "suni"
        return self._hat

    def rota_metni(self):
        """Ör. 'Lazer kesim → Zig-zag → Biye / Lanfel'."""
        gruplar = {}
        for adim in self.adimlar.select_related("asama"):
            gruplar.setdefault(adim.sira, []).append(adim.asama.ad)
        return " → ".join(" / ".join(adlar) for _, adlar in sorted(gruplar.items()))


class RotaAdimi(models.Model):
    """Halı türünün geçtiği istasyonlardan biri. Aynı sıra numaralı adımlar alternatiftir (ya biri ya diğeri)."""

    hali_turu = models.ForeignKey(HaliTuru, on_delete=models.CASCADE, related_name="adimlar", verbose_name="halı türü")
    sira = models.PositiveSmallIntegerField("sıra", help_text="Aynı sıra numarası verilen istasyonlardan biri yapılır.")
    asama = models.ForeignKey(Asama, on_delete=models.PROTECT, verbose_name="istasyon")

    class Meta:
        ordering = ["sira", "asama__sira"]
        verbose_name = "rota adımı"
        verbose_name_plural = "rota adımları"
        constraints = [models.UniqueConstraint(fields=["hali_turu", "asama"], name="rotada_istasyon_tek")]

    def __str__(self):
        return f"{self.hali_turu}: {self.sira}. {self.asama.ad}"


def hat_turleri(hat):
    """Bu hattaki halı türlerinin pk'leri (rotasının ilk istasyonu bu hatta olanlar)."""
    return [t.pk for t in HaliTuru.objects.prefetch_related("adimlar__asama") if t.hat == hat]


def hat_istasyonlari(hat):
    """Bu hattın istasyonları: kendi istasyonları + rotalarında geçen ortak istasyonlar (Kenar dikişi iki hatta da)."""
    return set(Asama.objects.filter(hat=hat).values_list("pk", flat=True)) | set(
        RotaAdimi.objects.filter(hali_turu_id__in=hat_turleri(hat)).values_list("asama_id", flat=True))


def hat_siparis_q(hat, onek=""):
    """Siparişleri hatta süzen Q: deri → türü deri hattında; suni → öteki (türü boş olanlar da)."""
    from django.db.models import Q

    deri = hat_turleri("deri")
    q = Q(**{f"{onek}hali_turu_id__in": deri})
    return q if hat == "deri" else ~q


def sonraki_asamalar(adimlar, son_asama):
    """Rotaya göre sıradaki istasyon(lar). adimlar: [(sira, asama), ...]; boşsa genel aşama sırası kullanılır.

    son_asama None ise ilk adım(lar) döner. Birden fazla dönerse alternatiftir. Boş liste: iş bitti.
    """
    if not adimlar:
        if son_asama is None:
            ilk = Asama.objects.filter(aktif=True).first()
            return [ilk] if ilk else []
        sonraki = son_asama.sonraki()
        return [sonraki] if sonraki else []
    if son_asama is None:
        esik = -1
    else:
        siralar = [s for s, a in adimlar if a.pk == son_asama.pk]
        if not siralar:  # rotada olmayan bir istasyonda çalışıldı
            return _rota_disi(adimlar, son_asama)
        esik = siralar[0]
    sonrakiler = [(s, a) for s, a in adimlar if s > esik]
    if not sonrakiler:
        return []
    ilk_sira = min(s for s, _ in sonrakiler)
    return [a for s, a in sonrakiler if s == ilk_sira]


def _rota_disi(adimlar, son_asama):
    """Rotada olmayan istasyondan sonra: genel sırada bu istasyondan sonra gelen ilk rota adımı."""
    sonrakiler = [(s, a) for s, a in adimlar if a.sira > son_asama.sira]
    if not sonrakiler:
        return []
    ilk_sira = min(s for s, _ in sonrakiler)
    return [a for s, a in sonrakiler if s == ilk_sira]


def rota_adimlari(hali_turu_id):
    if not hali_turu_id:
        return []
    return [(r.sira, r.asama) for r in RotaAdimi.objects.filter(hali_turu_id=hali_turu_id, asama__aktif=True)
            .select_related("asama")]


class Personel(models.Model):
    ad_soyad = models.CharField("ad soyad", max_length=100)
    pin = models.CharField(
        "PIN",
        max_length=128,
        help_text="4-6 haneli rakam. Kaydedilirken şifrelenir.",
    )
    gorev = models.CharField("görev", max_length=60, blank=True)
    aktif = models.BooleanField(default=True, help_text="İşten ayrılınca kapatın: PIN silinir; 5 yıl sonra adı anonim olur (KVKK).")
    ayrilis = models.DateField("ayrılış", null=True, blank=True, editable=False)

    class Meta:
        ordering = ["ad_soyad"]
        verbose_name = "personel"
        verbose_name_plural = "personel"

    def __str__(self):
        return self.ad_soyad

    def pin_ayarla(self, ham_pin):
        self.pin = make_password(ham_pin)

    def pin_dogru_mu(self, ham_pin):
        return check_password(ham_pin, self.pin)

    def save(self, *args, **kwargs):
        # İşten ayrılan personelin PIN'i hemen silinir (KVKK: saklama sebebi kalmadı), ayrılış günü yazılır.
        if not self.aktif:
            self.ayrilis = self.ayrilis or timezone.localdate()
            if not self.pin.startswith("!"):
                self.pin = make_password(None)
        else:
            self.ayrilis = None
        # Admin'den düz PIN girildiyse şifrele ("!" = kullanılamaz PIN, dokunulmaz).
        if self.pin and not self.pin.startswith(("pbkdf2_", "argon2", "bcrypt", "!")):
            self.pin_ayarla(self.pin)
        super().save(*args, **kwargs)


pin_dogrulayici = RegexValidator(r"^\d{4,6}$", "PIN 4-6 haneli rakam olmalı.")


class Tedarikci(models.Model):
    ad = models.CharField(max_length=120, unique=True)
    telefon = models.CharField(max_length=30, blank=True)
    notlar = models.TextField(blank=True)

    class Meta:
        ordering = ["ad"]
        verbose_name = "tedarikçi"
        verbose_name_plural = "tedarikçiler"

    def __str__(self):
        return self.ad


class Musteri(models.Model):
    ad = models.CharField(max_length=120, unique=True)
    telefon = models.CharField(max_length=30, blank=True)
    adres = models.CharField("adres", max_length=300, blank=True, help_text="Sipariş formunda görünür (isteğe bağlı).")
    notlar = models.TextField(blank=True)
    studyo_acik = models.BooleanField("tasarım stüdyosu açık", default=True,
                                      help_text="Bayi hesabı: kapalıysa yalnız katalog, kartela, sipariş ver ve siparişlerim.")
    vitrin_anahtari = models.CharField(
        "vitrin bağlantısı", max_length=40, blank=True, db_index=True,
        help_text="Bayinin mağazasında QR olarak duran, girişsiz vitrin sayfası (/v/…). Boşsa kapalı.")

    class Meta:
        ordering = ["ad"]
        verbose_name = "müşteri"
        verbose_name_plural = "müşteriler"

    def __str__(self):
        return self.ad


class DeriTuru(models.Model):
    """Ana malzeme türü: Deri çeşitleri, Keçe, Süet, Rono, Suni deri… ve fasonda birleştirilen malzemeler."""

    ad = models.CharField(max_length=60, unique=True)
    bilesik = models.BooleanField(
        "birleşik malzeme", default=False,
        help_text="Fasonda birkaç malzeme preslenerek yapılır (ör. 3'lü lamine, halı tabanı).",
    )
    toplu = models.BooleanField(
        "gelen mal eskisine eklensin", default=False,
        help_text="Rulo malzemeler (Rono, keçe, süet, lamine…): aynı renk + model + firmadan mal gelince yeni stok "
                  "kaydı açılmaz, eskisinin üstüne eklenir (tek etiket numarası). Deriler parti parti kalır.",
    )
    adetle = models.BooleanField(
        "stok adetle tutulur", default=False,
        help_text="Dana post gibi parça parça satılan malzeme: giriş, stok ve satış adetle.")
    min_kg = models.DecimalField(
        "en az stok (kg)", max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Bu türün toplam stoğu bunun altına düşünce uyarı verilir.",
    )
    min_m2 = models.DecimalField(
        "en az stok (m²)", max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Bu türün toplam m² stoğu bunun altına düşünce uyarı verilir.",
    )

    class Meta:
        ordering = ["bilesik", "ad"]
        verbose_name = "malzeme türü"
        verbose_name_plural = "malzeme türleri"

    def __str__(self):
        return self.ad


# --- Katalog -------------------------------------------------------------------

resim_dogrulayici = FileExtensionValidator(["jpg", "jpeg", "png", "webp"], "Yalnızca resim (jpg, png, webp) yükleyin.")


class KatalogSerisi(models.Model):
    ad = models.CharField("seri", max_length=60, unique=True)
    sira = models.PositiveIntegerField("liste sırası", default=0)
    hali_turu = models.ForeignKey(
        HaliTuru, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="halı türü",
        help_text="Bu seriden sipariş açılınca halı türü (istasyon sırası) kendiliğinden seçilir.",
    )
    kartela = models.CharField("renk kartelası", max_length=10, blank=True, choices=[("rono", "Rono"), ("bienca", "Bienca")],
                               help_text="Bayi bu seriden sipariş verirken renk bu kartelasından seçilir; boşsa renk yazılır.")

    class Meta:
        ordering = ["sira", "ad"]
        verbose_name = "katalog serisi"
        verbose_name_plural = "katalog serileri"

    def __str__(self):
        return self.ad


class Renk(models.Model):
    """Müşteriye sunulan renk / desen kartelası (Rono RN01…, Bienca BN01…)."""

    GRUPLAR = [("rono", "Rono"), ("bienca", "Bienca")]
    kod = models.CharField(max_length=10, unique=True, help_text="Ör. RN06")
    ad = models.CharField(max_length=60)
    grup = models.CharField("kartela", max_length=10, choices=GRUPLAR)
    resim = models.FileField(upload_to="kartela/", blank=True, validators=[resim_dogrulayici],
                             help_text="Boşsa programla gelen numune fotoğrafı gösterilir.")
    sira = models.PositiveIntegerField(default=0)
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["grup", "sira", "kod"]
        verbose_name = "kartela rengi"
        verbose_name_plural = "kartela renkleri"

    def __str__(self):
        return f"{self.kod} {self.ad}"

    @property
    def resim_adresi(self):
        if self.resim:
            return self.resim.url
        from django.templatetags.static import static
        return static(f"uretim/kartela/{self.kod}.jpg") + "?v=3"  # 2026-12-17 kartela kartları (Rono gerçek çekim, BN01/02 bütün desen): eski kart görünmesin


def _filigran_surumu():
    """Resim adresine logo sürümü: telefondaki eski (logosuz) resim önbellekten gösterilmesin."""
    from .filigran import SURUM
    return SURUM


class KatalogModeli(models.Model):
    kod = models.CharField("model kodu", max_length=20, unique=True, help_text="Ör. TOS-034")
    seri = models.ForeignKey(KatalogSerisi, on_delete=models.PROTECT, related_name="modeller")
    resim = models.FileField(upload_to="katalog/model/", validators=[resim_dogrulayici], blank=True)
    aktif = models.BooleanField(default=True)
    bayiye_acik = models.BooleanField(
        "bayi sipariş sayfasında görünsün", default=True,
        help_text="Kapalıysa model ofiste ve katalogda kalır, bayinin Sipariş ver sayfasında görünmez "
                  "(ör. fotoğrafı kötü olan).")
    notlar = models.TextField(blank=True)

    class Meta:
        ordering = ["seri__sira", "kod"]
        verbose_name = "katalog modeli"
        verbose_name_plural = "katalog modelleri"

    def __str__(self):
        return f"{self.kod} ({self.seri})"

    @property
    def gercek_foto(self):
        """Bayiye / müşteriye gösterilen asıl fotoğraf (ör. ahşap zeminde çekim, katalog_tohum/gercek/KOD.jpg; 2026-12-11).
        Yalnız görünüş içindir: ölçüye göre çizim, Tasarla, 3B ve Odamda gör katalog fotoğrafıyla çalışır."""
        from .foto_temel import GERCEK_KLASORU
        yol = GERCEK_KLASORU / f"{self.kod}.jpg"
        return yol if yol.exists() else None

    def resim_surumu(self):
        import hashlib
        ek = ""
        gercek = self.gercek_foto
        if gercek:
            ek = f"g{gercek.stat().st_size}"
        return hashlib.sha1((self.resim.name + ek).encode()).hexdigest()[:8]

    def ortali_adres(self, b=300):
        """Halı her yanında eşit beyaz payla (katalog fotoğrafında halı ortada değil; 2026-11-27). Asıl fotoğraf aynı kalır."""
        from django.urls import reverse
        if not self.resim:
            return ""
        return f"{reverse('model_ortali_resim', args=[self.kod])}?b={b}&v={self.resim_surumu()}f{_filigran_surumu()}"

    @property
    def ortali_kucuk(self):
        return self.ortali_adres(320)

    @property
    def ortali_buyuk(self):
        return self.ortali_adres(1000)

    def kesik_adres(self, b=360):
        """Halının kendisi, zemini saydam (Showroom / bayi kartları, 2026-12-01)."""
        from django.urls import reverse
        if not self.resim:
            return ""
        from .saydam import sekil_surumu
        return (f"{reverse('model_kesik_resim', args=[self.kod])}?b={b}&v={self.resim_surumu()}f{_filigran_surumu()}"
                f"{sekil_surumu(self.kod)}")

    @property
    def kesik_kucuk(self):
        return self.kesik_adres(360)

    @property
    def kesik_buyuk(self):
        return self.kesik_adres(1000)

    @property
    def gorunen_ad(self):
        """Bayiye görünen ad: seri + bordür deseni (modellerin yalnız kodu vardı; 2026-12-01 kullanıcı: 'Evet')."""
        from .parcali import model_adi
        return model_adi(self.kod, self.seri.ad)


class LazerDeseni(models.Model):
    kod = models.CharField("desen kodu", max_length=20, unique=True, help_text="Ör. DB001")
    resim = models.FileField(upload_to="katalog/desen/", validators=[resim_dogrulayici], blank=True)
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["kod"]
        verbose_name = "lazer deseni"
        verbose_name_plural = "lazer desenleri"

    def __str__(self):
        return self.kod


# --- Hammadde ve sipariş ------------------------------------------------------


EN_COK_M2 = Decimal(100000)  # bir stok kaydında kabul edilen en büyük m² (2026-12-30: aşırı büyük ölçü stok sayfalarını kilitliyordu)
AYAK_M2 = Decimal("0.09290304")  # 1 ayak kare (ft²) = 0,0929 m²


def sayi_metni(sayi):
    """12.50 → '12,5', 120.00 → '120'."""
    return format(sayi.normalize(), "f").replace(".", ",")


def sekilli_olcu(sekil, en, boy):
    """'160 × 230', 'oval 160 × 230', 'yuvarlak Ø185' (eni boyuna eşit oval)."""
    if sekil == "oval" and en == boy:
        return f"yuvarlak Ø{sayi_metni(en)}"
    return ("oval " if sekil == "oval" else "") + f"{sayi_metni(en)} × {sayi_metni(boy)}"


def m2_hesapla(birim, miktar, en_cm=None, adet=None):
    """Gelen miktarı m²'ye çevirir: m² olduğu gibi; rulo: en (cm) × boy (m); plaka: en × boy (cm) × adet; ayak × 0,0929."""
    if miktar is None:
        return None
    if birim in ("mtul", "plaka"):
        if not en_cm:
            return None
        sonuc = miktar * en_cm / 100
        if birim == "plaka":
            sonuc = sonuc / 100 * (adet or 1)
    elif birim == "ayak":
        sonuc = miktar * AYAK_M2
    elif birim == "adet":  # 2026-12-22: adetle tutulan stok (dana post): bir adet = bir birim, ekranda adet görünür
        sonuc = Decimal(int(miktar))
    else:
        sonuc = miktar
    return sonuc.quantize(Decimal("0.01"))


class HamDeriGirisi(models.Model):
    KALITE = [("A", "A"), ("B", "B"), ("C", "C"), ("K", "Karışık")]
    GIRIS_BIRIMLERI = [("mtul", "Rulo: en (cm) × boy (metre)"), ("plaka", "Plaka / parça: en × boy (cm)"),
                       ("m2", "m²"), ("ayak", "ayak (ft²)"), ("adet", "Adet (dana post…)")]

    lot_no = models.CharField("stok lot no", max_length=20, unique=True, blank=True)
    tarih = models.DateField(default=timezone.localdate)
    tedarikci = models.ForeignKey(Tedarikci, on_delete=models.PROTECT, verbose_name="tedarikçi")
    deri_turu = models.ForeignKey(DeriTuru, on_delete=models.PROTECT, verbose_name="malzeme türü")
    renk = models.CharField(max_length=60, blank=True)
    model = models.CharField(max_length=60, blank=True, help_text="Desen / model adı ya da kodu")
    kalite = models.CharField(max_length=1, choices=KALITE, default="K")
    adet = models.PositiveIntegerField(null=True, blank=True)
    kg = models.DecimalField(max_digits=10, decimal_places=2, validators=pozitif)
    m2 = models.DecimalField("m²", max_digits=10, decimal_places=2, validators=pozitif)
    giris_birimi = models.CharField("giriş birimi", max_length=5, choices=GIRIS_BIRIMLERI, default="mtul")
    giris_miktari = models.DecimalField("gelen miktar", max_digits=10, decimal_places=2, null=True, blank=True,
                                        validators=pozitif, help_text="Giriş biriminde gelen miktar.")
    en_cm = models.DecimalField("rulo eni (cm)", max_digits=7, decimal_places=1, null=True, blank=True,
                                validators=pozitif, help_text="Metretül girişinde m² hesabı için.")
    notlar = models.TextField(blank=True)

    class Meta:
        ordering = ["-tarih", "-lot_no"]
        verbose_name = "stok lotu (ana malzeme)"
        verbose_name_plural = "stok lotları (ana malzeme)"

    def __str__(self):
        return f"{self.lot_no} – {self.tedarikci} ({self.deri_turu})"

    def save(self, *args, **kwargs):
        if not self.lot_no:
            self.lot_no = sonraki_numara(HamDeriGirisi, "lot_no", STOK_ONEK)
        super().save(*args, **kwargs)

    @property
    def cesit_metni(self):
        """Ör. 'Süet · Bej · Mermer desen'."""
        return " · ".join(p for p in (str(self.deri_turu), self.renk, self.model) if p)

    @property
    def gelis_sayisi(self):
        return self.gelisler.count() if self.pk else 0

    @property
    def giris_metni(self):
        """Ör. '120 ayak' ya da '50 metretül × 140 cm'. m² girişinde boş. Üstüne eklenmiş stokta geliş sayısı."""
        if self.gelis_sayisi > 1:
            return f"{self.gelis_sayisi} gelişte"
        if self.giris_birimi == "m2" or self.giris_miktari is None:
            return ""
        if self.giris_birimi == "mtul" and self.en_cm:
            return f"{sayi_metni(self.en_cm)} cm × {sayi_metni(self.giris_miktari)} m"
        if self.giris_birimi == "plaka" and self.en_cm:
            return f"{sayi_metni(self.en_cm)} × {sayi_metni(self.giris_miktari)} cm" + (f" × {self.adet}" if self.adet else "")
        return f"{sayi_metni(self.giris_miktari)} {self.get_giris_birimi_display()}"

    @property
    def kullanilan_kg(self):
        return self.cikislar.aggregate(t=models.Sum("kg"))["t"] or SIFIR

    @property
    def kullanilan_m2(self):
        return self.cikislar.aggregate(t=models.Sum("m2"))["t"] or SIFIR

    @property
    def duzeltme_kg(self):
        return self.duzeltmeler.aggregate(t=models.Sum("kg"))["t"] or SIFIR

    @property
    def duzeltme_m2(self):
        return self.duzeltmeler.aggregate(t=models.Sum("m2"))["t"] or SIFIR

    @property
    def kalan_kg(self):
        return self.kg - self.kullanilan_kg + self.duzeltme_kg

    @property
    def kalan_m2(self):
        return self.m2 - self.kullanilan_m2 + self.duzeltme_m2

    @property
    def adetli_mi(self):
        """Adetle satılıp sayılan deri mi? Toplu malda (Rono, Süet… rulo) adet yalnız bilgidir, hesap m² ile (2026-12-30)."""
        return bool(self.adet) and not self.deri_turu.toplu

    @property
    def birim_m2(self):
        """Bir adedin (bir derinin) ortalama m²'si; adet yazılmamışsa None."""
        return (self.m2 / self.adet) if self.adet else None

    @property
    def satilan_adet(self):
        return -(self.duzeltmeler.filter(neden__in=["satis", "satisiptal"]).aggregate(t=models.Sum("adet"))["t"] or 0)

    @property
    def kalan_adet(self):
        """Kalan deri sayısı; adetsiz stokta None. Satılan adet olduğu gibi düşer, üretime m² ile verilen deriye çevrilir."""
        if not self.adetli_mi:
            return None
        satis = self.duzeltmeler.filter(neden__in=["satis", "satisiptal"]).aggregate(a=models.Sum("adet"), m2=models.Sum("m2"))
        return kalan_deri(self.adet, self.m2, self.kalan_m2, -(satis["a"] or 0), -(satis["m2"] or 0))

    def aktif_isler(self):
        """Bu stok lotundan malzeme almış, bitmemiş işler."""
        return (
            UretimLotu.objects.filter(kaynaklar__ham_deri=self)
            .exclude(durum__in=["tamamlandi", "iptal"])
            .select_related("siparis__musteri", "son_asama")
            .distinct()
            .order_by("olusturma")
        )


def kalan_deri(adet, m2, kalan_m2, satilan_adet, satilan_m2):
    """Kalan deri sayısı (2026-12-30): satılanlar yazılan adetle düşer (yuvarlanmış m²'den geri hesaplanınca sayı kayıyordu);
    üretime / fasona / fireye m² ile giden kısım bir derinin ortalamasıyla deriye çevrilir, başlanmış deri sayılmaz."""
    if not adet or not m2:
        return None
    if kalan_m2 <= 0:
        return 0
    birim = Decimal(m2) / adet
    pay = min(Decimal("0.05") / birim, Decimal("0.2"))  # m² yuvarlaması bir deri eksiltmesin
    giden = math.ceil((Decimal(m2) - kalan_m2 - satilan_m2) / birim - pay)
    return max(0, adet - satilan_adet - giden)


def stok_anahtari(tur_id, renk, model, tedarikci_id):
    """Toplu (eskisine eklenen) malzemede aynı stok kaydı sayılanlar: tür + renk + model + firma."""
    from .stok_birlestir import anahtar
    return anahtar(tur_id, renk, model, tedarikci_id)


def stok_bul(no):
    """Etiketteki numaradan stok kaydı: eski HD-… numarası ve başka kayda eklenmiş (birleşmiş) eski numaralar da."""
    no = stok_no(no)
    if not no:
        return None
    stok = HamDeriGirisi.objects.filter(lot_no=no).first()
    if stok is None:
        gelis = StokGelisi.objects.filter(eski_lot_no=no).select_related("ham_deri").first()
        stok = gelis.ham_deri if gelis else None
    return stok


class StokGelisi(models.Model):
    """Toplu stokta (DeriTuru.toplu) her gelen mal: miktar stok kaydının üstüne eklenir, geçmişi burada kalır."""

    KAYNAK = [("giris", "Mal girişi"), ("fason", "Fasondan geldi"), ("birlesme", "Eski kayıt eklendi")]

    ham_deri = models.ForeignKey(HamDeriGirisi, on_delete=models.CASCADE, related_name="gelisler",
                                 verbose_name="stok kaydı")
    tarih = models.DateField(default=timezone.localdate)
    tedarikci = models.ForeignKey(Tedarikci, on_delete=models.PROTECT, verbose_name="tedarikçi")
    kg = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    m2 = models.DecimalField("m²", max_digits=10, decimal_places=2)
    adet = models.PositiveIntegerField(null=True, blank=True)
    giris_birimi = models.CharField("giriş birimi", max_length=5, choices=HamDeriGirisi.GIRIS_BIRIMLERI, default="m2")
    giris_miktari = models.DecimalField("gelen miktar", max_digits=10, decimal_places=2, null=True, blank=True)
    en_cm = models.DecimalField("rulo eni (cm)", max_digits=7, decimal_places=1, null=True, blank=True)
    kaynak = models.CharField(max_length=8, choices=KAYNAK, default="giris")
    fason = models.ForeignKey("FasonIsi", on_delete=models.SET_NULL, null=True, blank=True, related_name="gelisler")
    eski_lot_no = models.CharField("eski stok no", max_length=20, blank=True, db_index=True,
                                   help_text="Bu geliş önce ayrı kayıttı: eski etiketi okutulunca bu kayda gelir.")
    notlar = models.TextField(blank=True)
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True)
    olusturma = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["tarih", "olusturma", "pk"]
        verbose_name = "stok gelişi"
        verbose_name_plural = "stok gelişleri"

    def __str__(self):
        return f"{self.ham_deri.lot_no} + {self.m2} m² ({self.tarih})"

    @property
    def giris_metni(self):
        if self.giris_birimi == "m2" or self.giris_miktari is None:
            return ""
        if self.giris_birimi == "mtul" and self.en_cm:
            return f"{sayi_metni(self.en_cm)} cm × {sayi_metni(self.giris_miktari)} m"
        if self.giris_birimi == "plaka" and self.en_cm:
            return f"{sayi_metni(self.en_cm)} × {sayi_metni(self.giris_miktari)} cm" + (f" × {self.adet}" if self.adet else "")
        return f"{sayi_metni(self.giris_miktari)} {self.get_giris_birimi_display()}"


ODEME_YONTEMLERI = [("nakit", "Nakit"), ("kart", "Kredi kartı"), ("havale", "Havale / EFT"), ("cek", "Çek / senet"),
                    ("diger", "Diğer")]


class OdemeSekli(models.Model):
    """Sipariş girilirken seçilen ödeme şekli (toplu 2026-12-23, tekli 2026-12-31); alınan para ödeme kayıtlarındadır."""

    odeme_sekli = models.CharField("nasıl ödeyecek", max_length=8, choices=ODEME_YONTEMLERI, blank=True)
    cek_no = models.CharField("çek / senet no", max_length=40, blank=True)
    cek_vade = models.DateField("çek vadesi", null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def odeme_metni(self):
        """'Çek / senet · vade 30.01.2027 · no 123' (seçilmediyse boş)."""
        if not self.odeme_sekli:
            return ""
        return " · ".join(p for p in (self.get_odeme_sekli_display(),
                                      f"vade {self.cek_vade:%d.%m.%Y}" if self.cek_vade else "",
                                      f"no {self.cek_no}" if self.cek_no else "") if p)


class Siparis(OdemeSekli):
    DURUM = [
        ("onay", "Onay bekliyor"),
        ("odeme", "Ödeme bekleniyor"),
        ("acik", "Açık"),
        ("uretimde", "Üretimde"),
        ("tamamlandi", "Tamamlandı"),
        ("sevk", "Sevk edildi"),
        ("tamirde", "Tamirde"),
        ("iptal", "İptal"),
    ]

    siparis_no = models.CharField("sipariş no", max_length=20, unique=True, blank=True)
    musteri = models.ForeignKey(Musteri, on_delete=models.PROTECT, verbose_name="müşteri")
    tarih = models.DateField(default=timezone.localdate)
    olusturma = models.DateTimeField("kayıt zamanı", default=timezone.now, editable=False)
    hali_turu = models.ForeignKey(
        HaliTuru, on_delete=models.PROTECT, null=True, blank=True, verbose_name="halı türü",
        help_text="İşin hangi istasyonlardan geçeceğini belirler.",
    )
    katalog_modeli = models.ForeignKey(KatalogModeli, on_delete=models.PROTECT, null=True, blank=True,
                                       verbose_name="katalog modeli")
    lazer_deseni = models.ForeignKey(LazerDeseni, on_delete=models.PROTECT, null=True, blank=True,
                                     verbose_name="lazer deseni")
    urun = models.CharField("ürün açıklaması", max_length=200, help_text="Örn: 200x300 krem kuzu patchwork halı")
    deri_turu = models.ForeignKey(DeriTuru, on_delete=models.PROTECT, null=True, blank=True, verbose_name="deri türü")
    renk = models.ForeignKey(Renk, on_delete=models.PROTECT, null=True, blank=True, verbose_name="renk (kartela)")
    renk_notu = models.CharField("renk", max_length=100, blank=True, help_text="Kartelası olmayan seride yazılan renk.")
    en_cm = models.DecimalField("en (cm)", max_digits=7, decimal_places=1, null=True, blank=True, validators=pozitif)
    boy_cm = models.DecimalField("boy (cm)", max_digits=7, decimal_places=1, null=True, blank=True, validators=pozitif)
    adet = models.PositiveIntegerField(default=1)
    toplam_m2 = models.DecimalField("toplam m²", max_digits=10, decimal_places=2, null=True, blank=True,
                                    help_text="En ve boy girilince kendiliğinden hesaplanır.")
    acil = models.BooleanField("⚡ acil", default=False, help_text="Acil siparişler istasyon ekranlarında en üstte durur.")
    # 2026-11-23: ofis ve lazer ustasının elle belirlediği öncelik sırası (küçük önce); boşsa öncelikli değil.
    # Bütün istasyonlarda ⚡ Öncelikli sekmesinde bu sırayla görünür (acil siparişler de o sekmede).
    oncelik_sira = models.PositiveIntegerField("öncelik sırası", null=True, blank=True)
    KENARLAR = [("", "Otomatik (sipariş yazısından)"), ("biye", "Biye"), ("lanfel", "Lanfel"),
                ("kenar_dikisi", "Kenar dikişi")]
    kenar = models.CharField("kenar istasyonu", max_length=12, choices=KENARLAR, blank=True,
                             help_text="Boşsa siparişte yazandan bulunur (biye / lanfel / kenar dikişi); "
                                       "bulunamazsa iş bütün kenar istasyonlarında görünür.")
    teslim_tarihi = models.DateField("teslim tarihi")
    durum = models.CharField(max_length=12, choices=DURUM, default="acik")
    sevk_tarihi = models.DateField("sevk tarihi", null=True, blank=True)
    bayide_gizli = models.BooleanField(
        "bayide gizli", default=False,
        help_text="Sisteme sonradan girilen kayıt (ör. kaydı yokken tamir için gelen halı); bayinin Siparişlerim'inde görünmez.")
    ofis_girdi = models.BooleanField(
        "ofis onaylamadan kaydetti", default=False, editable=False,
        help_text="+ Yeni sipariş'te 'Onaylamadan kaydet': önce fiyat verilir, müşteri kabul edince onaylanır (2026-12-30).")
    notlar = models.TextField(blank=True)
    # 💰 Ödeme (2026-12-17, kullanıcı): ofis tutarı yazar, bayiye sipariş formu gider; istenen ödeme (ön ödeme ya da
    # tamamı) gelince sipariş kendiliğinden üretime geçer. Kartla internetten ödeme (AHL Pay, taksit + vade farkı) SONRA.
    PARA_BIRIMLERI = [("TL", "TL"), ("USD", "$"), ("EUR", "€")]
    tutar = models.DecimalField("tutar", max_digits=12, decimal_places=2, null=True, blank=True, validators=pozitif)
    para_birimi = models.CharField("para birimi", max_length=3, choices=PARA_BIRIMLERI, default="USD")
    # 📄 Sipariş formu (2026-12-21): tablodaki açıklama; boşsa ürün + model + renkten yazılır
    form_aciklamasi = models.CharField("formdaki açıklama", max_length=200, blank=True)
    on_odeme = models.DecimalField("istenen ön ödeme", max_digits=12, decimal_places=2, null=True, blank=True,
                                   validators=pozitif, help_text="Boşsa tutarın tamamı istenir.")
    sevk_bilgisi = models.CharField("kargo / plaka", max_length=200, blank=True)
    termin_hatirlatma = models.DateField("termin hatırlatması", null=True, blank=True, editable=False)
    toplu = models.ForeignKey("TopluSiparis", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="siparisler", verbose_name="toplu sipariş")
    # 🐄 Tekli dana post siparişi (2026-12-24): adetle, stoktan; istasyona gitmez, onayda stoktan düşer
    KALITELER = [("A", "A kalite"), ("B", "B kalite"), ("C", "C kalite")]
    post_urunu = models.ForeignKey("UrunFiyati", on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                                   verbose_name="stoktan satılan ürün (dana post)")
    kalite = models.CharField(max_length=1, choices=KALITELER, blank=True)
    birim_fiyat = models.DecimalField("adet fiyatı", max_digits=10, decimal_places=2, null=True, blank=True,
                                      validators=pozitif)

    class Meta:
        ordering = ["teslim_tarihi"]
        verbose_name = "sipariş"
        verbose_name_plural = "siparişler"

    def __str__(self):
        return f"{self.siparis_no} – {self.musteri}"

    def save(self, *args, **kwargs):
        if not self.siparis_no:
            self.siparis_no = sonraki_numara(Siparis, "siparis_no", "SP")
        if self.en_cm and self.boy_cm:
            self.toplam_m2 = (self.en_cm * self.boy_cm * (self.adet or 1) / 10000).quantize(Decimal("0.01"))
        super().save(*args, **kwargs)

    # sipariş yazısında kenar istasyonunu bulmak için (küçük harf, Türkçe i/ı düzeltilmiş)
    KENAR_SOZCUKLERI = {"biye": ("biye",), "lanfel": ("lanfel", "lanfer"), "kenar_dikisi": ("kenar dikiş", "kenar dikis")}

    def kenar_turu(self):
        """Kenar istasyonu: ofisin seçtiği; yoksa tasarımdaki kenar; yoksa sipariş yazısında (ürün, not, renk) geçen
        tek kenar türü. Hiçbiri yoksa ya da birden çoğu geçiyorsa ''."""
        if self.kenar:
            return self.kenar
        from django.core.exceptions import ObjectDoesNotExist
        try:
            tasarim = self.tasarim
        except ObjectDoesNotExist:
            tasarim = None
        if tasarim is not None and (tasarim.veri or {}).get("kenar") in ("biye", "lanfel"):
            return tasarim.veri["kenar"]
        metin = " ".join([self.urun or "", self.notlar or "", self.renk_notu or ""])
        metin = metin.replace("İ", "i").replace("I", "ı").lower()
        bulunan = [tur for tur, sozler in self.KENAR_SOZCUKLERI.items() if any(s in metin for s in sozler)]
        return bulunan[0] if len(bulunan) == 1 else ""

    @property
    def renk_metni(self):
        return str(self.renk) if self.renk_id else self.renk_notu

    # --- 🐄 dana post (tekli sipariş; TopluSatir'da aynı adlı alanlar var, servisler ikisini de düşer) ---
    @property
    def stoktan_satis(self):
        """Dana post: istasyondan geçmez, stoktan verilir (tekli sipariş ya da toplu siparişin satırı)."""
        if self.post_urunu_id:
            return True
        satir = getattr(self, "toplu_satir", None) if self.toplu_id else None
        return satir is not None and satir.adetle

    @property
    def post_adi(self):
        """'Dana post · A kalite · siyah beyaz' (renk yazısında kalite varsa ikinci kez yazılmaz)."""
        kalite = "" if "kalite" in self.renk_notu.lower() else self.get_kalite_display()
        return " · ".join(p for p in (self.post_urunu.ad, self.renk_notu, kalite) if p)

    @property
    def stok_fisleri(self):
        return [f for f in self.stok_satislari.all() if not f.iptal]

    @property
    def stok_eksik(self):
        """Stoktan henüz düşülmemiş adet; fiş iptal edilirse yine beklemeye geçer."""
        if not self.post_urunu_id or not self.post_urunu.stok_turu_id or self.durum == "iptal":
            return 0
        return max(0, self.adet - sum(f.toplam_adet for f in self.stok_fisleri))

    @property
    def satis_bilgisi(self):
        """Stok satış fişine yazılanlar."""
        return {"musteri": self.musteri, "siparis": self, "aciklama": f"{self.siparis_no} · {self.post_adi}"[:200]}

    # --- 💰 ödeme ---
    @property
    def odenen(self):
        return sum((o.tutar for o in self.odemeler.all()), SIFIR) if self.pk else SIFIR

    @property
    def istenen_odeme(self):
        """Üretime geçmek için istenen: ön ödeme yazılmışsa o, yoksa tutarın tamamı (tutar yoksa None)."""
        if not self.tutar:
            return None
        return min(self.on_odeme, self.tutar) if self.on_odeme else self.tutar

    @property
    def kalan(self):
        """Tutardan kalan (tutar yoksa None; fazla ödemede 0)."""
        if not self.tutar:
            return None
        return max(SIFIR, self.tutar - self.odenen)

    @property
    def odeme_tamam(self):
        istenen = self.istenen_odeme
        return istenen is not None and self.odenen >= istenen

    @property
    def odeme_onerisi(self):
        """'💰 Ödeme al' penceresine önerilen tutar: ödeme bekleniyorsa istenenden kalan, yoksa tutardan kalan."""
        istenen = self.istenen_odeme
        deger = (istenen - self.odenen) if self.durum == "odeme" and istenen else self.kalan
        return deger if deger and deger > 0 else None

    @property
    def fazla_odenen(self):
        return max(SIFIR, self.odenen - self.tutar) if self.tutar else SIFIR

    @property
    def issiz_isler(self):
        """İşi iptal edilmiş, yerine iş açılmamış halılar (hiçbir istasyonda görünmezler): iptal edilmiş üretim işleri."""
        if self.durum not in ("acik", "uretimde", "tamamlandi") or self.stoktan_satis:
            return []
        isler = [l for l in self.lotlar.all() if l.tur == "uretim"]
        iptaller = [l for l in isler if l.durum == "iptal"]
        olculu = [l for l in iptaller if l.kalem_id or l.olculer.all()]
        if olculu or any(l.durum != "iptal" for l in isler):
            return olculu
        return iptaller[-1:]

    @property
    def issiz_hali(self):
        return sum(l.adet for l in self.issiz_isler)

    def para(self, deger):
        return para_metni(deger, self.para_birimi)

    # şablonda kolaylık
    @property
    def para_tutar(self):
        return self.para(self.tutar)

    @property
    def para_on_odeme(self):
        return self.para(self.on_odeme)

    @property
    def para_odenen(self):
        return self.para(self.odenen)

    @property
    def para_kalan(self):
        return self.para(self.kalan)

    @property
    def para_istenen(self):
        return self.para(self.istenen_odeme)

    @property
    def para_birim(self):
        return self.para(self.birim_fiyat)

    @property
    def form_aciklama(self):
        """Sipariş formundaki açıklama: ofis yazdıysa o, yoksa ürün · model · renk."""
        if self.form_aciklamasi.strip():
            return self.form_aciklamasi.strip()
        parcalar = [self.urun or ""]
        if self.katalog_modeli_id and self.katalog_modeli.kod not in parcalar[0]:
            parcalar.append(self.katalog_modeli.kod)
        renk = getattr(self, "renk_metni", "")
        if renk and not self.post_urunu_id:  # dana postun rengi ürün adında yazılı
            parcalar.append(renk)
        return " · ".join(p for p in parcalar if p)

    @property
    def fiyatli(self):
        """Bütün ölçü satırlarına m² fiyatı yazılmış mı (tutar satırlardan hesaplanır)."""
        kalemler = list(self.kalemler.all()) if self.pk else []
        return bool(kalemler) and all(k.birim_fiyat is not None for k in kalemler)

    @cached_property
    def sekil(self):
        """'oval' ya da '' (dikdörtgen / bilinmiyor): tasarımdan, sipariş adındaki şekilden (Kolay Sipariş) ya da katalog
        modelinin resminden. Eni boyuna eşit oval = yuvarlak (2026-12-30: istasyonda ve formda yalnız '185 × 185' yazıyordu)."""
        tasarim = getattr(self, "tasarim", None) if self.pk else None
        if tasarim is not None and not (tasarim.veri or {}).get("aynen"):
            v = tasarim.veri or {}
            return "oval" if v.get("sekil") in ("oval", "yuvarlak") or v.get("duzen") == "yuvarlak" else ""
        parcalar = {p.strip().lower() for p in (self.urun or "").split("·")}
        if parcalar & {"oval", "yuvarlak"}:
            return "oval"
        if parcalar & {"dikdörtgen"}:
            return ""
        if self.katalog_modeli_id:
            from .foto_temel import KUTU

            kutu = KUTU.get(self.katalog_modeli.kod)
            return "oval" if kutu and kutu[4] in ("oval", "yuvarlak") else ""
        return ""

    @property
    def olcu_metni(self):
        """Ör. '160 × 230 cm', 'yuvarlak Ø185 cm'; birden çok ölçü satırı varsa '160 × 230 ×2 · 200 × 300'; ölçü yoksa boş."""
        kalemler = list(self.kalemler.all()) if self.pk else []
        if len(kalemler) > 1:
            return " · ".join(k.olcu_metni(cm=False, sekil=self.sekil) for k in kalemler) + " cm"
        if not (self.en_cm and self.boy_cm):
            return ""
        return sekilli_olcu(self.sekil, self.en_cm, self.boy_cm) + " cm"

    def kalemleri_yansit(self):
        """Ölçü satırlarından siparişin özetini (en, boy, adet, toplam m²) günceller."""
        kalemler = list(SiparisKalemi.objects.filter(siparis=self))  # önbellekte silinmiş satır kalmasın
        if not kalemler:
            if self.en_cm or self.boy_cm:
                self.en_cm = self.boy_cm = None
                Siparis.objects.filter(pk=self.pk).update(en_cm=None, boy_cm=None)
            return
        self.adet = sum(k.adet for k in kalemler)
        self.toplam_m2 = sum((k.m2 for k in kalemler), SIFIR)
        tek = kalemler[0] if len(kalemler) == 1 else None
        self.en_cm, self.boy_cm = (tek.en_cm, tek.boy_cm) if tek else (None, None)
        Siparis.objects.filter(pk=self.pk).update(adet=self.adet, toplam_m2=self.toplam_m2, en_cm=self.en_cm,
                                                  boy_cm=self.boy_cm)

    @property
    def tek_m2(self):
        """Bir adedin m²'si (fire hesabı için)."""
        if self.en_cm and self.boy_cm:
            return (self.en_cm * self.boy_cm / 10000).quantize(Decimal("0.01"))
        if self.toplam_m2 and self.adet:
            return (self.toplam_m2 / self.adet).quantize(Decimal("0.01"))
        return None

    @property
    def teslim_metni(self):
        """'bugün teslim', '3 gün kaldı', '2 gün gecikti'."""
        gun = self.kalan_gun
        if gun == 0:
            return "bugün teslim"
        return f"{gun} gün kaldı" if gun > 0 else f"{-gun} gün gecikti"

    def ilk_asamalar(self):
        return sonraki_asamalar(rota_adimlari(self.hali_turu_id), None)

    @property
    def gecikti_mi(self):
        return self.durum in ("acik", "uretimde") and self.teslim_tarihi < timezone.localdate()

    @property
    def kalan_gun(self):
        return (self.teslim_tarihi - timezone.localdate()).days

    @property
    def gecikme_gun(self):
        return max(0, -self.kalan_gun)

    @property
    def isleri_bitti_mi(self):
        """Üretim işi var ve hepsi bitmiş (işsiz halı da yok)."""
        return (any(l.tur != "tamir" and l.durum == "tamamlandi" for l in self.lotlar.all())
                and not self.bitmemis_isler and not self.issiz_isler)

    @property
    def bitmemis_isler(self):
        return [l for l in self.lotlar.all() if l.durum in ("bekliyor", "islemde") and l.tur != "tamir"]

    @property
    def acik_tamirler(self):
        """Tamiri daha bitmemiş halılar (tamir işi istasyonda bekliyor ya da çalışılıyor)."""
        return [l for l in self.lotlar.all() if l.durum in ("bekliyor", "islemde") and l.tur == "tamir"]

    @property
    def sevk_borcu(self):
        """Sevkte sorulan kalan ödeme: toplu siparişin halısında para toplu siparişte durur (2026-12-30)."""
        if self.toplu_id:
            return self.toplu.para_kalan if self.toplu.kalan else ""
        return self.para_kalan if self.kalan else ""

    @classmethod
    def numaradan(cls, yazi):
        """'88', '0088', 'SP88' ya da 'SP-2026-0088' → sipariş (kısa yazılırsa en yenisi); yoksa None."""
        no = (yazi or "").strip().upper()
        siparis = cls.objects.filter(siparis_no=no).first() if no else None
        kisa = re.fullmatch(r"(?:SP)?[-\s]*(?:(20\d\d)[-\s/]+)?0*(\d{1,4})", no)
        if siparis is None and kisa:
            siparis = (cls.objects.filter(siparis_no__startswith=f"SP-{kisa[1] or ''}", siparis_no__endswith=f"-{int(kisa[2]):04d}")
                       .order_by("-siparis_no").first())
        return siparis

    @property
    def calisilan_isler(self):
        return [l for l in self.bitmemis_isler if l.durum == "islemde"]

    @property
    def toplu_disi_not(self):
        """İstasyondaki toplu kartta: siparişin yalnız kendine ait notu (toplu siparişin ortak notu kartın başında yazar)."""
        ortak = set((self.toplu.notlar or "").splitlines()) if self.toplu_id else set()
        satir = getattr(self, "toplu_satir", None) if self.toplu_id else None
        kendi = [s for s in (self.notlar or "").splitlines() if s.strip() and s not in ortak and not s.startswith("📦 Toplu sipariş")]
        if satir is not None and satir.aciklama_notu and satir.aciklama_notu not in self.urun:
            kendi.append(satir.aciklama_notu)
        return "\n".join(kendi)

    @property
    def hat(self):
        """'deri' (Deri / Deniz aslanı halı) ya da 'suni'."""
        return self.hali_turu.hat if self.hali_turu_id else "suni"

    def bayi_durumu(self):
        """Bayinin gördüğü sade durum: istasyon adı olur ama 'bekliyor / çalışılıyor', personel, gecikme ve tamir olmaz.

        {"etiket": "Üretimde", "istasyonlar": ["Zig-zag"], "hazir": 1, "toplam": 3}
        """
        durum = self.durum
        if durum == "tamirde":  # bayi tamiri görmez: tamirden önceki durum
            kayit = self.tamirler.order_by("-tarih").first()
            durum = (kayit.onceki_durum if kayit else "") or "sevk"
        lotlar = [l for l in self.lotlar.all() if l.durum != "iptal" and l.tur != "tamir"]
        hazir = sum(l.adet or 1 for l in lotlar if l.durum == "tamamlandi")  # halı sayısı (bir işte birden çok halı)
        toplam = sum(l.adet or 1 for l in lotlar)
        etiketler = {"onay": "Onay bekliyor", "odeme": "Ödeme bekleniyor", "acik": "Sipariş alındı", "uretimde": "Üretimde", "tamamlandi": "Hazır",
                     "sevk": "Sevk edildi", "iptal": "İptal"}
        istasyonlar = []
        if durum == "uretimde":
            for l in lotlar:
                if l.durum == "islemde" and l.son_asama:
                    ad = l.son_asama.ad
                elif l.durum == "bekliyor":
                    ad = l.siradaki_asama.ad if l.siradaki_asama else ""
                else:
                    continue
                if ad and ad not in istasyonlar:
                    istasyonlar.append(ad)
        return {"etiket": etiketler.get(durum, ""), "kod": durum, "istasyonlar": istasyonlar, "hazir": hazir, "toplam": toplam}

    def ilerleme(self):
        """Siparişin üretim durumu: tamamlanma yüzdesi ve lotların aşamalara dağılımı.

        Toplam m² girilmişse yüzde, biten lotların m²'sine göre; girilmemişse biten lot sayısına göre
        hesaplanır. İptal edilen lotlar sayılmaz.
        """
        lotlar = [lot for lot in self.lotlar.all() if lot.durum != "iptal" and lot.tur != "tamir"]
        biten = [lot for lot in lotlar if lot.durum == "tamamlandi"]
        uretilen_m2 = sum((lot.mevcut_m2 or SIFIR for lot in biten), SIFIR)
        if self.toplam_m2:
            yuzde = min(100, round(uretilen_m2 / self.toplam_m2 * 100))
        elif lotlar:
            yuzde = round(len(biten) / len(lotlar) * 100)
        else:
            yuzde = 0

        dagilim = {}
        for lot in lotlar:
            if lot.durum == "tamamlandi":
                etiket = "Bitti"
            elif lot.son_asama is None:
                etiket = "Başlamadı"
            elif lot.durum == "islemde":
                etiket = f"{lot.son_asama.ad} – çalışılıyor"
            else:
                etiket = f"{lot.siradaki_metni or lot.son_asama.ad} bekliyor"
            dagilim[etiket] = dagilim.get(etiket, 0) + 1
        return {
            "yuzde": yuzde,
            "lot_sayisi": len(lotlar),
            "biten_lot": len(biten),
            "uretilen_m2": uretilen_m2,
            "dagilim": sorted(dagilim.items(), key=lambda x: x[0] == "Bitti"),
        }


class SiparisKalemi(models.Model):
    """Siparişin bir ölçü satırı: aynı modelden en × boy × adet. Her satır için ayrı iş açılır."""

    siparis = models.ForeignKey(Siparis, on_delete=models.CASCADE, related_name="kalemler", verbose_name="sipariş")
    sira = models.PositiveIntegerField(default=1)
    en_cm = models.DecimalField("en (cm)", max_digits=7, decimal_places=1, validators=pozitif)
    boy_cm = models.DecimalField("boy (cm)", max_digits=7, decimal_places=1, validators=pozitif)
    adet = models.PositiveIntegerField(default=1)
    # 📄 2026-12-21: ofis satıra m² fiyatı yazar; satır tutarı = m² × fiyat, siparişin tutarı satırların toplamı
    birim_fiyat = models.DecimalField("m² fiyatı", max_digits=10, decimal_places=2, null=True, blank=True,
                                      validators=pozitif)

    class Meta:
        ordering = ["sira", "pk"]
        verbose_name = "ölçü satırı"
        verbose_name_plural = "ölçü satırları"

    def __str__(self):
        return f"{self.siparis.siparis_no} – {self.olcu_metni()}"

    @property
    def tek_m2(self):
        return (self.en_cm * self.boy_cm / 10000).quantize(Decimal("0.01"))

    @property
    def m2(self):
        return (self.en_cm * self.boy_cm * self.adet / 10000).quantize(Decimal("0.01"))

    def olcu_metni(self, cm=True, sekil=None):
        metin = sekilli_olcu(self.siparis.sekil if sekil is None else sekil, self.en_cm, self.boy_cm) + (" cm" if cm else "")
        return metin + (f" ×{self.adet}" if self.adet > 1 else "")

    @property
    def tutar(self):
        """m² × m² fiyatı (fiyat yoksa None)."""
        if self.birim_fiyat is None:
            return None
        return (self.m2 * self.birim_fiyat).quantize(Decimal("0.01"))


class SiparisOdemesi(models.Model):
    """Siparişe alınan ödeme (2026-12-17). Ofis '💰 Ödeme alındı' ile girer; kartla ödeme gelince de buraya yazılacak."""

    YONTEMLER = ODEME_YONTEMLERI
    siparis = models.ForeignKey(Siparis, on_delete=models.CASCADE, related_name="odemeler", verbose_name="sipariş")
    tutar = models.DecimalField("tutar", max_digits=12, decimal_places=2, validators=pozitif)
    yontem = models.CharField("ödeme şekli", max_length=8, choices=YONTEMLER, default="havale")
    tarih = models.DateField("tarih", default=timezone.localdate)
    # 💰 Ödeme al (2026-12-23): çekte vade + numara
    cek_no = models.CharField("çek / senet no", max_length=40, blank=True)
    cek_vade = models.DateField("vade", null=True, blank=True)
    aciklama = models.CharField("not", max_length=200, blank=True)
    giren = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    olusturma = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["tarih", "pk"]
        verbose_name = "sipariş ödemesi"
        verbose_name_plural = "sipariş ödemeleri"

    def __str__(self):
        return f"{self.siparis.siparis_no} – {self.tutar}"

    @property
    def para_metni(self):
        return para_metni(self.tutar, self.siparis.para_birimi)


def para_metni(deger, birim="TL"):
    """12500 → '12.500 TL', 12500.5 → '12.500,50 TL', $ ve € önde."""
    if deger is None:
        return ""
    deger = Decimal(deger)
    yazi = f"{deger:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    if yazi.endswith(",00"):
        yazi = yazi[:-3]
    return {"USD": f"${yazi}", "EUR": f"€{yazi}"}.get(birim, f"{yazi} TL")


def para_oku(yazi):
    """Elle yazılan para: '1.500' ve '1.250,50' (binlik nokta), '1250.5' → Decimal; anlaşılmazsa None (bütün para kutuları)."""
    yazi = re.sub(r"[\s$€]", "", str(yazi or ""))
    if "," in yazi or re.fullmatch(r"\d{1,3}(\.\d{3})+", yazi):
        yazi = yazi.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"\d{1,9}(\.\d+)?", yazi):
        return None
    return Decimal(yazi).quantize(Decimal("0.01"))


# --- 📦 Toplu sipariş + fiyat listesi (2026-12-22, fuar güncellemesi) ---------------------------------------------
# Bir müşteri tek seferde birçok ürün sipariş eder (Rono + Bienca + Deniz aslanı + Dana post…). Her satır kendi
# siparişi (SP-…) olur ve kendi rotasından geçer; onay, sipariş formu, ödeme ve sevk toplu siparişte (TS-…) birliktedir.


class UrunFiyati(models.Model):
    """Fiyat listesi: ürün türünün m² (ya da adet) fiyatı; yönetici değiştirir."""

    BIRIMLER = [("m2", "m²"), ("adet", "adet")]
    ad = models.CharField("ürün", max_length=60, unique=True)
    birim = models.CharField("fiyat birimi", max_length=4, choices=BIRIMLER, default="m2")
    fiyat = models.DecimalField("fiyat ($)", max_digits=10, decimal_places=2, validators=pozitif)
    seri = models.ForeignKey(KatalogSerisi, on_delete=models.SET_NULL, null=True, blank=True, related_name="fiyatlar",
                             verbose_name="katalog serisi", help_text="Model bu seriden seçilir.")
    hali_turu = models.ForeignKey(HaliTuru, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                  verbose_name="halı türü (rota)",
                                  help_text="Boşsa istasyondan geçmez (stoktan doğrudan satış, ör. dana post).")
    stok_turu = models.ForeignKey(DeriTuru, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                  verbose_name="stoktan düşülen tür",
                                  help_text="Adetle satılan ürün onaylanınca bu türün stoğundan (eskiden yeniye) düşülür.")
    sira = models.PositiveIntegerField("liste sırası", default=0)
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["sira", "ad"]
        verbose_name = "ürün fiyatı"
        verbose_name_plural = "fiyat listesi"

    def __str__(self):
        return self.ad

    @property
    def adetle(self):
        return self.birim == "adet"

    @property
    def fiyat_metni(self):
        return para_metni(self.fiyat, "USD") + (" / adet" if self.adetle else " / m²")

    @classmethod
    def dana_post(cls):
        """Stoktan adetle satılan ürün (dana post); listede yoksa None."""
        return cls.objects.filter(birim="adet", aktif=True, stok_turu__isnull=False).order_by("sira", "pk").first()


class Paket(models.Model):
    """🎁 Fuar paketi (2026-12-22): Eko / Premium / Exclusive. Fiyat kalemlerden (fiyat listesi) − indirim; renkler
    pakette verilir, bayi bunlardan seçer; her kaleme halı resmi yüklenir."""

    ad = models.CharField("paket", max_length=60, unique=True)
    sira = models.PositiveIntegerField("sıra", default=0)
    aktif = models.BooleanField("bayilere açık", default=True)
    indirim = models.DecimalField("paket indirimi (%)", max_digits=5, decimal_places=2, default=Decimal("15"),
                                  validators=[MinValueValidator(SIFIR), MaxValueValidator(Decimal("100"))])
    aciklama = models.CharField("açıklama (formda da yazar)", max_length=200, blank=True,
                                help_text="Ör. KDV hariç · 3 taksit bizden, üstü müşteriye")
    resim = models.FileField("kapak resmi", upload_to="paket/", blank=True, validators=[resim_dogrulayici])

    class Meta:
        ordering = ["sira", "ad"]
        verbose_name = "paket"
        verbose_name_plural = "paketler"

    def __str__(self):
        return self.ad

    @property
    def liste_tutari(self):
        return sum((k.tutar for k in self.kalemler.all()), SIFIR)

    @property
    def indirim_tutari(self):
        return (self.liste_tutari * self.indirim / 100).quantize(Decimal("0.01"))

    @property
    def tutar(self):
        return self.liste_tutari - self.indirim_tutari

    @property
    def hali_sayisi(self):
        return sum(k.adet for k in self.kalemler.all())

    para_liste = property(lambda self: para_metni(self.liste_tutari, "USD"))
    para_tutar = property(lambda self: para_metni(self.tutar, "USD"))
    para_indirim = property(lambda self: para_metni(self.indirim_tutari, "USD"))


class PaketKalemi(models.Model):
    paket = models.ForeignKey(Paket, on_delete=models.CASCADE, related_name="kalemler", verbose_name="paket")
    sira = models.PositiveIntegerField("sıra", default=0)
    urun = models.ForeignKey(UrunFiyati, on_delete=models.PROTECT, related_name="+", verbose_name="ürün")
    katalog_modeli = models.ForeignKey(KatalogModeli, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                       verbose_name="model (isteğe bağlı)")
    en_cm = models.DecimalField("en (cm)", max_digits=7, decimal_places=1, null=True, blank=True, validators=pozitif)
    boy_cm = models.DecimalField("boy (cm)", max_digits=7, decimal_places=1, null=True, blank=True, validators=pozitif)
    adet = models.PositiveIntegerField(default=1)
    renkler = models.CharField("renkler (virgülle)", max_length=300, blank=True,
                               help_text="Ör. Beyaz, Vizon, Kiremit, Gri. Boşsa renk sonra belirlenir.")
    resim = models.FileField("halı resmi", upload_to="paket/", blank=True, validators=[resim_dogrulayici])

    class Meta:
        ordering = ["sira", "pk"]
        verbose_name = "paket kalemi"
        verbose_name_plural = "paket kalemleri"

    def __str__(self):
        return f"{self.paket} · {self.urun}"

    @property
    def adetle(self):
        return self.urun.birim == "adet"

    @property
    def renk_listesi(self):
        return [r.strip() for r in (self.renkler or "").split(",") if r.strip()]

    @property
    def olcu_metni(self):
        if self.adetle or not (self.en_cm and self.boy_cm):
            return ""
        return f"{sayi_metni(self.en_cm)} × {sayi_metni(self.boy_cm)}"

    @property
    def m2(self):
        if self.adetle or not (self.en_cm and self.boy_cm):
            return None
        # halı halı yuvarlanır: toplu siparişte her halı ayrı satır olduğundan paket tutarı satırların toplamıyla aynı kalır
        return (self.en_cm * self.boy_cm / 10000).quantize(Decimal("0.01")) * self.adet

    @property
    def tutar(self):
        miktar = Decimal(self.adet) if self.adetle else (self.m2 or SIFIR)
        return (miktar * self.urun.fiyat).quantize(Decimal("0.01"))

    @property
    def resim_adresi(self):
        if self.resim:
            return self.resim.url
        if self.katalog_modeli_id and self.katalog_modeli.resim:
            return self.katalog_modeli.ortali_kucuk
        # resmi yüklenmemiş kalem: ürünün serisinden bir katalog resmi (2026-12-30; önce 'Resim yüklenecek' yazıyordu)
        ornek = (KatalogModeli.objects.filter(seri_id=self.urun.seri_id, aktif=True, bayiye_acik=True).exclude(resim="").first()
                 if self.urun.seri_id else None)
        return ornek.ortali_kucuk if ornek else ""

    def yuvalar(self):
        """Her halı için renk yuvası: [(no, varsayılan renk)] — verilen renkler sırayla, kalanı boş (sonra belirlenir)."""
        renkler = self.renk_listesi
        if self.adetle:
            return [(1, renkler[0] if renkler else "karışık")]
        return [(i + 1, renkler[i] if i < len(renkler) else "") for i in range(self.adet)]


class TopluSiparis(OdemeSekli):
    DURUM = [("onay", "Onay bekliyor"), ("odeme", "Ödeme bekleniyor"), ("acik", "Üretimde"), ("sevk", "Sevk edildi"),
             ("iptal", "İptal")]
    no = models.CharField("toplu sipariş no", max_length=20, unique=True, blank=True)
    musteri = models.ForeignKey(Musteri, on_delete=models.PROTECT, related_name="toplu_siparisler",
                                verbose_name="müşteri / bayi")
    alici = models.CharField("müşteri adı", max_length=120, blank=True,
                             help_text="Bayinin kendi müşterisi (isteğe bağlı).")
    adres = models.CharField("teslim adresi", max_length=300, blank=True)
    tarih = models.DateField(default=timezone.localdate)
    olusturma = models.DateTimeField("kayıt zamanı", default=timezone.now, editable=False)
    olusturan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    bayiden = models.BooleanField("bayi gönderdi", default=False)
    paket = models.CharField("paket", max_length=60, blank=True)
    teslim_tarihi = models.DateField("teslim tarihi")
    durum = models.CharField(max_length=6, choices=DURUM, default="onay")
    para_birimi = models.CharField("para birimi", max_length=3, choices=Siparis.PARA_BIRIMLERI, default="USD")
    indirim = models.DecimalField("indirim (%)", max_digits=5, decimal_places=2, default=SIFIR,
                                  validators=[MinValueValidator(SIFIR), MaxValueValidator(Decimal("100"))])
    on_odeme = models.DecimalField("istenen ön ödeme", max_digits=12, decimal_places=2, null=True, blank=True,
                                   validators=pozitif, help_text="Boşsa tutarın tamamı istenir.")
    notlar = models.TextField(blank=True)
    sevk_bilgisi = models.CharField("kargo / plaka", max_length=200, blank=True)
    sevk_tarihi = models.DateField("sevk tarihi", null=True, blank=True)

    class Meta:
        ordering = ["-olusturma"]
        verbose_name = "toplu sipariş"
        verbose_name_plural = "toplu siparişler"

    def __str__(self):
        return f"{self.no} – {self.musteri}"

    def save(self, *args, **kwargs):
        if not self.no:
            self.no = sonraki_numara(TopluSiparis, "no", "TS")
        super().save(*args, **kwargs)

    # sipariş formu ve şablonlar Siparis ile aynı adları kullanır
    @property
    def siparis_no(self):
        return self.no

    @property
    def form_satirlari(self):
        return self.gecerli_satirlar

    @property
    def gecerli_satirlar(self):
        """Tek tek iptal edilen halılar tutara, sayıya ve forma girmez (2026-12-23); bütünü iptal siparişte hepsi durur."""
        hazir = "satirlar" in getattr(self, "_prefetched_objects_cache", {})
        satirlar = list(self.satirlar.all() if hazir else self.satirlar.select_related("urun", "siparis", "katalog_modeli"))
        return satirlar if self.durum == "iptal" else [s for s in satirlar if not s.iptal_mi]

    @property
    def ara_toplam(self):
        return sum((s.tutar for s in self.gecerli_satirlar), SIFIR)

    @property
    def fazla_odenen(self):
        return max(SIFIR, self.odenen - self.tutar) if self.tutar else SIFIR

    para_fazla = property(lambda self: self.para(self.fazla_odenen))

    @property
    def ek_urunler(self):
        """Pakete eklenen ürünler (indirimsiz, liste fiyatından)."""
        return [s for s in self.gecerli_satirlar if s.ek]

    @property
    def paket_satirlari(self):
        return [s for s in self.gecerli_satirlar if not s.ek]

    @property
    def indirim_tutari(self):
        """İndirim pakete eklenen ürünlere uygulanmaz (kullanıcı 2026-12-23); paketsiz siparişte hepsine."""
        indirimli = sum((s.tutar for s in self.gecerli_satirlar if not s.ek), SIFIR)
        return (indirimli * (self.indirim or SIFIR) / 100).quantize(Decimal("0.01"))

    @property
    def tutar(self):
        return self.ara_toplam - self.indirim_tutari

    @property
    def odenen(self):
        return sum((o.tutar for o in self.odemeler.all()), SIFIR) if self.pk else SIFIR

    @property
    def istenen_odeme(self):
        if not self.tutar:
            return None
        return min(self.on_odeme, self.tutar) if self.on_odeme else self.tutar

    @property
    def kalan(self):
        return max(SIFIR, self.tutar - self.odenen) if self.tutar else None

    @property
    def odeme_tamam(self):
        istenen = self.istenen_odeme
        return istenen is not None and self.odenen >= istenen

    @property
    def odeme_onerisi(self):
        """'💰 Ödeme al' penceresine önerilen tutar: ödeme bekleniyorsa istenenden kalan, yoksa tutardan kalan."""
        istenen = self.istenen_odeme
        deger = (istenen - self.odenen) if self.durum == "odeme" and istenen else self.kalan
        return deger if deger and deger > 0 else None

    def para(self, deger):
        return para_metni(deger, self.para_birimi)

    para_tutar = property(lambda self: self.para(self.tutar))
    para_ara_toplam = property(lambda self: self.para(self.ara_toplam))
    para_indirim = property(lambda self: self.para(self.indirim_tutari))
    para_on_odeme = property(lambda self: self.para(self.on_odeme))
    para_odenen = property(lambda self: self.para(self.odenen))
    para_kalan = property(lambda self: self.para(self.kalan))
    para_istenen = property(lambda self: self.para(self.istenen_odeme))

    @property
    def hali_sayisi(self):
        return sum(s.adet for s in self.gecerli_satirlar)

    @property
    def ozet_metni(self):
        """Ör. 'Rono ×7, Bienca ×7, Dana post ×5'."""
        sayac = {}
        for s in self.gecerli_satirlar:
            sayac[s.urun.ad] = sayac.get(s.urun.ad, 0) + s.adet
        return ", ".join(f"{ad} ×{n}" if n > 1 else ad for ad, n in sayac.items())

    def durumu_yenile(self):
        """Halılar tek tek iptal edilince (2026-12-23): hepsi iptalse toplu sipariş de iptal, kalanların hepsi gittiyse sevk;
        bir halının sevki geri alınınca yeniden açık (2026-12-30)."""
        kalan = set(self.siparisler.exclude(durum="iptal").values_list("durum", flat=True))
        yeni = self.durum
        if not kalan:
            yeni = "iptal"
        elif self.durum == "acik" and kalan == {"sevk"}:
            yeni = "sevk"
        elif self.durum == "sevk" and kalan - {"sevk", "tamirde"}:
            yeni = "acik"
        if yeni != self.durum:
            self.durum = yeni
            self.save(update_fields=["durum"])

    def acik_siparisler(self):
        return [s for s in self.siparisler.all() if s.durum != "iptal"]

    @property
    def hazir_mi(self):
        """Bütün halılar bitti (sevke hazır)."""
        siparisler = self.acik_siparisler()
        return bool(siparisler) and all(s.durum in ("tamamlandi", "sevk") for s in siparisler)


class TopluSatir(models.Model):
    """Toplu siparişin bir satırı: ürün, model, renk, ölçü, adet, fiyat. Kendi siparişi (SP-…) vardır."""

    toplu = models.ForeignKey(TopluSiparis, on_delete=models.CASCADE, related_name="satirlar", verbose_name="toplu sipariş")
    sira = models.PositiveIntegerField(default=1)
    urun = models.ForeignKey(UrunFiyati, on_delete=models.PROTECT, related_name="+", verbose_name="ürün")
    katalog_modeli = models.ForeignKey(KatalogModeli, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                                       verbose_name="model")
    renk_notu = models.CharField("renk", max_length=100, blank=True)
    aciklama_notu = models.CharField("açıklama", max_length=150, blank=True,
                                     help_text="Ör. şerit model, oval, lazer kesim (kâğıt fişteki açıklama).")
    en_cm = models.DecimalField("en (cm)", max_digits=7, decimal_places=1, null=True, blank=True, validators=pozitif)
    boy_cm = models.DecimalField("boy (cm)", max_digits=7, decimal_places=1, null=True, blank=True, validators=pozitif)
    adet = models.PositiveIntegerField(default=1)
    birim_fiyat = models.DecimalField("birim fiyat", max_digits=10, decimal_places=2, validators=pozitif)
    ek = models.BooleanField("pakete ek ürün", default=False, help_text="Paketin dışında eklendi; paket indirimi uygulanmaz.")
    siparis = models.OneToOneField(Siparis, on_delete=models.SET_NULL, null=True, blank=True, related_name="toplu_satir")
    # 2026-12-23: adetle satılan üründe (dana post) istenen kalite; boşsa fark etmez, düşerken ofis seçer
    kalite = models.CharField(max_length=1, choices=Siparis.KALITELER, blank=True)

    class Meta:
        ordering = ["sira", "pk"]
        verbose_name = "toplu sipariş satırı"
        verbose_name_plural = "toplu sipariş satırları"

    def __str__(self):
        return f"{self.toplu.no} · {self.aciklama}"

    @property
    def adetle(self):
        return self.urun.birim == "adet"

    @property
    def post_urunu(self):
        return self.urun

    @property
    def satis_bilgisi(self):
        """Stok satış fişine yazılanlar."""
        return {"musteri": self.toplu.musteri, "toplu_satir": self, "aciklama": " · ".join(
            p for p in (self.toplu.no, self.siparis.siparis_no if self.siparis_id else "", self.aciklama) if p)[:200]}

    @property
    def m2(self):
        if self.adetle or not (self.en_cm and self.boy_cm):
            return None
        return (self.en_cm * self.boy_cm * self.adet / 10000).quantize(Decimal("0.01"))

    @property
    def tutar(self):
        miktar = Decimal(self.adet) if self.adetle else (self.m2 or SIFIR)
        return (miktar * self.birim_fiyat).quantize(Decimal("0.01"))

    @property
    def olcu_metni(self):
        if self.adetle or not (self.en_cm and self.boy_cm):
            return ""
        return f"{sayi_metni(self.en_cm)} × {sayi_metni(self.boy_cm)}"

    @property
    def aciklama(self):
        return " · ".join(p for p in (self.urun.ad, self.katalog_modeli.kod if self.katalog_modeli_id else "",
                                      self.renk_notu, self.kalite_metni, self.aciklama_notu) if p)

    @property
    def kalite_metni(self):
        return "" if "kalite" in f"{self.renk_notu} {self.aciklama_notu}".lower() else self.get_kalite_display()

    @property
    def stok_fisleri(self):
        """Bu satır için stoktan düşülen (iptal edilmemiş) satış fişleri."""
        return [f for f in self.stok_satislari.all() if not f.iptal]

    @property
    def iptal_mi(self):
        return self.siparis_id is not None and self.siparis.durum == "iptal"

    @property
    def stok_eksik(self):
        """Stoktan henüz düşülmemiş adet (yalnız stoğu tutulan, adetle satılan ürün). Fiş iptal edilirse yine beklemeye geçer."""
        if not self.adetle or not self.urun.stok_turu_id or self.iptal_mi:
            return 0
        return max(0, self.adet - sum(f.toplam_adet for f in self.stok_fisleri))


class TopluFisi(models.Model):
    """📷 Toplu siparişin çıktığı kâğıt fişin fotoğrafı (2026-12-23). Yalnız ofis görür; bayi görmez."""

    EN_COK = 3
    toplu = models.ForeignKey(TopluSiparis, on_delete=models.CASCADE, related_name="fisler", verbose_name="toplu sipariş")
    resim = models.ImageField(upload_to="fis/")
    eklenme = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["pk"]
        verbose_name = "sipariş fişi fotoğrafı"
        verbose_name_plural = "sipariş fişi fotoğrafları"

    def __str__(self):
        return f"{self.toplu.no} fişi"


class TopluOdeme(models.Model):
    toplu = models.ForeignKey(TopluSiparis, on_delete=models.CASCADE, related_name="odemeler", verbose_name="toplu sipariş")
    tutar = models.DecimalField("tutar", max_digits=12, decimal_places=2, validators=pozitif)
    yontem = models.CharField("ödeme şekli", max_length=8, choices=SiparisOdemesi.YONTEMLER, default="havale")
    tarih = models.DateField("tarih", default=timezone.localdate)
    cek_no = models.CharField("çek / senet no", max_length=40, blank=True)
    cek_vade = models.DateField("vade", null=True, blank=True)
    aciklama = models.CharField("not", max_length=200, blank=True)
    giren = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    olusturma = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["tarih", "pk"]
        verbose_name = "toplu sipariş ödemesi"
        verbose_name_plural = "toplu sipariş ödemeleri"

    @property
    def para_metni(self):
        return para_metni(self.tutar, self.toplu.para_birimi)


class Duyuru(models.Model):
    """📣 Bayilere duyuru (2026-12-22, fuar): bütün bayilere mesaj + telefon bildirimi, bayi ana sayfasında bant,
    ofise bayi bayi WhatsApp bağlantıları. İsteğe bağlı PDF (girişsiz bağlantıyla da açılır) ve resim."""

    BAGLANTILAR = [("", "Bağlantı yok"), ("paketler", "🎁 Fuar paketleri"), ("toplu", "📦 Toplu sipariş"),
                   ("siparis", "🛒 Sipariş ver")]
    baslik = models.CharField("başlık", max_length=120)
    metin = models.TextField("yazı", max_length=1500)
    baglanti = models.CharField("düğme", max_length=10, choices=BAGLANTILAR, blank=True, default="paketler")
    dosya = models.FileField("PDF (isteğe bağlı)", upload_to="duyuru/", blank=True,
                             validators=[FileExtensionValidator(["pdf"], "Yalnız PDF yükleyin.")])
    resim = models.FileField("resim (isteğe bağlı)", upload_to="duyuru/", blank=True, validators=[resim_dogrulayici])
    anahtar = models.CharField(max_length=32, unique=True, editable=False)
    bitis = models.DateField("bantta görünür (son gün)")
    olusturan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    olusturma = models.DateTimeField(default=timezone.now, editable=False)
    gonderilen = models.PositiveIntegerField("gönderilen bayi", default=0)

    class Meta:
        ordering = ["-olusturma"]
        verbose_name = "duyuru"
        verbose_name_plural = "duyurular"

    def __str__(self):
        return self.baslik

    def save(self, *args, **kwargs):
        if not self.anahtar:
            import secrets
            self.anahtar = secrets.token_urlsafe(12)
        super().save(*args, **kwargs)

    @property
    def gecerli(self):
        return self.bitis >= timezone.localdate()


# --- Üretim -------------------------------------------------------------------


class SiparisFotografi(models.Model):
    """Müşterinin gönderdiği ürün fotoğrafı (WhatsApp vb.). Ofis yükler; iş bitene kadar istasyonlarda görünür."""

    EN_COK = 4  # bayi 3 fotoğraf + boyanmış tasarım fotoğrafı
    siparis = models.ForeignKey(Siparis, on_delete=models.CASCADE, related_name="fotograflar", verbose_name="sipariş")
    resim = models.FileField(upload_to="siparis/%Y/%m/", validators=[resim_dogrulayici])
    olusturma = models.DateTimeField("yüklenme", default=timezone.now, editable=False)
    kucultuldu = models.BooleanField("arşiv için küçültüldü", default=False)

    class Meta:
        ordering = ["olusturma", "pk"]
        verbose_name = "sipariş fotoğrafı"
        verbose_name_plural = "sipariş fotoğrafları"

    def __str__(self):
        return f"{self.siparis.siparis_no} fotoğrafı"

class UretimLotu(models.Model):
    DURUM = [
        ("bekliyor", "Sıradaki aşamayı bekliyor"),
        ("islemde", "İşlemde"),
        ("tamamlandi", "Tamamlandı"),
        ("iptal", "İptal"),
    ]

    lot_no = models.CharField("iş no", max_length=20, unique=True, blank=True)
    siparis = models.ForeignKey(
        Siparis, on_delete=models.SET_NULL, null=True, blank=True, related_name="lotlar", verbose_name="sipariş"
    )
    kalem = models.ForeignKey(SiparisKalemi, on_delete=models.SET_NULL, null=True, blank=True, related_name="lotlar",
                              verbose_name="ölçü satırı")
    adet = models.PositiveIntegerField("halı adedi", default=1,
                                       help_text="Bu işte birlikte giden halı sayısı; bitenler ayrı işe bölünüp geçer.")
    ana_lot = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="bolunenler",
                                verbose_name="bölündüğü iş")
    # 2026-12-25: rota değişmeden önce başlamış iş kendi sırasıyla biter [[adım, istasyon], …]; boşsa halı türünün rotası
    ozel_rota = models.JSONField("işin kendi rotası", null=True, blank=True, editable=False)
    tur = models.CharField("iş türü", max_length=8, choices=[("uretim", "Üretim"), ("tamir", "Tamir / iade")],
                           default="uretim")
    olusturma = models.DateTimeField("oluşturma", default=timezone.now)
    baslangic_kg = models.DecimalField("başlangıç kg", max_digits=10, decimal_places=2, validators=pozitif)
    baslangic_m2 = models.DecimalField("başlangıç m²", max_digits=10, decimal_places=2, validators=pozitif)
    mevcut_kg = models.DecimalField("mevcut kg", max_digits=10, decimal_places=2, blank=True, null=True)
    mevcut_m2 = models.DecimalField("mevcut m²", max_digits=10, decimal_places=2, blank=True, null=True)
    son_asama = models.ForeignKey(
        Asama, on_delete=models.PROTECT, null=True, blank=True, verbose_name="son aşama",
        help_text="Lotun en son işlem gördüğü aşama.",
    )
    durum = models.CharField(max_length=12, choices=DURUM, default="bekliyor")
    eski_stok_turu = models.ForeignKey(
        DeriTuru, on_delete=models.PROTECT, null=True, blank=True, verbose_name="etiketsiz eski stok türü",
        help_text="Geçiş döneminde stok etiketi olmadan, eski stoktan başlatılan işlerde.",
    )
    notlar = models.TextField(blank=True)

    class Meta:
        ordering = ["-olusturma"]
        verbose_name = "iş"
        verbose_name_plural = "işler"

    def __str__(self):
        return self.lot_no

    def save(self, *args, **kwargs):
        if not self.lot_no:
            self.lot_no = sonraki_numara(UretimLotu, "lot_no", "IS")
        if self.mevcut_kg is None:
            self.mevcut_kg = self.baslangic_kg
        if self.mevcut_m2 is None:
            self.mevcut_m2 = self.baslangic_m2
        super().save(*args, **kwargs)
        # Tamamlanmış bir siparişe bitmemiş lot eklenirse sipariş yeniden üretime döner (tamir işi hariç).
        if self.siparis_id and self.durum not in ("tamamlandi", "iptal") and self.tur != "tamir":
            Siparis.objects.filter(pk=self.siparis_id, durum="tamamlandi").update(durum="uretimde")

    @property
    def kaynak_listesi(self):
        """Malzemenin alındığı stok lotları, ör. 'BNN-2026-0001, BNN-2026-0004'; etiketsiz eski stok da yazılır."""
        parcalar = [k.ham_deri.lot_no for k in self.kaynaklar.all()]
        if self.eski_stok_turu_id:
            parcalar.append(f"Eski stok ({self.eski_stok_turu})")
        return ", ".join(parcalar)

    def rota(self):
        """İşin istasyon sırası: tamir işinde ofisin seçtikleri, yoksa halı türünün rotası."""
        if self.tur == "tamir":
            kayit = TamirKaydi.objects.filter(lot=self).first()
            if kayit is not None:
                istasyonlar = list(kayit.istasyonlar.order_by("sira"))
                if kayit.adimlar:
                    bul = {a.pk: a for a in istasyonlar}
                    return [(s, bul[pk]) for s, pk in kayit.adimlar if pk in bul]
                return [(i, a) for i, a in enumerate(istasyonlar, 1)]
        if self.ozel_rota:
            bul = Asama.objects.filter(aktif=True).in_bulk([pk for _, pk in self.ozel_rota])
            return [(sira, bul[pk]) for sira, pk in self.ozel_rota if pk in bul]
        hazir = getattr(self, "_rota", None)  # istasyon ekranı bütün rotaları bir kez okur (uyarilar.rota_haritasi)
        if hazir is not None:
            return list(hazir)
        return rota_adimlari(self.siparis.hali_turu_id if self.siparis_id else None)

    def asama_sonrasi(self, asama):
        """Bu iş için verilen istasyondan sonra gelecek istasyon(lar); boş liste: iş biter."""
        return sonraki_asamalar(self.rota(), asama)

    @property
    def siradaki_asamalar(self):
        """Sıradaki istasyon(lar); Biye / Lanfel / Kenar dikişi gibi seçeneklerde siparişin kenarına uyan (2026-12-23)."""
        if self.durum in ("tamamlandi", "iptal"):
            return []
        from .uyarilar import kenara_gore

        return kenara_gore(self.asama_sonrasi(self.son_asama), self.siparis)

    @property
    def siradaki_asama(self):
        sonrakiler = self.siradaki_asamalar
        return sonrakiler[0] if sonrakiler else None

    @property
    def siradaki_metni(self):
        return " / ".join(a.ad for a in self.siradaki_asamalar)

    @property
    def konum_metni(self):
        """İşin şu an nerede olduğu: 'Zig-zag bekliyor', 'Biye – çalışılıyor (Ahmet, 2 sa)', 'Bitti'."""
        if self.durum == "tamamlandi":
            return "✓ Bitti"
        if self.durum == "iptal":
            return "İptal"
        if self.durum == "islemde":
            islem = self.acik_islem
            if islem is not None:
                from .uyarilar import sure_metni
                return f"🔧 {islem.asama.ad} – çalışılıyor ({islem.personel}, {sure_metni(timezone.now() - islem.baslangic)})"
            return f"🔧 {self.son_asama.ad if self.son_asama else ''} – çalışılıyor"
        sirada = self.siradaki_metni
        return f"⏳ {sirada} bekliyor" if sirada else "⏳ Bekliyor"

    @property
    def acik_islem(self):
        return self.islemler.filter(bitis__isnull=True).first()

    def olcu_satirlari(self):
        """Bu işteki halılar ölçü ölçü: [(ölçü satırı, adet)]. Yeni işler bütün ölçüleri tek işte taşır
        (LotOlcusu); eski işler tek ölçü satırına bağlıdır."""
        satirlar = [(o.kalem, o.adet) for o in self.olculer.all() if o.adet]
        if satirlar:
            return sorted(satirlar, key=lambda s: (s[0].sira, s[0].pk))
        if self.kalem_id:
            return [(self.kalem, self.adet)]
        return []

    @property
    def olcu_var(self):
        return bool(self.olcu_satirlari())

    @property
    def net_m2(self):
        """İşteki halıların toplam net m²'si (ölçülerden); ölçü yoksa None."""
        satirlar = self.olcu_satirlari()
        if not satirlar:
            return None
        return sum((k.tek_m2 * a for k, a in satirlar), SIFIR)

    @property
    def olcu_metni(self):
        """Bu işin ölçüsü: '160 × 230 cm ×2' ya da birden çok ölçüde '160 × 230 ×2 · 200 × 300 cm'; yoksa siparişten."""
        satirlar = self.olcu_satirlari()
        sekil = self.siparis.sekil if satirlar and self.siparis_id else ""
        if len(satirlar) > 1:
            return " · ".join(sekilli_olcu(sekil, k.en_cm, k.boy_cm) + (f" ×{a}" if a > 1 else "")
                              for k, a in satirlar) + " cm"
        if satirlar:
            k, a = satirlar[0]
            return sekilli_olcu(sekil, k.en_cm, k.boy_cm) + " cm" + (f" ×{a}" if a > 1 else "")
        return self.siparis.olcu_metni if self.siparis_id else ""

    @property
    def toplam_fire_kg(self):
        return self.baslangic_kg - (self.mevcut_kg or SIFIR)

    @property
    def toplam_fire_m2(self):
        return self.baslangic_m2 - (self.mevcut_m2 or SIFIR)


class LotOlcusu(models.Model):
    """Bir işte hangi ölçüden kaç halı olduğu: aynı modelin bütün ölçüleri tek işte (iş emrinde) gider."""

    lot = models.ForeignKey(UretimLotu, on_delete=models.CASCADE, related_name="olculer", verbose_name="iş")
    kalem = models.ForeignKey(SiparisKalemi, on_delete=models.CASCADE, related_name="lot_olculeri",
                              verbose_name="ölçü satırı")
    adet = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["kalem__sira", "pk"]
        verbose_name = "işteki ölçü"
        verbose_name_plural = "işteki ölçüler"
        constraints = [models.UniqueConstraint(fields=["lot", "kalem"], name="is_basina_olcu_tek")]

    def __str__(self):
        return f"{self.lot} – {self.kalem.olcu_metni(cm=False)} ×{self.adet}"


class LotKaynagi(models.Model):
    """Bir işe hangi stok lotundan ne kadar malzeme alındığı."""

    uretim_lotu = models.ForeignKey(UretimLotu, on_delete=models.CASCADE, related_name="kaynaklar", verbose_name="iş")
    ham_deri = models.ForeignKey(
        HamDeriGirisi, on_delete=models.PROTECT, related_name="cikislar", verbose_name="stok lotu"
    )
    kg = models.DecimalField(max_digits=10, decimal_places=2, validators=pozitif)
    m2 = models.DecimalField("m²", max_digits=10, decimal_places=2, validators=pozitif)
    tarih = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["tarih"]
        verbose_name = "malzeme çıkışı"
        verbose_name_plural = "malzeme çıkışları"
        constraints = [models.UniqueConstraint(fields=["uretim_lotu", "ham_deri"], name="is_basina_stok_lotu_tek")]

    def __str__(self):
        return f"{self.ham_deri.lot_no} → {self.uretim_lotu.lot_no}"


class IslemKaydi(models.Model):
    lot = models.ForeignKey(UretimLotu, on_delete=models.CASCADE, related_name="islemler")
    asama = models.ForeignKey(Asama, on_delete=models.PROTECT, verbose_name="aşama")
    makine = models.ForeignKey(Makine, on_delete=models.PROTECT, null=True, blank=True, related_name="islemler")
    personel = models.ForeignKey(Personel, on_delete=models.PROTECT, related_name="islemler")
    bitiren = models.ForeignKey(
        Personel, on_delete=models.PROTECT, null=True, blank=True, related_name="bitirdigi_islemler",
        verbose_name="bitiren personel",
    )
    baslangic = models.DateTimeField("başlangıç", default=timezone.now)
    bitis = models.DateTimeField("bitiş", null=True, blank=True)
    giris_kg = models.DecimalField("giriş kg", max_digits=10, decimal_places=2, validators=pozitif)
    giris_m2 = models.DecimalField("giriş m²", max_digits=10, decimal_places=2, validators=pozitif)
    cikis_kg = models.DecimalField("çıkış kg", max_digits=10, decimal_places=2, null=True, blank=True, validators=pozitif)
    cikis_m2 = models.DecimalField("çıkış m²", max_digits=10, decimal_places=2, null=True, blank=True, validators=pozitif)
    giris_en_cm = models.DecimalField("giren en (cm)", max_digits=7, decimal_places=1, null=True, blank=True)
    giris_boy_cm = models.DecimalField("giren boy (cm)", max_digits=7, decimal_places=1, null=True, blank=True)
    hali_adedi = models.PositiveIntegerField("bitirilen halı", null=True, blank=True,
                                             help_text="İş bitirilirken yazılır; iş sonra bölünse de değişmez (raporlar).")
    cikis_en_cm = models.DecimalField("çıkan en (cm)", max_digits=7, decimal_places=1, null=True, blank=True)
    cikis_boy_cm = models.DecimalField("çıkan boy (cm)", max_digits=7, decimal_places=1, null=True, blank=True)
    aciklama = models.TextField("açıklama", blank=True)
    stok_dusumu = models.JSONField("bitirirken stoktan düşülen", default=list, blank=True,
                                   help_text="[[stok lotu pk, m²], …] – yönetici bitirmeyi geri alırsa stoğa döner.")

    class Meta:
        ordering = ["-baslangic"]
        verbose_name = "işlem kaydı"
        verbose_name_plural = "işlem kayıtları"
        constraints = [
            models.UniqueConstraint(
                fields=["lot"], condition=models.Q(bitis__isnull=True), name="lot_basina_tek_acik_islem"
            )
        ]

    def __str__(self):
        return f"{self.lot} / {self.asama.ad} / {self.personel}"

    @property
    def tamamlandi(self):
        return self.bitis is not None

    @property
    def fire_kg(self):
        return None if self.cikis_kg is None else self.giris_kg - self.cikis_kg

    @property
    def fire_m2(self):
        return None if self.cikis_m2 is None else self.giris_m2 - self.cikis_m2

    @property
    def fire_yuzde_m2(self):
        if self.fire_m2 is None or not self.giris_m2:
            return None
        return round(self.fire_m2 / self.giris_m2 * 100, 1)

    @property
    def sure(self):
        return (self.bitis or timezone.now()) - self.baslangic


class IsNotu(models.Model):
    """İstasyonda personelin işe düştüğü not (ör. 'kenarda leke vardı'); sonraki istasyonlar ve ofis görür."""

    lot = models.ForeignKey(UretimLotu, on_delete=models.CASCADE, related_name="is_notlari", verbose_name="iş")
    asama = models.ForeignKey(Asama, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="istasyon")
    personel = models.ForeignKey(Personel, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="yazan")
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, verbose_name="hesap")
    metin = models.TextField("not")
    zaman = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["zaman", "pk"]
        verbose_name = "iş notu"
        verbose_name_plural = "iş notları"

    def __str__(self):
        return f"{self.lot.lot_no}: {self.metin[:40]}"

    @property
    def yazan(self):
        if self.personel_id:
            return str(self.personel)
        return self.kullanici.get_username() if self.kullanici_id else ""


# --- Stok düzeltme ve malzemeler ----------------------------------------------


NEDENLER = [
    ("sayim", "Sayım farkı"),
    ("fire", "Fire / bozulma"),
    ("iade", "Tedarikçiye iade"),
    ("diger", "Diğer"),
]


class FasonIsi(models.Model):
    """Fasoncuya preslenmeye giden malzemeler (ör. Keçe + Süet + Rono → 3'lü lamine).

    Gönderilen miktarlar stoktan "fasona gönderildi" düzeltmesiyle düşer; teslim alınınca yeni bir stok lotu açılır.
    """

    DURUMLAR = [("fasonda", "Fasonda"), ("teslim", "Teslim alındı"), ("iptal", "İptal")]

    no = models.CharField("fason no", max_length=20, unique=True, blank=True)
    fasoncu = models.ForeignKey(Tedarikci, on_delete=models.PROTECT, related_name="fason_isleri")
    hedef_tur = models.ForeignKey(DeriTuru, on_delete=models.PROTECT, verbose_name="yapılacak malzeme",
                                  limit_choices_to={"bilesik": True})
    durum = models.CharField(max_length=8, choices=DURUMLAR, default="fasonda")
    gonderim = models.DateTimeField("gönderim", default=timezone.now)
    teslim = models.DateTimeField("teslim", null=True, blank=True)
    gelen_lot = models.ForeignKey(HamDeriGirisi, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="fason_kaynaklari", verbose_name="gelen stok lotu")
    gelen_m2 = models.DecimalField("gelen m²", max_digits=10, decimal_places=2, null=True, blank=True,
                                   help_text="Fasondan gelen miktar (stok kaydı başka gelişlerle büyüyebilir).")
    notlar = models.TextField(blank=True)
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True,
                                  verbose_name="gönderen")

    class Meta:
        ordering = ["-gonderim"]
        verbose_name = "fason işi"
        verbose_name_plural = "fason işleri"

    def __str__(self):
        return f"{self.no} – {self.fasoncu} ({self.hedef_tur})"

    def save(self, *args, **kwargs):
        if not self.no:
            self.no = sonraki_numara(FasonIsi, "no", "FS")
        super().save(*args, **kwargs)

    def gidenler(self):
        """Gönderilen stok lotları ve miktarları (stoktan düşülen pozitif değerlerle)."""
        return [(d.ham_deri, -d.kg, -d.m2) for d in self.gonderimler.select_related("ham_deri__deri_turu")]

    @property
    def giden_kg(self):
        return -(self.gonderimler.aggregate(t=models.Sum("kg"))["t"] or SIFIR)

    @property
    def katman_m2(self):
        """Katman başına ortalama giden m²: üç katman 10'ar m² ise 10 m² lamine beklenir."""
        turler = {}
        for lot, _, m2 in self.gidenler():
            turler[lot.deri_turu_id] = turler.get(lot.deri_turu_id, SIFIR) + m2
        if not turler:
            return SIFIR
        return (sum(turler.values(), SIFIR) / len(turler)).quantize(Decimal("0.01"))

    @property
    def fire_m2(self):
        if self.gelen_lot is None:
            return None
        return self.katman_m2 - (self.gelen_m2 if self.gelen_m2 is not None else self.gelen_lot.m2)

    @property
    def fire_yuzde(self):
        if self.fire_m2 is None or not self.katman_m2:
            return None
        return round(self.fire_m2 / self.katman_m2 * 100, 1)


class DeriSatisi(models.Model):
    """Stoktan deri satışı (satış fişi SF-…): bir fişte birden çok stok lotu; her satır stoktan düşen bir DeriDuzeltme
    (neden 'satis'). İptalde ters kayıt ('satisiptal') eklenir, geçmiş kalır."""

    fis_no = models.CharField("fiş no", max_length=20, unique=True, blank=True)
    musteri = models.ForeignKey(Musteri, on_delete=models.PROTECT, related_name="deri_satislari", verbose_name="müşteri")
    tarih = models.DateField(default=timezone.localdate)
    belge_no = models.CharField("irsaliye / fatura no", max_length=40, blank=True)
    aciklama = models.CharField("not", max_length=300, blank=True)
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                  verbose_name="giren")
    olusturma = models.DateTimeField(default=timezone.now)
    toplu_satir = models.ForeignKey(TopluSatir, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="stok_satislari", verbose_name="toplu sipariş satırı")
    siparis = models.ForeignKey(Siparis, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="stok_satislari", verbose_name="sipariş")
    iptal = models.BooleanField(default=False)
    iptal_eden = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    iptal_zamani = models.DateTimeField(null=True, blank=True)
    iptal_nedeni = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-tarih", "-fis_no"]
        verbose_name = "deri satışı"
        verbose_name_plural = "deri satışları"

    def __str__(self):
        return f"{self.fis_no} – {self.musteri}"

    def save(self, *args, **kwargs):
        if not self.fis_no:
            self.fis_no = sonraki_numara(DeriSatisi, "fis_no", "SF")
        super().save(*args, **kwargs)

    def satirlar(self):
        return self.hareketler.filter(neden="satis").select_related("ham_deri__deri_turu", "ham_deri__tedarikci")

    @property
    def toplam_adet(self):
        return -sum(d.adet for d in self.satirlar())

    @property
    def toplam_m2(self):
        return -sum((d.m2 for d in self.satirlar()), SIFIR)


class DeriDuzeltme(models.Model):
    """Stok lotunun kalan miktarına elle yapılan düzeltme. Eksi: stoktan düşer, artı: stoğa eklenir."""

    ham_deri = models.ForeignKey(HamDeriGirisi, on_delete=models.CASCADE, related_name="duzeltmeler",
                                 verbose_name="stok lotu")
    neden = models.CharField(max_length=10, choices=NEDENLER + [("fason", "Fasona gönderildi"), ("satis", "Satış"),
                                                                ("satisiptal", "Satış iptali")])
    satis = models.ForeignKey(DeriSatisi, on_delete=models.CASCADE, null=True, blank=True, related_name="hareketler",
                              verbose_name="satış fişi")
    adet = models.IntegerField(default=0, help_text="Satışta düşülen deri sayısı (eksi).")
    fason = models.ForeignKey(FasonIsi, on_delete=models.CASCADE, null=True, blank=True, related_name="gonderimler",
                              verbose_name="fason işi")
    kg = models.DecimalField(max_digits=10, decimal_places=2, default=SIFIR)
    m2 = models.DecimalField("m²", max_digits=10, decimal_places=2, default=SIFIR)
    aciklama = models.CharField("açıklama", max_length=200, blank=True)
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True,
                                  verbose_name="giren")
    tarih = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-tarih"]
        verbose_name = "deri stok düzeltmesi"
        verbose_name_plural = "deri stok düzeltmeleri"

    def __str__(self):
        return f"{self.ham_deri.lot_no} {self.get_neden_display()} {self.kg} kg / {self.m2} m²"

    # satış fişinde gösterilen (artı) miktarlar
    @property
    def satilan_adet(self):
        return -self.adet

    @property
    def satilan_m2(self):
        return -self.m2

    @property
    def satilan_kg(self):
        return -self.kg


class Malzeme(models.Model):
    """Deri dışındaki sarf malzemeleri: kimyasal, iplik, astar, yapıştırıcı…"""

    BIRIMLER = [("kg", "kg"), ("lt", "litre"), ("m", "metre"), ("m2", "m²"), ("adet", "adet"), ("makara", "makara")]
    KATEGORILER = [("kimyasal", "Kimyasal"), ("iplik", "İplik"), ("astar", "Astar / taban"),
                   ("yapistirici", "Yapıştırıcı"), ("ambalaj", "Ambalaj"), ("diger", "Diğer")]

    kod = models.CharField(max_length=20, unique=True, blank=True, help_text="Etiketteki kod; boşsa otomatik verilir.")
    ad = models.CharField(max_length=100, unique=True)
    kategori = models.CharField(max_length=12, choices=KATEGORILER, default="diger")
    birim = models.CharField(max_length=6, choices=BIRIMLER, default="kg")
    min_stok = models.DecimalField("en az stok", max_digits=10, decimal_places=2, null=True, blank=True,
                                   help_text="Stok bunun altına düşünce uyarı verilir.")
    aktif = models.BooleanField(default=True)

    class Meta:
        ordering = ["kategori", "ad"]
        verbose_name = "malzeme"
        verbose_name_plural = "malzemeler"

    def __str__(self):
        return f"{self.ad} ({self.get_birim_display()})"

    def save(self, *args, **kwargs):
        if not self.kod:
            self.kod = malzeme_kodu_uret()
        self.kod = self.kod.upper()
        super().save(*args, **kwargs)

    @property
    def lot_no(self):
        """Etiket ve QR adresi için (stok lotlarıyla aynı arayüz)."""
        return self.kod

    @property
    def stok(self):
        return self.hareketler.aggregate(t=models.Sum("miktar"))["t"] or SIFIR

    @property
    def azaldi_mi(self):
        return self.min_stok is not None and self.stok < self.min_stok


def malzeme_kodu_uret():
    son = Malzeme.objects.filter(kod__startswith="MZ-").order_by("-kod").values_list("kod", flat=True).first()
    sira = int(son.split("-")[1]) + 1 if son and son.split("-")[1].isdigit() else 1
    return f"MZ-{sira:04d}"


class MalzemeHareketi(models.Model):
    """Malzeme stoğundaki her değişiklik. Miktar işaretlidir: giriş artı, kullanım/fire eksi."""

    TURLER = [("giris", "Giriş"), ("kullanim", "Üretimde kullanım"), *NEDENLER]

    malzeme = models.ForeignKey(Malzeme, on_delete=models.PROTECT, related_name="hareketler")
    tur = models.CharField("tür", max_length=10, choices=TURLER)
    miktar = models.DecimalField(max_digits=10, decimal_places=2)
    islem = models.ForeignKey("IslemKaydi", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="malzeme_kullanimlari", verbose_name="işlem")
    personel = models.ForeignKey(Personel, on_delete=models.SET_NULL, null=True, blank=True)
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True,
                                  verbose_name="giren")
    tedarikci = models.ForeignKey(Tedarikci, on_delete=models.SET_NULL, null=True, blank=True,
                                  verbose_name="tedarikçi")
    aciklama = models.CharField("açıklama", max_length=200, blank=True)
    tarih = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-tarih"]
        verbose_name = "malzeme hareketi"
        verbose_name_plural = "malzeme hareketleri"

    def __str__(self):
        return f"{self.malzeme.ad} {self.get_tur_display()} {self.miktar}"


# --- Tablet / oturum kayıtları ------------------------------------------------


class OturumKaydi(models.Model):
    """Hangi hesap ne zaman giriş yaptı, çıktı ya da hangi istasyon ekranını açtı."""

    TURLER = [("giris", "Giriş yaptı"), ("cikis", "Çıkış yaptı"), ("istasyon", "İstasyon ekranını açtı")]

    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, verbose_name="hesap")
    kullanici_adi = models.CharField("hesap adı", max_length=150, blank=True)
    tur = models.CharField("olay", max_length=10, choices=TURLER)
    asama = models.ForeignKey(Asama, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="istasyon")
    cihaz = models.CharField(max_length=60, blank=True)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    zaman = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-zaman"]
        verbose_name = "tablet / oturum kaydı"
        verbose_name_plural = "tablet / oturum kayıtları"

    def __str__(self):
        return f"{self.kullanici_adi} {self.get_tur_display()} {self.zaman:%d.%m.%Y %H:%M}"


class HesapAyari(models.Model):
    """Giriş hesabına bağlı ayar: istasyon tableti hangi istasyonun ekranını açar."""

    kullanici = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="hesap_ayari")
    istasyon = models.ForeignKey(Asama, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="istasyon")
    personel = models.ForeignKey(Personel, on_delete=models.SET_NULL, null=True, blank=True, related_name="hesaplar",
                                 verbose_name="hesabın sahibi",
                                 help_text="Kişisel telefon hesabı: işler bu kişiye yazılır, ad ve PIN sorulmaz.")
    musteri = models.ForeignKey(Musteri, on_delete=models.PROTECT, null=True, blank=True, related_name="bayi_hesaplari",
                                verbose_name="bayi (müşteri)",
                                help_text="Bayi hesabı: yalnızca tasarım stüdyosu ve kendi siparişleri.")
    duzeltme_yetkisi = models.BooleanField(
        "düzeltme yetkisi", default=False,
        help_text="Lazer tableti: Lazer / Nakış / Kaplama'da yanlış işlemi geri alır, çift işi ve çift siparişi iptal eder.")

    class Meta:
        verbose_name = "hesap ayarı"
        verbose_name_plural = "hesap ayarları"

    def __str__(self):
        return f"{self.kullanici} → {self.istasyon or '-'}"


class DuzeltmeKaydi(models.Model):
    """Yönetici ya da düzeltme yetkili tabletin yaptığı düzeltme (geri al / iş iptal / sipariş iptal / geri aç)."""

    TURLER = [("geri_al", "İşlem geri alındı"), ("is_iptal", "İş iptal edildi"), ("siparis_iptal", "Sipariş iptal edildi"),
              ("geri_ac", "İptal geri açıldı"), ("toplu_iptal", "Toplu sipariş iptal edildi"), ("silindi", "Tamamen silindi")]
    tur = models.CharField(max_length=14, choices=TURLER)
    lot = models.ForeignKey("UretimLotu", on_delete=models.SET_NULL, null=True, blank=True, related_name="duzeltmeler")
    siparis = models.ForeignKey(Siparis, on_delete=models.SET_NULL, null=True, blank=True, related_name="duzeltmeler")
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True)
    neden = models.CharField(max_length=200, blank=True)
    metin = models.CharField(max_length=300, blank=True)
    veri = models.JSONField(default=dict, blank=True, help_text="Geri açmak için önceki durum ve stok düşümleri.")
    zaman = models.DateTimeField(default=timezone.now)
    geri_acildi = models.BooleanField(default=False)

    class Meta:
        ordering = ["-zaman", "-pk"]
        verbose_name = "düzeltme kaydı"
        verbose_name_plural = "düzeltme kayıtları"

    def __str__(self):
        return f"{self.get_tur_display()} · {self.zaman:%d.%m.%Y %H:%M}"


def hesap_duzeltme_yetkili(kullanici):
    if not getattr(kullanici, "is_authenticated", False):
        return False
    if kullanici.is_superuser:
        return True
    return HesapAyari.objects.filter(kullanici=kullanici, duzeltme_yetkisi=True).exists()


def hesap_istasyonu(kullanici):
    """Hesaba bağlı (aktif) istasyon; yoksa None."""
    if not getattr(kullanici, "is_authenticated", False):
        return None
    ayar = HesapAyari.objects.filter(kullanici=kullanici, istasyon__aktif=True).select_related("istasyon").first()
    return ayar.istasyon if ayar else None


def hesap_personeli(kullanici):
    """Kişisel hesabın sahibi olan (aktif) personel; ortak tablet ya da eşleşmemiş hesapsa None."""
    if not getattr(kullanici, "is_authenticated", False):
        return None
    ayar = HesapAyari.objects.filter(kullanici=kullanici, personel__aktif=True).select_related("personel").first()
    return ayar.personel if ayar else None


def hesap_bayisi(kullanici):
    """Bayi hesabının bağlı olduğu müşteri; bayi değilse None."""
    if not getattr(kullanici, "is_authenticated", False) or kullanici.is_staff:
        return None
    ayar = HesapAyari.objects.filter(kullanici=kullanici, musteri__isnull=False).select_related("musteri").first()
    return ayar.musteri if ayar else None


class ShowroomSecimi(models.Model):
    """Showroom → Seçimim (2026-12-01): müşterinin beğendiği tasarım ya da model. Sunucuda, 30 gün sonra silinir
    (kvkk.imha). Bayi 'Siparişe çevir' ile sipariş verir; müşteri gönderemez. Favori (bayi katalogdaki ♡) de buradadır."""

    TURLER = [("tasarim", "Tasarım"), ("model", "Katalog modeli")]
    SAKLAMA_GUN = 30

    musteri = models.ForeignKey(Musteri, on_delete=models.CASCADE, related_name="secimler", verbose_name="bayi")
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    tur = models.CharField(max_length=10, choices=TURLER)
    kod = models.CharField("model kodu", max_length=20, blank=True)
    veri = models.JSONField("tasarım / seçim değerleri", default=dict, blank=True)
    kisa_not = models.CharField("not", max_length=120, blank=True,
                            help_text="İsteğe bağlı kısa not (ör. 'salon'); 30 gün sonra seçimle birlikte silinir.")
    olusturma = models.DateTimeField(default=timezone.now)
    guncelleme = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-guncelleme", "-pk"]
        verbose_name = "showroom seçimi"
        verbose_name_plural = "showroom seçimleri"

    def __str__(self):
        return f"{self.musteri} · {self.kod or 'tasarım'}"


class SiparisMesaji(models.Model):
    """Sipariş üstüne bayi ↔ atölye yazışması (2026-12-01, 'mesaj kutusu'). Ofis sipariş sayfasından cevaplar."""

    # siparis boşsa siparişe bağlı olmayan genel mesaj (2026-12-03); musteri her zaman dolu (hangi bayiyle yazışma)
    siparis = models.ForeignKey("Siparis", on_delete=models.CASCADE, related_name="mesajlar", null=True, blank=True)
    musteri = models.ForeignKey(Musteri, on_delete=models.CASCADE, related_name="bayi_mesajlari", null=True, blank=True,
                                verbose_name="bayi")
    yazan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    bayiden = models.BooleanField(default=True)
    metin = models.TextField(max_length=1000, blank=True)
    foto = models.ImageField(upload_to="bmesaj/%Y/%m/", blank=True)
    zaman = models.DateTimeField(default=timezone.now)
    okundu = models.BooleanField("karşı taraf okudu", default=False)

    class Meta:
        ordering = ["zaman", "pk"]
        verbose_name = "sipariş mesajı"
        verbose_name_plural = "sipariş mesajları"

    def __str__(self):
        return f"{self.siparis or self.musteri} · {'bayi' if self.bayiden else 'atölye'}"

    def save(self, *args, **kwargs):
        if self.musteri_id is None and self.siparis_id:
            self.musteri_id = self.siparis.musteri_id
        super().save(*args, **kwargs)


class Tasarim(models.Model):
    """Bayinin tasarım stüdyosunda hazırladığı halı. Ofis onaylayınca siparişe dönüşür."""

    DURUMLAR = [("gonderildi", "Onay bekliyor"), ("onaylandi", "Onaylandı"), ("reddedildi", "Reddedildi")]
    # Tasarım gönderilince "Onay bekliyor" durumunda bir sipariş açılır; onay / ret siparişin sayfasından yapılır.

    no = models.CharField("tasarım no", max_length=20, unique=True, blank=True)
    musteri = models.ForeignKey(Musteri, on_delete=models.PROTECT, related_name="tasarimlar", verbose_name="bayi")
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True)
    olusturma = models.DateTimeField(default=timezone.now)
    durum = models.CharField(max_length=10, choices=DURUMLAR, default="gonderildi")
    veri = models.JSONField("tasarım", default=dict)
    adet = models.PositiveIntegerField(default=1)
    istenen_tarih = models.DateField("istenen teslim", null=True, blank=True)
    notlar = models.TextField("bayinin notu", blank=True)
    ofis_notu = models.TextField("ofisin notu", blank=True)
    siparis = models.OneToOneField(Siparis, on_delete=models.SET_NULL, null=True, blank=True, related_name="tasarim")

    class Meta:
        ordering = ["-olusturma"]
        verbose_name = "tasarım"
        verbose_name_plural = "tasarımlar"

    def __str__(self):
        return f"{self.no} – {self.musteri}"

    def save(self, *args, **kwargs):
        if not self.no:
            self.no = sonraki_numara(Tasarim, "no", "TS")
        super().save(*args, **kwargs)

    @property
    def ozet(self):
        from .tasarim_views import tasarim_ozet
        return tasarim_ozet(self.veri)


class TamirKaydi(models.Model):
    """İade, tamir, düzeltme: ofis açar (biten / sevk edilen siparişte) ya da istasyon (2026-12-22'den her istasyon)
    kendi istasyonunda açar (müşteriden dönen ya da üretimde fark edilen hata). Bayi görmez; stoğa giriş yok."""

    NEDENLER = [("iade", "Müşteri iadesi"), ("tamir", "Tamir"), ("duzeltme", "Düzeltme"), ("garanti", "Garanti"),
                ("uretim", "Üretimde fark edildi")]
    no = models.CharField("tamir no", max_length=20, unique=True, blank=True)
    siparis = models.ForeignKey(Siparis, on_delete=models.CASCADE, related_name="tamirler", verbose_name="sipariş")
    kaynak_lot = models.ForeignKey(UretimLotu, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                   verbose_name="hangi halı (iş)")
    lot = models.OneToOneField(UretimLotu, on_delete=models.SET_NULL, null=True, blank=True, related_name="tamir_kaydi",
                               verbose_name="tamir işi")
    neden = models.CharField(max_length=10, choices=NEDENLER)
    aciklama = models.TextField("açıklama", blank=True)
    foto = models.FileField("fotoğraf", upload_to="tamir/%Y/%m/", blank=True, validators=[resim_dogrulayici])
    istasyonlar = models.ManyToManyField(Asama, related_name="tamirler", verbose_name="geçeceği istasyonlar")
    # İstasyonun açtığı tamirde geçiş sırası [[adım, istasyon pk], …]: aynı adımdaki istasyonlar (ör. Lazer
    # kesim 1 / 2) birbirinin yerine geçer. Boşsa istasyonlar sırayla tek tek (ofisin seçtiği tamir) (2026-12-22).
    adimlar = models.JSONField("rota adımları", default=list, blank=True)
    hata_asama = models.ForeignKey(Asama, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                   verbose_name="hata hangi istasyonda")
    hata_personel = models.ForeignKey(Personel, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                      verbose_name="hata kimin")
    onceki_durum = models.CharField(max_length=12, blank=True)
    kullanici = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, verbose_name="açan")
    tarih = models.DateTimeField(default=timezone.now)
    bitis = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-tarih"]
        verbose_name = "tamir / iade"
        verbose_name_plural = "tamir / iade kayıtları"

    def __str__(self):
        return f"{self.no} – {self.siparis.siparis_no}"

    def save(self, *args, **kwargs):
        if not self.no:
            self.no = sonraki_numara(TamirKaydi, "no", "TM")
        super().save(*args, **kwargs)


class BayiDavet(models.Model):
    """Bayiye WhatsApp'tan gönderilen tek kullanımlık davet. 2026-12-11'den: 6 haneli **kod** (mesajda mağaza
    bağlantıları + kod; bayi uygulamada "Davet kodum var" → kendi kullanıcı adı ve şifresi). Eski bağlantı (anahtar)
    daha önce gönderilmiş mesajlar için çalışmaya devam eder."""

    kullanici = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="davetler")
    anahtar = models.CharField(max_length=64, unique=True)
    kod = models.CharField(max_length=6, blank=True, db_index=True)
    olusturma = models.DateTimeField(default=timezone.now)
    son_gecerlilik = models.DateTimeField()
    kullanildi = models.DateTimeField(null=True, blank=True)
    olusturan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = "bayi daveti"
        verbose_name_plural = "bayi davetleri"

    @property
    def gecerli(self):
        return self.kullanildi is None and self.son_gecerlilik > timezone.now()

    @property
    def kod_yazisi(self):
        return f"{self.kod[:3]} {self.kod[3:]}" if self.kod else ""


class GorBaglantisi(models.Model):
    """🏠 Odamda gör: halıyı telefon kamerasında gerçek ölçüsünde gösteren girişsiz bağlantı (2026-11-30).
    Bayi kendisi açar ya da WhatsApp'tan müşterisine gönderir; 1 gün sonra kapanır (kullanıcı kararı)."""

    TURLER = [("tasarim", "Tasarım"), ("model", "Katalog modeli")]
    SURE_SAAT = 24

    anahtar = models.CharField(max_length=40, unique=True)
    tur = models.CharField(max_length=10, choices=TURLER)
    kod = models.CharField("model kodu", max_length=20, blank=True)
    en = models.PositiveIntegerField(null=True, blank=True)
    boy = models.PositiveIntegerField(null=True, blank=True)
    sorgu = models.TextField("tasarım değerleri", blank=True)
    olusturan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    olusturma = models.DateTimeField(default=timezone.now)
    son_gecerlilik = models.DateTimeField()

    class Meta:
        verbose_name = "odamda gör bağlantısı"
        verbose_name_plural = "odamda gör bağlantıları"

    @property
    def gecerli(self):
        return self.son_gecerlilik > timezone.now()


class BildirimAboneligi(models.Model):
    """Telefona anlık bildirim (web push) için tarayıcı aboneliği."""

    kullanici = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="bildirim_abonelikleri")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    olusturma = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "bildirim aboneliği"
        verbose_name_plural = "bildirim abonelikleri"


class IletisimOnayi(models.Model):
    """Kampanya / duyuru iletisi açık rızası (KVKK m.5/1, 6563). Her değişiklik yeni satır; geri alınan onay 3 yıl saklanır."""

    METIN_SURUMU = "2026-12"
    kullanici = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="iletisim_onaylari")
    onay = models.BooleanField()
    zaman = models.DateTimeField(default=timezone.now, db_index=True)
    metin_surumu = models.CharField(max_length=20, default=METIN_SURUMU)

    class Meta:
        ordering = ["-zaman", "-pk"]
        verbose_name = "iletişim onayı"
        verbose_name_plural = "iletişim onayları"

    @classmethod
    def son(cls, kullanici):
        kayit = cls.objects.filter(kullanici=kullanici).first()
        return bool(kayit and kayit.onay)


class SistemAyari(models.Model):
    """Tek satırlık genel ayarlar (yönetici değiştirir)."""

    gecis_modu = models.BooleanField(
        "geçiş dönemi", default=False,
        help_text="Açıkken yeni iş, stok etiketi olmadan 'eski stoktan' başlatılabilir; stoktan düşülmez.",
    )
    stok_zorunlu = models.BooleanField(
        "stok okutma zorunlu", default=False,
        help_text="Açıkken yeni iş stok etiketi okutmadan açılamaz ve ilk istasyonda kullanılan malzeme girilmeden "
                  "bitirilemez. Kapalıyken ikisi de isteğe bağlıdır.",
    )
    son_foto_kucultme = models.DateField("son fotoğraf küçültme", null=True, blank=True, editable=False)
    son_imha = models.DateField("son KVKK silme", null=True, blank=True, editable=False)
    # 💰 ödeme (2026-12-17): bayiye giden sipariş formu ve teşekkür mesajında
    temsilci_telefon = models.CharField("müşteri temsilcisi telefonu", max_length=30, blank=True,
                                        help_text="Onay mesajında 'müşteri temsilcimizi arayabilirsiniz' cümlesine yazılır.")
    banka_bilgisi = models.TextField("havale bilgisi", blank=True,
                                     help_text="Sipariş formunda görünür. Ör. banka adı, hesap adı, IBAN (her biri bir satır).")
    son_termin_hatirlatma = models.DateField(null=True, blank=True, editable=False)
    vapid_ozel = models.TextField(blank=True, editable=False)
    vapid_acik = models.CharField(max_length=200, blank=True, editable=False)
    # her veri değişikliğinde bir artar (`degisiklik.py`); istasyon ekranı yenilenirken bakılır (2026-11-24, hız)
    degisiklik_no = models.PositiveBigIntegerField(default=0, editable=False)
    # 📷 Kâğıt fişten sipariş (2026-12-23): Google Gemini anahtarı; yalnız yönetici girer, ekranda tamamı görünmez
    gemini_anahtari = models.CharField("Gemini anahtarı", max_length=200, blank=True, editable=False)

    class Meta:
        verbose_name = "sistem ayarı"
        verbose_name_plural = "sistem ayarları"

    def __str__(self):
        return "Sistem ayarları"

    @classmethod
    def yukle(cls):
        ayar, _ = cls.objects.get_or_create(pk=1)
        return ayar


# --- 💬 Atölye mesajları (2026-12-03, kullanıcı) ------------------------------------------------
# İstasyonlar, ofis, yönetici ve personel birbirine yazar (bayi bu bölümü görmez). Malzeme talebi ofiste açık durur,
# "Getirildi" ile kapanır. Bayi yalnız ofisle yazışır (SiparisMesaji); ofis bayinin isteğini istasyona iletebilir.


class AtolyeMesaji(models.Model):
    TURLER = [("mesaj", "💬 Mesaj"), ("malzeme", "📦 Malzeme lazım"), ("bitti", "✓ İş bitti / hazır"),
              ("sorun", "⚠ Sorun var"), ("ariza", "🔧 Makine arızası"), ("bayi", "🤝 Bayiden iletildi"),
              ("getirildi", "📦 Malzeme getirildi")]
    HEDEFLER = [("herkes", "Herkes"), ("ofis", "Ofis"), ("istasyon", "İstasyon"), ("kisi", "Kişi")]
    TALEPLER = [("", "—"), ("acik", "Açık"), ("getirildi", "Getirildi")]

    gonderen = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    gonderen_istasyon = models.ForeignKey(Asama, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                          verbose_name="gönderen istasyon")
    hedef = models.CharField(max_length=10, choices=HEDEFLER, default="ofis")
    hedef_istasyon = models.ForeignKey(Asama, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                       verbose_name="alıcı istasyon")
    hedef_kisi = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="gelen_atolye_mesajlari", verbose_name="alıcı kişi")
    tur = models.CharField(max_length=10, choices=TURLER, default="mesaj")
    metin = models.TextField(max_length=500, blank=True)
    foto = models.ImageField(upload_to="mesaj/%Y/%m/", blank=True)
    lot = models.ForeignKey(UretimLotu, on_delete=models.SET_NULL, null=True, blank=True, related_name="mesajlar",
                            verbose_name="iş")
    siparis = models.ForeignKey(Siparis, on_delete=models.SET_NULL, null=True, blank=True, related_name="atolye_mesajlari")
    zaman = models.DateTimeField(default=timezone.now)
    okuyan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    okunma = models.DateTimeField(null=True, blank=True)
    talep = models.CharField("malzeme talebi", max_length=10, choices=TALEPLER, blank=True, default="")
    kapatan = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    kapanma = models.DateTimeField(null=True, blank=True)
    # ✕ Kaldır: mesaj yalnız bu hesapların listesinden kalkar (başkalarında ve yöneticide durur) — 2026-12-03
    kaldiranlar = models.ManyToManyField("auth.User", blank=True, related_name="+")

    HAZIR = ("malzeme", "ariza", "sorun", "bitti")  # yönetici bunları kim kime yazarsa yazsın görür
    SILINEBILIR = ("mesaj", "bitti", "bayi")  # yazan herkesten silebilir; malzeme / arıza / sorun kayıt olarak kalır

    class Meta:
        ordering = ["-zaman", "-pk"]
        verbose_name = "atölye mesajı"
        verbose_name_plural = "atölye mesajları"

    def __str__(self):
        return f"{self.get_tur_display()} · {self.zaman:%d.%m %H:%M}"


class MesajOkuma(models.Model):
    """Hesabın en son baktığı mesaj (okunmamış sayısı için; ortak mesajlar herkes için ayrı okunur)."""

    kullanici = models.OneToOneField("auth.User", on_delete=models.CASCADE, related_name="mesaj_okuma")
    son_pk = models.PositiveBigIntegerField(default=0)


class MusteriIstegi(models.Model):
    """Müşterinin bayinin vitrininden / Odamda gör sayfasından bayiye gönderdiği istek (sohbet yok).
    Beğendiği halı ya da kendi fotoğrafı; ad ve telefon isteğe bağlı. 30 gün sonra silinir (kvkk.imha)."""

    TURLER = [("model", "Beğendiği halı"), ("tasarim", "Tasarladığı halı"), ("foto", "Kendi fotoğrafı")]
    SAKLAMA_GUN = 30
    GUNLUK_BAYI = 50
    GUNLUK_KAYNAK = 10

    musteri = models.ForeignKey(Musteri, on_delete=models.CASCADE, related_name="musteri_istekleri", verbose_name="bayi")
    tur = models.CharField(max_length=10, choices=TURLER)
    model_kod = models.CharField("model", max_length=20, blank=True)
    baslik = models.CharField(max_length=120, blank=True)
    en = models.PositiveIntegerField(null=True, blank=True)
    boy = models.PositiveIntegerField(null=True, blank=True)
    notlar = models.CharField("not", max_length=300, blank=True)
    ad = models.CharField(max_length=60, blank=True)
    telefon = models.CharField(max_length=20, blank=True)
    zaman = models.DateTimeField(default=timezone.now)
    okundu = models.BooleanField(default=False)
    siparis = models.ForeignKey("Siparis", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                verbose_name="çevrildiği sipariş")
    kaynak_ozet = models.CharField(max_length=16, blank=True, editable=False)  # gönderen bağlantının özeti (günlük sınır)

    class Meta:
        ordering = ["-zaman", "-pk"]
        verbose_name = "müşteri isteği"
        verbose_name_plural = "müşteri istekleri"

    def __str__(self):
        return f"{self.musteri} · {self.get_tur_display()}"


class MusteriIstekFotografi(models.Model):
    EN_COK = 3
    istek = models.ForeignKey(MusteriIstegi, on_delete=models.CASCADE, related_name="fotograflar")
    resim = models.ImageField(upload_to="istek/%Y/%m/")
