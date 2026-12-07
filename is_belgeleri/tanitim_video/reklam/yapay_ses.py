"""Kadın yapay zekâ sesi: Chatterbox Multilingual (Resemble AI, MIT lisans, varsayılan sentetik ses; gerçek kişi taklidi yok).
Her satır ADAY kez üretilir, faster-whisper ile yazıya dökülür, metne en yakın olan seçilir.
Kullanım (cb venv; HF_HUB_DISABLE_XET=1): python yapay_ses.py kadin_satirlar.json CIKTI_KLASORU [ADAY]"""
import json, sys, os, re, difflib, time, numpy as np, torch, torchaudio as ta
from chatterbox.mtl_tts import ChatterboxMultilingualTTS
from faster_whisper import WhisperModel
SATIR, OUT = sys.argv[1], sys.argv[2]; ADAY = int(sys.argv[3]) if len(sys.argv) > 3 else 3
os.makedirs(OUT, exist_ok=True)
tts = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
asr = WhisperModel("small", device="cpu", compute_type="int8")
def sade(s):
    s = s.replace('I', 'ı').replace('İ', 'i').lower()
    return re.sub(r'[^a-zçğıöşü ]', '', s).split()
def dinle(w):
    x = w.squeeze().numpy().astype(np.float64); sr = tts.sr
    x = np.interp(np.arange(int(len(x) * 16000 / sr)) * sr / 16000, np.arange(len(x)), x).astype(np.float32)
    seg, _ = asr.transcribe(x, language="tr", beam_size=5)
    return ' '.join(s.text.strip() for s in seg)
rapor = []
for i, metin in enumerate(json.load(open(SATIR)), 1):
    hedef = f'{OUT}/k{i:02d}.wav'
    if os.path.exists(hedef): continue
    en = None
    for a in range(ADAY):
        torch.manual_seed(1000 * i + a)
        w = tts.generate(metin, language_id="tr", exaggeration=0.6, cfg_weight=0.45, temperature=0.75)
        duy = dinle(w); puan = difflib.SequenceMatcher(None, sade(metin), sade(duy)).ratio()
        sure = w.shape[-1] / tts.sr
        if sure > 1.2 + 0.11 * len(metin): puan -= 0.3  # uzayıp giden / sonda saçmalayan
        print(f'{i:02d}.{a} {puan:.2f} {sure:.1f}s | {duy}', flush=True)
        if en is None or puan > en[0]: en = (puan, w, duy)
        if puan >= 0.99: break
    ta.save(hedef, en[1], tts.sr); rapor.append({'no': i, 'metin': metin, 'duyulan': en[2], 'puan': round(en[0], 2)})
    json.dump(rapor, open(f'{OUT}/rapor.json', 'a' if False else 'w'), ensure_ascii=False, indent=1)
print('bitti')
