"""Buzlu cam logo örneği: şimdiki filigran | yeni (kumlama gibi, yalnız halka + yazı)."""
import importlib.util, sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat
U = "/home/user/sifreli/uretim_takip/uretim/"
spec = importlib.util.spec_from_file_location("filigran", U + "filigran.py"); f = importlib.util.module_from_spec(spec); spec.loader.exec_module(f)

def cizgi_maskesi(cap):
    logo = Image.open(f.LOGO).convert("RGBA")
    buyuk = logo.resize((cap * 2, cap * 2), Image.LANCZOS)
    r, g, b, a = buyuk.split()
    # altın çizgiler: kırmızı kanal parlak (siyah daire koyu)
    m = r.point(lambda v: max(0, min(255, (v - 70) * 255 // 110)))
    m = ImageChops.multiply(m, a).resize((cap, cap), Image.LANCZOS)
    return m

def buzlu(resim, ara=True, guc=0.62):
    resim = resim.convert("RGB")
    x0, y0, x1, y1 = f.halinin_kutusu(resim) if ara else (0, 0, *resim.size)
    cap = round(min(x1 - x0, y1 - y0) * f.ORAN)
    if cap < f.EN_KUCUK: return resim
    m = cizgi_maskesi(cap)
    yer = ((x0 + x1 - cap) // 2, (y0 + y1 - cap) // 2)
    kutu = (yer[0], yer[1], yer[0] + cap, yer[1] + cap)
    alt = resim.crop(kutu)
    parlak = ImageStat.Stat(alt.convert("L"), m).mean[0]
    bulanik = alt.filter(ImageFilter.GaussianBlur(max(1.5, cap / 90)))
    if parlak < 150:   # koyu halı: beyaz buz
        ton = Image.blend(bulanik, Image.new("RGB", alt.size, (245, 245, 242)), 0.62)
    else:              # açık halı: gri gölge (kumlamanın açık zeminde görünüşü)
        ton = Image.blend(bulanik, Image.new("RGB", alt.size, (70, 66, 60)), 0.42)
    alfa = m.point(lambda v: int(v * guc))
    # kabartma: çizginin sağ-altına ince yumuşak gölge, üstüne mat açık dolgu (her zeminde okunur)
    golge = Image.new("L", m.size, 0); kay = max(1, cap // 160)
    golge.paste(m, (kay, kay)); golge = golge.filter(ImageFilter.GaussianBlur(max(0.8, cap / 260)))
    golge = ImageChops.subtract(golge, m).point(lambda v: int(v * 0.55))
    alt.paste(Image.new("RGB", alt.size, (25, 22, 18)), (0, 0), golge)
    acik = Image.blend(bulanik, Image.new("RGB", alt.size, (248, 247, 243)), 0.55)
    alt.paste(acik, (0, 0), alfa)
    resim.paste(alt, kutu[:2])
    return resim

kodlar = sys.argv[1:] or ["RNO-012", "BNA-018", "TOS-035"]
satirlar = []
for kod in kodlar:
    import os
    yol = U + f"katalog_tohum/model/{kod}.jpg"
    if not os.path.exists(yol): yol = U + f"katalog_tohum/gemini/{kod}.jpg"
    im = Image.open(yol).convert("RGB")
    im.thumbnail((900, 900))
    a = f.ekle(im.copy()); b = buzlu(im.copy())
    w, h = im.size
    tuval = Image.new("RGB", (w * 2 + 30, h + 50), "white"); d = ImageDraw.Draw(tuval)
    yazi = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
    tuval.paste(a, (0, 50)); tuval.paste(b, (w + 30, 50))
    d.text((10, 12), f"{kod} · ŞİMDİKİ", fill="black", font=yazi); d.text((w + 40, 12), f"{kod} · YENİ (buzlu + gölge)", fill="black", font=yazi)
    satirlar.append(tuval)
    # yakın görünüm
    x0, y0, x1, y1 = f.halinin_kutusu(im); cap = round(min(x1-x0, y1-y0)*f.ORAN); cx, cy = (x0+x1)//2, (y0+y1)//2
    k = (cx - cap*0.7, cy - cap*0.7, cx + cap*0.7, cy + cap*0.7)
    ya, yb = a.crop(k).resize((w, w)), b.crop(k).resize((w, w))
    t2 = Image.new("RGB", (w * 2 + 30, w + 10), "white"); t2.paste(ya, (0, 0)); t2.paste(yb, (w + 30, 0)); satirlar.append(t2)
G = max(s.width for s in satirlar); H = sum(s.height for s in satirlar) + 20 * len(satirlar)
son = Image.new("RGB", (G, H), "white"); y = 0
for s in satirlar: son.paste(s, (0, y)); y += s.height + 20
son.save("/tmp/claude-0/s/390887117506/scratchpad/buzlu/ornek2.jpg", quality=88)
print(son.size)
