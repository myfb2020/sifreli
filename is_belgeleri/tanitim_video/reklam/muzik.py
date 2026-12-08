"""Reklam müziği: 120 BPM, La minör, Am-F-C-G; davul + bas + akor vuruşu + arp. Kendi üretimimiz (telif yok).
Kullanım: python3 muzik.py cikti.wav SURE_SN [bolum_json]   bolum_json: [[bar, 'intro'|'tam'|'hafif'|'son'], ...]"""
import sys, json, wave, numpy as np
CIKTI = sys.argv[1]; SURE = float(sys.argv[2])
BOLUM = json.loads(sys.argv[3]) if len(sys.argv) > 3 else [[0, 'intro'], [2, 'tam']]
SR = 44100; BPM = 120; VURUS = 60 / BPM; BAR = 4 * VURUS
N = int(SURE * SR); rng = np.random.default_rng(3)
kanal = {k: np.zeros(N + SR) for k in ('kick', 'clap', 'hat', 'bas', 'stab', 'pad', 'arp', 'riser')}
def ekle(ad, t, x):
    a = int(t * SR); m = min(len(x), len(kanal[ad]) - a)
    if m > 0: kanal[ad][a:a + m] += x[:m]
def tur(bar):
    t = 'intro'
    for b, k in BOLUM:
        if bar >= b: t = k
    return t
NOTA = lambda m: 440 * 2 ** ((m - 69) / 12)
AKOR = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]  # Am F C G
KOK = [33, 29, 36, 31]
import os
if os.environ.get('MUZIK_AKOR'):  # başka akor dizisi: [[notalar], ...] ve kök notalar (ör. Do majör C-G-Am-F)
    AKOR = json.loads(os.environ['MUZIK_AKOR']); KOK = json.loads(os.environ['MUZIK_KOK'])
def kick():
    t = np.arange(int(0.35 * SR)) / SR; f = 48 + 110 * np.exp(-t * 32)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8) + 0.3 * np.exp(-t * 300) * rng.standard_normal(len(t)) * 0.2
def gurultu(n, yuksek=False):
    x = rng.standard_normal(n)
    if yuksek: x = x - np.convolve(x, np.ones(6) / 6, 'same')
    else: x = np.convolve(x, np.ones(3) / 3, 'same') - np.convolve(x, np.ones(40) / 40, 'same')
    return x
def clap():
    n = int(0.25 * SR); t = np.arange(n) / SR; x = gurultu(n); e = np.exp(-t * 18)
    for d in (0.0, 0.011, 0.022): e = e + (t >= d) * np.exp(-(t - d) * 120) * 0.6
    return x * e * 0.6
def hat(acik=False):
    n = int((0.18 if acik else 0.05) * SR); t = np.arange(n) / SR
    return gurultu(n, True) * np.exp(-t * (14 if acik else 70))
def pluck(f, sure, parlak=8):
    t = np.arange(int(sure * SR)) / SR; x = sum(np.sin(2 * np.pi * f * k * t) / k * np.exp(-t * (6 + k * parlak / 2)) for k in range(1, 9))
    return x * np.minimum(1, t / 0.003)
def bas(f, sure):
    t = np.arange(int(sure * SR)) / SR
    x = sum(np.sin(2 * np.pi * f * k * t) / k ** 1.3 for k in range(1, 6))
    return x * np.minimum(1, t / 0.004) * np.exp(-t * 3)
toplam_bar = int(SURE / BAR) + 1
for b in range(toplam_bar):
    k = tur(b); t0 = b * BAR; i = b % 4
    if k == 'yok': continue
    for n in AKOR[i]:  # pad
        t = np.arange(int(BAR * SR)) / SR
        ekle('pad', t0, np.sin(2 * np.pi * NOTA(n) * t) * np.minimum(1, t / 0.3) * np.minimum(1, (BAR - t) / 0.3))
    if k in ('tam', 'hafif', 'son'):
        for v in range(4):
            ekle('kick', t0 + v * VURUS, kick())
    if k == 'tam':
        for v in (1, 3): ekle('clap', t0 + v * VURUS, clap())
        for s in range(8): ekle('hat', t0 + s * VURUS / 2, hat(acik=(s % 2 == 1)) * (1.0 if s % 2 else 0.5))
        for s in range(16):  # arp
            nota = AKOR[i][s % 3] + 12 * (1 + (s // 3) % 2)
            ekle('arp', t0 + s * VURUS / 4, pluck(NOTA(nota), 0.2, 10) * (0.9 if s % 4 == 0 else 0.6))
    if k in ('tam', 'hafif'):
        for s in range(8):  # bas sekizlik
            ekle('bas', t0 + s * VURUS / 2, bas(NOTA(KOK[i] + (12 if s % 2 else 0)), VURUS / 2 * 0.9))
        for s in (1, 3, 5, 7):  # ara vuruş akor
            for n in AKOR[i]: ekle('stab', t0 + s * VURUS / 2, pluck(NOTA(n + 12), 0.28, 6))
    if k == 'intro':
        for s in (0, 3, 6):
            for n in AKOR[i]: ekle('stab', t0 + s * VURUS / 2, pluck(NOTA(n + 12), 0.35, 14) * 0.7)
    # bölüm değişmeden önceki barda yükselen geçiş
    if tur(b + 1) != k and tur(b + 1) in ('tam', 'son'):
        t = np.arange(int(BAR * SR)) / SR
        ekle('riser', t0, gurultu(len(t), True) * (t / BAR) ** 2)
        for s in range(8): ekle('clap', t0 + BAR / 2 + s * VURUS / 4, clap() * (0.3 + 0.08 * s))
# sidechain (kick sonrası diğerleri kısılır)
pump = np.ones(N + SR)
for b in range(toplam_bar):
    if tur(b) in ('tam', 'hafif', 'son'):
        for v in range(4):
            a = int((b * BAR + v * VURUS) * SR); n = int(VURUS * SR)
            m = max(0, min(n, len(pump) - a)); t = np.arange(m) / n
            pump[a:a + m] = np.minimum(pump[a:a + m], 0.35 + 0.65 * np.clip(t / 0.45, 0, 1))
def yanki(x, gec=(0.375, 0.75), g=(0.3, 0.15)):
    y = x.copy()
    for d, k in zip(gec, g): n = int(d * SR); y[n:] += k * x[:-n]
    return y
mix = (0.95 * kanal['kick'] + 0.32 * kanal['clap'] + 0.10 * kanal['hat'] +
       pump * (0.30 * kanal['bas'] + 0.18 * yanki(kanal['stab']) + 0.05 * kanal['pad'] + 0.08 * yanki(kanal['arp'])) + 0.06 * kanal['riser'])
mix = mix[:N]
son = np.clip((N - np.arange(N)) / (2.5 * SR), 0, 1); mix *= son
mix = np.tanh(mix * 1.3) / np.tanh(1.3)
mix /= np.max(np.abs(mix)) * 1.05
st = np.stack([mix, np.roll(mix, int(0.0004 * SR))], 1)
w = wave.open(CIKTI, 'w'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((st * 32767).astype(np.int16).tobytes()); w.close(); print('muzik', SURE)
