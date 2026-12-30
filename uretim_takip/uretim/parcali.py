"""Parçalı (lego) suni deri halı: halı lazerle kesilen parçalardan oluşur, zig-zag ile birleştirilir.

Bir tasarım (`v`) bir düzen ve ölçülerden oluşur; `parcalar(v)` her parçanın şeklini (cm), malzemesini,
desenini ve istasyonunu verir. Atölye sınırları: rulo eni 140 cm, lazer tablası 140×300 cm, nakış alanı
40×60 cm (7 kafa aynı anda işler). Bu sınırları aşan parçalar program tarafından bölünür.
"""

import math
import re

RULO_ENI = 140  # cm
TABLA_BOYU = 300  # cm (lazer tablası 140×300)
NAKIS_EN, NAKIS_BOY = 40, 60  # cm, nakış makinesinin en büyük alanı
NAKIS_KAFA = 7  # aynı motif aynı anda kaç kez işlenir

DUZENLER = [
    ("halkali", "Bordürlü", "İç içe bordürler + orta; dikdörtgen ya da oval"),
    ("cerceve", "Dikdörtgen çerçeve", "Zemin + desenli bantlar; bantlar uç uca birleşir"),
    ("oval_serit", "Oval + nakış şeridi", "Oval zemin, ortadan geçen nakışlı şerit"),
    ("yuvarlak", "Yuvarlak halka", "Orta disk + parçalı desenli halka + dış halka"),
    ("seritler", "Şeritler", "Yan yana dikilmiş şeritler; eşit ya da serbest genişlikte"),
    ("izgara", "Kare ızgara", "Kare parçalar; dama, geçiş ya da karışık renk"),
    ("elmas", "Elmas (45°)", "Çapraz kare parçalar; merkezden kenara geçiş"),
    ("yarim", "İki parçalı", "Halı düz ya da çapraz iki bölgeye ayrılır"),
]
IZGARALI = ("seritler", "izgara", "elmas", "yarim")  # bu düzenlerde isteğe bağlı dış desenli bant da olur
# Atölyenin asıl yapısı "halkali": dış hat dikdörtgen ya da oval; dışarıdan içeriye en çok 4 halka, ortada büyük parça.
# Dikdörtgen halka 4 parça: uzun yanlar boydan boya, kısa üst/alt aralarına. Oval halka: düz yanlar + uç yayları.
# Diğer düzenler eski tasarımlar açılsın diye duruyor; bayi ekranında gösterilmez.
SEKILLER = [("dikdortgen", "Dikdörtgen"), ("oval", "Oval")]
HALKA_TURLERI = [("duz", "Düz"), ("desenli", "Lazer desenli"), ("nakisli", "Nakışlı")]
ORTA_TURLERI = [("duz", "Düz"), ("panel", "Nakış paneli"), ("serit", "Şerit")]
SERIT_TURLERI = [("desenli", "Lazer desenli"), ("nakisli", "Nakışlı")]
SERIT_YONLERI = [("boyuna", "Boyuna (uzunlamasına)"), ("enine", "Enine")]
EN_COK_HALKA = 4

# Renk aileleri: açıktan koyuya. Izgara / şerit / elmas parçaları bu sırayla boyanır.
AILELER = [
    ("krem_kahve", "Krem → kahve", ["beyaz_keten", "krem_keten", "acik_gri_keten", "vizon_keten", "kahve_keten"]),
    ("gri_antrasit", "Beyaz → antrasit", ["beyaz_keten", "acik_gri_keten", "gri_keten", "antrasit_keten"]),
    ("siyah_altin", "Siyah – altın", ["antrasit_keten", "varak_altin", "altin", "gumus"]),
    ("gri_gumus", "Gri – gümüş", ["acik_gri_keten", "varak_gumus", "gri_keten", "gumus_sim"]),
    ("toprak_bakir", "Toprak – bakır", ["krem_keten", "bakir_varak", "vizon_keten", "kahve_keten"]),
    ("kontrast", "Siyah – beyaz", ["beyaz_keten", "antrasit_keten"]),
]
AILE = {k: m for k, _, m in AILELER}
DIZILIMLER = [("gecis", "Merkezden kenara geçiş"), ("dama", "Dama (sırayla)"), ("karisik", "Karışık")]

# Suni deri malzemeler: doku = fotoğraf dokusu (tasarim_varlik/doku), yoksa renk.
MALZEMELER = [
    # katalogdaki lazer serilerinin malzemeleri (İpek Peluş, Peluche, Bienca, Rono); adlar geçici
    ("pelus_krem", "Krem peluş", "#ded8d3"),
    ("pelus_beyaz", "Beyaz peluş", "#efece6"),
    ("pelus_gri", "Gri peluş", "#9a9a9c"),
    ("pelus_vizon", "Vizon peluş", "#8c7a68"),
    ("pelus_taba", "Taba peluş", "#96552d"),
    ("pelus_pembe", "Pembe peluş", "#deb4b4"),
    ("pelus_lacivert", "Lacivert peluş", "#283458"),
    ("pelus_siyah", "Siyah peluş", "#262424"),
    # Bienca – müşteri kartelası BN01–BN05 (BN01–04 2026-12-15 yeni varak kartelası, BN05 Süheyla çekimi)
    ("bienca_bn01", "Bienca BN01 Krem & altın varak", "#b3a792"),
    ("bienca_bn02", "Bienca BN02 Füme & gümüş varak", "#6f6c67"),
    ("bienca_bn03", "Bienca BN03 Açık gri & altın varak", "#b0a28d"),
    ("bienca_bn04", "Bienca BN04 Koyu kahve & krem varak", "#847970"),
    ("bienca_bn05", "Bienca BN05 Siyah & gümüş varak", "#2c2a23"),
    # Rono (üçlü lamine: süet + keçe + Rono) – müşteri kartelası RN01–RN07 (2026-12-15 yeni simli kartela, kodlar aynı). Anahtarlar eski kayıtlar için aynı.
    ("acik_gri_keten", "Rono RN01 Taş grisi simli", "#85817d"),
    ("gri_keten", "Rono RN02 Antrasit simli", "#4e4e4d"),
    ("krem_keten", "Rono RN03 Açık bej simli", "#c2b3a0"),
    ("antrasit_keten", "Rono RN04 Siyah simli", "#1c1c1c"),
    ("vizon_keten", "Rono RN05 Bronz simli", "#826949"),
    ("kahve_keten", "Rono RN06 Koyu kahve simli", "#413228"),
    ("beyaz_keten", "Rono RN07 Ekru simli", "#dcd6c9"),
    # varaklı / simli / metalik
    ("varak_altin", "Beyaz-altın varak", "#e9dcbc"),
    ("varak_gumus", "Beyaz-gümüş varak", "#cfd0d1"),
    ("bakir_varak", "Gri-bakır varak", "#b7a99a"),
    ("varak_sampanya", "Şampanya varak", "#ddd0b8"),
    ("gumus_sim", "Gümüş sim", "#b9bbbe"),
    # diğer
    ("siyah_kadife", "Siyah kadife", "#151417"),
    ("gri_kadife", "Gri kadife", "#a7a6a3"),
    ("dalgali_pelus", "Dalgalı peluş", "#d9d3c8"),
    ("krem_deri", "Krem deri", "#e4d6b8"),
    ("siyah_deri", "Siyah deri", "#1f1d1c"),
    ("altin", "Altın (düz metalik)", "#d6b26a"),
    ("gumus", "Gümüş (düz metalik)", "#c2c5c9"),
]
# Kartelada olmayan eski malzemeler: eski kayıtlar açılınca en yakın Rono rengine çevrilir.
ESKI_MALZEME = {"bej_keten": "krem_keten", "siyah_keten": "antrasit_keten", "rona_kahve_simli": "kahve_keten",
                "bienca_krem": "bienca_bn01", "bienca_gri": "bienca_bn03",
                "siyah_simli": "antrasit_keten", "altin_ayna": "altin"}  # 2026-11-09: BN05 geri geldi; 2026-12-02: eski BN05 resmi = BN01, BN05 = siyah & gümüş (Süheyla çekimi)  # 2026-11-05: simli ve ayna altın kalktı
# Kartelalı seriler: modelin bütün parçaları yalnız kendi kartelasından; ince çizgiler metalik; kenar kartelaya bağlı.
KARTELA_MALZEMELERI = {
    "RNO": ["acik_gri_keten", "gri_keten", "krem_keten", "antrasit_keten", "vizon_keten", "kahve_keten", "beyaz_keten"],
    "BNA": ["bienca_bn01", "bienca_bn02", "bienca_bn03", "bienca_bn04", "bienca_bn05"],
}
METALIK = ["altin", "gumus"]


def kartela_malzemesi(kod):
    """Kartela kodu (RN03, BN05) → stüdyodaki malzeme anahtarı; bilinmiyorsa "". Sıraya değil koda bakılır
    (2026-12-16: Showroom kartelasında BN05 listede başta olduğu için her Bienca kartı kaymış deriyi açıyordu)."""
    kod = (kod or "").strip().upper()
    on = {"RN": "RNO", "BN": "BNA"}.get(kod[:2])
    if not on or not kod[2:].isdigit():
        return ""
    liste = KARTELA_MALZEMELERI[on]
    i = int(kod[2:]) - 1
    return liste[i] if 0 <= i < len(liste) else ""
# Hazır modellerin eski malzemeleri kartelada en yakın karşılığına (katalog fotoğrafına bakarak)
KARTELA_ESLEME = {
    "RNO": {"pelus_gri": "gri_keten", "pelus_krem": "krem_keten", "bienca_gri": "gri_keten", "bienca_krem": "krem_keten",
            "pelus_beyaz": "beyaz_keten", "pelus_siyah": "antrasit_keten", "pelus_vizon": "vizon_keten",
            "pelus_taba": "kahve_keten"},
    "BNA": {"bienca_krem": "bienca_bn01", "bienca_gri": "bienca_bn03", "pelus_krem": "bienca_bn01",
            "pelus_taba": "bienca_bn02", "pelus_siyah": "bienca_bn02", "pelus_lacivert": "bienca_bn03",
            "bakir_varak": "bienca_bn04", "pelus_beyaz": "bienca_bn01", "pelus_gri": "bienca_bn03"},
}
MALZEME_ALANLARI = ["zemin", "panel_malzeme", "serit_malzeme", "madalyon_malzeme"] + [f"h{i}_malzeme" for i in range(1, 5)]


def seri_kartelasi(katalog):
    """'RNO-003' → Rono kartelası anahtarı ('RNO'); kartelasız seri / serbest tasarım → None."""
    on = (katalog or "")[:3]
    return on if on in KARTELA_MALZEMELERI else None


def kartela_secenekleri(on):
    """Bu seride seçilebilen malzemeler (kartela + ince çizgi için metalik)."""
    return KARTELA_MALZEMELERI[on] + METALIK


def kartelaya_uydur(v, on):
    """Zemin serinin kartelasında; bantlar Rono ya da Bienca + altın/gümüş; biye Rono / Bienca rengi ya da altın/gümüş."""
    izinli, esle = kartela_secenekleri(on), KARTELA_ESLEME[on]
    # 2026-12-10: kullanılan zemin / bordür / madalyon Rono, Bienca ya da peluş olabilir; kullanılmayan (ör. kapalı
    # madalyon) alanın varsayılanı yine kartelaya çekilir (açılınca kartela rengiyle gelsin)
    aile, kullanilan = AILE_MALZEMELERI[on], set(kullanilan_malzeme_alanlari(v))
    kartela = set(izinli) | {m for liste in KARTELA_MALZEMELERI.values() for m in liste}
    ilk = KARTELA_MALZEMELERI[on][0]
    for alan in MALZEME_ALANLARI:
        bant_izinli = kartela | set(aile["bordur"]) if alan in kullanilan else kartela
        uygun = list(aile["zemin"]) if alan == "zemin" else bant_izinli
        if alan == "zemin":  # katalog fotoğrafında ortası öteki kartelada olan model (ör. BNA-011 siyah Rono orta)
            kendi = FOTO_RENK.get(v.get("katalog") or v.get("hazir") or "", {}).get("zemin")
            uygun = uygun + ([kendi] if kendi else [])
        if alan in v and v[alan] not in uygun:
            v[alan] = esle.get(v[alan], ilk)
            if v[alan] not in uygun:
                v[alan] = ilk
    if v.get("madalyon_cerceve") and v["madalyon_cerceve"] not in izinli:
        v["madalyon_cerceve"] = esle.get(v["madalyon_cerceve"], "altin")
    tum_kartela = {m for liste in KARTELA_MALZEMELERI.values() for m in liste}
    if v.get("kenar_renk") not in tum_kartela and v.get("kenar_renk") not in METALIK:
        # biye / lanfel: zeminden ayrı görünen kartela rengi (dış halka düz kartela rengiyse o)
        dis = v.get("h1_malzeme") if v.get("halka_sayisi") else None
        v["kenar_renk"] = dis if dis in KARTELA_MALZEMELERI[on] else (
            v["zemin"] if v.get("zemin") in KARTELA_MALZEMELERI[on] else ilk)
    return v
MALZEME_AD = {k: a for k, a, _ in MALZEMELER}
MALZEME_HEX = {k: h for k, _, h in MALZEMELER}
for _eski, _yeni in ESKI_MALZEME.items():
    MALZEME_AD[_eski], MALZEME_HEX[_eski] = MALZEME_AD[_yeni], MALZEME_HEX[_yeni]
ALTLAR = [("yok", "Boş (altı yok)"), ("siyah", "Siyah"), ("kahve", "Kahve"), ("krem", "Krem"), ("altin_sim", "Altın sim"),
          ("gumus_sim", "Gümüş sim"), ("siyah_rugan", "Siyah rugan")]
# Peluş modellerde (IPS/PCH) bordür zemini = lazer deseninin altındaki peluş (2026-12-01, kullanıcı: desen değişince
# geniş krem alan sabit kalıyordu). Zemindeki peluş renklerinin aynısı.
PELUS_ALTLAR = [(k, MALZEME_AD[k]) for k in ("pelus_krem", "pelus_beyaz", "pelus_gri", "pelus_vizon", "pelus_siyah")]
NAKISLAR = [("yok", "Nakış yok"), ("grek_kare", "Grek kare (altın iplik)"), ("grek_kare_gumus", "Grek kare (gümüş iplik)")]

# Nakış makinesindeki motifler (atölyenin nakış kataloğundan; ölçüler nakış dosyasındaki gibi, cm).
# tur "serit": uç uca dizilmek için yapılmış bant motifi; "tek": tek başına motif.
# Marka logoları (FF, GG, LV, Medusa) ve görüntüsü bozuk olanlar (2026-10-30, kullanıcı onayı) listede yok. Maske: tasarim_varlik/nakis/<kod>.png
NAKIS_MOTIFLERI = [  # atölye nakış kataloğu (2026-11-06, marka logoları yok); ölçü cm
    ("61.01", "Grek madalyon", 11.5, 11.5, "tek"),
    ("60.03", "Grek köşe", 10.7, 10.0, "tek"),
    ("56.01", "Bienna Fur logo", 15.0, 15.0, "tek"),
    ("57.01", "Elmas kafes", 40.0, 25.0, "tek"),
    ("75.01", "Grek madalyon panelleri", 40.0, 43.0, "tek"),
    ("60.01", "Grek şerit", 40.0, 10.0, "serit"),
    ("60.04", "Çift Grek şerit", 40.0, 30.0, "serit"),
    ("68.01", "İnce Grek şerit", 40.0, 6.0, "serit"),
    ("62.01", "Madalyon şeridi", 40.0, 9.8, "serit"),
    ("65.01", "Zincir", 39.7, 3.2, "serit"),
    ("79.01", "Çiçek dalı", 40.0, 18.0, "serit"),  # 2026-11-26: ölçü ve maske makinenin dikiş dosyasından (DSZ)
    ("81.01", "Dalgalı örgü", 40.0, 18.0, "serit"),
    ("82.01", "Dalgalı örgü (dar)", 18.0, 10.0, "tek"),
    ("77.03", "Grek harf (G)", 40.0, 18.0, "serit"),  # 2026-11-26: maske DSZ dosyasından (üst/alt bant dahil)
]
MOTIF = {k: {"ad": a, "en": e, "boy": b, "tur": t} for k, a, e, b, t in NAKIS_MOTIFLERI}
MOTIFLER = [(k, f"{k} {a}") for k, a, _, _, _ in NAKIS_MOTIFLERI]
ESKI_MOTIF = {"grek_kare": "61.01", "grek_kare_gumus": "61.01",  # ilk sürümün motif adları
              # iyi görünmediği için kaldırılan motifler (2026-11-05) → en yakını
              "61.02": "61.01", "54.01": "61.01", "73.01": "57.01", "74.01": "60.01",
              "60.05": "60.04", "61.03": "61.01", "76.03": "75.01"}
IPLIKLER = [("altin", "Altın", "#c9a75e"), ("gumus", "Gümüş", "#c2c5c9"), ("bej", "Bej", "#b9a582"),
            ("beyaz", "Beyaz", "#f1ede4"), ("kahve", "Kahve", "#6b5440"), ("siyah", "Siyah", "#1e1d1c")]
IPLIK_HEX = {k: h for k, _, h in IPLIKLER}
MOTIF_PAY = 2  # motifin iki yanında kalan en az pay (cm)
# suni deri tasarımda gösterilmeyen lazer desenleri; DB012 / DB014 yalnız köşeye motif koyar, bordür boş görünür
# (2026-11-16, bayi denemesi: bayi desensiz bordür sanıyordu)
# DB003 = LZ03 Dama, DB007 = LZ05 Line (2026-11-26 aynı DXF): seçimde bir kez görünsün, eski kayıtlar çalışır
GIZLI_DESENLER = {"DB002", "DB003", "DB007", "DB010", "DB011", "DB012", "DB014"}
MADALYONLAR = [("yok", "Yok"), ("duz", "Sade"), ("nakisli", "Nakışlı")]  # "duz" = nakışsız (2026-12-11: ekranda "Sade")


def motif_kisa(kod):
    return min(MOTIF[kod]["en"], MOTIF[kod]["boy"])


def motif_uzun(kod):
    return max(MOTIF[kod]["en"], MOTIF[kod]["boy"])
KENARLAR = [("biye", "Biye"), ("lanfel", "Lanfel")]
KENAR_RENKLERI = [("altin", "Altın"), ("gumus", "Gümüş"), ("siyah", "Siyah"), ("beyaz", "Beyaz"), ("bej", "Bej")]
# Kartelalı serilerde biye / lanfel kartela renginden (Rono RN.., Bienca BN..)
KENAR_KARTELA = [(k, MALZEME_AD[k]) for liste in KARTELA_MALZEMELERI.values() for k in liste]


# Model ailesine göre seçilebilen malzemeler (2026-11-23, kullanıcı: "tasarımda her şey seçilebiliyor, sadeleşsin").
# Modelin katalogdaki kendi rengi her zaman seçilebilir (izinli_mi).
# atölyede olmayan peluş renkleri (2026-11-24, kullanıcı): yeni tasarımda seçilemez, Fikir ver'de çıkmaz; eski kayıtta
# seçiliyse görünür kalır
KALDIRILAN_MALZEMELER = {"pelus_pembe", "pelus_taba", "pelus_lacivert"}
PELUS = [k for k, _, _ in MALZEMELER if k.startswith("pelus_") and k not in KALDIRILAN_MALZEMELER]
_RONO, _BIENCA = KARTELA_MALZEMELERI["RNO"], KARTELA_MALZEMELERI["BNA"]
# 2026-12-10 (kullanıcı): zemin, düz bordür ve madalyon her modelde Rono, Bienca ya da peluş olabilir (modelin kendi
# ailesi listede başta); LAZER DESENLİ bordür / şerit yalnız Bienca ya da altın / gümüş; nakışlı parça
# Rono ya da Bienca (peluşa lazer ve nakış yapılamaz: pelus_yasakli_alanlar). "kendi" = ailenin kendi kartelası (Fikir ver).
def _aile(kendi, oteki1, oteki2, kenar, metal=False):
    hepsi = kendi + oteki1 + oteki2
    return {"kendi": kendi, "zemin": hepsi, "bordur": hepsi + (METALIK if metal else []),
            "desenli": _BIENCA + METALIK, "madalyon": hepsi, "kenar": kenar}


_PELUS_AILE = _aile(PELUS, _BIENCA, _RONO, METALIK)
AILE_MALZEMELERI = {
    "IPS": _PELUS_AILE, "PCH": _PELUS_AILE,
    "RNO": _aile(_RONO, _BIENCA, PELUS, _RONO + METALIK),
    "BNA": _aile(_BIENCA, _RONO, PELUS, _BIENCA + METALIK, metal=True),
}


def alan_turu(alan, v=None):
    """Form alanı → malzeme parça türü (zemin / bordur / desenli / madalyon / kenar). v verilirse lazer desenli
    bordür ve şerit 'desenli' sayılır."""
    if alan in ("zemin", "madalyon_malzeme", "kenar_renk"):
        return {"zemin": "zemin", "madalyon_malzeme": "madalyon", "kenar_renk": "kenar"}[alan]
    if v:
        if alan.startswith("h") and alan.endswith("_malzeme") and v.get(alan[:-8] + "_tur") == "desenli":
            return "desenli"
        if alan == "serit_malzeme" and v.get("orta") == "serit" and v.get("serit_tur") == "desenli":
            return "desenli"
    return "bordur"  # h1..h4_malzeme, serit_malzeme, panel_malzeme


def izinli_mi(katalog, alan, deger, v=None):
    """Bu model ailesinde bu parçaya bu malzeme seçilebilir mi (ailesiz / serbest tasarımda hep evet). v (tasarım
    değerleri) verilirse lazer desenli parçada yalnız desenli listesi."""
    kendi = hazir_degerler(katalog).get(alan) if katalog and (katalog in HAZIR or katalog in FOTO_RENK) else None
    if deger in KALDIRILAN_MALZEMELER and deger != kendi:
        return False
    aile = AILE_MALZEMELERI.get((katalog or "")[:3])
    if not aile or not katalog:
        return True
    return deger in aile[alan_turu(alan, v)] or deger == kendi


def kenar_secenekleri():
    return KENAR_RENKLERI + KENAR_KARTELA


KENAR_AD = dict(kenar_secenekleri())

VARSAYILAN = {
    "duzen": "halkali", "en": 120, "boy": 180, "pay": 1,
    # halkalı
    "sekil": "dikdortgen", "halka_sayisi": 2,
    "a1_gen": 0, "a2_gen": 0, "a3_gen": 0,  # eski kayıtlar bitişik kalır; yeni tasarımda ara_bantla 10 cm verir
    "h1_tur": "duz", "h1_gen": 12, "h1_malzeme": "beyaz_keten", "h1_desen": "", "h1_nakis": "61.01",
    "h2_tur": "desenli", "h2_gen": 14, "h2_malzeme": "antrasit_keten", "h2_desen": "DB003", "h2_nakis": "61.01",
    "h3_tur": "duz", "h3_gen": 8, "h3_malzeme": "antrasit_keten", "h3_desen": "", "h3_nakis": "61.01",
    "h4_tur": "duz", "h4_gen": 8, "h4_malzeme": "beyaz_keten", "h4_desen": "", "h4_nakis": "61.01",
    "orta": "duz", "panel_en": 40, "panel_boy": 60, "panel_malzeme": "beyaz_keten", "motif_adet": 1, "iplik": "altin",
    "madalyon": "yok", "madalyon_cap": 28, "madalyon_malzeme": "pelus_krem", "madalyon_cerceve": "varak_altin",
    "madalyon_motif": "61.01",
    "serit_tur": "desenli", "serit_yon": "boyuna", "serit_adet": 1, "serit_desen": "DB003",
    # çerçeve
    "dis_bant": 8, "dis_malzeme": "antrasit_keten", "dis_desen": "",
    "ara": 14, "ara_malzeme": "beyaz_keten",
    "ic_bant": 12, "ic_malzeme": "antrasit_keten", "ic_desen": "DB003",
    "zemin": "beyaz_keten", "desen_alti": "kahve",
    # oval + şerit
    "serit": 26, "serit_malzeme": "beyaz_keten", "nakis": "grek_kare", "motif": 22, "aralik": 4,
    # yuvarlak
    "cap": 200, "dis_halka": 26, "desen_halka": 24, "halka_malzeme": "siyah_kadife",
    "desen_malzeme": "varak_gumus", "desen": "DB003",
    "kenar": "biye", "kenar_renk": "altin",
    # şerit / ızgara / elmas / iki parçalı
    "aile": "krem_kahve", "dizilim": "gecis", "hucre": 40, "serit_sayisi": 7, "yon": "dikey", "serbest": "",
    "tohum": 1, "bolme": "capraz", "ikinci": "kahve_keten",
}

# Atölye halıları (başlangıç noktası); hepsi halkalı yapıda.
def _h(*halkalar):
    d = {"halka_sayisi": len(halkalar)}
    for i, (tur, gen, mal, ek) in enumerate(halkalar, 1):
        d.update({f"h{i}_tur": tur, f"h{i}_gen": gen, f"h{i}_malzeme": mal,
                  f"h{i}_desen": ek if tur == "desenli" else "", f"h{i}_nakis": ek if tur == "nakisli" else "61.01"})
    return d


# Hazır modeller = katalogdaki tamamen lazerle üretilen seriler (İpek Peluş, Bienca, Peluche, Rono).
# Kartta katalog fotoğrafı görünür (katalog_tohum/model). Değerler o modele en yakın tasarımdır; programın henüz
# kuramadığı yapıdaki modeller (çapraz/kavisli çizgi, köşe parçası, dama) yalnız "olduğu gibi sipariş" edilir.
G = "DB015"  # Grek bant (lazer)


def _k(zemin, *halkalar, sekil="dikdortgen", en=160, boy=230, madalyon=None, **ek):
    d = {"sekil": sekil, "en": en, "boy": boy, "zemin": zemin, "orta": "duz", **_h(*halkalar), **ek}
    if madalyon:
        cerceve = next((h[2] for h in halkalar if h[2] in ("altin", "gumus")), "altin")
        d.update(madalyon="duz", madalyon_malzeme=madalyon, madalyon_cerceve=cerceve, madalyon_cap=28)
    return d


def _serit(zemin, halka, tur, yon, adet, gen, mal, desen):
    return _k(zemin, halka, orta="serit", serit_tur=tur, serit_yon=yon, serit_adet=adet, serit=gen,
              serit_malzeme=mal, serit_desen=desen)


A, GU = "altin", "gumus"  # katalogdaki bantlar düz metalik
KATALOG_SERILERI = [("IPS", "İpek Peluş"), ("BNA", "Bienca"), ("PCH", "Peluche"), ("RNO", "Rono")]
EK_SERILER = [("MM", "Müşteri modelleri")]  # ofisin müşteri fotoğraflarından eklediği modeller (yalnız olduğu gibi sipariş)
KATALOG_DEGER = {
    # İpek Peluş
    "IPS-435": _k("pelus_krem", ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-439": _k("pelus_krem", ("duz", 8, A, ""), madalyon="pelus_krem"),
    "IPS-440": _k("pelus_gri", ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-442": _k("pelus_siyah", ("duz", 5, A, ""), ("duz", 14, "pelus_siyah", ""), ("duz", 3, "pelus_beyaz", "")),
    "IPS-448": _k("pelus_krem", ("desenli", 10, A, G), ("duz", 8, "pelus_krem", ""), ("duz", 3, A, ""), madalyon="pelus_krem"),
    "IPS-449": _k("pelus_krem", ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-451": _k("pelus_gri", ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-452": _k("pelus_krem", ("desenli", 10, GU, G), madalyon="pelus_beyaz"),
    "IPS-453": _k("pelus_gri", ("duz", 10, GU, ""), ("duz", 6, "pelus_gri", ""), ("duz", 3, GU, "")),
    "IPS-454": _k("pelus_krem", ("duz", 14, A, ""), madalyon="pelus_krem"),
    "IPS-455": _k("pelus_siyah", ("duz", 10, A, ""), ("duz", 10, "pelus_siyah", ""), ("duz", 3, A, "")),
    "IPS-456": _k("pelus_beyaz", ("duz", 12, GU, ""), madalyon="pelus_beyaz"),
    "IPS-457": _k("pelus_siyah", ("desenli", 10, A, G), ("duz", 10, "pelus_siyah", ""), ("duz", 3, "pelus_beyaz", ""),
                  madalyon="pelus_beyaz"),
    "IPS-458": _k("pelus_siyah", ("desenli", 10, A, G), ("duz", 12, "pelus_siyah", ""), ("duz", 3, "pelus_beyaz", ""),
                  madalyon="pelus_krem"),
    "IPS-459": _k("pelus_krem", ("duz", 14, A, "")),
    "IPS-460": _k("pelus_siyah", ("duz", 12, A, ""), madalyon="pelus_krem"),
    "IPS-461": _k("pelus_krem", ("duz", 10, A, ""), madalyon="pelus_krem"),
    "IPS-462": _k("pelus_siyah", ("duz", 3, A, ""), ("duz", 10, "pelus_siyah", ""), ("duz", 3, A, "")),
    "IPS-463": _k("pelus_krem", ("duz", 14, "pelus_siyah", ""), ("desenli", 10, GU, G), madalyon="pelus_pembe"),
    "IPS-465": _k("pelus_krem", ("duz", 14, "pelus_siyah", ""), ("duz", 8, A, "")),
    "IPS-466": _k("pelus_krem", ("duz", 10, A, "")),
    "IPS-467": _k("pelus_taba", ("desenli", 10, "pelus_beyaz", G), ("duz", 10, "pelus_taba", ""), ("duz", 3, "pelus_beyaz", ""),
                  madalyon="pelus_beyaz"),
    "IPS-468": _k("pelus_beyaz", ("duz", 10, "pelus_krem", "")),
    "IPS-469": _k("pelus_taba", ("desenli", 12, "pelus_beyaz", G), sekil="oval"),
    "IPS-470": _k("pelus_krem", ("duz", 14, "pelus_siyah", ""), ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-471": _k("pelus_gri", ("desenli", 10, GU, G), madalyon="pelus_beyaz"),
    "IPS-473": _k("pelus_krem", ("duz", 10, "pelus_pembe", ""), ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-475": _k("pelus_siyah", ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-476": _k("pelus_siyah", ("desenli", 10, GU, G), madalyon="pelus_beyaz"),
    "IPS-477": _k("pelus_krem", ("desenli", 10, A, G), madalyon="pelus_krem"),
    "IPS-478": _k("pelus_siyah", ("desenli", 10, GU, G), madalyon="pelus_beyaz"),
    "IPS-481": _k("pelus_krem", ("duz", 14, "pelus_siyah", ""), ("desenli", 10, GU, G), madalyon="pelus_krem"),
    "IPS-482": _k("pelus_krem", ("duz", 12, "pelus_pembe", ""), ("desenli", 8, A, G), sekil="oval"),
    "IPS-483": _k("pelus_beyaz", ("desenli", 8, A, G), sekil="oval", en=100),
    "IPS-484": _k("pelus_siyah", ("duz", 20, "pelus_siyah", ""), ("desenli", 10, GU, G), sekil="oval", en=200, boy=200,
                  madalyon="pelus_beyaz"),
    "IPS-485": _k("pelus_siyah", ("duz", 12, "pelus_siyah", ""), ("desenli", 8, GU, G), ("duz", 14, "pelus_siyah", ""),
                  ("desenli", 6, GU, G), sekil="oval", en=200, boy=200, madalyon="pelus_beyaz"),
    # Bienca
    "BNA-001": _k("bienca_krem", ("desenli", 8, "bienca_krem", "DB005")),
    "BNA-002": _k("bienca_gri", ("desenli", 18, GU, "DB003")),
    "BNA-003": _k("pelus_krem", ("desenli", 18, "bienca_krem", "DB013")),
    "BNA-004": _k("bakir_varak", ("desenli", 16, A, "DB001")),
    "BNA-005": _k("bienca_gri", ("desenli", 14, "bienca_gri", "DB005")),
    "BNA-006": _k("bienca_gri", ("desenli", 10, "bienca_gri", "DB009")),
    "BNA-007": _k("bienca_krem", ("desenli", 12, "bienca_krem", "DB004")),
    "BNA-008": _k("bienca_krem", ("desenli", 12, "bienca_krem", "DB013")),
    "BNA-009": _k("bienca_krem", ("desenli", 8, A, "DB001")),
    "BNA-010": _k("pelus_taba", ("duz", 4, A, ""), ("desenli", 16, "bienca_gri", "DB005"), sekil="oval"),
    "BNA-011": _k("pelus_siyah", ("duz", 4, A, ""), ("duz", 22, "bienca_gri", "")),
    "BNA-013": _k("pelus_taba", ("duz", 26, "bienca_gri", "")),
    "BNA-014": _k("pelus_lacivert", ("desenli", 16, "bienca_krem", "DB013")),
    "BNA-015": _k("pelus_lacivert", ("desenli", 18, "bienca_gri", "DB006"), sekil="oval"),
    "BNA-016": _k("bienca_krem", ("desenli", 14, "bienca_krem", "DB003"), sekil="oval"),
    "BNA-017": _serit("bienca_gri", ("duz", 4, "bienca_gri", ""), "desenli", "enine", 2, 30, "bienca_gri", "DB005"),
    "BNA-018": _k("bienca_krem", ("desenli", 16, "bakir_varak", "DB001")),
    "BNA-019": _k("bienca_krem", ("desenli", 16, "bienca_gri", "DB004")),
    "BNA-021": _serit("pelus_lacivert", ("duz", 3, A, ""), "desenli", "boyuna", 2, 18, A, "DB009"),
    "BNA-025": _k("pelus_siyah", ("duz", 3, A, ""), ("duz", 18, "pelus_siyah", ""), ("duz", 4, A, "")),
    "BNA-026": _k("bienca_krem", ("desenli", 14, "bienca_krem", "DB008")),
    # Peluche
    "PCH-002": _k("pelus_siyah", ("desenli", 12, A, "DB013"), madalyon="pelus_krem"),
    "PCH-003": _k("pelus_beyaz", ("desenli", 12, GU, "DB013"), madalyon="pelus_beyaz"),
    "PCH-004": _k("pelus_beyaz", ("duz", 4, "pelus_siyah", ""), ("desenli", 16, GU, "DB005")),
    "PCH-005": _k("pelus_gri", ("desenli", 16, GU, "DB001"), madalyon="pelus_gri"),
    "PCH-006": _k("pelus_beyaz", ("desenli", 12, A, "DB013"), madalyon="pelus_krem"),
    "PCH-008": _k("pelus_beyaz", ("desenli", 14, A, "DB005"), madalyon="pelus_beyaz"),
    "PCH-009": _k("pelus_krem", ("desenli", 14, GU, "DB006"), sekil="oval", madalyon="pelus_beyaz"),
    "PCH-010": _k("pelus_siyah", ("duz", 6, "pelus_siyah", ""), ("desenli", 14, GU, "DB006"), sekil="oval"),
    "PCH-011": _k("pelus_siyah", ("desenli", 12, A, "DB013"), madalyon="pelus_krem"),
    "PCH-012": _k("pelus_beyaz", ("duz", 10, "pelus_beyaz", ""), ("desenli", 10, A, "DB013"), sekil="oval",
                  madalyon="pelus_krem"),
    "PCH-013": _k("pelus_siyah", ("desenli", 16, GU, "DB006"), madalyon="pelus_beyaz"),
    "PCH-014": _k("pelus_beyaz", ("desenli", 12, GU, "DB005")),
    "PCH-015": _k("pelus_siyah", ("desenli", 12, GU, "DB013"), madalyon="pelus_beyaz"),
    "PCH-016": _k("pelus_beyaz", ("desenli", 12, A, "DB013"), madalyon="pelus_krem"),
    # Rono
    "RNO-001": _k("pelus_gri", ("desenli", 12, GU, "DB001")),
    "RNO-002": _serit("pelus_gri", ("duz", 4, GU, ""), "desenli", "boyuna", 1, 24, "kahve_keten", "DB006"),
    "RNO-003": _k("pelus_gri", ("desenli", 14, A, "DB004")),
    "RNO-004": _k("pelus_krem", ("duz", 3, A, ""), ("desenli", 10, "bienca_gri", "DB001")),
    "RNO-005": _k("pelus_krem", ("duz", 16, "pelus_krem", ""), ("desenli", 8, "bienca_gri", "DB013")),
    # kullanıcının çektiği Rono fotoğrafları (2026-11-16; değerler FOTO_RENK'te)
    **{k: _k("beyaz_keten") for k in ("RNO-007", "RNO-009", "RNO-010", "RNO-011", "RNO-012")},
    # 2026-12-15 yeni modeller (Drive 'Yeni Eklenecek'; değerler FOTO_RENK'te)
    **{k: _k("beyaz_keten") for k in ("RNO-015", "RNO-016", "RNO-017", "RNO-019", "RNO-020", "RNO-021", "RNO-022",
                                      "RNO-024", "BNA-030")},
}
HAZIRLAR = [(k, dict(KATALOG_SERILERI)[k[:3]], d) for k, d in KATALOG_DEGER.items()]
HAZIR = {k: d for k, _, d in HAZIRLAR}


# --- Değerleri temizleme --------------------------------------------------------


def _sayi(deger, varsayilan, alt, ust):
    try:
        s = float(str(deger).replace(",", "."))
    except (TypeError, ValueError):
        s = varsayilan
    if math.isnan(s):
        s = varsayilan
    return round(min(max(s, alt), ust), 1)


def _sec(deger, secenekler, varsayilan):
    deger = ESKI_MALZEME.get(deger, deger)
    anahtarlar = [s[0] for s in secenekler]
    return deger if deger in anahtarlar else varsayilan


# Gerçekçi görünüm için seçilen 10 model: renkler katalog fotoğrafına bakılarak (2026-11-06)
SECILI_MODELLER = ["RNO-001", "RNO-003", "RNO-004", "RNO-005", "BNA-001", "BNA-003", "BNA-005", "BNA-009", "BNA-018",
                   "BNA-026"]
def _yapi(zemin, kenar, *halkalar, alt="yok", **ek):
    """Katalog fotoğrafından ölçülen yapı: halkalar dıştan içe (tür, genişlik cm, malzeme, desen); ek: orta şerit,
    oval şekil vb. doğrudan alanlar."""
    d = {"duzen": "halkali", "sekil": "dikdortgen", "orta": "duz", "zemin": zemin, "kenar": "biye", "kenar_renk": kenar,
         "halka_sayisi": len(halkalar), "desen_alti": alt, **ek}
    for i, (tur, gen, mal, desen) in enumerate(halkalar, 1):
        d.update({f"h{i}_tur": tur, f"h{i}_gen": gen, f"h{i}_malzeme": mal, f"h{i}_desen": desen})
    return d


FOTO_RENK = {
    "RNO-001": _yapi("gri_keten", "gumus", ("duz", 10, "bienca_bn01", ""), ("desenli", 10, "bienca_bn01", "LZ04"),
                     ("duz", 4, "bienca_bn01", "")),
    "RNO-003": _yapi("acik_gri_keten", "altin", ("duz", 11, "bienca_bn04", ""), ("desenli", 10, "bienca_bn04", "LZ05"),
                     ("duz", 5, "bienca_bn04", "")),
    "RNO-004": _yapi("beyaz_keten", "altin", ("duz", 5, "bienca_bn01", ""), ("desenli", 11, "beyaz_keten", "LZ04"),
                     ("duz", 4, "beyaz_keten", "")),
    "RNO-005": _yapi("beyaz_keten", "altin", ("duz", 21, "krem_keten", ""), ("duz", 4.5, "gumus", ""),
                     ("desenli", 10, "beyaz_keten", "LZ01")),
    "BNA-001": _yapi("bienca_bn01", "bienca_bn01", ("desenli", 15, "bienca_bn01", "LZ02")),
    "BNA-003": _yapi("bienca_bn01", "altin", ("desenli", 28, "antrasit_keten", "LZ03"), alt="krem"),
    "BNA-005": _yapi("bienca_bn01", "gumus", ("desenli", 24, "gumus", "LZ01"), alt="krem"),
    "BNA-009": _yapi("bienca_bn04", "altin", ("desenli", 25, "bienca_bn04", "LZ02")),
    "BNA-018": _yapi("bienca_bn01", "gumus", ("desenli", 28, "kahve_keten", "LZ02")),
    "BNA-026": _yapi("bienca_bn01", "altin", ("duz", 7, "bienca_bn01", ""), ("desenli", 17, "bienca_bn01", "LZ02"),
                     ("duz", 3, "altin", "")),
    # 2026-11-10: kalan Rono / Bienca katalog modelleri (fotoğraftan; desen en yakın LZ)
    "RNO-002": _yapi("beyaz_keten", "gumus", orta="serit", serit_tur="desenli", serit_yon="boyuna", serit_adet=1,
                     serit=24, serit_malzeme="kahve_keten", serit_desen="LZ08"),
    "BNA-002": _yapi("bienca_bn03", "gumus", ("desenli", 21, "gumus", "LZ03"), alt="krem"),
    "BNA-004": _yapi("bienca_bn02", "bienca_bn02", ("desenli", 19, "bienca_bn02", "LZ06")),
    "BNA-006": _yapi("bienca_bn03", "gumus", ("desenli", 19, "bienca_bn03", "LZ04"), alt="gumus_sim"),
    "BNA-007": _yapi("bienca_bn03", "gumus", ("desenli", 23, "gumus", "LZ04"), alt="krem"),
    "BNA-008": _yapi("bienca_bn02", "gumus", ("desenli", 24, "gumus", "LZ07"), alt="gumus_sim"),
    "BNA-010": _yapi("kahve_keten", "altin", ("desenli", 25, "bienca_bn02", "LZ03"), sekil="oval"),
    "BNA-011": _yapi("antrasit_keten", "gumus", ("desenli", 28, "bienca_bn03", "LZ07"), alt="gumus_sim"),
    "BNA-013": _yapi("kahve_keten", "gumus", ("desenli", 23, "bienca_bn03", "LZ02"), alt="gumus_sim"),
    "BNA-014": _yapi("pelus_lacivert", "altin", ("desenli", 23, "krem_keten", "LZ01")),
    "BNA-015": _yapi("pelus_lacivert", "gumus", ("desenli", 25, "gumus", "LZ05"), alt="gumus_sim", sekil="oval"),
    "BNA-016": _yapi("bienca_bn04", "altin", ("desenli", 22, "bienca_bn04", "LZ01"), sekil="oval"),
    "BNA-017": _yapi("gumus", "gumus", orta="serit", serit_tur="desenli", serit_yon="enine", serit_adet=2, serit=40,
                     serit_malzeme="gumus", serit_desen="LZ06", aralik=100),
    "BNA-019": _yapi("bienca_bn01", "altin", ("duz", 4, "altin", ""), ("desenli", 22, "altin", "FD01")),
    "BNA-021": _yapi("pelus_lacivert", "altin", orta="serit", serit_tur="desenli", serit_yon="boyuna", serit_adet=2,
                     serit=16, serit_malzeme="altin", serit_desen="LZ08", aralik=90),
    "BNA-025": _yapi("pelus_siyah", "altin", ("duz", 16, "pelus_siyah", ""), ("desenli", 6, "altin", "LZ04"),
                     ("duz", 17, "pelus_siyah", ""), ("duz", 3, "altin", "")),
}


# 2026-11-10: Peluche (PCH) modelleri fotoğrafa göre yeniden: geniş lazer bordür (LZ), beyaz zemin pelus_krem (beyaz
# peluş dokusu varak gibi parlıyordu), düz beyaz dış bant, altın / gümüş biye
_P = lambda zemin, kenar, *h, **ek: _yapi(zemin, kenar, *h, alt="krem", **ek)  # noqa: E731
# 2026-11-16: kullanıcının çektiği Rono fotoğrafları (tasarim_varlik/foto_duz, düzleştirilmiş; köşeler gönye)
FOTO_RENK.update({
    "RNO-007": _yapi("beyaz_keten", "gri_keten", ("duz", 3.5, "gri_keten", ""), ("desenli", 17, "antrasit_keten", "LZ04"),
                     ("duz", 5.5, "gri_keten", ""), alt="gumus_sim"),
    "RNO-009": _yapi("beyaz_keten", "altin", ("duz", 6.5, "altin", ""), ("desenli", 13.5, "altin", "LZ03"),
                     ("duz", 4, "altin", ""), alt="altin_sim"),
    "RNO-010": _yapi("kahve_keten", "kahve_keten", ("duz", 14, "kahve_keten", ""), ("duz", 14, "bienca_bn02", "")),
    "RNO-011": _yapi("krem_keten", "krem_keten", ("duz", 20, "bienca_bn03", "")),
    "RNO-012": _yapi("gri_keten", "gri_keten", ("duz", 10, "gri_keten", ""), ("duz", 13, "antrasit_keten", ""),
                     ("duz", 13, "antrasit_keten", ""), a1_gen=0, a2_gen=15, a3_gen=10),
})
# 2026-12-15: Drive 'Yeni Eklenecek' çerçeveli modeller (kullanıcı: yeni modeller de tasarlansın); ölçüler fotoğraftan
# (160 × 230 cm), renkler yeni kartelaya göre
FOTO_RENK.update({
    "RNO-015": _yapi("acik_gri_keten", "acik_gri_keten", ("duz", 19.5, "acik_gri_keten", ""), ("duz", 17.5, "gri_keten", "")),
    "RNO-016": _yapi("beyaz_keten", "vizon_keten", ("desenli", 19, "vizon_keten", "LZ03"), ("duz", 5.5, "bienca_bn02", ""),
                     alt="krem"),
    "RNO-017": _yapi("beyaz_keten", "kahve_keten", ("duz", 14, "kahve_keten", ""), ("duz", 7, "beyaz_keten", ""),
                     ("duz", 11.5, "kahve_keten", "")),
    "RNO-019": _yapi("beyaz_keten", "beyaz_keten", ("duz", 7, "beyaz_keten", ""), ("desenli", 16, "antrasit_keten", "LZ05"),
                     ("duz", 5, "beyaz_keten", ""), ("duz", 7.5, "antrasit_keten", ""), alt="krem"),
    "RNO-020": _yapi("beyaz_keten", "kahve_keten", ("desenli", 14, "kahve_keten", "LZ04"), ("duz", 7, "beyaz_keten", ""),
                     ("duz", 11, "kahve_keten", ""), alt="krem"),
    "RNO-021": _yapi("beyaz_keten", "krem_keten", ("desenli", 19.5, "krem_keten", "LZ02"), alt="krem"),
    "RNO-022": _yapi("antrasit_keten", "antrasit_keten", ("duz", 7.5, "antrasit_keten", ""), ("duz", 12, "beyaz_keten", ""),
                     ("duz", 4.5, "antrasit_keten", ""), ("duz", 5, "beyaz_keten", "")),
    "RNO-024": _yapi("krem_keten", "krem_keten", ("duz", 14.5, "krem_keten", ""), ("duz", 3.5, "kahve_keten", ""),
                     ("duz", 7.5, "bienca_bn02", ""), ("duz", 3.5, "kahve_keten", "")),
    "BNA-030": _yapi("bienca_bn01", "kahve_keten", ("desenli", 15.5, "bienca_bn01", "LZ01"), alt="krem"),
})
FOTO_RENK.update({
    "PCH-002": _P("pelus_siyah", "altin", ("duz", 20, "pelus_siyah", ""), ("desenli", 13, "altin", "LZ04"),
                  madalyon="duz", madalyon_malzeme="altin", madalyon_cap=22),
    "PCH-003": _P("pelus_krem", "gumus", ("duz", 18, "pelus_krem", ""), ("desenli", 12, "gumus", "LZ07"),
                  madalyon="duz", madalyon_malzeme="gumus", madalyon_cap=22),
    "PCH-005": _P("pelus_gri", "gumus", ("duz", 19, "pelus_gri", ""), ("desenli", 12, "gumus", "LZ04"),
                  madalyon="duz", madalyon_malzeme="gumus", madalyon_cap=24),
    "PCH-006": _P("pelus_krem", "altin", ("duz", 16, "pelus_krem", ""), ("desenli", 17, "altin", "LZ07"),
                  madalyon="duz", madalyon_malzeme="altin", madalyon_cap=26),
    "PCH-011": _P("pelus_siyah", "gumus", ("duz", 17, "pelus_krem", ""), ("desenli", 15, "altin", "LZ01"),
                  madalyon="duz", madalyon_malzeme="altin", madalyon_cap=22),
    "PCH-012": _P("pelus_krem", "gumus", ("duz", 18, "pelus_krem", ""), ("desenli", 13, "altin", "LZ04"),
                  sekil="oval", madalyon="duz", madalyon_malzeme="altin", madalyon_cap=24),
    "PCH-013": _P("pelus_siyah", "gumus", ("duz", 15, "pelus_krem", ""), ("desenli", 15, "gumus", "LZ02"),
                  madalyon="duz", madalyon_malzeme="gumus", madalyon_cap=30),
    "PCH-016": _P("pelus_krem", "altin", ("duz", 16, "pelus_krem", ""), ("desenli", 17, "altin", "LZ07"),
                  madalyon="duz", madalyon_malzeme="altin", madalyon_cap=28),
})


# 2026-11-13: İpek peluş (IPS) modelleri fotoğrafa göre yeniden (kullanıcı: seçince şablona gidenler). Bordür yeri ve
# genişliği, ara bant, ince iç çerçeve, madalyon rengi/çapı katalog fotoğrafından; Grek bant = DB015.
def _I(zemin, kenar, *h, mad=None, cap=24, cerceve="", **ek):
    d = _yapi(zemin, kenar, *h, alt="krem", **ek)
    if mad:
        d.update(madalyon="duz", madalyon_malzeme=mad, madalyon_cap=cap, madalyon_cerceve=cerceve)
    return d


_KR, _BY, _SY, _GR, _TB, _PM = "pelus_krem", "pelus_beyaz", "pelus_siyah", "pelus_gri", "pelus_taba", "pelus_pembe"
FOTO_RENK.update({
    "IPS-435": _I(_KR, A, ("desenli", 12, A, G), mad=A, cap=38),
    "IPS-440": _I(_GR, A, ("duz", 15, _KR, ""), ("desenli", 13, A, G), mad=_KR, cap=32, cerceve=A),
    "IPS-442": _I(_SY, A, ("desenli", 11, A, "FD02"), ("duz", 4, _BY, ""), a1_gen=20),
    "IPS-448": _I(_KR, A, ("duz", 13, _KR, ""), ("desenli", 12, A, G), ("duz", 3, _BY, ""), a2_gen=20, mad=A, cap=26),
    "IPS-449": _I(_KR, A, ("duz", 14, _KR, ""), ("desenli", 12, A, G), ("duz", 3, _BY, ""), a2_gen=20, mad=A, cap=27),
    "IPS-451": _I(_GR, A, ("desenli", 14, A, G), ("duz", 3.5, _BY, ""), mad=_KR, cap=44, cerceve=A),
    "IPS-452": _I(_KR, GU, ("desenli", 10, GU, G), mad=GU, cap=34),
    "IPS-453": _I(_GR, GU, ("desenli", 10, GU, G), ("duz", 3, GU, ""), a1_gen=15),
    "IPS-455": _I(_SY, A, ("desenli", 9, A, G), ("duz", 3, _KR, ""), a1_gen=15),
    "IPS-457": _I(_SY, A, ("desenli", 17, A, "FD03"), ("duz", 5, _BY, ""), a1_gen=20, mad=_BY, cap=26, cerceve=A),
    "IPS-458": _I(_SY, A, ("desenli", 17, A, G), ("duz", 5, _BY, ""), a1_gen=20, mad=_BY, cap=34, cerceve=A),
    "IPS-459": _I(_KR, A, ("duz", 11, _BY, ""), ("desenli", 8, A, G), ("duz", 3, A, ""), a2_gen=15),
    "IPS-460": _I(_SY, GU, ("duz", 8, _GR, ""), ("desenli", 12, A, G), mad=_KR, cap=30, cerceve=A),
    "IPS-463": _I(_KR, GU, ("desenli", 14, GU, G), ("duz", 15, _SY, ""), ("duz", 3.5, _BY, ""), mad=_PM, cap=29,
                  cerceve=A),
    "IPS-465": _I(_KR, A, ("desenli", 12, A, G), ("duz", 17, _SY, ""), ("desenli", 8, A, G), ("duz", 3, A, ""),
                  a3_gen=15),
    "IPS-467": _I(_TB, A, ("duz", 8, _TB, ""), ("desenli", 10, GU, G), ("duz", 3, _BY, ""), a2_gen=10, mad=_BY, cap=28,
                  cerceve=GU),
    "IPS-469": _I(_TB, A, ("duz", 8, _TB, ""), ("desenli", 20, A, G), sekil="oval"),
    "IPS-470": _I(_KR, A, ("desenli", 15, A, G), mad=_KR, cap=29, cerceve=A),
    "IPS-471": _I(_SY, GU, ("duz", 6, _SY, ""), ("desenli", 10, GU, G), ("duz", 2, _BY, ""), mad=_BY, cap=30,
                  cerceve=GU),
    "IPS-473": _I(_KR, A, ("duz", 13, _PM, ""), ("desenli", 8, A, G), mad=A, cap=28),
    "IPS-481": _I(_KR, A, ("duz", 4, _SY, ""), ("desenli", 15, A, G), ("duz", 14, _SY, ""), ("duz", 3.5, _BY, ""),
                  mad=GU, cap=33),
    # 2026-11-16: mermer / benekli zemin fotoğraftan geldiği için bayiye açıldı (BNA-004 de)
    "IPS-476": _I(_SY, GU, ("desenli", 8, GU, "FD04"), ("desenli", 8, GU, "FD04"), a1_gen=15, mad=_BY, cap=33),
    "IPS-478": _I(_SY, GU, ("desenli", 15, GU, G), mad=_BY, cap=30),
    "IPS-482": _I(_KR, A, ("duz", 16, _PM, ""), ("desenli", 12, A, G), ("duz", 3, A, ""), sekil="oval"),
    "IPS-484": _I(_SY, GU, ("desenli", 13, GU, G), sekil="oval", en=200, boy=200, mad=_BY, cap=44, cerceve=GU),
    "IPS-485": _I(_SY, GU, ("desenli", 19, GU, G), sekil="oval", en=200, boy=200, mad=_BY, cap=48, cerceve=GU),
})


# Bayiye açık (🎨 tasarla) modeller: çizimi katalog fotoğrafına yeterince benzeyenler (2026-11-10, kullanıcı: kötü
# görünen bayiye gösterilmesin). Öteki modeller bayide yalnız fotoğrafıyla "olduğu gibi sipariş".
BAYIDE_GIZLI = {
    "BNA-006", "BNA-008", "BNA-016", "BNA-021",  # Bienca baskısı / desen fotoğraftan çok farklı
    "IPS-439", "IPS-454", "IPS-456", "IPS-461", "IPS-462", "IPS-466", "IPS-468", "IPS-469", "IPS-475", "IPS-477",
    "IPS-483",  # mermer / varak yaprak / leopar / çapraz köşe / marka logolu bant: elimizdekilerle olmuyor
    # 2026-11-16 (kullanıcı): açılışı katalog fotoğrafına benzemeyen, fotoğraf esaslı olmayan modeller
    "BNA-017", "BNA-025", "RNO-002", "IPS-467", "IPS-471",
    # 2026-11-18 (kullanıcı): fotoğrafı kesik (IPS-482 ovalin yanları, IPS-484 yuvarlağın sağı) ya da başka modelle
    # aynı fotoğraf (PCH-016 = PCH-006); bayi sipariş sayfasında da görünmez (KatalogModeli.bayiye_acik)
    "IPS-482", "IPS-484", "PCH-016",
}
SECILI_MODELLER[:] = [k for k in dict.fromkeys(list(FOTO_RENK) + [k for k in KATALOG_DEGER if k.startswith("IPS")])
                      if k not in BAYIDE_GIZLI]

# Bayinin vitrini (2026-11-23, kullanıcı: "bayiye en iyisini gösterelim"): bayi Suni deri Sipariş ver'de yalnız bu
# modeller (olduğu gibi + 🎨 Tasarla). Öteki suni deri modelleri bayide gizli (migration 0047); kötü fotoğraflılar pasif.
BAYI_VITRINI = ["BNA-018", "BNA-019", "IPS-442", "IPS-457", "IPS-476", "RNO-004", "RNO-010", "RNO-011", "RNO-012",
               # 2026-12-15 yeni çerçeveli modeller (kullanıcı: tasarlansın)
               "RNO-015", "RNO-016", "RNO-017", "RNO-019", "RNO-020", "RNO-021", "RNO-022", "RNO-024", "BNA-030"]


def hazir_degerler(kod):
    ips_alt = {"desen_alti": "pelus_krem"} if kod[:3] in ("IPS", "PCH") and "desen_alti" not in HAZIR.get(kod, {}) else {}
    tanim = ara_bantla({**HAZIR.get(kod, {}), **FOTO_RENK.get(kod, {})})
    v = {**VARSAYILAN, **ips_alt, **tanim,
         "hazir": kod if kod in HAZIR else "", "katalog": kod if kod in HAZIR else ""}
    on = seri_kartelasi(kod)
    return kartelaya_uydur(v, on) if on and kod in HAZIR else v


def temizle(veri, desen_kodlari=()):
    veri = veri or {}
    g = lambda a: veri.get(a, VARSAYILAN[a])  # noqa: E731
    desen = lambda a: (str(g(a) or "").upper() if str(g(a) or "").upper() in desen_kodlari  # noqa: E731
                       and re.fullmatch(r"[A-Z0-9-]{1,20}", str(g(a) or "").upper()) else "")
    v = {"tip": "parcali", "duzen": _sec(g("duzen"), DUZENLER, "cerceve")}
    v["pay"] = _sayi(g("pay"), 1, 0, 2)
    v["zemin"] = _sec(g("zemin"), MALZEMELER, "beyaz_keten")
    v["desen_alti"] = _sec(g("desen_alti"), ALTLAR, "siyah")
    v["kenar"] = _sec(g("kenar"), KENARLAR, "biye")
    v["kenar_renk"] = _sec(g("kenar_renk"), kenar_secenekleri(), "altin")
    v["hazir"] = veri.get("hazir") if veri.get("hazir") in HAZIR else ""
    kat = str(veri.get("katalog") or "").upper()
    v["katalog"] = kat if re.fullmatch(r"(IPS|BNA|PCH|RNO|MM)-\d{3}", kat) else ""
    v["aynen"] = "on" if v["katalog"] and veri.get("aynen") in ("on", True, "1", "true") else ""
    if v["duzen"] == "halkali":
        v = _halkali_temizle(v, g, desen)
        on = seri_kartelasi(v["katalog"])
        return kartelaya_uydur(v, on) if on else v
    if v["duzen"] == "yuvarlak":
        v["cap"] = _sayi(g("cap"), 200, 60, 400)
        v["en"] = v["boy"] = v["cap"]
        kalan = v["cap"] / 2 - 15
        v["dis_halka"] = _sayi(g("dis_halka"), 0, 0, max(0, min(50, kalan)))
        v["desen_halka"] = _sayi(g("desen_halka"), 0, 0, max(0, min(40, kalan - v["dis_halka"])))
        v["halka_malzeme"] = _sec(g("halka_malzeme"), MALZEMELER, "siyah_kadife")
        v["desen_malzeme"] = _sec(g("desen_malzeme"), MALZEMELER, "varak_gumus")
        v["desen"] = desen("desen")
        return v
    v["en"] = _sayi(g("en"), 120, 60, 400)
    v["boy"] = _sayi(g("boy"), 180, 60, 600)
    kisa = min(v["en"], v["boy"])
    if v["duzen"] == "oval_serit":
        v["serit"] = _sayi(g("serit"), 26, 10, max(10, min(60, kisa / 2)))
        v["serit_malzeme"] = _sec(g("serit_malzeme"), MALZEMELER, "beyaz_keten")
        v["nakis"] = _sec(g("nakis"), NAKISLAR, "grek_kare")
        v["motif"] = _sayi(g("motif"), 22, 8, min(NAKIS_EN, v["serit"] - 2))
        v["aralik"] = _sayi(g("aralik"), 4, 1, 30)
        return v
    if v["duzen"] in IZGARALI:
        v["dis_bant"] = _sayi(g("dis_bant"), 0, 0, max(0, min(30, kisa / 2 - 20)))
        v["dis_malzeme"] = _sec(g("dis_malzeme"), MALZEMELER, "antrasit_keten")
        v["dis_desen"] = desen("dis_desen")
        v["ara"] = v["ic_bant"] = 0
        v["ara_malzeme"] = v["ic_malzeme"] = v["dis_malzeme"]
        v["ic_desen"] = ""
        v["aile"] = _sec(g("aile"), AILELER, "krem_kahve")
        v["dizilim"] = _sec(g("dizilim"), DIZILIMLER, "gecis")
        ic_kisa = kisa - 2 * v["dis_bant"]
        v["hucre"] = _sayi(g("hucre"), 40, 15, max(15, min(140, ic_kisa / 2)))
        v["serit_sayisi"] = int(_sayi(g("serit_sayisi"), 7, 2, 24))
        v["yon"] = g("yon") if g("yon") in ("dikey", "yatay") else "dikey"
        v["serbest"] = "on" if g("serbest") in ("on", True, "1", "true") else ""
        v["tohum"] = int(_sayi(g("tohum"), 1, 1, 9999))
        v["bolme"] = g("bolme") if g("bolme") in ("capraz", "duz") else "capraz"
        v["ikinci"] = _sec(g("ikinci"), MALZEMELER, "kahve_keten")
        return v
    kalan = kisa / 2 - 10
    for alan, mal in (("dis_bant", "dis_malzeme"), ("ara", "ara_malzeme"), ("ic_bant", "ic_malzeme")):
        v[alan] = _sayi(g(alan), 0, 0, max(0, min(40, kalan)))
        kalan -= v[alan]
        v[mal] = _sec(g(mal), MALZEMELER, "beyaz_keten")
    v["dis_desen"] = desen("dis_desen")
    v["ic_desen"] = desen("ic_desen")
    return v


def pelus_modeli(v):
    return (v.get("katalog", "") or "")[:3] in ("IPS", "PCH")


def veri_alt_izinli(v):
    k = v.get("katalog", "") or ""
    return k in FOTO_RENK or k[:3] in ("IPS", "PCH")


def _halkali_temizle(v, g, desen):
    # atölyede desenli parçanın altı çoğu modelde boş; bazı katalog modellerinde altta açık renk lamine görünür
    altlar = ALTLAR + PELUS_ALTLAR if pelus_modeli(v) else ALTLAR
    v["desen_alti"] = _sec(g("desen_alti"), altlar, "yok") if veri_alt_izinli(v) else "yok"
    v["sekil"] = _sec(g("sekil"), SEKILLER, "dikdortgen")
    v["en"] = _sayi(g("en"), 120, 60, 400)
    v["boy"] = _sayi(g("boy"), 180, 60, 600)
    if g("sekil") == "yuvarlak":  # yuvarlak = eni boyuna eşit oval; tek ölçü (çap) girilir
        v["sekil"], v["boy"] = "oval", v["en"]
    kisa = min(v["en"], v["boy"])
    v["halka_sayisi"] = int(_sayi(g("halka_sayisi"), 2, 0, EN_COK_HALKA))
    kalan = kisa / 2 - 15  # ortada en az 30 cm kalsın
    for i in range(1, EN_COK_HALKA + 1):
        on = f"h{i}_"
        v[on + "tur"] = _sec(g(on + "tur"), HALKA_TURLERI, "duz")
        v[on + "malzeme"] = _sec(g(on + "malzeme"), MALZEMELER, "beyaz_keten")
        v[on + "desen"] = desen(on + "desen")
        v[on + "nakis"] = _motif_sec(g(on + "nakis"))
        v[on + "gen"] = _sayi(g(on + "gen"), 10, 0, 50)
        if i <= v["halka_sayisi"]:
            v[on + "gen"] = min(v[on + "gen"], round(max(0, kalan), 1))
            # genişlik kendiliğinden büyütülmez (2026-11-09, kullanıcı: bayi yalnız deseni / nakışı değiştirince
            # halka modeldeki gibi kalsın); sığmıyorsa uyarı çıkar (uyarilar: "en az … cm ister")
            kalan -= v[on + "gen"]
        if i < EN_COK_HALKA:
            v[f"a{i}_gen"] = _ara_sec(g(f"a{i}_gen"))  # eski kayıtta yok → 0 = bitişik (değişmesin)
            if i < v["halka_sayisi"]:
                kalan -= v[f"a{i}_gen"]
    v["orta"] = _sec(g("orta"), ORTA_TURLERI, "duz")
    v["nakis"] = _motif_sec(g("nakis"))
    v["iplik"] = "gumus" if g("nakis") == "grek_kare_gumus" else _sec(g("iplik"), IPLIKLER, "altin")
    v["motif_adet"] = int(_sayi(g("motif_adet"), 1, 1, 3))
    v["aralik"] = _sayi(g("aralik"), 4, 1, 30)
    v["panel_en"] = _sayi(g("panel_en"), 40, 20, 200)
    v["panel_boy"] = _sayi(g("panel_boy"), 60, 20, 300)
    v["panel_malzeme"] = _sec(g("panel_malzeme"), MALZEMELER, "beyaz_keten")
    v["motif"] = _sayi(g("motif"), 22, 8, NAKIS_EN)
    v["serit_tur"] = _sec(g("serit_tur"), SERIT_TURLERI, "desenli")
    v["serit_yon"] = _sec(g("serit_yon"), SERIT_YONLERI, "boyuna")
    v["serit_adet"] = int(_sayi(g("serit_adet"), 1, 1, 3))
    v["serit"] = _sayi(g("serit"), 20, 8 if v["serit_tur"] == "desenli" else motif_kisa(v["nakis"]) + 2 * MOTIF_PAY, 60)
    v["serit_malzeme"] = _sec(g("serit_malzeme"), MALZEMELER, "beyaz_keten")
    v["serit_desen"] = desen("serit_desen")
    # Atölye kuralı (2026-11-09, kullanıcı): lazer desenli çerçevesi olan halıya nakış yapılmaz; nakış şeridi / paneli
    # yalnız lazer desenli çerçevesi olmayan halıda (düz bantlı ya da bantsız)
    if lazer_cerceveli(v):
        for i in range(1, v["halka_sayisi"] + 1):
            if v[f"h{i}_tur"] == "nakisli":
                v[f"h{i}_tur"] = "duz"
        if v["orta"] == "panel":
            v["orta"] = "duz"
        if v["serit_tur"] == "nakisli":
            v["serit_tur"] = "desenli"
    v["madalyon"] = _sec(g("madalyon"), MADALYONLAR, "yok") if v["orta"] == "duz" else "yok"
    v["madalyon_cap"] = _sayi(g("madalyon_cap"), 28, 15, 80)
    v["madalyon_malzeme"] = _sec(g("madalyon_malzeme"), MALZEMELER, "pelus_krem")
    v["madalyon_cerceve"] = _sec(g("madalyon_cerceve"), MALZEMELER + [("", "Yok")], "")
    v["madalyon_motif"] = _motif_sec(g("madalyon_motif"))
    return v


def lazer_cerceveli(v):
    """Halıda lazer desenli halka (çerçeve) var mı?"""
    return any(v.get(f"h{i}_tur") == "desenli" for i in range(1, int(v.get("halka_sayisi") or 0) + 1))


def _motif_sec(deger):
    deger = ESKI_MOTIF.get(deger, deger)
    return deger if deger in MOTIF else "61.01"


def halka_en_az(tur, motif):
    """Halkanın türüne göre en az genişliği (cm); nakışlıda motif iki yanında pay kalacak kadar."""
    return {"duz": 3, "desenli": 8}.get(tur) or motif_kisa(motif) + 2 * MOTIF_PAY


def eskiden_cevir(v):
    """Eski düzenli bir tasarımı (çerçeve, oval şerit, yuvarlak) yeni halkalı yapıya çevirir; ızgara türleri IPS-449 dan başlar."""
    if v.get("duzen") == "halkali":
        return v
    d = {k: v.get(k, VARSAYILAN[k]) for k in ("en", "boy", "pay", "zemin", "kenar", "kenar_renk")}
    d.update(duzen="halkali", orta="duz", sekil="dikdortgen")
    halka = []
    if v.get("duzen") == "cerceve":
        for gen, mal, desen in ((v.get("dis_bant"), v.get("dis_malzeme"), v.get("dis_desen")),
                                (v.get("ara"), v.get("ara_malzeme"), ""), (v.get("ic_bant"), v.get("ic_malzeme"), v.get("ic_desen"))):
            if gen:
                halka.append(("desenli" if desen else "duz", gen, mal, desen or ""))
    elif v.get("duzen") == "oval_serit":
        d.update(sekil="oval", orta="serit", serit_tur="nakisli" if v.get("nakis") != "yok" else "desenli",
                 serit_yon="boyuna", serit_adet=1, serit=v.get("serit"), serit_malzeme=v.get("serit_malzeme"),
                 nakis=v.get("nakis"), iplik="gumus" if v.get("nakis") == "grek_kare_gumus" else "altin",
                 aralik=v.get("aralik"))
    elif v.get("duzen") == "yuvarlak":
        d.update(sekil="oval", en=v.get("cap"), boy=v.get("cap"))
        if v.get("dis_halka"):
            halka.append(("duz", v["dis_halka"], v.get("halka_malzeme"), ""))
        if v.get("desen_halka"):
            halka.append(("desenli" if v.get("desen") else "duz", v["desen_halka"], v.get("desen_malzeme"), v.get("desen") or ""))
    else:
        return {**hazir_degerler("IPS-449"), "en": d["en"], "boy": d["boy"]}
    d["halka_sayisi"] = len(halka)
    for i, (tur, gen, mal, desen) in enumerate(halka, 1):
        d.update({f"h{i}_tur": tur, f"h{i}_gen": gen, f"h{i}_malzeme": mal, f"h{i}_desen": desen})
    return d


def halkalar(v):
    """Kullanılan halkalar, dışarıdan içeriye: [{"no", "tur", "gen", "malzeme", "desen", "nakis", "d"(dış kenara uzaklık)}]."""
    sonuc, d = [], 0.0
    for i in range(1, v["halka_sayisi"] + 1):
        on = f"h{i}_"
        if v[on + "gen"] <= 0:
            continue
        sonuc.append({"no": i, "tur": v[on + "tur"], "gen": v[on + "gen"], "malzeme": v[on + "malzeme"],
                      "desen": v[on + "desen"] if v[on + "tur"] == "desenli" else "",
                      "nakis": v[on + "nakis"] if v[on + "tur"] == "nakisli" else "", "d": d})
        d += v[on + "gen"]
        ara = v.get(f"a{i}_gen") or 0
        if ara and i < v["halka_sayisi"]:  # iki bordür arası: orta renginde ara bant
            sonuc.append({"no": f"a{i}", "ara": True, "tur": "duz", "gen": ara, "malzeme": v["zemin"], "desen": "",
                          "nakis": "", "d": d})
            d += ara
    if sonuc and sonuc[-1].get("ara"):  # içeride bordür kalmadıysa ara bant da olmaz
        sonuc.pop()
    return sonuc


ARA_SECENEK = (5, 10, 15, 20, 25, 30)  # iki bordür arası ara bant genişlikleri (cm); 0 = bitişik (yalnız katalog modeli)


def _ara_sec(deger):
    """Ara bant genişliği: 0 (bitişik) ya da 5–30 arası en yakın 5'in katı."""
    try:
        d = float(str(deger).replace(",", "."))
    except (TypeError, ValueError):
        return 0
    if d <= 0:
        return 0
    return min(ARA_SECENEK, key=lambda a: abs(a - d))


def ara_bantla(v):
    """Katalog tanımındaki 'iki bordür arasında kalan, orta malzemesinden düz bant'ı ara banda çevirir; bordürler
    yeniden numaralanır. Ara bandı zaten tanımlı (a*_gen anahtarı olan) değerlere dokunmaz."""
    if v.get("duzen", "halkali") != "halkali" or any(f"a{i}_gen" in v for i in range(1, EN_COK_HALKA)):
        return v
    n = int(v.get("halka_sayisi") or 0)
    alanlar = ("tur", "gen", "malzeme", "desen", "nakis")
    eski = [{a: v.get(f"h{i}_{a}") for a in alanlar} for i in range(1, n + 1)]
    yeni, aralar, bekleyen = [], [], None  # aralar[k]: yeni[k] bordüründen sonraki ara bant
    for j, h in enumerate(eski):
        if 0 < j < n - 1 and yeni and bekleyen is None and h["tur"] == "duz" and h["malzeme"] == v.get("zemin"):
            bekleyen = _ara_sec(h["gen"]) or 5
            continue
        if yeni:
            aralar.append(bekleyen or 0)  # 0: bitişik iki bordür (katalogdaki gibi)
        bekleyen = None
        yeni.append(h)
    for i in range(1, EN_COK_HALKA + 1):
        if i <= len(yeni):
            for a in alanlar:
                if yeni[i - 1][a] is not None:
                    v[f"h{i}_{a}"] = yeni[i - 1][a]
        if i < EN_COK_HALKA:
            v[f"a{i}_gen"] = aralar[i - 1] if i - 1 < len(aralar) else 10  # sonradan eklenecek bordür için 10 cm
    if n:
        v["halka_sayisi"] = len(yeni)
    return v


def halka_toplami(v):
    return sum(h["gen"] for h in halkalar(v))


def ana_desen(v):
    """Siparişe yazılacak lazer deseni: tasarımda geçen ilk desen."""
    if v.get("duzen") == "halkali":
        kodlar = [h["desen"] for h in halkalar(v) if h["desen"]]
        if v["orta"] == "serit" and v["serit_tur"] == "desenli" and v["serit_desen"]:
            kodlar.append(v["serit_desen"])
        return kodlar[0] if kodlar else ""
    return v.get("ic_desen") or v.get("dis_desen") or v.get("desen") or ""


# --- Geometri (cm, y aşağı) --------------------------------------------------------


def dikd(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def daire(cx, cy, r, n=120):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def yay(cx, cy, r1, r2, a0, a1, n=24):
    dis = [(cx + r2 * math.cos(a0 + (a1 - a0) * i / n), cy + r2 * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    ic = [(cx + r1 * math.cos(a1 - (a1 - a0) * i / n), cy + r1 * math.sin(a1 - (a1 - a0) * i / n)) for i in range(n + 1)]
    return dis + ic


def stadyum(en, boy, n=40):
    """Uçları yarım daire oval (atölyedeki oval halılar böyle)."""
    if boy >= en:
        r = en / 2
        ust = [(r + r * math.cos(math.pi + math.pi * i / n), r + r * math.sin(math.pi + math.pi * i / n)) for i in range(n + 1)]
        alt = [(r + r * math.cos(math.pi * i / n), boy - r + r * math.sin(math.pi * i / n)) for i in range(n + 1)]
        return ust + alt
    r = boy / 2
    sag = [(en - r + r * math.cos(-math.pi / 2 + math.pi * i / n), r + r * math.sin(-math.pi / 2 + math.pi * i / n))
           for i in range(n + 1)]
    sol = [(r + r * math.cos(math.pi / 2 + math.pi * i / n), r + r * math.sin(math.pi / 2 + math.pi * i / n))
           for i in range(n + 1)]
    return sag + sol


def kirp(poli, eksen, deger, buyuk):
    """Sutherland–Hodgman: poligonu eksen (0=x, 1=y) için deger'in büyük/küçük tarafında bırakır."""
    if not poli:
        return []
    icinde = (lambda p: p[eksen] >= deger - 1e-9) if buyuk else (lambda p: p[eksen] <= deger + 1e-9)
    sonuc = []
    for i, cur in enumerate(poli):
        prev = poli[i - 1]
        if icinde(cur):
            if not icinde(prev):
                sonuc.append(_kesisim(prev, cur, eksen, deger))
            sonuc.append(cur)
        elif icinde(prev):
            sonuc.append(_kesisim(prev, cur, eksen, deger))
    return sonuc


def _kesisim(a, b, eksen, deger):
    t = (deger - a[eksen]) / ((b[eksen] - a[eksen]) or 1e-12)
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def kutu(poli):
    xs, ys = [p[0] for p in poli], [p[1] for p in poli]
    return min(xs), min(ys), max(xs), max(ys)


def alan(poli):
    return abs(sum(poli[i][0] * poli[i - 1][1] - poli[i - 1][0] * poli[i][1] for i in range(len(poli)))) / 2


def sigar(w, h, pay=0):
    a, b = sorted((w + 2 * pay, h + 2 * pay))
    return a <= RULO_ENI and b <= TABLA_BOYU


def bol(poli, pay):
    """Lazer tablasına (140×300) sığmayan parçayı ızgarayla en az parçaya böler."""
    x0, y0, x1, y1 = kutu(poli)
    w, h = x1 - x0, y1 - y0
    en_iyi = None
    for nx in range(1, 12):
        for ny in range(1, 12):
            if sigar(w / nx, h / ny, pay) and (en_iyi is None or nx * ny < en_iyi[0] * en_iyi[1]):
                en_iyi = (nx, ny)
    nx, ny = en_iyi or (1, 1)
    parcalar = []
    for i in range(nx):
        for j in range(ny):
            p = poli
            if nx > 1:
                p = kirp(kirp(p, 0, x0 + w * i / nx, True), 0, x0 + w * (i + 1) / nx, False)
            if ny > 1:
                p = kirp(kirp(p, 1, y0 + h * j / ny, True), 1, y0 + h * (j + 1) / ny, False)
            if len(p) >= 3 and alan(p) > 1:
                parcalar.append(p)
    return parcalar


def _disa_kaydir(poli, d):
    """Dikiş payı: poligonu d cm dışa büyütür (kenarlar paralel kaydırılıp kesiştirilir)."""
    if d <= 0:
        return list(poli)
    isaret = 1 if sum(poli[i][0] * poli[i - 1][1] - poli[i - 1][0] * poli[i][1] for i in range(len(poli))) > 0 else -1
    cizgiler = []
    for i in range(len(poli)):
        (x1, y1), (x2, y2) = poli[i], poli[(i + 1) % len(poli)]
        dx, dy = x2 - x1, y2 - y1
        u = math.hypot(dx, dy) or 1
        nx, ny = -dy / u * isaret, dx / u * isaret
        cizgiler.append(((x1 - nx * d, y1 - ny * d), (dx, dy)))
    sonuc = []
    for i in range(len(cizgiler)):
        (a, da), (b, db) = cizgiler[i - 1], cizgiler[i]
        bolen = da[0] * db[1] - da[1] * db[0]
        if abs(bolen) < 1e-9:
            sonuc.append(b)
            continue
        t = ((b[0] - a[0]) * db[1] - (b[1] - a[1]) * db[0]) / bolen
        sonuc.append((a[0] + da[0] * t, a[1] + da[1] * t))
    return sonuc


# --- Parçalar --------------------------------------------------------------------


def _parca(ad, tur, poli, malzeme, desen="", **ek):
    return {"ad": ad, "tur": tur, "poli": poli, "malzeme": malzeme, "desen": desen, **ek}


def _cerceve(v):
    en, boy = v["en"], v["boy"]
    sonuc, d = [], 0.0
    for gen, mal, desen, ad in ((v["dis_bant"], v["dis_malzeme"], v["dis_desen"], "Dış bant"),
                                (v["ara"], v["ara_malzeme"], "", "Ara şerit"),
                                (v["ic_bant"], v["ic_malzeme"], v["ic_desen"], "İç bant")):
        if gen <= 0:
            continue
        w, h = en - 2 * d, boy - 2 * d
        tur = "bant" if desen else "serit"
        # yan bantlar boydan boya, üst/alt bantlar aralarına uç uca
        for yon, poli in (("sol", dikd(d, d, gen, h)), ("sağ", dikd(en - d - gen, d, gen, h)),
                          ("üst", dikd(d + gen, d, w - 2 * gen, gen)), ("alt", dikd(d + gen, boy - d - gen, w - 2 * gen, gen))):
            sonuc.append(_parca(f"{ad} ({yon})", tur, poli, mal, desen, yon="dikey" if yon in ("sol", "sağ") else "yatay"))
        d += gen
    sonuc.append(_parca("Orta zemin", "zemin", dikd(d, d, en - 2 * d, boy - 2 * d), v["zemin"]))
    return sonuc


def nakis_konumlari(v):
    """Oval şeritteki motiflerin merkezleri (cm)."""
    en, boy, s, m, a = v["en"], v["boy"], v["serit"], v["motif"], v["aralik"]
    dikey = boy >= en
    uzun, kisa = (boy, en) if dikey else (en, boy)
    # şeridin oval içinde kalan boyu (uçlar yarım daire): kenardan güvenli pay
    r = kisa / 2
    kenar_pay = r - math.sqrt(max(0, r * r - (s / 2) ** 2)) + 4
    kullanilir = uzun - 2 * kenar_pay
    n = max(0, int((kullanilir + a) // (m + a)))
    toplam = n * m + (n - 1) * a if n else 0
    bas = (uzun - toplam) / 2 + m / 2
    merkezler = [bas + i * (m + a) for i in range(n)]
    return [(kisa / 2, c) if dikey else (c, kisa / 2) for c in merkezler]


def _oval_serit(v):
    en, boy, s = v["en"], v["boy"], v["serit"]
    oval = stadyum(en, boy)
    dikey = boy >= en
    eksen, orta = (0, en / 2) if dikey else (1, boy / 2)
    taraf = ("sol", "sağ") if dikey else ("üst", "alt")
    return [
        _parca(f"Zemin ({taraf[0]})", "zemin", kirp(oval, eksen, orta - s / 2, False), v["zemin"]),
        _parca(f"Zemin ({taraf[1]})", "zemin", kirp(oval, eksen, orta + s / 2, True), v["zemin"]),
        _parca("Nakış şeridi", "nakis" if v["nakis"] != "yok" else "serit",
               kirp(kirp(oval, eksen, orta - s / 2, True), eksen, orta + s / 2, False), v["serit_malzeme"],
               nakis=v["nakis"], yon="dikey" if dikey else "yatay"),
    ]


def _halka_parcalari(ad, tur, cx, r1, r2, malzeme, desen, pay):
    """Halkayı lazer tablasına sığan en az (en az 4) yay parçasına böler."""
    for n in range(4, 40):
        aci = 2 * math.pi / n
        a0 = -math.pi / 2
        x0, y0, x1, y1 = kutu(yay(cx, cx, r1, r2, a0, a0 + aci))
        if sigar(x1 - x0, y1 - y0, pay):
            break
    return [_parca(f"{ad} {i + 1}/{n}", tur, yay(cx, cx, r1, r2, -math.pi / 2 + i * aci, -math.pi / 2 + (i + 1) * aci),
                   malzeme, desen, halka=(r1, r2)) for i in range(n)]


def _yuvarlak(v):
    R = v["cap"] / 2
    sonuc, r = [], R
    if v["dis_halka"] > 0:
        sonuc += _halka_parcalari("Dış halka", "yay", R, r - v["dis_halka"], r, v["halka_malzeme"], "", v["pay"])
        r -= v["dis_halka"]
    if v["desen_halka"] > 0:
        sonuc += _halka_parcalari("Desenli halka", "yay", R, r - v["desen_halka"], r, v["desen_malzeme"], v["desen"], v["pay"])
        r -= v["desen_halka"]
    sonuc.append(_parca("Orta disk", "zemin", daire(R, R, r), v["zemin"]))
    return sonuc


def _dis_bant_ve_alan(v):
    """Izgaralı düzenlerde isteğe bağlı dış bant parçaları ve içte kalan alan (x, y, w, h)."""
    en, boy, b = v["en"], v["boy"], v["dis_bant"]
    sonuc = []
    if b > 0:
        tur = "bant" if v["dis_desen"] else "serit"
        for yon, poli in (("sol", dikd(0, 0, b, boy)), ("sağ", dikd(en - b, 0, b, boy)),
                          ("üst", dikd(b, 0, en - 2 * b, b)), ("alt", dikd(b, boy - b, en - 2 * b, b))):
            sonuc.append(_parca(f"Dış bant ({yon})", tur, poli, v["dis_malzeme"], v["dis_desen"]))
    return sonuc, (b, b, en - 2 * b, boy - 2 * b)


def _boya(v, i, j, ni, nj, rast):
    """Parçanın renk ailesindeki malzemesi: geçiş (merkezden uzaklık), dama ya da karışık."""
    renkler = AILE[v["aile"]]
    if v["dizilim"] == "dama":
        return renkler[(i + j) % len(renkler)]
    if v["dizilim"] == "karisik":
        return rast.choice(renkler)
    dx = abs((i + 0.5) / ni - 0.5) * 2 if ni else 0
    dy = abs((j + 0.5) / nj - 0.5) * 2 if nj else 0
    uzak = min(1.0, max(dx, dy))
    return renkler[min(len(renkler) - 1, int(uzak * len(renkler)))]


def _seritler(v):
    import random

    sonuc, (x, y, w, h) = _dis_bant_ve_alan(v)
    rast = random.Random(v["tohum"])
    n = v["serit_sayisi"]
    uzun = w if v["yon"] == "dikey" else h
    if v["serbest"]:
        agirlik = [rast.uniform(0.5, 1.6) for _ in range(n)]
    else:
        agirlik = [1] * n
    toplam = sum(agirlik)
    konum = 0.0
    for i, a in enumerate(agirlik):
        gen = uzun * a / toplam
        poli = dikd(x + konum, y, gen, h) if v["yon"] == "dikey" else dikd(x, y + konum, w, gen)
        sonuc.append(_parca(f"Şerit {i + 1}", "panel", poli, _boya(v, i, 0, n, 1, rast) if v["dizilim"] != "gecis"
                            else _boya(v, i, 0, n, 0, rast)))
        konum += gen
    return sonuc


def _izgara(v):
    import random

    sonuc, (x, y, w, h) = _dis_bant_ve_alan(v)
    rast = random.Random(v["tohum"])
    ni, nj = max(1, round(w / v["hucre"])), max(1, round(h / v["hucre"]))
    cw, ch = w / ni, h / nj
    for j in range(nj):
        for i in range(ni):
            sonuc.append(_parca(f"Kare {j + 1}-{i + 1}", "panel", dikd(x + i * cw, y + j * ch, cw, ch),
                                _boya(v, i, j, ni, nj, rast)))
    return sonuc


def _elmas(v):
    import random

    sonuc, (x, y, w, h) = _dis_bant_ve_alan(v)
    rast = random.Random(v["tohum"])
    d = v["hucre"] / math.sqrt(2)  # elmasın yarı köşegeni; kenar = hucre
    cx0, cy0 = x + w / 2, y + h / 2
    ki, kj = int(w / 2 / d) + 2, int(h / 2 / d) + 2
    for b in range(-kj, kj + 1):
        for a in range(-ki, ki + 1):
            if (a + b) % 2:
                continue
            cx, cy = cx0 + a * d, cy0 + b * d
            poli = [(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)]
            for eksen, deger, buyuk in ((0, x, True), (0, x + w, False), (1, y, True), (1, y + h, False)):
                poli = kirp(poli, eksen, deger, buyuk)
            if len(poli) < 3 or alan(poli) < 4:
                continue
            ui, uj = (a + ki) / (2 * ki), (b + kj) / (2 * kj)
            sonuc.append(_parca(f"Elmas {b + kj + 1}-{a + ki + 1}", "panel", poli,
                                _boya(v, int(ui * 20), int(uj * 20), 20, 20, rast) if v["dizilim"] == "gecis"
                                else _boya(v, (a + b) // 2 + ki, (b - a) // 2 + kj, 2 * ki, 2 * kj, rast)))
    return sonuc


def _yarim(v):
    sonuc, (x, y, w, h) = _dis_bant_ve_alan(v)
    alanp = dikd(x, y, w, h)
    if v["bolme"] == "duz":
        eksen, orta = (1, y + h / 2) if h >= w else (0, x + w / 2)
        a, b = kirp(alanp, eksen, orta, False), kirp(alanp, eksen, orta, True)
    else:  # sol üstten sağ alta çapraz: döndürülmüş eksende kırp
        def capraz(buyuk):
            sonuc_ = []
            pts = alanp
            for i, cur in enumerate(pts):
                prev = pts[i - 1]
                f = lambda p: (p[0] - x) / w - (p[1] - y) / h  # noqa: E731
                ic = (lambda p: f(p) >= 0) if buyuk else (lambda p: f(p) <= 0)
                if ic(cur):
                    if not ic(prev):
                        t = f(prev) / (f(prev) - f(cur))
                        sonuc_.append((prev[0] + (cur[0] - prev[0]) * t, prev[1] + (cur[1] - prev[1]) * t))
                    sonuc_.append(cur)
                elif ic(prev):
                    t = f(prev) / (f(prev) - f(cur))
                    sonuc_.append((prev[0] + (cur[0] - prev[0]) * t, prev[1] + (cur[1] - prev[1]) * t))
            return sonuc_
        a, b = capraz(True), capraz(False)
    sonuc.append(_parca("Bölge 1", "panel", a, v["zemin"]))
    sonuc.append(_parca("Bölge 2", "panel", b, v["ikinci"]))
    return sonuc


def stadyum_ofset(en, boy, d):
    """Ovalin d cm içeriden geçen eşi (merkezler aynı kalır)."""
    return [(x + d, y + d) for x, y in stadyum(en - 2 * d, boy - 2 * d)]


def icinde(poli, p):
    x, y = p
    ic = False
    for i in range(len(poli)):
        (x1, y1), (x2, y2) = poli[i - 1], poli[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / ((y2 - y1) or 1e-12):
            ic = not ic
    return ic


def _sira(bas, son, m, a):
    """bas–son arasına ortalanmış, m boyunda, a aralıklı motif merkezleri."""
    n = int((son - bas + a) // (m + a)) if son - bas >= m else 0
    ilk = (bas + son) / 2 - (n * m + (n - 1) * a) / 2 + m / 2
    return [ilk + i * (m + a) for i in range(n)]


def _dikd_icinde(poli, cx, cy, w, h, pay=1.0):
    return all(icinde(poli, (cx + sx * (w / 2 + pay), cy + sy * (h / 2 + pay))) for sx in (-1, 1) for sy in (-1, 1))


def _aralik(v, kod):
    return 0.5 if MOTIF[kod]["tur"] == "serit" else v["aralik"]


def _boyunca(kod, yatay, bas, son, merkez, aralik):
    """Bir şerit boyunca motifler: motifin uzun kenarı şerit yönünde. (cx, cy, w, h, açı) listesi."""
    uzun, kisa = motif_uzun(kod), motif_kisa(kod)
    return [(c, merkez, uzun, kisa, 0) if yatay else (merkez, c, kisa, uzun, 0) for c in _sira(bas, son, uzun, aralik)]


def _halkali_yerel(v):
    """Parçalar yerel düzende: x kısa kenar (S), y uzun kenar (L). Yatay halıda sonra çevrilir."""
    S, L = sorted((v["en"], v["boy"]))
    oval = v["sekil"] == "oval"
    a = v["aralik"]
    sonuc = []
    for h in halkalar(v):
        d, g, no = h["d"], h["gen"], h["no"]
        tur = {"duz": "serit", "desenli": "bant", "nakisli": "nakis"}[h["tur"]]
        ad = f"{no[1:]}. ara bant" if h.get("ara") else bordur_adi(no, v["halka_sayisi"])
        kod = h["nakis"] or "61.01"
        if tur == "nakis" and g < motif_kisa(kod) + 2:  # motif sığmaz: nakışsız kalır, uyarı verilir
            tur = "serit"
        ara = _aralik(v, kod)
        ek = {"halka": no, "desen_anahtar": ("h", no) if h["desen"] else None, "nakis": h["nakis"], "ara": bool(h.get("ara"))}
        if not oval:
            for yon, (x, y, w, hh) in (("sol", (d, d, g, L - 2 * d)), ("sağ", (S - d - g, d, g, L - 2 * d)),
                                        ("üst", (d + g, d, S - 2 * d - 2 * g, g)), ("alt", (d + g, L - d - g, S - 2 * d - 2 * g, g))):
                motifler = []
                if tur == "nakis":
                    if yon in ("sol", "sağ"):
                        motifler = _boyunca(kod, False, y + 2, y + hh - 2, x + w / 2, ara)
                    else:
                        motifler = _boyunca(kod, True, x + 2, x + w - 2, y + hh / 2, ara)
                sonuc.append(_parca(f"{ad} ({yon})", tur, dikd(x, y, w, hh), h["malzeme"], h["desen"],
                                    yon="dikey" if yon in ("sol", "sağ") else "yatay", motifler=motifler, **ek))
            continue
        r = S / 2
        r2, r1 = r - d, r - d - g
        rm = (r1 + r2) / 2
        duz = L - 2 * r
        if duz > 0.5:
            for yon, x in (("sol", d), ("sağ", S - d - g)):
                motifler = _boyunca(kod, False, r, L - r, x + g / 2, ara) if tur == "nakis" else []
                sonuc.append(_parca(f"{ad} ({yon})", tur, dikd(x, r, g, duz), h["malzeme"], h["desen"], yon="dikey",
                                    motifler=motifler, **ek))
        for uc, (cy, a0) in (("üst", (r, math.pi)), ("alt", (L - r, 0.0))):
            for k in range(2, 40):
                x0, y0, x1, y1 = kutu(yay(r, cy, r1, r2, a0, a0 + math.pi / k))
                if sigar(x1 - x0, y1 - y0, v["pay"]):
                    break
            for i in range(k):
                b0, b1 = a0 + math.pi * i / k, a0 + math.pi * (i + 1) / k
                motifler = []
                if tur == "nakis":
                    motifler = [(r + rm * math.cos(t / rm), cy + rm * math.sin(t / rm), motif_uzun(kod), motif_kisa(kod),
                                 math.degrees(t / rm) + 90) for t in _sira(b0 * rm + 1, b1 * rm - 1, motif_uzun(kod), ara)]
                sonuc.append(_parca(f"{ad} ({uc} yay {i + 1}/{k})", tur, yay(r, cy, r1, r2, b0, b1), h["malzeme"],
                                    h["desen"], yay=True, motifler=motifler, **ek))
    D = halka_toplami(v)
    orta = stadyum_ofset(S, L, D) if oval else dikd(D, D, S - 2 * D, L - 2 * D)
    x0, y0, x1, y1 = kutu(orta)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    zemin = v["zemin"]
    if v["orta"] == "panel":
        # panel = seçilen motif(ler) + kenar payı; motifler uzunlamasına sıralanır (her motif bir kasnak)
        kod, kenar_pay, ara = v["nakis"], 4.0, 4.0
        mw, mh = (motif_kisa(kod), motif_uzun(kod))
        n = v["motif_adet"]
        while n:
            pw, ph = mw + 2 * kenar_pay, n * mh + (n - 1) * ara + 2 * kenar_pay
            if pw <= x1 - x0 - 16 and ph <= y1 - y0 - 16 and (not oval or _dikd_icinde(orta, cx, cy, pw, ph, 8)):
                break
            n -= 1
        if n:
            px0, py0 = cx - pw / 2, cy - ph / 2
            motifler = [(cx, cy - (n - 1) * (mh + ara) / 2 + i * (mh + ara), mw, mh, 0) for i in range(n)]
            orta_sutun = kirp(kirp(orta, 0, px0, True), 0, px0 + pw, False)
            sonuc += [_parca("Zemin (sol)", "zemin", kirp(orta, 0, px0, False), zemin),
                      _parca("Zemin (sağ)", "zemin", kirp(orta, 0, px0 + pw, True), zemin),
                      _parca("Zemin (üst)", "zemin", kirp(orta_sutun, 1, py0, False), zemin),
                      _parca("Zemin (alt)", "zemin", kirp(orta_sutun, 1, py0 + ph, True), zemin),
                      _parca("Nakış paneli", "nakis", dikd(px0, py0, pw, ph), v["panel_malzeme"], nakis=kod,
                             motifler=motifler)]
        else:
            sonuc.append(_parca("Orta zemin", "zemin", orta, zemin))
    elif v["orta"] == "serit":
        n = v["serit_adet"]
        eksen = 0 if v["serit_yon"] == "boyuna" else 1  # şeritlerin dizildiği eksen
        bas, son = (x0, x1) if eksen == 0 else (y0, y1)
        w = min(v["serit"], (son - bas) / (n + 1) * 0.8)
        merkezler = [bas + (son - bas) * (i + 1) / (n + 1) for i in range(n)]
        desenli = v["serit_tur"] == "desenli"
        kod = v["nakis"]
        ara = _aralik(v, kod)
        onceki = bas
        for i, c in enumerate(merkezler, 1):
            parca = kirp(kirp(orta, eksen, onceki, True), eksen, c - w / 2, False)
            sonuc.append(_parca(f"Zemin {i}", "zemin", parca, zemin))
            serit = kirp(kirp(orta, eksen, c - w / 2, True), eksen, c + w / 2, False)
            motifler = []
            if not desenli and w >= motif_kisa(kod) + 2:
                ub, us = (y0, y1) if eksen == 0 else (x0, x1)
                m = motif_uzun(kod)
                for say in range(int((us - ub + ara) // (m + ara)), 0, -1):
                    yari = (say * (m + ara) - ara) / 2
                    adaylar = _boyunca(kod, eksen == 1, (ub + us) / 2 - yari, (ub + us) / 2 + yari, c, ara)
                    if all(_dikd_icinde(orta, *p[:4], pay=4) for p in adaylar):
                        motifler = adaylar
                        break
            ad = f"{'Desenli' if desenli else 'Nakışlı'} şerit" + (f" {i}" if n > 1 else "")
            sonuc.append(_parca(ad, "bant" if desenli else "nakis", serit, v["serit_malzeme"],
                                v["serit_desen"] if desenli else "", yon="dikey" if eksen == 0 else "yatay",
                                desen_anahtar=("s", i) if desenli and v["serit_desen"] else None,
                                nakis="" if desenli else kod, motifler=motifler))
            onceki = c + w / 2
        sonuc.append(_parca(f"Zemin {n + 1}", "zemin", kirp(orta, eksen, onceki, True), zemin))
    elif v["madalyon"] != "yok":
        sonuc += _madalyonlu_orta(v, orta, cx, cy, min(x1 - x0, y1 - y0))
    else:
        sonuc.append(_parca("Orta zemin", "zemin", orta, zemin))
    return [p for p in sonuc if len(p["poli"]) >= 3 and alan(p["poli"]) > 1]


MADALYON_CERCEVE = 3  # cm


def _oyuk_yari(poli, cx, cy, r, sag):
    """Orta zeminin yarısı; madalyonun yeri yarım daire olarak oyulur."""
    yari = kirp(poli, 0, cx, sag)
    sonraki = lambda i: yari[(i + 1) % len(yari)]  # noqa: E731
    kenarlar = [i for i in range(len(yari)) if abs(yari[i][0] - cx) < 1e-6 and abs(sonraki(i)[0] - cx) < 1e-6]
    if not kenarlar:
        return yari
    i = max(kenarlar, key=lambda i: abs(yari[i][1] - sonraki(i)[1]))  # kesim kenarı (en uzunu)
    asagi = sonraki(i)[1] > yari[i][1]
    bas = -math.pi / 2 if asagi else math.pi / 2  # yayın başladığı uç (üst ya da alt)
    yon = 1 if sag == asagi else -1  # sağ yarıda yay sağa, sol yarıda sola şişer
    acilar = [bas + yon * math.pi * k / 36 for k in range(37)]
    return yari[:i + 1] + [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in acilar] + yari[i + 1:]


def _madalyonlu_orta(v, orta, cx, cy, kisa):
    """Orta zemin + ortada yuvarlak madalyon (isteğe bağlı çerçeve halkası ve nakış motifi)."""
    cerceve = MADALYON_CERCEVE if v["madalyon_cerceve"] else 0
    r = min(v["madalyon_cap"] / 2, kisa / 2 - 10 - cerceve)
    if r < 6:
        return [_parca("Orta zemin", "zemin", orta, v["zemin"])]
    dis = r + cerceve
    sonuc = [_parca("Zemin (sol)", "zemin", _oyuk_yari(orta, cx, cy, dis, False), v["zemin"]),
             _parca("Zemin (sağ)", "zemin", _oyuk_yari(orta, cx, cy, dis, True), v["zemin"])]
    if cerceve:
        for i, (a0, a1) in enumerate(((-math.pi / 2, math.pi / 2), (math.pi / 2, 3 * math.pi / 2)), 1):
            sonuc.append(_parca(f"Madalyon çerçevesi {i}/2", "serit", yay(cx, cy, r, dis, a0, a1, 36),
                                v["madalyon_cerceve"], yay=True))
    motifler = []
    kod = v["madalyon_motif"]
    if v["madalyon"] == "nakisli" and motif_uzun(kod) <= 2 * r * 0.75:
        motifler = [(cx, cy, MOTIF[kod]["en"], MOTIF[kod]["boy"], 0)]
    sonuc.append(_parca("Madalyon", "nakis" if motifler else "zemin", daire(cx, cy, r, 90), v["madalyon_malzeme"],
                        nakis=kod if motifler else "", motifler=motifler, yay=True))
    return sonuc


_CEVIR = {"sol": "üst", "sağ": "alt", "üst": "sol", "alt": "sağ"}


def _halkali(v):
    ps = _halkali_yerel(v)
    if v["en"] <= v["boy"]:
        return ps
    for p in ps:  # yatay halı: x ↔ y
        p["poli"] = [(y, x) for x, y in p["poli"]]
        p["motifler"] = [(y, x, h, w, 0) if not a else (y, x, w, h, 90 - a) for x, y, w, h, a in p.get("motifler", [])]
        p["ad"] = re.sub(r"\((sol|sağ|üst|alt)", lambda e: "(" + _CEVIR[e.group(1)], p["ad"])
        if p.get("yon"):
            p["yon"] = "yatay" if p["yon"] == "dikey" else "dikey"
    return ps


def parcalar(v):
    """Tasarımın tüm parçaları; tablaya sığmayanlar bölünmüş, numaralı, kesim ölçüleriyle."""
    ham = {"halkali": _halkali, "cerceve": _cerceve, "oval_serit": _oval_serit, "yuvarlak": _yuvarlak, "seritler": _seritler,
           "izgara": _izgara, "elmas": _elmas, "yarim": _yarim}[v["duzen"]](v)
    sonuc = []
    for p in ham:
        if p["tur"] == "yay" or p.get("yay"):
            bolunmus = [p["poli"]]
        else:
            bolunmus = bol(p["poli"], v["pay"])
        for i, poli in enumerate(bolunmus):
            q = dict(p, poli=poli)
            x0, y0, x1, y1 = kutu(poli)
            if len(bolunmus) > 1:
                q["ad"] = f"{p['ad']} {i + 1}/{len(bolunmus)}"
                q["motifler"] = [m for m in p.get("motifler", []) if x0 <= m[0] < x1 and y0 <= m[1] < y1]
            q["en"], q["boy"] = round(x1 - x0, 1), round(y1 - y0, 1)
            q["kesim_en"], q["kesim_boy"] = round(x1 - x0 + 2 * v["pay"], 1), round(y1 - y0 + 2 * v["pay"], 1)
            q["m2"] = round(alan(poli) / 10000, 3)
            q["istasyon"] = "Lazer kesim" + (" + Nakış" if q["tur"] == "nakis" else "")
            sonuc.append(q)
    for i, q in enumerate(sonuc, 1):
        q["no"] = f"P{i}"
    return sonuc


def dis_hat(v):
    if v["duzen"] == "yuvarlak":
        return daire(v["cap"] / 2, v["cap"] / 2, v["cap"] / 2)
    if v["duzen"] == "oval_serit" or (v["duzen"] == "halkali" and v["sekil"] == "oval"):
        return stadyum(v["en"], v["boy"])
    return dikd(0, 0, v["en"], v["boy"])


def cevre(poli):
    return sum(math.dist(poli[i - 1], poli[i]) for i in range(len(poli)))


def alan_m2(v):
    return round(alan(dis_hat(v)) / 10000, 2)


# --- Üretim çıktıları --------------------------------------------------------------


def rulo_yerlesimi(parcalar_, pay):
    """Raf yöntemi: her malzeme için parçaları 140 cm ene dizer. {malzeme: {"metre", "yerler": [(parça, x, y, döndü)]}}."""
    gruplar = {}
    for p in parcalar_:
        gruplar.setdefault(p["malzeme"], []).append(p)
    sonuc = {}
    for malzeme, liste in gruplar.items():
        kutular = []
        for p in liste:
            w, h = p["kesim_en"], p["kesim_boy"]
            dondu = w > RULO_ENI or (h <= RULO_ENI and h > w)  # uzun kenar rulo boyunca
            if dondu:
                w, h = h, w
            kutular.append((p, w, h, dondu))
        kutular.sort(key=lambda k: -k[2])
        yerler, x, y, raf_h = [], 0.0, 0.0, 0.0
        for p, w, h, dondu in kutular:
            if x + w > RULO_ENI + 1e-6:
                x, y, raf_h = 0.0, y + raf_h + 1, 0.0
            yerler.append((p, x, y, dondu))
            x += w + 1
            raf_h = max(raf_h, h)
        sonuc[malzeme] = {"metre": round((y + raf_h) / 100, 2), "yerler": yerler,
                          "m2": round(sum(p["m2"] for p in liste), 2), "adet": len(liste)}
    return sonuc


def _halkali_nakis(v):
    gruplar = {}
    for p in parcalar(v):
        if p["tur"] == "nakis" and p.get("motifler"):
            gruplar.setdefault(p["nakis"], []).extend(p["motifler"])
    if not gruplar:
        return None
    satirlar = [{"motif": f"{k} {MOTIF[k]['ad']}", "olcu": f"{MOTIF[k]['en']:g}×{MOTIF[k]['boy']:g}", "adet": len(liste),
                 "tur": math.ceil(len(liste) / NAKIS_KAFA)} for k, liste in gruplar.items()]
    adet = sum(s_["adet"] for s_ in satirlar)
    bos = sum(s_["tur"] * NAKIS_KAFA - s_["adet"] for s_ in satirlar)
    return {"motif": ", ".join(f"{s_['motif']} ({s_['olcu']} cm)" for s_ in satirlar), "olcu": satirlar[0]["olcu"],
            "adet": adet, "tur": sum(s_["tur"] for s_ in satirlar), "satirlar": satirlar,
            "oneri": f"Son turda {bos} kafa boş çalışır." if bos else None}


def _halkali_uyarilar(v):
    return [u["metin"] for u in halkali_uyari_listesi(v)]


def bordur_adi(no, n):
    """Bordürün adı, tasarım ekranındaki gibi (JS bordurAdi): 2 bordürde Dış / İç, 3'te Dış / Orta / İç (2026-12-30)."""
    no, n = int(no), int(n)
    if n <= 1:
        return "Bordür"
    if n <= 3:
        return (("Dış", "İç") if n == 2 else ("Dış", "Orta", "İç"))[no - 1] + " bordür"
    return f"{no}." + (" (dış)" if no == 1 else " (iç)" if no == n else "") + " bordür"


def pelus_yasakli_alanlar(v):
    """Lazer deseni ya da nakış olan parçaların malzeme alanları: bunlar peluş olamaz (2026-11-24, kullanıcı:
    'peluş üzerine lazer ya da nakış yapılamıyor'). [(alan, ekranda adı, adım, bordür no)]"""
    alanlar = []
    for i in range(1, int(v.get("halka_sayisi") or 0) + 1):
        if v.get(f"h{i}_tur") in ("desenli", "nakisli"):
            ad = "Lazer desenli" if v[f"h{i}_tur"] == "desenli" else "Nakışlı"
            alanlar.append((f"h{i}_malzeme", f"{bordur_adi(i, v['halka_sayisi'])} ({ad.lower()})", 2, i))
    if v.get("orta") == "duz" and v.get("madalyon") == "nakisli":
        alanlar.append(("madalyon_malzeme", "Nakışlı madalyon", 3, None))
    if v.get("orta") == "panel":
        alanlar.append(("panel_malzeme", "Nakış paneli", 3, None))
    if v.get("orta") == "serit" and v.get("serit_tur") in ("desenli", "nakisli"):
        alanlar.append(("serit_malzeme", "Desenli / nakışlı şerit", 3, None))
    return alanlar


def pelus_yasaklari(v):
    return [a for a in pelus_yasakli_alanlar(v) if str(v.get(a[0], "")).startswith("pelus_")]


def halkali_uyari_listesi(v):
    """Uyarılar, ekranda nerede gösterileceğiyle: adim (2 halkalar, 3 orta), halka no; teknik olanlar bayiye gösterilmez."""
    u = []
    ps = parcalar(v)
    ekle = lambda metin, adim, halka=None, teknik=False, engel=False: u.append(  # noqa: E731
        {"metin": metin, "adim": adim, "halka": halka, "teknik": teknik, "engel": engel})
    for i in range(1, v["halka_sayisi"] + 1):
        gen, tur = v[f"h{i}_gen"], v[f"h{i}_tur"]
        if gen < halka_en_az(tur, v[f"h{i}_nakis"]):
            ekle(f"{bordur_adi(i, v['halka_sayisi'])} için yer kalmadı ({gen:g} cm; bu seçim en az {halka_en_az(tur, v[f'h{i}_nakis']):g} cm ister); "
                 "halıyı büyütün ya da diğer bordürleri daraltın.", 2, i)
    for h in halkalar(v):
        if h["tur"] == "nakisli" and h["gen"] >= halka_en_az("nakisli", h["nakis"]) and not any(p.get("motifler") for p in ps if p.get("halka") == h["no"]):
            ekle(f"{bordur_adi(h['no'], v['halka_sayisi'])} nakış için çok dar.", 2, h["no"])
    if v["orta"] == "serit" and v["serit_tur"] == "nakisli" and not any(
            p.get("motifler") for p in ps if p["ad"].startswith("Nakışlı şerit")):
        ekle("Ortadaki şerit nakış için çok kısa ya da dar.", 3)
    if v["orta"] == "panel":
        panel = next((p for p in ps if p["ad"] == "Nakış paneli"), None)
        if not panel:
            ekle("Seçilen motif ortaya sığmıyor; daha küçük bir motif seçin ya da bordürleri daraltın.", 3)
        elif len(panel["motifler"]) < v["motif_adet"]:
            ekle(f"Ortaya {v['motif_adet']} motif sığmadı; {len(panel['motifler'])} motif kondu.", 3)
    for alan, metin, adim, halka in pelus_yasaklari(v):
        ekle(f"{metin} peluş olamaz: peluşa lazer ve nakış yapılamaz; başka bir renk seçin.", adim, halka, engel=True)
    if v["orta"] == "duz" and v["madalyon"] != "yok":
        # 2026-11-23: madalyon ortaya sığmayınca çizimden sessizce düşüyordu, özette 'Üretilebilir' yazıyordu
        en_cok = madalyon_en_cok(v)
        if en_cok < MADALYON_EN_AZ:
            ekle("Ortada madalyona yer yok; madalyonu kaldırın ya da bordürleri / ara bantları daraltın.", 3, engel=True)
        elif v["madalyon_cap"] > en_cok:
            ekle(f"Madalyon bu halıda en fazla {en_cok} cm olabilir; çapı küçültün ya da bordürleri daraltın.", 3,
                 engel=True)
    kucuk = [p for p in ps if min(p["en"], p["boy"]) < 4]
    if kucuk:
        ekle(f"{len(kucuk)} parça 4 cm'den dar; dikişi zor olabilir.", 2, teknik=True)
    # katalog fotoğrafından çizilen desenlerin kesim dosyası programda yok (2026-11-30): atölye kendi dosyasını kullanır
    from .hali_gorsel import desen_bilgisi
    for kod in dict.fromkeys(h["desen"] for h in halkalar(v) if h["desen"]):
        b = desen_bilgisi().get(kod, {})
        if b.get("lazer_dosyasi") is False:
            ekle(f"{kod} ({b.get('ad', '')}) deseni katalog fotoğrafından çizildi; lazer dosyası atölyede.", 2,
                 teknik=True)
    return u


MADALYON_EN_AZ = 15  # cm (çap kutusunun alt sınırı)


def madalyon_en_cok(v):
    """Ortaya sığan en büyük madalyon çapı (cm): `_madalyonlu_orta` ile aynı kural (her yanda 10 cm zemin + çerçeve)."""
    kisa = min(v["en"], v["boy"]) - 2 * halka_toplami(v)
    cerceve = MADALYON_CERCEVE if v["madalyon_cerceve"] else 0
    return max(0, math.floor(kisa - 20 - 2 * cerceve))


def kalan_yer(v):
    """Halkalara daha ne kadar genişlik verilebilir (cm); ortada en az 30 cm kalır."""
    return round(max(0.0, min(v["en"], v["boy"]) / 2 - 15 - halka_toplami(v)), 1)


def _halkali_montaj(v):
    oval = v["sekil"] == "oval"
    adimlar = ["Lazer: tüm parçaları malzemelerine göre kes (desen delikleri dahil); parça numaralarını arkalarına yaz."]
    n = _halkali_nakis(v)
    if n:
        adimlar.append(f"Nakış: nakışlı parçalara {n['adet']} motif işle ({NAKIS_KAFA} kafa, {n['tur']} tur).")
    if str(v.get("desen_alti", "")).startswith("pelus_") and any(h.get("tur") == "desenli" for h in halkalar(v)):
        adimlar.append(f"Bordür zemini: desenli bordürlerin altına {MALZEME_AD[v['desen_alti']].lower()} koy.")
    if v["orta"] == "panel":
        adimlar.append("Orta: nakış panelini zemin parçalarının arasına zig-zag ile dik.")
    elif v["orta"] == "serit":
        adimlar.append("Orta: zemin parçalarını şeritlerle sırayla zig-zag ile birleştir.")
    if halkalar(v):
        adimlar.append("İçten dışa her bordür: önce yay parçalarını birbirine, sonra düz yanlarla birlikte ortaya zig-zag ile dik."
                       if oval else
                       "İçten dışa her bordür: önce kısa üst/alt parçaları, sonra boydan boya uzun yanları zig-zag ile dik.")
    adimlar.append(f"Kenar: {dict(KENARLAR)[v['kenar']]} ({KENAR_AD[v['kenar_renk']].lower()}) ile çevir.")
    return adimlar


def _halkali_ozet(v):
    if v.get("aynen"):
        return f"Suni deri halı – katalog modeli {v['katalog']} (olduğu gibi) · {v['en']:g}×{v['boy']:g} cm"
    if v["sekil"] == "oval" and v["en"] == v["boy"]:
        p = [f"Suni deri halı – yuvarlak Ø{v['en']:g} cm"]
    else:
        p = [f"Suni deri halı – {dict(SEKILLER)[v['sekil']].lower()} {v['en']:g}×{v['boy']:g} cm"]
    for h in halkalar(v):
        if h.get("ara"):
            p.append(f"ara bant {h['gen']:g} cm (orta renginde)")
            continue
        tur = {"duz": "düz", "desenli": "lazer desenli", "nakisli": "nakışlı"}[h["tur"]]
        p.append(f"{bordur_adi(h['no'], v['halka_sayisi'])} {h['gen']:g} cm {tur} {MALZEME_AD[h['malzeme']].lower()}"
                 + (f" {h['desen']}" if h["desen"] else "") + (f" {h['nakis']}" if h["nakis"] else "")
                 + (f" (zemini {MALZEME_AD[v['desen_alti']].lower()})"
                    if h["tur"] == "desenli" and str(v.get("desen_alti", "")).startswith("pelus_") else ""))
    orta = f"orta {MALZEME_AD[v['zemin']].lower()}"
    iplik = dict((k, a) for k, a, _ in IPLIKLER)[v["iplik"]].lower()
    if v["orta"] == "panel":
        orta += f" + nakış paneli {v['motif_adet']} × {v['nakis']} {MOTIF[v['nakis']]['ad'].lower()} ({iplik} iplik)"
    elif v.get("madalyon", "yok") != "yok":
        orta += (f" + madalyon Ø{v['madalyon_cap']:g} cm {MALZEME_AD[v['madalyon_malzeme']].lower()}"
                 + (f" ({v['madalyon_motif']} nakışlı)" if v["madalyon"] == "nakisli" else ""))
    elif v["orta"] == "serit":
        orta += (f" + {v['serit_adet']} {'enine' if v['serit_yon'] == 'enine' else 'boyuna'} "
                 f"{'desenli' if v['serit_tur'] == 'desenli' else 'nakışlı'} şerit {v['serit']:g} cm"
                 + (f" {v['serit_desen']}" if v["serit_tur"] == "desenli" and v["serit_desen"] else "")
                 + (f" {v['nakis']} ({iplik} iplik)" if v["serit_tur"] == "nakisli" else ""))
    p.append(orta)
    p.append(f"{dict(KENARLAR)[v['kenar']].lower()} {KENAR_AD[v['kenar_renk']].lower()}")
    if v.get("katalog"):
        p.append(f"({v['katalog']} esinli)")
    return " · ".join(p)


def _rastlar(adet, tohum):
    import random

    ana = random.Random(tohum)
    return [(i, random.Random(ana.randint(1, 10 ** 9))) for i in range(adet)]


def nakis_bilgisi(v):
    if v["duzen"] == "halkali":
        return _halkali_nakis(v)
    if v["duzen"] != "oval_serit" or v["nakis"] == "yok":
        return None
    n = len(nakis_konumlari(v))
    return {"motif": dict(NAKISLAR)[v["nakis"]], "olcu": v["motif"], "adet": n,
            "tur": math.ceil(n / NAKIS_KAFA) if n else 0,
            "oneri": None if n % NAKIS_KAFA == 0 or n < NAKIS_KAFA else
            f"{n} motif {NAKIS_KAFA} kafaya tam bölünmüyor; {n - n % NAKIS_KAFA} ya da {n - n % NAKIS_KAFA + NAKIS_KAFA} motif makineyi boş çalıştırmaz."}


def uyarilar(v):
    if v["duzen"] == "halkali":
        return _halkali_uyarilar(v)
    u = []
    if v["duzen"] == "oval_serit" and v["nakis"] != "yok" and v["motif"] > NAKIS_EN:
        u.append(f"Nakış motifi {NAKIS_EN}×{NAKIS_BOY} cm alanı aşıyor.")
    if v["duzen"] == "oval_serit" and v["nakis"] != "yok" and not nakis_konumlari(v):
        u.append("Şerit nakış motifi için çok kısa.")
    if v["duzen"] in IZGARALI:
        kucuk = [p for p in parcalar(v) if p["tur"] == "panel" and min(p["en"], p["boy"]) < 8]
        if kucuk:
            u.append(f"{len(kucuk)} parça 8 cm'den dar (kenarlarda kalan küçük parçalar); dikişi zor olabilir.")
    return u


def montaj_sirasi(v):
    if v["duzen"] == "halkali":
        return _halkali_montaj(v)
    kenar = dict(KENARLAR)[v["kenar"]]
    if v["duzen"] == "cerceve":
        adimlar = ["Lazer: tüm parçaları malzemelerine göre kes (desenli bantların delikleri dahil).",
                   "Desenli bantların altına desen altı malzemesini yerleştir.",
                   "İçten dışa: orta zemine üst/alt bantları, sonra yan bantları zig-zag ile ekle; her halka için tekrarla."]
    elif v["duzen"] == "oval_serit":
        adimlar = ["Lazer: zemin yarımlarını ve şeridi kes.",
                   "Nakış: şeride motifleri işle (7 kafa aynı anda)." if v["nakis"] != "yok" else "Şeridi hazırla.",
                   "Şeridi iki zemin yarımı arasına zig-zag ile dik."]
    elif v["duzen"] in IZGARALI:
        adimlar = ["Lazer: parçaları malzemelerine göre kes; parça numaralarını arkalarına yaz.",
                   "Planına göre parçaları önce sıra sıra, sonra sıraları birbirine zig-zag ile dik.",
                   "Dış bant varsa: üst/alt bantları, sonra yan bantları ekle."]
    else:
        adimlar = ["Lazer: orta diski ve halka yay parçalarını kes.",
                   "Desenli halka parçalarının altına desen altı malzemesini yerleştir.",
                   "Yay parçalarını kendi aralarında zig-zag ile birleştir, sonra diske ve dış halkaya dik."]
    adimlar.append(f"Kenar: {kenar} ({KENAR_AD[v['kenar_renk']].lower()}) ile çevir.")
    return adimlar


def ozet(v):
    if v["duzen"] == "halkali":
        return _halkali_ozet(v)
    d = dict((k, a) for k, a, _ in DUZENLER)[v["duzen"]]
    if v["duzen"] == "yuvarlak":
        olcu = f"Ø{v['cap']:g} cm"
    else:
        olcu = f"{v['en']:g}×{v['boy']:g} cm"
    p = [f"Suni deri parçalı halı – {d.replace('İ', 'i').lower()} {olcu}"]
    if v["duzen"] not in IZGARALI:
        p.append(f"zemin {MALZEME_AD[v['zemin']].lower()}")
    if v["duzen"] in IZGARALI:
        if v["duzen"] == "yarim":
            p.append(f"{'çapraz' if v['bolme'] == 'capraz' else 'düz'} bölme: {MALZEME_AD[v['zemin']].lower()} + "
                     f"{MALZEME_AD[v['ikinci']].lower()}")
        else:
            adet = len([q for q in parcalar(v) if q["tur"] == "panel"])
            olc = f"{v['serit_sayisi']} {v['yon']} şerit" if v["duzen"] == "seritler" else f"{v['hucre']:g} cm parça"
            p.append(f"{olc}, {adet} panel, {dict((k, a) for k, a, _ in AILELER)[v['aile']].lower()}, "
                     f"{dict(DIZILIMLER)[v['dizilim']].lower()}")
        if v["dis_bant"]:
            p.append(f"dış bant {v['dis_bant']:g} cm {MALZEME_AD[v['dis_malzeme']].lower()}"
                     + (f" {v['dis_desen']}" if v["dis_desen"] else ""))
    elif v["duzen"] == "cerceve":
        for gen, mal, desen, ad in ((v["dis_bant"], v["dis_malzeme"], v["dis_desen"], "dış bant"),
                                    (v["ara"], v["ara_malzeme"], "", "ara şerit"),
                                    (v["ic_bant"], v["ic_malzeme"], v["ic_desen"], "iç bant")):
            if gen:
                p.append(f"{ad} {gen:g} cm {MALZEME_AD[mal].lower()}" + (f" {desen}" if desen else ""))
    elif v["duzen"] == "oval_serit":
        p.append(f"şerit {v['serit']:g} cm {MALZEME_AD[v['serit_malzeme']].lower()}")
        if v["nakis"] != "yok":
            p.append(f"{len(nakis_konumlari(v))} × {dict(NAKISLAR)[v['nakis']].lower()} {v['motif']:g} cm")
    else:
        if v["dis_halka"]:
            p.append(f"dış halka {v['dis_halka']:g} cm {MALZEME_AD[v['halka_malzeme']].lower()}")
        if v["desen_halka"]:
            p.append(f"desenli halka {v['desen_halka']:g} cm {MALZEME_AD[v['desen_malzeme']].lower()}"
                     + (f" {v['desen']}" if v["desen"] else ""))
    p.append(f"{dict(KENARLAR)[v['kenar']].lower()} {KENAR_AD[v['kenar_renk']].lower()}")
    if v.get("hazir"):
        p.append(f"({v['hazir']} esinli)")
    return " · ".join(p)


def _secili_fikirler():
    """Kullanıcının seçtiği öneri renk takımları (2026-11-24): {model: [{alan: malzeme}, …]}."""
    import json
    from pathlib import Path

    return json.loads((Path(__file__).parent / "tasarim_varlik" / "fikir_secimi.json").read_text())


SECILI_FIKIRLER = _secili_fikirler()


def fikirler(adet=6, tohum=None, desen_kodlari=(), olcu=None, katalog="", seri="", sekil=None):
    """'Bana fikir ver' (2026-11-24, kullanıcı): öneriler modelin kendi yapısından — bordür sayısı, genişliği, deseni,
    ara bantlar, madalyon aynen kalır; renkler kullanıcının seçtiği takımlardan (SECILI_FIKIRLER; her basışta
    karışık sırayla 6'sı). Seçili model yoksa bayi vitrinindeki modellerden (sekmesi açık seri varsa o seriden).
    Listesi olmayan modelde (yalnız yönetici stüdyosu) renkler ailenin malzemelerinden rastgele (_aile_renklendir).
    Öneride ortaya şerit / nakış paneli konmaz; bayi isterse kendisi ekler."""
    import random

    katalog = (katalog or "").upper()
    if katalog in HAZIR and katalog[:3] in AILE_MALZEMELERI:
        modeller = [katalog]
    else:
        modeller = [k for k in BAYI_VITRINI if k.startswith(seri)] if seri else []
        modeller = modeller or list(BAYI_VITRINI)

    def hazirla(kod, renk):
        v = hazir_degerler(kod)
        if olcu:
            v["en"], v["boy"] = olcu
        if sekil in ("dikdortgen", "oval", "yuvarlak"):
            v["sekil"] = sekil
        v.update(renk)
        v["katalog"], v["hazir"] = kod, ""
        return temizle(v, desen_kodlari)

    havuz = [(kod, renk) for kod in modeller for renk in SECILI_FIKIRLER.get(kod, [])]
    random.Random(tohum).shuffle(havuz)
    # 2026-12-10: kurala uymayan seçili takım (ör. Rono'dan lazer desenli bordür) gösterilmez; eksik kalanı ailenin
    # renklerinden tamamlanır
    sonuc = [v for v in (hazirla(kod, renk) for kod, renk in havuz) if kurala_uyar(v)][:adet]
    if len(sonuc) == adet:
        return sonuc
    gorulen = set()
    for i, rast in _rastlar(adet * 6, tohum):
        if len(sonuc) == adet:
            break
        kod = modeller[i % len(modeller)]
        v = hazirla(kod, {})
        v = temizle(_aile_renklendir(v, kod, rast), desen_kodlari)
        if not kurala_uyar(v):
            continue
        anahtar = (kod,) + tuple(v.get(a) for a in MALZEME_ALANLARI + ["kenar_renk"])
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        sonuc.append(v)
    return sonuc


def kullanilan_malzeme_alanlari(v):
    """Tasarımda gerçekten kullanılan malzeme alanları (sunucu denetimi ve Fikir ver)."""
    alanlar = ["zemin", "kenar_renk"] + [f"h{i}_malzeme" for i in range(1, int(v.get("halka_sayisi") or 0) + 1)]
    alanlar += {"serit": ["serit_malzeme"], "panel": ["panel_malzeme"]}.get(v.get("orta"), [])
    alanlar += ["madalyon_malzeme"] if v.get("orta") == "duz" and v.get("madalyon", "yok") != "yok" else []
    return alanlar


def kurala_uyar(v):
    kod = v.get("katalog")
    return all(izinli_mi(kod, a, v[a], v) for a in kullanilan_malzeme_alanlari(v) if a in v) and not pelus_yasaklari(v)


def _aile_renklendir(v, kod, rast):
    """Yapıya dokunmadan renkleri modelin ailesinde değiştirir: zemin ailenin zemin renklerinden, bordürler zeminden
    belirgin ayrı (açık zemine koyu, koyu zemine açık), metal bordür / çerçeve metal kalır (hepsi aynı metal),
    madalyon ve kenar da ailenin listesinden."""
    aile = AILE_MALZEMELERI[kod[:3]]
    v = dict(v)
    zemin = rast.choice(aile["kendi"])
    zp = _parlaklik(zemin)

    def vurgusu(liste):
        liste = [m for m in liste if m not in METALIK and m != zemin]
        return rast.choice([m for m in liste if abs(_parlaklik(m) - zp) > 45] or liste)
    yakin = aile["kendi"] + (_RONO if kod[:3] == "BNA" else _BIENCA)  # fikirde eskisi gibi aile + bir komşu kartela
    vurgu = vurgusu(yakin)
    desen_vurgu = vurgusu(aile["desenli"])
    # metal parçalar: hepsi aynı metal; ailede o parçaya izinli değilse (ör. peluşta modelin kendi altını) aynen kalır
    metal_alanlar = [f"h{i}_malzeme" for i in range(1, int(v.get("halka_sayisi") or 0) + 1) if v.get(f"h{i}_malzeme") in METALIK]
    if v.get("madalyon", "yok") != "yok" and v.get("madalyon_malzeme") in METALIK:
        metal_alanlar.append("madalyon_malzeme")
    metaller = [m for m in METALIK if all(izinli_mi(kod, a, m) for a in metal_alanlar)]
    metal = rast.choice(metaller) if metaller else None
    v["zemin"] = zemin
    for i in range(1, int(v.get("halka_sayisi") or 0) + 1):
        alan = f"h{i}_malzeme"
        if v.get(alan) in METALIK:
            v[alan] = metal or v[alan]
        else:
            v[alan] = desen_vurgu if alan_turu(alan, v) == "desenli" else vurgu
    if v.get("madalyon", "yok") != "yok":
        if v.get("madalyon_malzeme") in METALIK:
            v["madalyon_malzeme"] = metal or v["madalyon_malzeme"]
        else:
            secenek = [m for m in (yakin if kod[:3] in ("RNO", "BNA") else aile["kendi"]) if m != zemin]
            v["madalyon_malzeme"] = rast.choice([m for m in secenek if abs(_parlaklik(m) - zp) > 45] or secenek)
    metal = metal or rast.choice(METALIK)  # çerçeve ve kenar biyesi her ailede altın / gümüş olabilir
    if v.get("madalyon_cerceve") in METALIK:
        v["madalyon_cerceve"] = metal
    kenarlar = [m for m in (vurgu, zemin) if m in aile["kenar"]] + [metal]
    v["kenar_renk"] = rast.choice(kenarlar)
    v["kenar"] = v.get("kenar") or "biye"
    v["katalog"], v["hazir"] = kod, v.get("hazir", "")
    return v


def _parlaklik(ad):
    h = MALZEME_HEX.get(ad, "#888888").lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def dxf(v, malzeme=None, baslik=""):
    """Malzeme bazlı lazer dosyası (mm): parçalar rulo yerleşimindeki yerlerinde, dikiş payı eklenmiş hâlde.

    Katmanlar: KESIM (dış hat), DIKIS (net hat, işaret), NOT (parça no). Desen delikleri DXF desen dosyası
    gelince eklenecek; şimdilik parça üzerine desen kodu yazılır.
    """
    mm = 10
    yer = rulo_yerlesimi(parcalar(v), v["pay"])
    s = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$MEASUREMENT", "70", "1",
         "0", "ENDSEC", "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", "3"]
    for ad, renk in (("KESIM", 7), ("DIKIS", 3), ("NOT", 8)):
        s += ["0", "LAYER", "2", ad, "70", "0", "62", str(renk), "6", "CONTINUOUS"]
    s += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def cokgen(noktalar, katman):
        s.extend(["0", "POLYLINE", "8", katman, "66", "1", "70", "1"])
        for x, y in noktalar:
            s.extend(["0", "VERTEX", "8", katman, "10", f"{x * mm:.3f}", "20", f"{-y * mm:.3f}"])
        s.extend(["0", "SEQEND", "8", katman])

    def yazi(x, y, metin, boy=25):
        guvenli = re.sub(r"[^\w .×·/()-]", "", metin)[:120]
        s.extend(["0", "TEXT", "8", "NOT", "10", f"{x * mm:.1f}", "20", f"{-y * mm:.1f}", "40", str(boy), "1", guvenli])

    ofset = 0.0
    for mal, bilgi in yer.items():
        if malzeme and mal != malzeme:
            continue
        yazi(ofset, -8, f"{MALZEME_AD[mal]} - rulo {RULO_ENI} cm - {bilgi['metre']} m", 40)
        for p, x, y, dondu in bilgi["yerler"]:
            poli = [(b, a) for a, b in p["poli"]] if dondu else p["poli"]
            x0, y0, _, _ = kutu(poli)
            kaydir = lambda q: [(a - x0 + x + v["pay"] + ofset, b - y0 + y + v["pay"]) for a, b in q]  # noqa: E731
            cokgen(kaydir(_disa_kaydir(poli, v["pay"])), "KESIM")
            if v["pay"]:
                cokgen(kaydir(poli), "DIKIS")
            cx, cy = kutu(kaydir(poli))[:2]
            yazi(cx + 2, cy + 6, f"{p['no']} {p['ad']}" + (f" {p['desen']}" if p["desen"] else ""))
        ofset += RULO_ENI + 40
    if baslik:
        yazi(0, -20, baslik, 40)
    s += ["0", "ENDSEC", "0", "EOF"]
    return "\r\n".join(s) + "\r\n"


# --- Bayiye görünen model adı (2026-12-01, kullanıcı: model adları seri + bordür deseninden kendiliğinden) -----------
def _desen_adi(kod):
    from .hali_gorsel import desen_bilgisi
    ad = (desen_bilgisi().get(kod) or {}).get("ad")
    return ad or ""


def model_adi(kod, seri_ad=""):
    """'İpek Peluş · Baklava kafes bordürlü · madalyonlu' gibi; tanımı olmayan modelde yalnız seri adı."""
    tanim = {**HAZIR.get(kod, {}), **FOTO_RENK.get(kod, {})}
    seri_ad = seri_ad or dict(KATALOG_SERILERI).get(kod[:3], "")
    if not tanim:
        return seri_ad
    parcalar = []
    n = int(tanim.get("halka_sayisi") or 0)
    turler = [tanim.get(f"h{i}_tur") for i in range(1, n + 1)]
    desenli = next((tanim.get(f"h{i}_desen") for i in range(1, n + 1) if tanim.get(f"h{i}_tur") == "desenli"), None)
    if desenli and _desen_adi(desenli):
        parcalar.append(f"{_desen_adi(desenli)} desenli bordür")
    elif "nakisli" in turler:
        parcalar.append("Nakışlı bordür")
    elif n >= 2:
        parcalar.append("Çift bordür" if n == 2 else "Çok bordür")
    elif n == 1:
        parcalar.append("Düz bordür")
    if tanim.get("orta", "duz") == "duz" and tanim.get("madalyon") not in (None, "", "yok"):
        parcalar.append("madalyonlu")
    elif tanim.get("orta") == "serit":
        parcalar.append("şeritli")
    if tanim.get("sekil") == "oval":
        parcalar.append("oval")
    return " · ".join([seri_ad] + parcalar) if parcalar else seri_ad
