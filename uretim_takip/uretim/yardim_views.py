"""❓ Yardım (2026-12-25, kullanıcı): basan kişi kendi kullanım videosunu görür — bayi, istasyon, ofis.
Videolar `static/uretim/yardim/<ad>.mp4` (+ .jpg kapak, .json bölümler); üretici `is_belgeleri/yardim_video/`."""

import json
from functools import lru_cache
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.templatetags.static import static

KLASOR = Path(__file__).resolve().parent / "static/uretim/yardim"
VIDEOLAR = {"istasyon": "İstasyon ekranı nasıl kullanılır?", "bayi": "Uygulama nasıl kullanılır?",
            "ofis": "Ofis ekranı nasıl kullanılır?"}
KISA = {"ofis": "Ofis", "istasyon": "İstasyon", "bayi": "Bayi"}


@lru_cache(maxsize=None)
def video(ad):
    """Video adresi, kapağı ve bölümleri. Adresteki ?v= dosya değişince değişir (tarayıcı eskisini oynatmasın)."""
    bilgi = json.loads((KLASOR / f"{ad}.json").read_text(encoding="utf-8"))
    surum = (KLASOR / f"{ad}.mp4").stat().st_size
    bolumler = [{**b, "saat": f"{int(b['sn']) // 60}:{int(b['sn']) % 60:02d}"} for b in bilgi["bolumler"]]
    return {"ad": ad, "baslik": VIDEOLAR[ad], "adres": f"{static(f'uretim/yardim/{ad}.mp4')}?v={surum}",
            "kapak": f"{static(f'uretim/yardim/{ad}.jpg')}?v={surum}", "bolumler": bolumler, "dik": ad == "bayi",
            "sure": f"{bilgi['sure'] // 60}:{bilgi['sure'] % 60:02d}"}


@login_required
def yardim(request):
    """Bayi bayi videosunu, istasyon hesabı istasyon videosunu görür; ofis ve yönetici ofis videosuyla açar, ötekileri de
    seçebilir (çalışana ya da bayiye göstermek için)."""
    secenekler = []
    if getattr(request, "bayi", None) is not None:
        ad = "bayi"
    elif not request.user.is_staff:
        ad = "istasyon"
    else:
        ad = request.GET.get("video") if request.GET.get("video") in VIDEOLAR else "ofis"
        secenekler = [{"ad": k, "etiket": e, "secili": k == ad} for k, e in KISA.items()]
    return render(request, "uretim/yardim.html", {"video": video(ad), "secenekler": secenekler})
