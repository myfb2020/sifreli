"""🏠 Odamda gör (2026-11-30): halı telefonun kamerasında, gerçek ölçüsünde yere konur.

Halı = ölçüsündeki ince bir kalıp (dikdörtgende 3 cm yuvarlak köşe, ovalde yanları düz, uçları yarım daire) + üstünde 3B görünümün yüzey resmi
(tasarım çizimi ya da katalog fotoğrafı) ve kabartmadan çıkarılan normal haritası. Dosya glTF ikili (GLB) olarak
yalnız Pillow ile yazılır; tarayıcıda model-viewer bunu Android'de (WebXR / Scene Viewer) doğrudan, iPhone'da AR Quick
Look için USDZ'ye çevirerek gösterir. Birim metre, Y yukarı; halının altı y = 0 (yere oturur).
"""

import io
import json
import math
import struct

from PIL import Image, ImageChops

from . import ucboyut
from .parcali import stadyum

KENAR_SAYISI = 96  # oval / köşe yuvarlağı çevresinde kaç nokta
NORMAL_BOYU = 1024
NORMAL_GUCU = 3.0  # kabartmanın normal haritasındaki etkisi


# --- çevre çizgisi -------------------------------------------------------------------------------------------------
def cevre(en, boy, sekil, kose=ucboyut.KOSE_CM):
    """Halının dış çizgisi (cm, merkez 0,0; x sağa, z öne), saat yönünün tersine (yukarıdan bakınca)."""
    a, b = en / 2, boy / 2
    noktalar = []
    if sekil == "oval":
        # atölyenin kestiği oval (2026-12-31): kesim listesiyle aynı hat; en = boy ise daire
        noktalar = [(x - a, y - b) for x, y in stadyum(en, boy, KENAR_SAYISI // 2)]
    else:
        r = max(0.0, min(kose, a, b))
        adim = max(2, KENAR_SAYISI // 4)
        for kx, kz, bas in ((a - r, b - r, 0), (-a + r, b - r, 90), (-a + r, -b + r, 180), (a - r, -b + r, 270)):
            for i in range(adim + 1):
                t = math.radians(bas + 90 * i / adim)
                noktalar.append((kx + r * math.cos(t), kz + r * math.sin(t)))
    # yukarıdan (+Y) bakınca saat yönünün tersi: x→z düzleminde alan işareti
    alan = sum(x0 * z1 - x1 * z0 for (x0, z0), (x1, z1) in zip(noktalar, noktalar[1:] + noktalar[:1]))
    if alan > 0:  # x-z düzleminde pozitif alan, +Y'den bakınca saat yönü demektir
        noktalar.reverse()
    temiz = []
    for p in noktalar:
        if not temiz or abs(p[0] - temiz[-1][0]) + abs(p[1] - temiz[-1][1]) > 1e-6:
            temiz.append(p)
    if len(temiz) > 2 and abs(temiz[0][0] - temiz[-1][0]) + abs(temiz[0][1] - temiz[-1][1]) < 1e-6:
        temiz.pop()
    return temiz


# --- örgü (mesh) -----------------------------------------------------------------------------------------------------
def orgu(en, boy, sekil, kalinlik):
    """(üst yüz, yan yüz) için konum / normal / uv / üçgen listeleri (metre)."""
    m = 0.01
    t = kalinlik * m
    nokta = cevre(en, boy, sekil)
    n = len(nokta)
    uv = lambda x, z: ((x + en / 2) / en, (z + boy / 2) / boy)  # noqa: E731  (resmin üstü = halının arkası)

    # üst yüz: merkezden yelpaze (şekil dışbükey)
    ust = {"konum": [(0.0, t, 0.0)], "normal": [(0.0, 1.0, 0.0)], "uv": [uv(0, 0)], "ucgen": []}
    for x, z in nokta:
        ust["konum"].append((x * m, t, z * m))
        ust["normal"].append((0.0, 1.0, 0.0))
        ust["uv"].append(uv(x, z))
    for i in range(n):
        ust["ucgen"] += [0, 1 + i, 1 + (i + 1) % n]

    # yan yüz: her noktada dışa bakan yumuşak normal
    yan = {"konum": [], "normal": [], "uv": [], "ucgen": []}
    for i, (x, z) in enumerate(nokta):
        (xa, za), (xb, zb) = nokta[i - 1], nokta[(i + 1) % n]
        dx, dz = xb - xa, zb - za
        nx, nz = dz, -dx  # saat yönünün tersi çevrede dış normal
        if nx * x + nz * z < 0:
            nx, nz = -nx, -nz
        u = math.hypot(nx, nz) or 1.0
        for y in (t, 0.0):
            yan["konum"].append((x * m, y, z * m))
            yan["normal"].append((nx / u, 0.0, nz / u))
            yan["uv"].append(uv(x, z))
    for i in range(n):
        a, b = 2 * i, 2 * ((i + 1) % n)
        yan["ucgen"] += [a, a + 1, b, b, a + 1, b + 1]
    return ust, yan


def _yonu_duzelt(parca):
    """Üçgenlerin dönüş yönü normalle aynı tarafa baksın (glTF: saat yönünün tersi ön yüz)."""
    k, nr, u = parca["konum"], parca["normal"], parca["ucgen"]
    for j in range(0, len(u), 3):
        a, b, c = (k[u[j]], k[u[j + 1]], k[u[j + 2]])
        e1 = [b[i] - a[i] for i in range(3)]
        e2 = [c[i] - a[i] for i in range(3)]
        cap = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        ort = [sum(nr[u[j + q]][i] for q in range(3)) for i in range(3)]
        if sum(cap[i] * ort[i] for i in range(3)) < 0:
            u[j + 1], u[j + 2] = u[j + 2], u[j + 1]


# --- dokular -------------------------------------------------------------------------------------------------------
def normal_haritasi(kabartma_png):
    """Gri kabartmadan (128 düz, açık = kabarık) normal haritası JPEG (OpenGL düzeni: yeşil yukarı)."""
    h = Image.open(io.BytesIO(kabartma_png)).convert("L")
    if max(h.size) > NORMAL_BOYU:
        o = NORMAL_BOYU / max(h.size)
        h = h.resize((max(1, int(h.width * o)), max(1, int(h.height * o))), Image.LANCZOS)
    sag, sol = ImageChops.offset(h, -1, 0), ImageChops.offset(h, 1, 0)
    alt, ust = ImageChops.offset(h, 0, -1), ImageChops.offset(h, 0, 1)
    olcek = 2.0 / NORMAL_GUCU  # subtract: (a - b) / scale + offset
    r = ImageChops.subtract(sol, sag, scale=olcek, offset=128)  # sağa yükselen yüzey → normal sola
    g = ImageChops.subtract(alt, ust, scale=olcek, offset=128)  # aşağı (öne) yükselen yüzey → normal yukarı (resimde)
    b = Image.new("L", h.size, 235)
    t = io.BytesIO()
    Image.merge("RGB", (r, g, b)).save(t, "JPEG", quality=88)
    return t.getvalue()


def kenar_rengi(yuzey_jpeg):
    """Yan yüz rengi: yüzey resminin dış şeridinin ortalaması, biraz koyu (halının kesit kenarı)."""
    r = Image.open(io.BytesIO(yuzey_jpeg)).convert("RGB")
    k = r.resize((64, 64))
    piksel = [k.getpixel((x, y)) for x in range(64) for y in range(64) if min(x, y, 63 - x, 63 - y) < 3]
    ort = [sum(p[i] for p in piksel) / len(piksel) / 255 for i in range(3)]
    return [round((c * 0.72) ** 2.2, 4) for c in ort] + [1.0]  # sRGB → doğrusal (baseColorFactor doğrusaldır)


# --- GLB yazıcı ----------------------------------------------------------------------------------------------------
def glb(yuzey_jpeg, en, boy, sekil="dikdortgen", kalinlik=ucboyut.KALINLIK_CM, kabartma_png=None, ad="Halı"):
    """Halının GLB baytları."""
    ust, yan = orgu(en, boy, sekil, kalinlik)
    for p in (ust, yan):
        _yonu_duzelt(p)
    ikili = bytearray()
    gorunumler, erisimler = [], []

    def ekle(veri, hedef=None):
        while len(ikili) % 4:
            ikili.append(0)
        gorunum = {"buffer": 0, "byteOffset": len(ikili), "byteLength": len(veri)}
        if hedef:
            gorunum["target"] = hedef
        ikili.extend(veri)
        gorunumler.append(gorunum)
        return len(gorunumler) - 1

    def erisim(degerler, tur):
        if tur == "VEC4":
            duz = [c for d in degerler for c in d]
            e = {"bufferView": ekle(struct.pack(f"<{len(duz)}f", *duz), 34962), "componentType": 5126,
                 "count": len(degerler), "type": "VEC4"}
        elif tur == "SCALAR":
            veri = struct.pack(f"<{len(degerler)}I", *degerler)
            e = {"bufferView": ekle(veri, 34963), "componentType": 5125, "count": len(degerler), "type": "SCALAR"}
        else:
            boyut = len(degerler[0])
            duz = [c for d in degerler for c in d]
            veri = struct.pack(f"<{len(duz)}f", *duz)
            e = {"bufferView": ekle(veri, 34962), "componentType": 5126, "count": len(degerler), "type": tur}
            if tur == "VEC3" and boyut == 3:
                e["min"] = [min(d[i] for d in degerler) for i in range(3)]
                e["max"] = [max(d[i] for d in degerler) for i in range(3)]
        erisimler.append(e)
        return len(erisimler) - 1

    def ilkel(p, malzeme, teget=False):
        ozellik = {"POSITION": erisim(p["konum"], "VEC3"), "NORMAL": erisim(p["normal"], "VEC3"),
                   "TEXCOORD_0": erisim(p["uv"], "VEC2")}
        if teget:  # üst yüzde u sağa (+X); normal × teğet = −Z = resimde yukarı (normal haritasının yeşili)
            ozellik["TANGENT"] = erisim([(1.0, 0.0, 0.0, 1.0)] * len(p["konum"]), "VEC4")
        return {"attributes": ozellik, "indices": erisim(p["ucgen"], "SCALAR"), "material": malzeme, "mode": 4}

    ilkeller = [ilkel(ust, 0, teget=bool(kabartma_png)), ilkel(yan, 1)]
    resimler = [{"bufferView": ekle(yuzey_jpeg), "mimeType": "image/jpeg"}]
    yuz_malzeme = {"name": "yuzey", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
                                                              "metallicFactor": 0.0, "roughnessFactor": 0.82}}
    if kabartma_png:
        resimler.append({"bufferView": ekle(normal_haritasi(kabartma_png)), "mimeType": "image/jpeg"})
        yuz_malzeme["normalTexture"] = {"index": 1, "scale": 1.0}
    dokular = [{"source": i, "sampler": 0} for i in range(len(resimler))]
    belge = {
        "asset": {"version": "2.0", "generator": "Bienna Fur Üretim Takip"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": ad}],
        "meshes": [{"name": ad, "primitives": ilkeller}],
        "materials": [yuz_malzeme, {"name": "kenar", "pbrMetallicRoughness": {
            "baseColorFactor": kenar_rengi(yuzey_jpeg), "metallicFactor": 0.0, "roughnessFactor": 0.9}}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": resimler, "textures": dokular,
        "accessors": erisimler, "bufferViews": gorunumler, "buffers": [{"byteLength": 0}],
    }
    while len(ikili) % 4:
        ikili.append(0)
    belge["buffers"][0]["byteLength"] = len(ikili)
    js = json.dumps(belge, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    toplam = 12 + 8 + len(js) + 8 + len(ikili)
    return (struct.pack("<4sII", b"glTF", 2, toplam) + struct.pack("<I4s", len(js), b"JSON") + js
            + struct.pack("<I4s", len(ikili), b"BIN\x00") + bytes(ikili))


def glb_oku(veri):
    """(JSON, ikili) — testler için."""
    sihir, surum, toplam = struct.unpack_from("<4sII", veri, 0)
    assert sihir == b"glTF" and surum == 2 and toplam == len(veri)
    uz, tur = struct.unpack_from("<I4s", veri, 12)
    assert tur == b"JSON"
    js = json.loads(veri[20:20 + uz])
    uz2, tur2 = struct.unpack_from("<I4s", veri, 20 + uz)
    assert tur2 == b"BIN\x00"
    return js, veri[28 + uz:28 + uz + uz2]
