"""Katalog fotoğrafındaki geometrik bordür desenleri, fotoğraftaki ölçülere göre yeniden çizilir (2026-11-30;
kullanıcı: 'B — fotoğraftan'; otomatik ortalama fotoğraf düşük çözünürlüklü olduğu için bulanıktı).
Maske: L, 255 = delik (kesilen yer), 40 px/cm, yükseklik = bordür eni, genişlik = bir tekrar. Yumuşak kenar için
4 kat büyük çizilip küçültülür. Kullanım: python desen_ciz.py CIKTI_KLASORU"""
import math, sys
from pathlib import Path
from PIL import Image, ImageDraw

PXCM = 40
K = 4  # kenar yumuşatma için büyük çizim


def _bitir(im, w_cm, h_cm):
    return im.resize((round(w_cm * PXCM), round(h_cm * PXCM)), Image.LANCZOS).point(lambda q: 255 if q > 127 else 0)


def yildiz_kafes(bant=22.0, satir=2, kenar=0.06, yildiz=0.53, arti_boy=0.52, arti_en=0.19):
    """Sekiz köşeli yıldızlar (kare + 45° kare) kare ızgarada, aralarda artı; malzeme beyaz kafes (BNA-019)."""
    a = bant / satir; s = a * PXCM * K; W = H = None
    W, H = round(s), round(bant * PXCM * K)
    im = Image.new("L", (W, H), 0); d = ImageDraw.Draw(im)

    def yildiz_ciz(cx, cy):
        r = yildiz * s / 2  # karenin yarı köşegeni değil, yarı kenarı
        d.rectangle((cx - r, cy - r, cx + r, cy + r), fill=255)
        q = r * math.sqrt(2)
        d.polygon([(cx, cy - q), (cx + q, cy), (cx, cy + q), (cx - q, cy)], fill=255)

    def arti_ciz(cx, cy):
        L, e = arti_boy * s / 2, arti_en * s / 2
        d.rectangle((cx - L, cy - e, cx + L, cy + e), fill=255); d.rectangle((cx - e, cy - L, cx + e, cy + L), fill=255)

    for j in range(satir):
        for dx in (0, s):  # tekrarın iki ucunda yarım yıldız
            yildiz_ciz(dx + 0, (j + .5) * s) if False else None
        yildiz_ciz(s / 2, (j + .5) * s)
    for j in range(satir + 1):
        for x in (0, s):
            arti_ciz(x, j * s)
    # bandın üst / alt kenarında ince malzeme payı (kesik bant kenarına değmesin)
    pay = kenar * s
    d.rectangle((0, 0, W, pay), fill=0); d.rectangle((0, H - pay, W, H), fill=0)
    return _bitir(im, a, bant)


def baklava_kafes(bant=11.0, tekrar=4.2, kenar=0.35, cizgi=0.32):
    """Çapraz ince çizgiler (malzeme) arasında uzun baklavalar (delik) (IPS-442)."""
    W, H = round(tekrar * PXCM * K), round(bant * PXCM * K)
    im = Image.new("L", (W, H), 255); d = ImageDraw.Draw(im)
    p = kenar * PXCM * K; c = cizgi * PXCM * K
    for x0 in (-W, 0, W):
        d.line([(x0, p), (x0 + W, H - p)], fill=0, width=round(c))
        d.line([(x0 + W, p), (x0, H - p)], fill=0, width=round(c))
    d.rectangle((0, 0, W, p), fill=0); d.rectangle((0, H - p, W, H), fill=0)
    return _bitir(im, tekrar, bant)


def grek(bant=17.0, serit=5.8, satir=5, sutun=8, cizgi_bosluk=1.4, cizgi=0.3):
    """Klasik Grek (kıvrımlı anahtar): tabandan kalkan dikme, üstten sağa, aşağı, içe doğru kıvrım; taban bir sonraki
    anahtara bağlanır. Izgara: satir × sutun birim (çizgi = boşluk = bir birim). Malzeme = anahtar çizgisi ve
    şeridin üstünde / altında birer ince kenar çizgisi; delik = aradaki boşluk."""
    u = serit / satir; tekrar = sutun * u
    W, H = round(tekrar * PXCM * K), round(bant * PXCM * K)
    im = Image.new("L", (W, H), 255); d = ImageDraw.Draw(im)
    U = u * PXCM * K; y0 = (bant - serit) / 2 * PXCM * K

    def kutu(c1, r1, c2, r2):  # ızgara hücreleri c1..c2, r1..r2 (dahil) malzeme
        d.rectangle((c1 * U, y0 + r1 * U, (c2 + 1) * U - 1, y0 + (r2 + 1) * U - 1), fill=0)

    alt = satir - 1
    kutu(0, alt, sutun - 1, alt)          # taban
    kutu(0, 0, 0, alt)                    # sol dikme
    kutu(0, 0, sutun - 2, 0)              # üst
    sag, ust, sol_, alt_ = sutun - 2, 0, 0, alt - 2
    # içe doğru sarmal: aşağı, sola, yukarı … iki birim içeri girerek
    adim = 0
    while True:
        if adim % 4 == 0:   # sağ dikme aşağı
            if alt_ < ust: break
            kutu(sag, ust, sag, alt_); ust += 2
        elif adim % 4 == 1:  # alt yatay sola
            if sag - 1 < sol_ + 2: break
            kutu(sol_ + 2, alt_, sag, alt_); sag -= 2
        elif adim % 4 == 2:  # sol dikme yukarı
            if alt_ - 1 < ust: break
            kutu(sol_ + 2, ust, sol_ + 2, alt_); alt_ -= 2
        else:                # üst yatay sağa
            if sag < sol_ + 2: break
            kutu(sol_ + 2, ust, sag, ust); sol_ += 2
        adim += 1
    # şeridin üstünde ve altında birer kenar çizgisi
    for yy in ((bant - serit) / 2 - cizgi_bosluk - cizgi, (bant + serit) / 2 + cizgi_bosluk):
        d.rectangle((0, yy * PXCM * K, W, (yy + cizgi) * PXCM * K), fill=0)
    d.rectangle((0, 0, W, 0.25 * PXCM * K), fill=0); d.rectangle((0, H - 0.25 * PXCM * K, W, H), fill=0)
    return _bitir(im, tekrar, bant)


if __name__ == "__main__" and "--yaz" not in sys.argv:
    k = Path(sys.argv[1]); k.mkdir(parents=True, exist_ok=True)
    yildiz_kafes().save(k / "FD01.png"); baklava_kafes().save(k / "FD02.png")
    grek(serit=5.8, satir=5, sutun=8, cizgi_bosluk=1.3).save(k / "FD03.png")
    grek(bant=8.0, serit=4.0, satir=7, sutun=7, cizgi_bosluk=0.5, cizgi=0.3).save(k / "FD04.png")


def programa_yaz():
    """Maskeleri, seçim resimlerini ve desenler.json kaydını programa yazar."""
    import json
    varlik = Path(__file__).resolve().parents[2] / "uretim_takip" / "uretim" / "tasarim_varlik"
    bilgi_yol = varlik / "desen" / "desenler.json"; bilgi = json.loads(bilgi_yol.read_text(encoding="utf-8"))
    liste = {"FD01": (yildiz_kafes(), "Yıldız kafes", "BNA-019"), "FD02": (baklava_kafes(), "Baklava kafes", "IPS-442"),
             "FD03": (grek(serit=5.8, satir=5, sutun=8, cizgi_bosluk=1.3), "Klasik Grek", "IPS-457"),
             "FD04": (grek(bant=8.0, serit=4.0, satir=7, sutun=7, cizgi_bosluk=0.5, cizgi=0.3), "Klasik Grek ince", "IPS-476")}
    for kod, (m, ad, model) in liste.items():
        m.save(varlik / "desen" / f"{kod}.png", optimize=True)
        yuk = 120; tek = m.resize((max(2, round(m.width * yuk / m.height)), yuk), Image.LANCZOS)
        adet = max(1, min(6, round(520 / tek.width)))
        serit = Image.new("L", (tek.width * adet, yuk), 0)
        for i in range(adet):
            serit.paste(tek, (i * tek.width, 0))
        Image.composite(Image.new("RGB", serit.size, (40, 34, 28)), Image.new("RGB", serit.size, (214, 203, 180)),
                        serit).save(varlik / "desen_onizleme" / f"{kod}.jpg", quality=90)
        bilgi[kod] = {"tur": "lz", "ad": ad, "en_cm": round(m.height / PXCM, 1), "boy_cm": round(m.width / PXCM, 1),
                      "alan": False, "bant": m.height, "periyot": m.width, "kaynak": f"foto:{model}", "lazer_dosyasi": False}
        print(kod, ad, m.size)
    bilgi_yol.write_text(json.dumps(bilgi, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
if __name__ == "__main__" and "--yaz" in sys.argv:
    programa_yaz()
