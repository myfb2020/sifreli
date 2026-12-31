from decimal import Decimal

from django import forms
from django.utils import timezone
from django.core.exceptions import ValidationError

from .arama import ayni_ad
from .models import (
    sayi_metni,
    NEDENLER, Asama, DeriTuru, HaliTuru, HamDeriGirisi, KatalogModeli, LazerDeseni, Makine, Malzeme, Musteri, Personel, Siparis, Tedarikci, UretimLotu,
    EN_COK_M2, m2_hesapla, para_oku, pin_dogrulayici, stok_bul, stok_no,
)


EN_AZ_CM, EN_COK_CM = 20, 1500  # halının bir kenarı (toplu siparişteki sınırın aynısı)


def ondalik_alan(etiket, **kw):
    """Hem 12,5 hem 12.5 yazımını kabul eden, telefonda sayı klavyesi açan alan."""
    return forms.DecimalField(
        label=etiket, min_value=0, max_digits=10, decimal_places=2, localize=True,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}), **kw,
    )


class PinliForm(forms.Form):
    """Ortak tablette çalışanın kendini PIN ile doğrulaması."""

    personel = forms.ModelChoiceField(
        queryset=Personel.objects.filter(aktif=True), label="Adınız", empty_label="— Seçin —"
    )
    pin = forms.CharField(
        label="PIN",
        validators=[pin_dogrulayici],
        widget=forms.PasswordInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
    )

    def __init__(self, *args, personel=None, **kwargs):
        """personel verilirse (kişisel telefon hesabı) ad ve PIN sorulmaz; iş o kişiye yazılır."""
        super().__init__(*args, **kwargs)
        self.sabit_personel = personel
        if personel is not None:
            del self.fields["personel"]
            del self.fields["pin"]

    def clean(self):
        veri = super().clean()
        if self.sabit_personel is not None:
            veri["personel"] = self.sabit_personel
            return veri
        personel, pin = veri.get("personel"), veri.get("pin")
        if personel and pin and not personel.pin_dogru_mu(pin):
            raise ValidationError("PIN hatalı.")
        return veri


class IsNotuForm(PinliForm):
    metin = forms.CharField(label="Not", max_length=1000, widget=forms.Textarea(attrs={"rows": 3, "autofocus": True}),
                            help_text="Ör. 'kenarda leke vardı', 'biye rengi farklı geldi'. Sonraki istasyonlar ve ofis görür.")

    def __init__(self, *args, ofis=False, **kwargs):
        super().__init__(*args, **kwargs)
        if ofis and "personel" in self.fields:  # ofis / yönetici hesabı: PIN sorulmaz, hesabın adı yazılır
            del self.fields["personel"]
            del self.fields["pin"]
            self.ofis = True
        else:
            self.ofis = False

    def clean(self):
        if self.ofis:
            veri = forms.Form.clean(self)
            veri["personel"] = None
            return veri
        return super().clean()


class MakineSecimi(forms.Select):
    """Seçeneklere istasyon bilgisini ekler; sayfa yalnızca seçilen istasyonun makinelerini gösterir."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        secenek = super().create_option(name, value, label, selected, index, subindex, attrs)
        makine = getattr(value, "instance", None)
        if makine is not None:
            secenek["attrs"]["data-asama"] = makine.asama_id
        return secenek


def makine_alani():
    return forms.ModelChoiceField(
        queryset=Makine.objects.filter(aktif=True).select_related("asama"), label="Makine", required=False,
        empty_label="— Makine seçin —", widget=MakineSecimi,
    )


def makine_kontrol(form, veri):
    """Seçilen istasyonun makinesi varsa makine seçimi zorunlu, makine o istasyona ait olmalı."""
    asama, makine = veri.get("asama"), veri.get("makine")
    if asama is None:
        return
    if makine is not None and makine.asama_id != asama.pk:
        form.add_error("makine", f"{makine} makinesi “{asama.ad}” istasyonunda değil.")
    elif makine is None and asama.makineler.filter(aktif=True).exists():
        form.add_error("makine", "Hangi makinede çalıştığınızı seçin.")


class HaliTuruAlani(forms.ModelChoiceField):
    def label_from_instance(self, tur):
        rota = tur.rota_metni()
        return f"{tur.ad} ({rota})" if rota else tur.ad


class IsSecimAlani(forms.ModelChoiceField):
    def label_from_instance(self, lot):
        parcalar = [lot.lot_no]
        if lot.siparis:
            parcalar.append(f"{lot.siparis.siparis_no} {lot.siparis.musteri}")
        parcalar.append(f"son: {lot.son_asama.ad}" if lot.son_asama else "başlamadı")
        return " – ".join(parcalar)


class SiparisSecimi(forms.Select):
    """Seçeneklere siparişin ilk istasyon(lar)ını ekler; makine listesi buna göre süzülür."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        secenek = super().create_option(name, value, label, selected, index, subindex, attrs)
        siparis = getattr(value, "instance", None)
        if siparis is not None:
            secenek["attrs"]["data-ilk"] = ",".join(str(a.pk) for a in siparis.ilk_asamalar())
        return secenek


class SiparisSecimAlani(forms.ModelChoiceField):
    widget = SiparisSecimi

    def label_from_instance(self, s):
        tur = f" [{s.hali_turu}]" if s.hali_turu_id else ""
        return f"{s.siparis_no} – {s.musteri} – {s.urun}{tur} (teslim {s.teslim_tarihi:%d.%m})"


class IslemBaslatForm(PinliForm):
    lot = IsSecimAlani(
        queryset=UretimLotu.objects.filter(durum="bekliyor").select_related("siparis__musteri", "son_asama"),
        label="İş", empty_label="— İş seçin —",
    )
    asama = forms.ModelChoiceField(
        queryset=Asama.objects.filter(aktif=True), label="Aşama", empty_label="— Aşama seçin —"
    )
    makine = makine_alani()
    giris_en = ondalik_alan("Giren parça en (cm)", required=False)
    giris_boy = ondalik_alan("Giren parça boy (cm)", required=False)
    aciklama = forms.CharField(label="Not (isteğe bağlı)", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    field_order = ["personel", "pin", "lot", "asama", "makine", "giris_en", "giris_boy", "aciklama"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sira_uyari = False
        self.fields["giris_en"].help_text = "Yalnız lazerde, isteğe bağlı. Bir halının ölçüsü."

    def clean(self):
        veri = super().clean()
        makine_kontrol(self, veri)
        en, boy = veri.get("giris_en"), veri.get("giris_boy")
        asama = veri.get("asama")
        if asama is None or not asama.lazer_mi:
            en = boy = None
        elif bool(en) != bool(boy):
            self.add_error("giris_boy" if en else "giris_en", "Eni ve boyu birlikte yazın (ya da ikisini de boş bırakın).")
        elif en and boy and min(en, boy) < EN_AZ_CM:
            self.add_error("giris_boy", "Ölçüyü santimetre olarak yazın, örnek: 160 × 230.")
        veri["giris_olcu"] = (en, boy) if en and boy else None
        lot = veri.get("lot")
        sirada = lot.siradaki_asamalar if lot is not None and asama is not None else []
        if sirada and asama not in sirada:  # sırası gelmemiş istasyon: bir kez sorulur (2026-12-30)
            self.sira_uyari = True
            if not self.data.get("sira_tamam"):
                self.add_error(None, f"Bu işin sırası {' / '.join(a.ad for a in sirada)} istasyonunda, orası daha yapılmadı. Yine de "
                                     f"{asama.ad} istasyonunda başlatılacaksa kutuyu işaretleyip yeniden Başlat'a basın.")
        return veri


class IslemBitirForm(PinliForm):
    """İşi bitirir. İlk istasyonda (lazer) kullanılan ana malzemeler ve ölçüleri girilir (birden çok satır);
    diğerlerinde yalnız Bitir."""

    SATIR_SAYISI = 8  # en çok bu kadar malzeme satırı; 1. satırın alan adları eklentisiz (eski sayfalar da çalışır)

    cikis_en = ondalik_alan("Çıkan en (cm, bir halının)", required=False)
    cikis_boy = ondalik_alan("Çıkan boy (cm, bir halının)", required=False)
    fire_m2 = ondalik_alan("Fire (m²)", required=False)
    aciklama = forms.CharField(label="Not (isteğe bağlı)", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    biten_adet = forms.IntegerField(label="Kaç halı bitti?", required=False, min_value=1)

    @staticmethod
    def satir_adlari(n, deri=False):
        ek = "" if n == 1 else f"_{n}"
        if deri:  # deri hattı: en × boy yerine kaç deri ya da m²
            return {"cesit": f"cesit{ek}", "rulo_no": f"rulo_no{ek}", "en": f"deri_adet{ek}", "boy": f"deri_m2{ek}"}
        return {"cesit": f"cesit{ek}", "rulo_no": f"rulo_no{ek}", "en": f"kesim_en{ek}", "boy": f"kesim_boy{ek}"}

    def __init__(self, *args, ilk_adim=False, stok_zorunlu=False, cesitler=(), lazer=False, adet=1, olculer=(), ek=False,
                 deri=False, hali_m2=None, **kwargs):
        """hali_m2: bir halının m²'si {ölçü satırı ya da None: m²} — kullanılan malzeme halıdan küçük yazılırsa sorulur."""
        super().__init__(*args, **kwargs)
        self.hali_m2 = {k: m for k, m in (hali_m2 or {}).items() if m}
        self.toplam_adet = adet
        self.az_uyari = False
        self.olcu_alanlari = []
        if len(olculer) > 1:  # bir işte birden çok ölçü: her ölçüden kaç halı bittiği ayrı sorulur
            del self.fields["biten_adet"]
            for kalem, n in olculer:
                ad = f"biten_{kalem.pk}"
                self.fields[ad] = forms.IntegerField(
                    label=f"{sayi_metni(kalem.en_cm)} × {sayi_metni(kalem.boy_cm)} cm ({n} halı)", min_value=0,
                    max_value=n, initial=n, widget=forms.NumberInput(attrs={"max": n, "min": 0, "inputmode": "numeric"}))
                self.olcu_alanlari.append((ad, kalem.pk))
        elif adet > 1:
            self.fields["biten_adet"].max_value = adet
            self.fields["biten_adet"].initial = adet
            self.fields["biten_adet"].widget.attrs.update({"max": adet, "inputmode": "numeric"})
            self.fields["biten_adet"].help_text = (f"Bu işte {adet} halı var. Hepsi bitmediyse bitenlerin sayısını yazın: "
                                                   "onlar sıradaki istasyona geçer, kalanlar burada devam eder.")
        else:
            del self.fields["biten_adet"]
        self.ilk_adim = ilk_adim
        self.ek = ilk_adim and ek  # işin malzemesi daha önce girildi: kalan halılar için isteğe bağlı ek malzeme
        self.lazer = lazer
        if lazer:
            self.fields["fire_m2"].help_text = "İsteğe bağlı. Boş bırakılırsa giren ve çıkan ölçüden hesaplanır."
        else:
            for alan in ("cikis_en", "cikis_boy", "fire_m2"):
                del self.fields[alan]
        self.stok_zorunlu = ilk_adim and stok_zorunlu and not self.ek
        self.malzeme_satirlari = []
        self.deri = deri
        if ilk_adim:
            secenekler = [("", "— Deri seçin —" if deri else "— Malzeme seçin —")] + list(cesitler)
            for n in range(1, self.SATIR_SAYISI + 1):
                a = self.satir_adlari(n, deri)
                self.fields[a["cesit"]] = forms.ChoiceField(label="Kullanılan deri" if deri else "Kullanılan malzeme",
                                                            required=False, choices=secenekler)
                self.fields[a["rulo_no"]] = forms.CharField(
                    label="veya derinin etiketi" if deri else "veya rulonun etiketi", required=False, max_length=20,
                    widget=forms.TextInput(attrs={"autocapitalize": "characters", "placeholder": "BNN-…",
                                                  "class": "rulo-no"}))
                if deri:
                    self.fields[a["en"]] = forms.IntegerField(label="Kaç deri (adet)", required=False, min_value=1,
                                                              widget=forms.NumberInput(attrs={"inputmode": "numeric"}))
                    self.fields[a["boy"]] = ondalik_alan("veya kullanılan m²", required=False)
                    if n == 1:
                        self.fields[a["en"]].help_text = "Adet yazarsanız m²'si o derinin stoktaki ortalamasından hesaplanır."
                        self.fields[a["boy"]].help_text = "Biliyorsanız m² yazın; adetten önce o kullanılır."
                else:
                    self.fields[a["en"]] = ondalik_alan("Kullanılan en (cm)", required=False)
                    self.fields[a["boy"]] = ondalik_alan("Kullanılan boy (cm)", required=False)
                    if n == 1:
                        self.fields[a["en"]].help_text = "Rulonun eni ya da kestiğiniz parçanın eni."
                        self.fields[a["boy"]].help_text = "Bu iş için rulodan kullandığınız toplam boy."
                self.malzeme_satirlari.append({"no": n, **a})

    def satirlar(self):
        """Şablon için: [{no, cesit, rulo_no, en, boy (BoundField), dolu}], ilk satır her zaman görünür."""
        sonuc = []
        for s in self.malzeme_satirlari:
            alanlar = {k: self[s[k]] for k in ("cesit", "rulo_no", "en", "boy")}
            dolu = any(str(alanlar[k].value() or "").strip() for k in alanlar) or bool(
                any(alanlar[k].errors for k in alanlar))
            sonuc.append({"no": s["no"], **alanlar, "dolu": dolu or s["no"] == 1})
        return sonuc

    def clean(self):
        veri = super().clean()
        veri["cikis_olcu"] = None
        if self.olcu_alanlari:
            biten = {k: veri.get(ad) or 0 for ad, k in self.olcu_alanlari}
            if not sum(biten.values()):
                self.add_error(None, "En az bir halının bittiğini yazın.")
            veri["biten_adet"] = biten
        if self.lazer:
            cen, cboy = veri.get("cikis_en"), veri.get("cikis_boy")
            if bool(cen) != bool(cboy):
                self.add_error("cikis_boy" if cen else "cikis_en", "Eni ve boyu birlikte yazın (ya da ikisini de boş bırakın).")
            elif cen and cboy:
                if min(cen, cboy) < EN_AZ_CM:
                    self.add_error("cikis_boy", "Ölçüyü santimetre olarak yazın, örnek: 160 × 230.")
                veri["cikis_olcu"] = (cen, cboy)
        veri["kesim"] = None
        if not self.ilk_adim:
            return veri
        kesimler, hata = [], False
        for s in self.malzeme_satirlari:
            en, boy = veri.get(s["en"]), veri.get(s["boy"])
            rulo_no = (veri.get(s["rulo_no"]) or "").strip().upper()
            rulo = None
            if rulo_no:
                rulo = stok_bul(rulo_no)
                if rulo is None:
                    self.add_error(s["rulo_no"], f"“{rulo_no}” numaralı stok lotu bulunamadı.")
                    hata = True
            secildi = bool(rulo_no or veri.get(s["cesit"]))
            if not (secildi or en or boy):
                continue
            if self.deri:
                if not secildi:
                    self.add_error(s["cesit"], "Kullanılan deriyi seçin ya da etiketini okutun.")
                    hata = True
                    continue
                if rulo_no and rulo is None:
                    hata = True
                    continue
                m2 = boy
                if not m2 and en:
                    m2 = _deri_m2_hesapla(en, rulo, veri.get(s["cesit"]))
                    if m2 is None:
                        self.add_error(s["boy"], "Bu deride adet kayıtlı değil; kullanılan m²'yi yazın.")
                        hata = True
                        continue
                if not m2:
                    self.add_error(s["en"], "Kaç deri kullandığınızı ya da m²'sini yazın.")
                    hata = True
                    continue
                kesimler.append({"m2": Decimal(m2).quantize(Decimal("0.01")), "rulo": rulo,
                                 "cesit": None if rulo else veri.get(s["cesit"]), "satir": s["no"], "adet": en})
                continue
            if not secildi:
                self.add_error(s["cesit"], "Kullanılan malzemeyi seçin ya da rulonun etiketini okutun.")
            if not en:
                self.add_error(s["en"], "Eni yazın.")
            if not boy:
                self.add_error(s["boy"], "Boyu yazın.")
            if not (secildi and en and boy) or (rulo_no and rulo is None):
                hata = True
                continue
            kesimler.append({"m2": (en * boy / 10000).quantize(Decimal("0.01")), "rulo": rulo,
                             "cesit": None if rulo else veri.get(s["cesit"]), "satir": s["no"]})
        if not kesimler and not hata and self.stok_zorunlu:
            ilk = self.malzeme_satirlari[0]
            if self.deri:
                self.add_error(ilk["cesit"], "Kullanılan deriyi seçin ya da etiketini okutun.")
                self.add_error(ilk["en"], "Kaç deri kullandığınızı ya da m²'sini yazın.")
            else:
                self.add_error(ilk["cesit"], "Kullanılan malzemeyi seçin ya da rulonun etiketini okutun.")
                self.add_error(ilk["en"], "Eni yazın.")
                self.add_error(ilk["boy"], "Boyu yazın.")
        if kesimler and not self.errors:
            self._az_mi(veri, sum(k["m2"] for k in kesimler))
        if kesimler and not self.errors:
            veri["kesim"] = kesimler
        return veri

    def _az_mi(self, veri, kullanilan):
        """Kullanılan malzeme halının kendisinden küçükse (boyu metre yazmak gibi) bir kez sorulur (2026-12-30)."""
        if veri.get("fire_m2") and veri["fire_m2"] > kullanilan:
            self.add_error("fire_m2", f"Fire, kullanılan malzemeden ({sayi_metni(kullanilan)} m²) çok olamaz.")
        if self.ek or not self.hali_m2:
            return
        biten = veri.get("biten_adet")
        if isinstance(biten, dict):
            net = sum((self.hali_m2.get(k, 0) * n for k, n in biten.items()), Decimal(0))
        else:
            net = next(iter(self.hali_m2.values())) * (biten or self.toplam_adet)
        if net and kullanilan < net * Decimal("0.9"):
            self.az_uyari = True
            if not self.data.get("az_tamam"):
                olcu = "" if self.deri else " En ve boyu santimetre yazdığınızdan emin olun (örnek: 140 × 260)."
                self.add_error(None, f"Kullanılan malzeme {sayi_metni(kullanilan)} m², biten halı ise {sayi_metni(net)} m²."
                                     f"{olcu} Doğruysa alttaki kutuyu işaretleyip yeniden Bitir'e basın.")


def _deri_ortalama_m2(stok):
    """Bir derinin ortalama m²'si (stok kaydının m² / adet); adet kayıtlı değilse None."""
    if not stok.adet or not stok.m2:
        return None
    return Decimal(stok.m2) / stok.adet


def _deri_m2_hesapla(adet, rulo, cesit):
    """Adet → m²: okutulan derinin, yoksa çeşidin stokta kalanı olan en eski kaydının ortalamasıyla (FIFO)."""
    if rulo is not None:
        ort = _deri_ortalama_m2(rulo)
    else:
        try:
            tur_id, renk, model = (cesit or "").split("|", 2)
        except ValueError:
            return None
        ort = None
        for stok in HamDeriGirisi.objects.filter(deri_turu_id=tur_id, renk=renk, model=model).order_by("tarih", "lot_no"):
            if stok.kalan_m2 > 0 and _deri_ortalama_m2(stok):
                ort = _deri_ortalama_m2(stok)
                break
    return None if ort is None else ort * adet



class TarihAraligiForm(forms.Form):
    baslangic = forms.DateField(label="Başlangıç", widget=forms.DateInput(attrs={"type": "date"}))
    bitis = forms.DateField(label="Bitiş", widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        veri = super().clean()
        if veri.get("baslangic") and veri.get("bitis") and veri["baslangic"] > veri["bitis"]:
            raise ValidationError("Başlangıç tarihi bitişten sonra olamaz.")
        return veri


class CokluResim(forms.ClearableFileInput):
    allow_multiple_selected = True


class CokluResimAlani(forms.FileField):
    """Birden çok fotoğraf (telefonda galeriden çoklu seçim)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", CokluResim(attrs={"accept": "image/*", "multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, veri, ilk=None):
        tek = super().clean
        if isinstance(veri, (list, tuple)):
            return [tek(d, ilk) for d in veri if d]
        return [tek(veri, ilk)] if veri else []


class FotografForm(forms.Form):
    fotograflar = CokluResimAlani(label="Müşterinin gönderdiği fotoğraf(lar)", required=True,
                                  help_text="WhatsApp'tan telefona kaydettiğiniz fotoğrafları seçin (en çok 3).")


class SiparisForm(forms.ModelForm):
    # Müşteri model doğrulamasına girmez: yeni müşteri ancak form geçerliyse save() içinde oluşturulur.
    musteri = forms.ModelChoiceField(
        queryset=Musteri.objects.all(), label="Müşteri", required=False, empty_label="— Müşteri seçin —"
    )
    hali_turu = HaliTuruAlani(
        queryset=HaliTuru.objects.filter(aktif=True), label="Halı türü", empty_label="— Halı türü seçin —",
        help_text="İş bu türün istasyonlarından sırayla geçer.",
    )
    yeni_musteri = forms.CharField(
        label="veya yeni müşteri adı", required=False, max_length=120,
        help_text="Müşteri listede yoksa buraya yazın, otomatik eklenir.",
    )
    model_kodu = forms.CharField(
        label="Katalog modeli (isteğe bağlı)", required=False, max_length=20,
        widget=forms.TextInput(attrs={"list": "model-kodlari", "autocomplete": "off", "autocapitalize": "characters",
                                      "placeholder": "Ör. TOS-034"}),
        help_text="Katalogdaki model kodu. Seçince resmi siparişte ve istasyon ekranlarında görünür.",
    )
    lazer_deseni = forms.ModelChoiceField(
        queryset=LazerDeseni.objects.filter(aktif=True), label="Lazer deseni (isteğe bağlı)", required=False,
        empty_label="— Desen yok —",
    )
    fotograflar = CokluResimAlani(
        label="📷 Müşterinin gönderdiği fotoğraf(lar)", required=False,
        help_text="WhatsApp'tan telefona kaydettiğiniz ürün fotoğraflarını seçin (en çok 3). "
                  "İş bitene kadar istasyon ekranlarında görünür.",
    )

    class Meta:
        model = Siparis
        fields = ["hali_turu", "urun", "deri_turu", "renk", "renk_notu", "teslim_tarihi", "notlar", "lazer_deseni", "acil",
                  "kenar"]
        widgets = {
            "teslim_tarihi": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notlar": forms.Textarea(attrs={"rows": 2}),
        }
        labels = {"notlar": "Not (isteğe bağlı)"}

    field_order = ["musteri", "yeni_musteri", "fotograflar", "model_kodu", "lazer_deseni", "hali_turu", "urun", "deri_turu",
                   "renk", "renk_notu", "teslim_tarihi", "acil", "notlar", "kenar"]

    def __init__(self, *args, foto_sayisi=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.foto_sayisi = foto_sayisi  # düzenlemede: kalacak eski fotoğraf sayısı
        if self.instance.pk:
            self.fields["musteri"].initial = self.instance.musteri_id
            if self.instance.katalog_modeli_id:
                self.fields["model_kodu"].initial = self.instance.katalog_modeli.kod
            self.fields["fotograflar"].label = "📷 Fotoğraf ekle"
        self.fields["deri_turu"].empty_label = "— (isteğe bağlı) —"
        self.fields["renk"].empty_label = "— Kartela rengi (Rono / Bienca, isteğe bağlı) —"
        self.fields["renk"].queryset = self.fields["renk"].queryset.filter(aktif=True)
        self.fields["renk_notu"].label = "veya renk (yazın)"
        # Halı türü kaydederken denetlenir: katalog serisinden de gelebilir.
        self.fields["hali_turu"].required = False
        self.fields["urun"].required = False
        self.fields["urun"].help_text = "Renk, özel istek vb. Model ya da fotoğraf seçildiyse boş bırakılabilir."
        self.fields["acil"].label = "⚡ Acil – istasyon ekranlarında en üstte görünür"
        self.fields["notlar"].help_text = "İstasyonlarda görünür (ör. 'kenar altın biye', 'acele')."

    def clean_teslim_tarihi(self):
        teslim = self.cleaned_data["teslim_tarihi"]  # eski siparişte değiştirilmeyen geçmiş tarih kalabilir
        if teslim and teslim < timezone.localdate() and "teslim_tarihi" in self.changed_data:
            raise forms.ValidationError("Teslim tarihi geçmiş bir gün olamaz.")
        return teslim

    def clean_model_kodu(self):
        kod = (self.cleaned_data.get("model_kodu") or "").strip().upper().replace(".", "")
        if not kod:
            return None
        model = KatalogModeli.objects.filter(kod__iexact=kod).select_related("seri__hali_turu").first()
        if model is None:
            raise forms.ValidationError(f"“{kod}” kodlu katalog modeli yok. Katalog sayfasından bakabilirsiniz.")
        return model

    def clean_fotograflar(self):
        from .models import SiparisFotografi

        fotolar = self.cleaned_data.get("fotograflar") or []
        yer = SiparisFotografi.EN_COK - self.foto_sayisi
        if len(fotolar) > yer:
            raise forms.ValidationError(f"En çok {SiparisFotografi.EN_COK} fotoğraf olabilir"
                                        + (f"; {yer} yer kaldı." if self.foto_sayisi else "."))
        return fotolar

    def clean(self):
        veri = super().clean()
        if not (veri.get("yeni_musteri") or "").strip() and not veri.get("musteri"):
            self.add_error("musteri", "Bir müşteri seçin ya da yeni müşteri adı yazın.")
        model = veri.get("model_kodu")
        if not veri.get("hali_turu") and model and model.seri.hali_turu and model.seri.hali_turu.aktif:
            veri["hali_turu"] = self.instance.hali_turu = model.seri.hali_turu
        if not veri.get("hali_turu") and HaliTuru.objects.filter(aktif=True).exists() and "hali_turu" not in self.errors:
            self.add_error("hali_turu", "Halı türünü seçin.")
        if not (veri.get("urun") or "").strip():
            if (veri.get("fotograflar") or self.foto_sayisi) and "urun" not in self.errors:
                veri["urun"] = self.instance.urun = "Müşteri fotoğrafındaki ürün"
            elif model:
                veri["urun"] = self.instance.urun = f"{model.kod} {model.seri}"
            elif "urun" not in self.errors:
                self.add_error("urun", "Ürünü yazın ya da katalog modeli seçin.")
        return veri

    def save(self, commit=True):
        yeni = self.cleaned_data["yeni_musteri"].strip()
        if yeni:
            musteri = ayni_ad(Musteri.objects.all(), yeni) or Musteri.objects.create(ad=yeni)
        else:
            musteri = self.cleaned_data["musteri"]
        self.instance.musteri = musteri
        self.instance.katalog_modeli = self.cleaned_data.get("model_kodu")
        return super().save(commit)


class OlcuSatiriForm(forms.Form):
    """Siparişin bir ölçü satırı: en × boy × adet (cm)."""

    kalem = forms.IntegerField(required=False, widget=forms.HiddenInput)
    en_cm = ondalik_alan("En (cm)", required=False)
    boy_cm = ondalik_alan("Boy (cm)", required=False)
    adet = forms.IntegerField(label="Adet", min_value=1, max_value=999, required=False,
                              error_messages={"min_value": "Adet en az 1 olmalı.", "max_value": "Adet en çok 999 olabilir."},
                              widget=forms.NumberInput(attrs={"inputmode": "numeric", "min": 1, "max": 999}))
    # yalnız ofisin '+ Yeni sipariş' ekranında görünür (2026-12-31); öteki ekranlar okumaz
    fiyat = forms.CharField(label="m² fiyatı ($)", required=False, max_length=20,
                            widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off", "placeholder": "$"}))

    def clean_fiyat(self):
        yazi = (self.cleaned_data.get("fiyat") or "").strip()
        if not yazi:
            return None
        fiyat = para_oku(yazi)
        if not fiyat or fiyat >= 100000000:
            raise ValidationError("m² fiyatını rakamla yazın (ör. 55).")
        return fiyat

    def clean(self):
        veri = super().clean()
        en, boy = veri.get("en_cm"), veri.get("boy_cm")
        if en or boy:  # ikisi de boşsa satır silinmiş sayılır
            if not en or not boy:
                raise ValidationError("Eni ve boyu birlikte yazın.")
            if min(en, boy) < EN_AZ_CM:
                raise ValidationError("Ölçüyü santimetre olarak yazın, örnek: 160 × 230 (en az 20 cm).")
            if max(en, boy) > EN_COK_CM:
                raise ValidationError("Bir kenar en çok 1500 cm (15 metre) olabilir; ölçüyü santimetre olarak yazın.")
        return veri

    @property
    def dolu(self):
        v = getattr(self, "cleaned_data", {}) or {}
        return bool(v.get("en_cm") and v.get("boy_cm"))


class OlcuFormSetTemeli(forms.BaseFormSet):
    def satirlar(self, siparis=None):
        """[(kalem ya da None, en, boy, adet), ...] — boş satırlar atlanır."""
        eldekiler = {k.pk: k for k in siparis.kalemler.all()} if siparis and siparis.pk else {}
        sonuc = []
        for f in self.forms:
            if f.dolu:
                v = f.cleaned_data
                sonuc.append((eldekiler.get(v.get("kalem")), v["en_cm"], v["boy_cm"], v.get("adet") or 1))
        return sonuc

    def fiyatlar(self):
        """Dolu satırların m² fiyatları (satirlar() ile aynı sırada); hiç yazılmadıysa boş liste."""
        sonuc = [f.cleaned_data.get("fiyat") for f in self.forms if f.dolu]
        if any(sonuc) and not all(sonuc):
            raise ValidationError("Bütün ölçülerin m² fiyatını yazın ya da hepsini boş bırakın.")
        return sonuc if any(sonuc) else []


OlcuFormSet = forms.formset_factory(OlcuSatiriForm, formset=OlcuFormSetTemeli, extra=1, max_num=20)


def olcu_formseti(veri=None, siparis=None):
    """Ölçü satırları. Satır alanları gönderilmemişse (eski açık sayfa) satır yok sayılır ve var olanlara dokunulmaz."""
    initial = [{"kalem": k.pk, "en_cm": sayi_metni(k.en_cm), "boy_cm": sayi_metni(k.boy_cm), "adet": k.adet}
               for k in siparis.kalemler.all()] if siparis and siparis.pk else []
    gonderildi = veri is None or "olcu-TOTAL_FORMS" in veri
    if not gonderildi:
        veri = {"olcu-TOTAL_FORMS": "0", "olcu-INITIAL_FORMS": "0"}
    fs = OlcuFormSet(veri, prefix="olcu", initial=initial if gonderildi else [])
    fs.gonderildi = gonderildi
    return fs


class YeniIsForm(PinliForm):
    siparis = SiparisSecimAlani(
        queryset=Siparis.objects.filter(durum__in=["acik", "uretimde"]).select_related("musteri", "hali_turu").order_by("teslim_tarihi"),
        label="Sipariş", empty_label="— Hangi sipariş için? —",
    )
    asama = forms.ModelChoiceField(
        queryset=Asama.objects.filter(aktif=True), label="Başlanacak istasyon", required=False,
        empty_label="— Halı türüne göre ilk istasyon —",
    )
    makine = makine_alani()
    eski_tur = forms.ModelChoiceField(
        queryset=DeriTuru.objects.all(), label="Eski stoktan (etiketsiz) – malzeme türü", required=False,
        empty_label="— Eski stok kullanılmadı —",
        help_text="Geçiş dönemi: etiketi olmayan eski malzemeden aldıysanız türünü seçip miktarı yazın.",
    )
    eski_m2 = ondalik_alan("Eski stoktan alınan m²", required=False)
    eski_kg = ondalik_alan("Eski stoktan alınan kg (isteğe bağlı)", required=False)
    aciklama = forms.CharField(label="Not (isteğe bağlı)", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    field_order = ["personel", "pin", "siparis", "asama", "makine", "eski_tur", "eski_m2", "eski_kg", "aciklama"]

    def __init__(self, *args, gecis_modu=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not gecis_modu:
            for alan in ("eski_tur", "eski_m2", "eski_kg"):
                del self.fields[alan]

    def eski_stok(self):
        v = self.cleaned_data
        if not v.get("eski_tur"):
            return None
        return v["eski_tur"], v.get("eski_kg"), v.get("eski_m2")

    def clean(self):
        veri = super().clean()
        if veri.get("eski_tur") and not veri.get("eski_m2") and not veri.get("eski_kg"):
            self.add_error("eski_m2", "Eski stoktan aldığınız miktarı girin.")
        siparis = veri.get("siparis")
        if siparis and not veri.get("asama"):
            ilkler = siparis.ilk_asamalar()
            makine = veri.get("makine")
            if len(ilkler) == 1:
                veri["asama"] = ilkler[0]
            elif makine is not None and makine.asama in ilkler:
                # İlk adım alternatifliyse (Lazer kesim 1 / 2) seçilen makine istasyonu belirler.
                veri["asama"] = makine.asama
            elif ilkler:
                self.add_error("makine", "Bu halı türü " + " ya da ".join(a.ad for a in ilkler)
                               + " ile başlıyor; hangi makinede çalıştığınızı seçin.")
            else:
                self.add_error("asama", "Başlanacak istasyonu seçin.")
        makine_kontrol(self, veri)
        return veri


class KaynakSatirForm(forms.Form):
    """Yeni işe malzeme veren bir stok lotu: QR okutularak ya da elle yazılarak."""

    stok_no = forms.CharField(
        label="Stok lot no", required=False, max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "QR okutun ya da yazın", "autocapitalize": "characters",
                                      "class": "stok-no"}),
    )
    kg = ondalik_alan("Alınan kg", required=False)
    m2 = ondalik_alan("Alınan m²", required=False)

    def clean(self):
        veri = super().clean()
        no = (veri.get("stok_no") or "").strip().upper()
        if not no:
            if veri.get("kg") or veri.get("m2"):
                self.add_error("stok_no", "Stok lot numarasını girin.")
            return veri
        stok = stok_bul(no)
        if stok is None:
            malzeme = Malzeme.objects.filter(kod=no).first()
            if malzeme is not None:
                self.add_error("stok_no", f"{no} bir malzeme etiketi ({malzeme.ad}), işin ana malzemesi değil. "
                                          "Malzemeler işi bitirirken “Kullanılan malzemeler” bölümüne girilir.")
            else:
                self.add_error("stok_no", f"“{no}” numaralı stok lotu bulunamadı.")
        elif not veri.get("kg") and not veri.get("m2"):
            self.add_error("m2", "Alınan miktarı girin.")
        veri["stok"] = stok
        return veri


KaynakFormSet = forms.formset_factory(KaynakSatirForm, extra=4, max_num=10)


class StokGirisForm(forms.ModelForm):
    # Tedarikçi model doğrulamasına girmez: yeni tedarikçi ancak form geçerliyse save() içinde oluşturulur.
    tedarikci = forms.ModelChoiceField(
        queryset=Tedarikci.objects.all(), label="Tedarikçi", required=False, empty_label="— Tedarikçi seçin —"
    )
    yeni_tedarikci = forms.CharField(label="veya yeni tedarikçi adı", required=False, max_length=120)
    giris_birimi = forms.ChoiceField(label="Nasıl geldi?", choices=HamDeriGirisi.GIRIS_BIRIMLERI, initial="mtul")
    en_cm = ondalik_alan("En (cm)", required=False)
    giris_miktari = ondalik_alan("Boy (metre)")
    kg = ondalik_alan("Kg (isteğe bağlı)", required=False)

    class Meta:
        model = HamDeriGirisi
        fields = ["tarih", "deri_turu", "renk", "model", "kalite", "adet", "giris_birimi", "giris_miktari", "en_cm", "kg",
                  "notlar"]
        widgets = {
            "tarih": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "notlar": forms.Textarea(attrs={"rows": 2}),
        }
        labels = {"notlar": "Not (isteğe bağlı)", "adet": "Adet / rulo (isteğe bağlı)", "renk": "Renk",
                  "model": "Model / desen", "deri_turu": "Malzeme türü"}

    field_order = ["tedarikci", "yeni_tedarikci", "tarih", "deri_turu", "renk", "model", "kalite", "giris_birimi",
                   "en_cm", "giris_miktari", "adet", "kg", "notlar"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Daha önce yazılan renk ve modeller öneri olarak çıkar (aynı adın farklı yazımı azalır).
        self.fields["renk"].widget.attrs.update({"list": "renk-onerileri", "autocomplete": "off"})
        self.fields["model"].widget.attrs.update({"list": "model-onerileri", "autocomplete": "off"})
        self.fields["deri_turu"].help_text = ("Fasonda birleştirilen malzemeler (lamine, taban) normalde Stok → Fason'dan "
                                              "teslim alınırken kendiliğinden oluşur; buradan yalnızca hazır alınanları girin.")

    def clean(self):
        veri = super().clean()
        if not (veri.get("yeni_tedarikci") or "").strip() and not veri.get("tedarikci"):
            self.add_error("tedarikci", "Bir tedarikçi seçin ya da yeni tedarikçi adı yazın.")
        birim, miktar = veri.get("giris_birimi"), veri.get("giris_miktari")
        if birim in ("mtul", "plaka") and not veri.get("en_cm"):
            self.add_error("en_cm", "Enini (cm) yazın; m² buna göre hesaplanır.")
        if birim not in ("mtul", "plaka"):
            veri["en_cm"] = None
        tur = veri.get("deri_turu")
        if tur is not None and tur.adetle and birim != "adet":
            self.add_error("giris_birimi", f"{tur.ad} adetle girilir: 'Nasıl geldi?' kutusunda Adet seçin.")
        if birim == "adet" and miktar is not None:
            if miktar != int(miktar) or miktar < 1:
                self.add_error("giris_miktari", "Adedi tam sayı olarak yazın.")
            else:
                veri["adet"] = int(miktar)
                self.instance.adet = int(miktar)
        if veri.get("kg") is None:
            veri["kg"] = 0
        # Stok her zaman m² tutulur.
        m2 = m2_hesapla(birim, miktar, veri.get("en_cm"), veri.get("adet")) or 0
        if miktar is not None and "giris_miktari" not in self.errors and "en_cm" not in self.errors:
            if m2 <= 0:
                self.add_error("giris_miktari", "Bu ölçüyle stok 0 m² çıkıyor; miktarı ve eni kontrol edin.")
            elif m2 > EN_COK_M2:
                self.add_error("giris_miktari", f"Bu ölçüyle stok {sayi_metni(m2)} m² çıkıyor; miktarı ve eni kontrol edin "
                                                "(en santimetre, boy metre).")
        self.instance.m2 = min(m2, EN_COK_M2)
        return veri

    def save(self, commit=True):
        yeni = self.cleaned_data["yeni_tedarikci"].strip()
        if yeni:
            self.instance.tedarikci = ayni_ad(Tedarikci.objects.all(), yeni) or Tedarikci.objects.create(ad=yeni)
        else:
            self.instance.tedarikci = self.cleaned_data["tedarikci"]
        return super().save(commit)


# --- Fason ---------------------------------------------------------------------


class FasonGonderForm(forms.Form):
    fasoncu = forms.ModelChoiceField(queryset=Tedarikci.objects.all(), label="Fasoncu", required=False,
                                     empty_label="— Fasoncu seçin —")
    yeni_fasoncu = forms.CharField(label="veya yeni fasoncu adı", required=False, max_length=120)
    hedef_tur = forms.ModelChoiceField(queryset=DeriTuru.objects.filter(bilesik=True), label="Ne yapılacak",
                                       empty_label="— Seçin (ör. 3'lü lamine) —")
    notlar = forms.CharField(label="Not (isteğe bağlı)", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def clean(self):
        veri = super().clean()
        if not (veri.get("yeni_fasoncu") or "").strip() and not veri.get("fasoncu"):
            self.add_error("fasoncu", "Bir fasoncu seçin ya da yeni fasoncu adı yazın.")
        return veri

    def fasoncu_bul(self):
        yeni = self.cleaned_data["yeni_fasoncu"].strip()
        if yeni:
            return ayni_ad(Tedarikci.objects.all(), yeni) or Tedarikci.objects.create(ad=yeni)
        return self.cleaned_data["fasoncu"]


class FasonTeslimForm(forms.Form):
    m2 = ondalik_alan("Gelen m²")
    kg = ondalik_alan("Gelen kg (isteğe bağlı)", required=False)
    adet = forms.IntegerField(label="Adet / rulo (isteğe bağlı)", required=False, min_value=0)
    renk = forms.CharField(label="Renk", required=False, max_length=60,
                           help_text="Üst katmandan (rono / suni deri) geldi; farklıysa düzeltin.")
    model = forms.CharField(label="Model / desen", required=False, max_length=60)
    notlar = forms.CharField(label="Not (isteğe bağlı)", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, giden_m2=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.giden_m2, self.fazla_uyari = giden_m2, False

    def clean_m2(self):
        """Gönderilenden belirgin çok geldiyse (yazım hatası olabilir) bir kez sorulur."""
        m2 = self.cleaned_data["m2"]
        if m2 and self.giden_m2 and m2 > self.giden_m2 * Decimal("1.1"):
            self.fazla_uyari = True
            if not self.data.get("fazla_tamam"):
                raise forms.ValidationError(f"Katman başına {sayi_metni(self.giden_m2)} m² gönderilmişti, {sayi_metni(m2)} m² yazdınız. "
                                            "Doğruysa alttaki kutuyu işaretleyip yeniden Teslim al'a basın.")
        return m2


# --- Malzemeler ve stok düzeltme ----------------------------------------------


class MalzemeKullanimForm(forms.Form):
    malzeme = forms.ModelChoiceField(queryset=Malzeme.objects.filter(aktif=True), required=False,
                                     label="Malzeme", empty_label="— Malzeme —")
    miktar = ondalik_alan("Miktar", required=False)

    def clean(self):
        veri = super().clean()
        if veri.get("malzeme") and not veri.get("miktar"):
            self.add_error("miktar", "Kullanılan miktarı girin.")
        if veri.get("miktar") and not veri.get("malzeme"):
            self.add_error("malzeme", "Malzemeyi seçin.")
        return veri


MalzemeKullanimFormSet = forms.formset_factory(MalzemeKullanimForm, extra=3, max_num=10)


class MalzemeForm(forms.ModelForm):
    min_stok = ondalik_alan("En az stok (uyarı sınırı)", required=False)

    class Meta:
        model = Malzeme
        fields = ["ad", "kategori", "birim", "min_stok"]


class MalzemeGirisForm(forms.Form):
    malzeme = forms.ModelChoiceField(queryset=Malzeme.objects.filter(aktif=True), label="Malzeme",
                                     empty_label="— Malzeme seçin —")
    miktar = ondalik_alan("Gelen miktar")
    tedarikci = forms.ModelChoiceField(queryset=Tedarikci.objects.all(), required=False, label="Tedarikçi (isteğe bağlı)")
    aciklama = forms.CharField(label="Açıklama (isteğe bağlı)", required=False, max_length=200,
                               help_text="Örn. fatura no")


class MalzemeDuzeltmeForm(forms.Form):
    neden = forms.ChoiceField(choices=NEDENLER, label="Neden")
    miktar = ondalik_alan("Miktar", help_text="Sayım farkı: sayılan gerçek miktar. Diğerleri: stoktan düşülecek miktar.")
    aciklama = forms.CharField(label="Açıklama (isteğe bağlı)", required=False, max_length=200)


class DeriDuzeltmeForm(forms.Form):
    neden = forms.ChoiceField(choices=NEDENLER, label="Neden")
    m2 = ondalik_alan("m²", required=False, help_text="Boş bıraktığınız kutu değişmez.")
    kg = ondalik_alan("kg", required=False)
    aciklama = forms.CharField(label="Açıklama (isteğe bağlı)", required=False, max_length=200)


class KayitsizHaliForm(forms.Form):
    """Sipariş numarası olmayan (sisteme girilmeden üretilip gönderilmiş) halı: tamir için kayıt açılır."""

    musteri = forms.ModelChoiceField(queryset=Musteri.objects.order_by("ad"), required=False, label="Müşteri",
                                     empty_label="— Listeden seçin —")
    yeni_musteri = forms.CharField(label="Listede yoksa müşterinin adı", max_length=120, required=False)
    model = forms.CharField(label="Model kodu (biliniyorsa)", max_length=30, required=False,
                            widget=forms.TextInput(attrs={"list": "kayitsiz-modeller", "autocomplete": "off",
                                                          "placeholder": "Ör. RNO-010", "autocapitalize": "characters"}))
    urun = forms.CharField(label="Halı (kısaca)", max_length=200, required=False,
                           widget=forms.TextInput(attrs={"placeholder": "Ör. Rono krem, altın biyeli"}))
    en = ondalik_alan("En (cm)", required=False)
    boy = ondalik_alan("Boy (cm)", required=False)

    def clean(self):
        veri = super().clean()
        ad = (veri.get("yeni_musteri") or "").strip()
        if veri.get("musteri") is None and not ad:
            self.add_error("musteri", "Müşteriyi seçin ya da adını yazın.")
        kod = (veri.get("model") or "").strip().upper()
        veri["katalog_modeli"] = None
        if kod:
            veri["katalog_modeli"] = KatalogModeli.objects.filter(kod=kod).select_related("seri").first()
            if veri["katalog_modeli"] is None:
                self.add_error("model", f"“{kod}” kodlu model yok. Boş bırakıp halıyı kısaca yazabilirsiniz.")
        if not kod and not (veri.get("urun") or "").strip():
            self.add_error("urun", "Model kodunu ya da halıyı kısaca yazın.")
        en, boy = veri.get("en"), veri.get("boy")
        if bool(en) != bool(boy):
            self.add_error("boy" if en else "en", "Eni ve boyu birlikte yazın (ya da ikisini de boş bırakın).")
        return veri


class IstasyonTamirForm(forms.Form):
    """İstasyonda 🔧 Tamir: müşteriden dönen ya da üretimde fark edilen hata; tamirin geçeceği istasyonlar işaretlenir."""

    siparis_no = forms.CharField(label="Sipariş no", max_length=20,
                                 widget=forms.TextInput(attrs={"list": "tamir-siparisleri", "autocomplete": "off",
                                                               "placeholder": "SP-2026-…", "autocapitalize": "characters"}))
    neden = forms.ChoiceField(label="Neden", widget=forms.RadioSelect,
                              choices=[("iade", "Müşteriden döndü"), ("uretim", "Üretimde fark edildi")])
    aciklama = forms.CharField(label="Ne yapılacak / sorun ne?", max_length=1000,
                               widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Ör. biye söküldü, köşe kalkmış"}))
    foto = forms.FileField(label="📷 Fotoğraf (isteğe bağlı)", required=False,
                           widget=forms.ClearableFileInput(attrs={"accept": "image/*", "capture": "environment"}))
    istasyonlar = forms.ModelMultipleChoiceField(
        queryset=Asama.objects.filter(aktif=True).order_by("sira"), label="Tamir nerelerden geçecek?",
        widget=forms.CheckboxSelectMultiple, error_messages={"required": "En az bir istasyon işaretleyin."})

    def __init__(self, *args, kayitsiz=False, **kwargs):
        super().__init__(*args, **kwargs)
        if kayitsiz:  # sisteme girilmemiş halı: sipariş kaydı tamirle birlikte açılır
            del self.fields["siparis_no"]

    def clean_siparis_no(self):
        no = self.cleaned_data["siparis_no"].strip().upper()
        siparis = Siparis.numaradan(no)  # '88' de yeter (2026-12-30)
        if siparis is None:
            raise forms.ValidationError(f"“{no}” numaralı sipariş bulunamadı.")
        if siparis.durum in ("onay", "odeme", "iptal"):
            raise forms.ValidationError("Onay bekleyen ya da iptal edilen siparişe tamir açılmaz.")
        self.siparis = siparis
        return siparis.siparis_no


class TamirForm(forms.Form):
    """Ofisin açtığı iade, tamir, düzeltme (bayi görmez)."""

    neden = forms.ChoiceField(label="Neden", choices=[("", "— Seçin —")] + [
        ("iade", "Müşteri iadesi"), ("tamir", "Tamir"), ("duzeltme", "Düzeltme"), ("garanti", "Garanti"),
        ("uretim", "Üretimde fark edildi")])
    kaynak_lot = forms.ModelChoiceField(queryset=UretimLotu.objects.none(), label="Hangi halı", required=False,
                                        empty_label="— Siparişin tamamı / bilinmiyor —")
    aciklama = forms.CharField(label="Açıklama", required=False, max_length=1000,
                               widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Ör. biye söküldü, köşe kalkmış"}))
    foto = forms.FileField(label="📷 Fotoğraf (isteğe bağlı)", required=False,
                           widget=forms.ClearableFileInput(attrs={"accept": "image/*"}))
    istasyonlar = forms.ModelMultipleChoiceField(queryset=Asama.objects.filter(aktif=True).order_by("sira"),
                                                 label="Hangi istasyonlardan geçecek", widget=forms.CheckboxSelectMultiple)
    hata_asama = forms.ModelChoiceField(queryset=Asama.objects.filter(aktif=True).order_by("sira"), required=False,
                                        label="Hata hangi istasyonda oldu", empty_label="— Bilinmiyor —")
    hata_personel = forms.ModelChoiceField(queryset=Personel.objects.filter(aktif=True), required=False,
                                           label="Hata kimin", empty_label="— Bilinmiyor —")

    def __init__(self, *args, siparis=None, **kwargs):
        super().__init__(*args, **kwargs)
        if siparis is not None:
            self.fields["kaynak_lot"].queryset = siparis.lotlar.filter(tur="uretim").select_related("kalem")
            self.fields["kaynak_lot"].label_from_instance = lambda l: f"{l.lot_no} · {l.olcu_metni or '–'}"
