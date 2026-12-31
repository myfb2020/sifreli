"""film_<ad>.json + kareler → <ad>.mp4 (altyazı, bölüm kartları, dokunma işareti) + <ad>.jpg kapak + <ad>.json bölüm saniyeleri.
python3 birlestir.py istasyon|bayi|ofis CIKTI_KLASORU [--sure]     ($YARDIM_KLASORU/ses/<ad>_<no>.wav varsa anlatım eklenir)"""
import json, os, subprocess, sys, wave
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
AD, CIK = sys.argv[1], Path(sys.argv[2]); CIK.mkdir(parents=True, exist_ok=True)
S = Path(os.environ["YARDIM_KLASORU"]); YAZI = Path(__file__).resolve().parents[2] / "uretim_takip/uretim/tasarim_varlik/yazi"
film = json.load(open(S / f"film_{AD}.json", encoding="utf-8")); TEL = film["tur"] == "telefon"; FPS = 25
BASLIK = {"istasyon": ("İstasyon ekranı", "nasıl kullanılır?"), "bayi": ("Bienna Fur uygulaması", "nasıl kullanılır?"), "ofis": ("Ofis ekranı", "nasıl kullanılır?")}[AD]
ORAN = {"telefon": 2.5, "tablet": 5 / 3, "ofis": 1.5}[film["tur"]]
W, H = (1080, 1920) if TEL else (1920, 1080)
EKR = (52, 96, 975, 1560) if TEL else (0, 0, 1920, 930)  # x, y, en, boy
KOYU, ALTIN, ACIK = (24, 21, 18), (198, 164, 104), (247, 243, 236)
@lru_cache(None)
def yazi(ad, boy): return ImageFont.truetype(str(YAZI / f"{ad}.ttf"), boy)
def satirla(metin, f, en):
    """Satırlara böler; son satırda tek sözcük kalmasın diye satır sayısı değişmeden olabildiğince daraltır."""
    s = _bol(metin, f, en)
    while len(s) > 1 and len(_bol(metin, f, en - 20)) == len(s) and en > 300: en -= 20
    return _bol(metin, f, en)
def _bol(metin, f, en):
    s = [""]
    for k in metin.split():
        if f.getlength((s[-1] + " " + k).strip()) <= en: s[-1] = (s[-1] + " " + k).strip()
        else: s.append(k)
    return s
SESLI = lambda i: S / "ses" / f"{AD}_{i + 1:02d}.wav"
def ses_suresi(i):
    if not SESLI(i).exists(): return 0
    w = wave.open(str(SESLI(i))); return w.getnframes() / w.getframerate()
# --- zaman çizelgesi: [süre, çizici]
BOLUM_SN, ACILIS_SN, KAPANIS_SN = 1.5, 2.8, 3.5
plan, bolumler, ses_plani, t = [], [], [], ACILIS_SN
plan.append((ACILIS_SN, ("acilis",)))
bas = {b["adim"]: b["baslik"] for b in film["bolumler"]}; baslik = ""; onceki = None; say = 0
for i, a in enumerate(film["adimlar"]):
    if i in bas:
        baslik = bas[i]; say += 1; bolumler.append({"baslik": baslik, "sn": round(t, 1)}); plan.append((BOLUM_SN, ("bolum", say, baslik))); t += BOLUM_SN
    ks = a["kareler"]; gor = sum(k["sure"] for k in ks)
    hedef = max(gor, len(a["metin"]) / 14.5 + 1.3, ses_suresi(i) + 0.7)
    uz = [k for k in ks if k["sure"] >= 0.6] or ks[-1:]; ek = (hedef - gor) / sum(k["sure"] for k in uz)
    ses_plani.append((t + 0.15, i))
    for k in ks:
        sn = k["sure"] * (1 + ek) if any(k is u for u in uz) else k["sure"]
        plan.append((sn, ("kare", k, onceki if k.get("gecis") else None, baslik, a["metin"]))); onceki = k["ad"]; t += sn
plan.append((KAPANIS_SN, ("kapanis",))); t += KAPANIS_SN
print(AD, f"{t:.0f} sn, {len(film['adimlar'])} cümle, {sum(len(a['metin']) for a in film['adimlar'])} harf")
if "--sure" in sys.argv: sys.exit()
json.dump({"sure": round(t), "bolumler": bolumler}, open(CIK / f"{AD}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
logo = Image.open(YAZI.parents[1] / "static/uretim/marka/logo.png").convert("RGBA")
def kart(ust, alt, kucuk="", logolu=True):
    r = Image.new("RGB", (W, H), KOYU); d = ImageDraw.Draw(r); y = H // 2 - (190 if logolu else 90)
    if logolu: l = logo.resize((300, 300), Image.LANCZOS); r.paste(l, (W // 2 - 150, y - 160), l); y += 190
    f = yazi("cormorant-600", 92 if not TEL else 84)
    for s in satirla(ust, f, W - 120): d.text((W // 2, y), s, font=f, fill=ACIK, anchor="ma"); y += 100
    if alt: d.text((W // 2, y + 6), alt, font=yazi("cormorant-500i", 60), fill=ALTIN, anchor="ma"); y += 80
    if kucuk:
        for s in satirla(kucuk, yazi("jakarta-400", 36), W - 140): d.text((W // 2, y + 20), s, font=yazi("jakarta-400", 36), fill=(207, 197, 180), anchor="ma"); y += 50
    return r
def bolum_karti(no, ad):
    r = Image.new("RGB", (W, H), KOYU); d = ImageDraw.Draw(r); f = yazi("cormorant-600", 100 if not TEL else 88); s = satirla(ad, f, W - 140)
    y = H // 2 - 60 - 55 * (len(s) - 1); d.text((W // 2, y - 90), f"{no} / {len(film['bolumler'])}", font=yazi("jakarta-600", 36), fill=ALTIN, anchor="ma")
    for x in s: d.text((W // 2, y), x, font=f, fill=ACIK, anchor="ma"); y += 108
    d.line((W // 2 - 60, y + 34, W // 2 + 60, y + 34), fill=ALTIN, width=4); return r
@lru_cache(4)
def ekran(yol):
    i = Image.open(yol).convert("RGB"); return i if i.size == EKR[2:] else i.resize(EKR[2:], Image.LANCZOS)
@lru_cache(2)
def zemin(baslik, metin):
    r = Image.new("RGB", (W, H), KOYU); d = ImageDraw.Draw(r)
    if TEL:
        d.text((W // 2, 30), baslik, font=yazi("jakarta-600", 34), fill=ALTIN, anchor="ma"); f = yazi("jakarta-600", 46); s = satirla(metin, f, W - 90)
        y = 1656 + (258 - 60 * len(s)) // 2
        for x in s: d.text((W // 2, y), x, font=f, fill=ACIK, anchor="ma"); y += 60
    else:
        f = yazi("jakarta-600", 44); s = satirla(metin, f, W - 480); d.text((44, 1005), baslik, font=yazi("jakarta-600", 26), fill=ALTIN, anchor="lm")
        y = 1005 - 28 * (len(s) - 1)
        for x in s: d.text((W // 2 + 150, y), x, font=f, fill=ACIK, anchor="mm"); y += 56
    return r
maske = Image.new("L", EKR[2:], 255)
if TEL: maske = Image.new("L", EKR[2:], 0); ImageDraw.Draw(maske).rounded_rectangle((0, 0, EKR[2] - 1, EKR[3] - 1), 36, fill=255)
def isaretli(e, k, g):  # g: karenin 0-1 ilerleyişi, sn ile
    if "dokun" not in k and "kutu" not in k: return e
    e = e.copy(); kat = Image.new("RGBA", e.size, (0, 0, 0, 0)); d = ImageDraw.Draw(kat)
    if "kutu" in k:
        x, y, w, h = [v * ORAN for v in k["kutu"]]; u = min(1, g / 0.25); p = 9; b = [max(4, x - p), max(4, y - p), min(e.width - 4, x + w + p), min(e.height - 4, y + h + p)]
        d.rectangle((0, 0, *e.size), fill=(0, 0, 0, int(95 * u))); d.rounded_rectangle(b, 20, fill=(0, 0, 0, 0), outline=(214, 170, 90, int(255 * u)), width=7)
    else:
        x, y = [v * ORAN for v in k["dokun"]]; u = min(1, g / 0.35); r = 78 - 34 * u; a = int(255 * u)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(214, 170, 90, int(95 * u)), outline=(255, 255, 255, a), width=9); r -= 7; d.ellipse((x - r, y - r, x + r, y + r), outline=(184, 134, 52, a), width=6)
    e.paste(kat, (0, 0), kat); return e
def cerceve(e, baslik, metin):
    r = zemin(baslik, metin).copy(); r.paste(e, EKR[:2], maske); return r
sesli = any(SESLI(i).exists() for i in range(len(film["adimlar"]))); cikti = CIK / f"{AD}.mp4"; gecici = S / f"{AD}_sessiz.mp4"
ff = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-tune", "stillimage", "-crf", "26",
                       "-pix_fmt", "yuv420p", "-g", "250", "-movflags", "+faststart", str(gecici if sesli else cikti)], stdin=subprocess.PIPE)
toplam = 0; yazilan = 0; son = None
CUBUK = lambda r, o: ImageDraw.Draw(r).rectangle((0, H - 6, int(W * o), H), fill=ALTIN)
for sn, p in plan:
    b = toplam; toplam += sn; n = round(toplam * FPS) - yazilan; onbellek = None; giris = son
    for j in range(n):
        g = j / FPS
        if p[0] == "kare":
            _, k, once, bsl, met = p; canli = (("dokun" in k or "kutu" in k) and g < 0.4) or (once and g < 0.24)
            if canli or onbellek is None:
                e = isaretli(ekran(k["ad"]), k, g)
                if once and g < 0.24: e = Image.blend(ekran(once), e, min(1, (g + 1 / FPS) / 0.24))
                r = cerceve(e, bsl, met)
                if not canli: onbellek = r
            else: r = onbellek
        else:
            if onbellek is None:
                onbellek = {"acilis": lambda: kart(*BASLIK), "bolum": lambda: bolum_karti(*p[1:]), "kapanis": lambda: kart("Yine takılırsanız", "Yardım düğmesine basın", "Bu videoyu istediğiniz zaman yeniden izleyebilirsiniz.")}[p[0]]()
                if p[0] == "acilis": onbellek.save(CIK / f"{AD}.jpg", quality=86)
            r = Image.blend(giris, onbellek, (g + 1 / FPS) / 0.24) if giris is not None and g < 0.2 else onbellek
        r = r.copy(); CUBUK(r, (yazilan + j) / FPS / t); ff.stdin.write(r.tobytes())
    if n: son = r
    yazilan += n
ff.stdin.close(); assert ff.wait() == 0
if sesli:
    gir = [x for _, i in ses_plani if SESLI(i).exists() for x in ("-i", str(SESLI(i)))]; ms = [int(s * 1000) for s, i in ses_plani if SESLI(i).exists()]
    f = ";".join(f"[{q + 1}:a]adelay={m}:all=1[a{q}]" for q, m in enumerate(ms)) + ";" + "".join(f"[a{q}]" for q in range(len(ms))) + f"amix=inputs={len(ms)}:normalize=0,loudnorm=I=-16:TP=-1.5[o]"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(gecici), *gir, "-filter_complex", f, "-map", "0:v", "-map", "[o]", "-c:v", "copy", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(cikti)], check=True)
print(cikti, cikti.stat().st_size // 1024, "KB")
