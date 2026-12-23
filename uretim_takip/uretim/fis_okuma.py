"""📷 Kâğıt sipariş fişinden toplu sipariş (2026-12-23, kullanıcı: 'fotoğrafını çeksem uygulamada direkt geçsin').

Ofis elle doldurulmuş 'SİPARİŞ FİŞİ'nin fotoğrafını çeker → Google Gemini fişi okur (JSON) → bu modül okunanı toplu
sipariş ekranının satırlarına çevirir (ürün fiyat listesinden, fiyat fişteki fiyat, açıklama satır notu) ve
hesapları denetler (en × boy = m², m² × fiyat = tutar, satırların toplamı = fişteki toplam). Tutmayan satır sarı
görünür; ofis fişe bakıp düzeltir ve kaydeder. Okunan bilgi doğrudan siparişe dönüşmez.

Anahtar: SistemAyari.gemini_anahtari (yönetici 'Ödeme ayarları' sayfasından girer) ya da .env GEMINI_ANAHTARI.
Denemede (`fis_okuma.gemini_cagir`) taklit edilir; gerçek çağrı yalnız düğmeye basılınca yapılır (~1 TL / fiş).
"""
import base64
import json
import re
import socket
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings

MODEL = getattr(settings, "GEMINI_MODEL", "gemini-3.5-flash")
ADRES = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
ZAMAN_ASIMI = 90  # sn; fiş okuması genelde 15–25 sn sürer (gunicorn 120 sn bekler)


class FisHatasi(Exception):
    """Kullanıcıya olduğu gibi gösterilecek, sade Türkçe hata."""


def anahtar():
    from .models import SistemAyari

    return (SistemAyari.yukle().gemini_anahtari or getattr(settings, "GEMINI_ANAHTARI", "") or "").strip()


def istem(urun_adlari, paket_adlari=()):
    return f"""Bu fotoğraf(lar), Bienna Fur halı atölyesinin elle doldurulmuş "SİPARİŞ FİŞİ"dir.
Tabloda sütunlar: ADET, AÇIKLAMA, ÖLÇÜ, m², FİYAT, TUTAR; üstte FİRMA ADI, ADRES, Tarih; altta toplam olabilir.
Fişi oku ve YALNIZ JSON ver. Kurallar:
- Tırnak işareti (〃, ", “ ya da 'aynı') üstteki satırın aynısı demektir: o satırın açıklamasını tam yaz.
- Ölçü "en x boy" santimetredir (ör. 160x230). m², fiyat, tutar ve toplamı fişte YAZDIĞI GİBİ oku;
  kendin hesaplayıp düzeltme. Para birimi dolar ($).
- "urun" alanına açıklamaya en uyan ürünü şu listeden aynen yaz: {", ".join(urun_adlari)}.
  Bienca bazen 'Bianco', 'Bienka' diye yazılır; 'nakış' → nakışlı, 'sim' → simli. Uymuyorsa boş bırak.
- "paket": satır hazır bir fuar paketiyse (ör. "Eko paket", "1 Premium paket") paketin adı
  ({", ".join(paket_adlari) or "yok"}); paket değilse boş. Paketin altındaki öteki halılar ayrı satırlardır.
- "renk": açıklamadaki renk sözcüğü (ör. Beyaz, Siyah, Gri), yoksa boş.
- "sekil": "oval", "yuvarlak" ya da "dikdortgen" (açıklamada yazmıyorsa dikdortgen).
- Okuyamadığın ya da emin olmadığın alanın adını o satırın "emin_degil" listesine yaz (ör. "en", "m2").
- Boş satırları atla.
Biçim: {{"firma": str, "adres": str, "satirlar": [{{"adet": int, "aciklama": str, "urun": str, "paket": str, "renk": str,
"en": number, "boy": number, "m2": number, "fiyat": number, "tutar": number, "sekil": str,
"emin_degil": [str]}}], "toplam": number}}"""


def gemini_cagir(resimler, urun_adlari, paket_adlari=()):
    """Fiş resimlerini (JPEG baytları) Gemini'ye gönderir, okunan JSON'u (dict) döndürür."""
    kod = anahtar()
    if not kod:
        raise FisHatasi("Gemini anahtarı girilmemiş. Yönetici Bayiler → 💰 Ödeme ayarları sayfasından girsin.")
    parcalar = [{"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(r).decode()}} for r in resimler]
    parcalar.append({"text": istem(urun_adlari, paket_adlari)})
    govde = {"contents": [{"parts": parcalar}], "generationConfig": {"responseMimeType": "application/json"}}
    istek = urllib.request.Request(ADRES.format(model=MODEL), data=json.dumps(govde).encode(),
                                   headers={"Content-Type": "application/json", "x-goog-api-key": kod})
    try:
        with urllib.request.urlopen(istek, timeout=ZAMAN_ASIMI) as yanit:
            veri = json.load(yanit)
    except urllib.error.HTTPError as e:
        try:
            ayrinti = e.read().decode("utf-8", "replace")[:500]
        except Exception:
            ayrinti = ""
        if e.code == 402 or "credits are depleted" in ayrinti:
            raise FisHatasi("Gemini bakiyesi bitmiş. aistudio.google.com → Billing sayfasından (uygulama@ hesabıyla) "
                            "bakiye yükleyin.")
        if e.code in (400, 401, 403) and ("API key" in ayrinti or "API_KEY" in ayrinti or e.code != 400):
            raise FisHatasi("Gemini anahtarı geçersiz. Yönetici Ödeme ayarları sayfasından yeniden girsin.")
        if e.code == 429:
            raise FisHatasi("Gemini şu an çok yoğun. Bir dakika sonra yeniden deneyin.")
        raise FisHatasi(f"Gemini fişi okuyamadı (hata {e.code}). Biraz sonra yeniden deneyin.")
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError):
        raise FisHatasi("Gemini'ye ulaşılamadı ya da cevap gecikti. Yeniden deneyin.")
    try:
        parca = veri["candidates"][0]["content"]["parts"]
        metin = next(p["text"] for p in reversed(parca) if "text" in p)
        return json.loads(_json_ayikla(metin))
    except (KeyError, IndexError, StopIteration, ValueError, TypeError):
        raise FisHatasi("Fiş okunamadı. Fotoğrafı daha yakından, düz ve aydınlık çekip yeniden deneyin.")


def _json_ayikla(metin):
    metin = metin.strip()
    if metin.startswith("```"):
        metin = re.sub(r"^```(json)?|```$", "", metin, flags=re.M).strip()
    return metin


# --- okunanı forma çevirme ---------------------------------------------------------------------------------------

_TR = str.maketrans("çğıöşüâîûÇĞIİÖŞÜ", "cgiosuaiucgiiosu")


def sade(yazi):
    """Türkçe harfsiz, küçük, yalnız harf/rakam."""
    yazi = (yazi or "").replace("İ", "i").replace("I", "ı").lower().translate(_TR)
    return re.sub(r"[^a-z0-9]+", " ", yazi).strip()


FIRMA_EKLERI = {"hali", "halicilik", "ltd", "sti", "tic", "san", "ve", "a", "s", "as", "dekorasyon", "mobilya", "ev"}


def _firma_anahtari(ad):
    return " ".join(k for k in sade(ad).split() if k not in FIRMA_EKLERI)


def musteri_bul(ad, musteriler):
    """Fişteki firma adını kayıtlı bayilerle eşler. Tek ve açık eşleşme varsa o müşteri, yoksa None."""
    hedef = _firma_anahtari(ad)
    if len(hedef) < 3:
        return None
    tam = [m for m in musteriler if _firma_anahtari(m.ad) == hedef]
    if len(tam) == 1:
        return tam[0]
    if tam:
        return None
    adaylar = [m for m in musteriler if (a := _firma_anahtari(m.ad)) and len(a) >= 3 and (a in hedef or hedef in a)]
    return adaylar[0] if len(adaylar) == 1 else None


# açıklamadaki sözcük → fiyat listesindeki ürün ailesi (sade yazı)
AILELER = [("bienca", ("bienca", "bianco", "bianca", "bienka", "bienco", "bienc")),
           ("rono", ("rono", "rona")),
           ("pelus", ("pelus", "ipek")),
           ("etali", ("etali", "etoly", "etoli")),
           ("toskana", ("toskana",)),
           ("hamteks", ("hamteks", "hamtex")),
           ("dana patchwork", ("patchwork", "patch")),
           ("deniz aslani", ("deniz aslan", "aslan")),
           ("spc", ("spc",)),
           ("dana post", ("post",))]


def urun_bul(urunler, secilen, aciklama):
    """Gemini'nin seçtiği ad listede aynen varsa o; yoksa açıklamadaki sözcüklerden aile + nakış/sim/cam kırığı."""
    adlar = {sade(u.ad): u for u in urunler}
    if sade(secilen) in adlar:
        return adlar[sade(secilen)]
    yazi = f" {sade(aciklama)} {sade(secilen)} "
    aile = next((a for a, sozler in AILELER if any(f" {s}" in yazi for s in sozler)), None)
    if aile is None:
        return None
    if aile in ("rono", "bienca"):
        if "cam" in yazi and aile == "bienca":
            return adlar.get("bienca cam kirigi") or adlar.get(aile)
        if "nakis" in yazi:
            return adlar.get(f"{aile} nakisli") or adlar.get(aile)
        if re.search(r"\bsim", yazi):
            return adlar.get(f"{aile} simli") or adlar.get(aile)
    return adlar.get(aile)


def paket_bul(paketler, secilen, aciklama):
    """'Eko paket', '1 PREMİUM PAKETİ' → Paket; değilse None. Yalnız 'paket' yazıyorsa ya da Gemini paket dediyse."""
    yazi = f" {sade(secilen)} {sade(aciklama)} "
    if not sade(secilen) and not re.search(r"\bpaket", yazi):
        return None
    adlar = sorted(paketler, key=lambda p: -len(p.ad))
    return next((p for p in adlar if re.search(rf"\b{re.escape(sade(p.ad))}", yazi)), None)


def _sayi(deger):
    if deger in (None, ""):
        return None
    try:
        d = Decimal(str(deger).replace(",", ".").strip())
    except InvalidOperation:
        return None
    return d if d > 0 else None


def _yazi(sayi):
    if sayi is None:
        return ""
    sayi = sayi.quantize(Decimal("0.01")).normalize()
    return format(sayi, "f")


def _para(sayi):
    return "$" + f"{sayi:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


ALAN_ADLARI = {"en": "en", "boy": "boy", "olcu": "ölçü", "m2": "m²", "fiyat": "fiyat", "tutar": "tutar",
               "adet": "adet", "aciklama": "açıklama", "urun": "ürün"}


def forma_cevir(okunan, urunler, musteriler, paketler=()):
    """Gemini'nin okuduğu fişi toplu sipariş ekranının 'eski' verisine çevirir.
    Dönen: {"eski": {...satirlar}, "uyarilar": [genel uyarı], "fis_toplam": Decimal|None, "firma": str}"""
    satirlar, uyarilar, paket = [], [], None
    hesap_toplam, fis_satir_toplam = Decimal(0), Decimal(0)
    for i, s in enumerate(okunan.get("satirlar") or [], 1):
        if not isinstance(s, dict):
            continue
        aciklama = str(s.get("aciklama") or "").strip()
        en, boy, m2, fiyat, tutar = (_sayi(s.get(a)) for a in ("en", "boy", "m2", "fiyat", "tutar"))
        if not (aciklama or en or tutar):
            continue
        try:
            adet = max(1, min(999, int(Decimal(str(s.get("adet") or 1)))))
        except (InvalidOperation, ValueError):
            adet = 1
        bulunan = paket_bul(paketler, str(s.get("paket") or ""), aciklama)
        if bulunan is not None:  # 🎁 paket satırı: halıları ekranda tek tek açılır
            if tutar:
                fis_satir_toplam += tutar
            if paket is not None or adet > 1:
                uyarilar.append(f"Fişte birden çok paket var ({adet} × {bulunan.ad}): bir toplu siparişe bir paket girer, "
                                f"ötekini ayrı sipariş olarak girin.")
            if paket is None:
                paket = bulunan
                hesap_toplam += paket.tutar
                if tutar and adet == 1 and abs(tutar - paket.tutar) > Decimal("0.5"):
                    uyarilar.append(f"{paket.ad} paketi programda {_para(paket.tutar)}, fişte {_para(tutar)}.")
            continue
        urun = urun_bul(urunler, str(s.get("urun") or ""), aciklama)
        sekil = sade(str(s.get("sekil") or ""))
        notu = aciklama
        if sekil in ("oval", "yuvarlak") and sekil not in sade(notu):
            notu = f"{notu} · {sekil}".strip(" ·")
        satir_uyari = []
        kalite = re.search(r"\b([abc])\s*[-.]?\s*kal[iı]te", aciklama.lower().replace("i̇", "i"))
        if urun is None:
            satir_uyari.append(f"Ürün anlaşılamadı (“{aciklama or '—'}”): listeden seçin.")
        elif urun.birim == "adet":
            en = boy = None
        elif not (en and boy):
            satir_uyari.append("Ölçü okunamadı: fişe bakıp yazın.")
        if urun is not None and urun.birim != "adet" and en and boy:
            hesap_m2 = (en * boy * adet / 10000).quantize(Decimal("0.01"))
            if m2 and abs(hesap_m2 - m2) > max(Decimal("0.03"), m2 * Decimal("0.02")) and \
                    abs((en * boy / 10000) - m2) > max(Decimal("0.03"), m2 * Decimal("0.02")):
                satir_uyari.append(f"Ölçü ile m² tutmuyor: {_yazi(en)} × {_yazi(boy)} = {_yazi(hesap_m2)} m², "
                                   f"fişte {_yazi(m2)} m². Fişe bakıp ölçüyü düzeltin.")
        miktar = Decimal(adet) if (urun is not None and urun.birim == "adet") else m2
        if fiyat and tutar and miktar and abs(miktar * fiyat - tutar) > max(Decimal("0.1"), tutar * Decimal("0.01")):
            satir_uyari.append(f"Fiyat ile tutar tutmuyor: {_yazi(miktar)} × {_para(fiyat)} = {_para(miktar * fiyat)}, "
                               f"fişte {_para(tutar)}.")
        if not fiyat:
            satir_uyari.append("Fiyat okunamadı: fiyat listesindeki fiyat yazıldı, fişe bakın.")
        emin = [ALAN_ADLARI.get(str(a), str(a)) for a in (s.get("emin_degil") or []) if a]
        if emin:
            satir_uyari.append("Gemini emin değil: " + ", ".join(dict.fromkeys(emin)) + ".")
        if tutar:
            fis_satir_toplam += tutar
        if urun is not None:
            birim_fiyat = fiyat or urun.fiyat
            if urun.birim == "adet":
                hesap_toplam += birim_fiyat * adet
            elif en and boy:
                hesap_toplam += (en * boy * adet / 10000).quantize(Decimal("0.01")) * birim_fiyat
        satirlar.append({"urun": str(urun.pk) if urun else "", "model": "",
                         "renk": str(s.get("renk") or "").strip()[:100], "en": _yazi(en), "boy": _yazi(boy),
                         "adet": str(adet), "fiyat": _yazi(fiyat), "not": notu[:150],
                         "kalite": kalite.group(1).upper() if kalite and urun is not None and urun.birim == "adet" else "",
                         "uyari": " ".join(satir_uyari), "fis_satir": i})
    if not satirlar and paket is None:
        raise FisHatasi("Fişte okunabilen satır bulunamadı. Fotoğrafı daha yakından, düz ve aydınlık çekin.")
    fis_toplam = _sayi(okunan.get("toplam"))
    hesap_toplam = hesap_toplam.quantize(Decimal("0.01"))
    if fis_toplam and abs(fis_toplam - hesap_toplam) > Decimal("0.5"):
        uyarilar.append(f"Satırlardan hesaplanan toplam {_para(hesap_toplam)}, fişteki toplam {_para(fis_toplam)}: "
                        f"sarı satırlara bakın.")
    if fis_toplam and fis_satir_toplam and abs(fis_toplam - fis_satir_toplam) > Decimal("0.5"):
        uyarilar.append(f"Fişteki tutarların toplamı {_para(fis_satir_toplam)}, alttaki toplam {_para(fis_toplam)}: "
                        f"fişte hesap farkı olabilir.")
    firma = str(okunan.get("firma") or "").strip()[:120]
    musteri = musteri_bul(firma, musteriler) if firma else None
    if firma and musteri is None:
        uyarilar.append(f"“{firma}” bayi listesinde bulunamadı: listeden seçin ya da yeni müşteri olarak kaydedin.")
    if not firma:
        uyarilar.append("Firma adı okunamadı: müşteriyi seçin.")
    eski = {"musteri": str(musteri.pk) if musteri else "", "yeni_musteri": "" if musteri else firma,
            "adres": str(okunan.get("adres") or "").strip()[:300], "alici": "", "notlar": "",
            "paket": str(paket.pk) if paket else "", "satirlar": satirlar}
    return {"eski": eski, "uyarilar": uyarilar, "fis_toplam": fis_toplam, "hesap_toplam": hesap_toplam,
            "firma": firma, "musteri": musteri}
