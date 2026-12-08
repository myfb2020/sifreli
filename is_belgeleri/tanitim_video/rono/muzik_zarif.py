"""Rono videosu müziği (kendi üretimimiz, telif yok): 120 BPM, Do majör, Cmaj7–Am7–Fmaj7–G6.
Elektrik piyano akorları + çan arpejleri + yumuşak davul + alt bas; başta 'whoosh' + vuruş (atölye sesinden geçiş).
Kullanım: python3 muzik_zarif.py cikti.wav SURE_SN"""
import sys, wave, numpy as np
CIKTI, SURE = sys.argv[1], float(sys.argv[2])
SR = 44100; VURUS = 0.5; BAR = 2.0; N = int(SURE * SR); rng = np.random.default_rng(11)
NOTA = lambda m: 440 * 2 ** ((m - 69) / 12)
AKOR = [[48, 55, 59, 64, 67], [45, 52, 55, 60, 64], [41, 48, 52, 57, 60], [43, 50, 55, 59, 64]]  # Cmaj7 Am7 Fmaj7 G6
KOK = [36, 33, 29, 31]
k = {a: np.zeros(N + SR * 2) for a in ('ep', 'can', 'bas', 'kick', 'snap', 'shk', 'fx')}
def ekle(a, t, x):
    i = int(t * SR); m = min(len(x), len(k[a]) - i)
    if m > 0 and i >= 0: k[a][i:i + m] += x[:m]
def ep(f, sure):  # FM elektrik piyano
    t = np.arange(int(sure * SR)) / SR; mod = np.sin(2 * np.pi * f * 2 * t) * 1.2 * np.exp(-t * 4)
    return np.sin(2 * np.pi * f * t + mod) * np.exp(-t * 1.6) * np.minimum(1, t / 0.005)
def can(f, sure=0.6):
    t = np.arange(int(sure * SR)) / SR
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 9)) * np.exp(-t * 5.5) * np.minimum(1, t / 0.002)
def kick():
    t = np.arange(int(0.4 * SR)) / SR; f = 45 + 90 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
def snap():
    n = int(0.12 * SR); t = np.arange(n) / SR; x = rng.standard_normal(n); x = x - np.convolve(x, np.ones(8) / 8, 'same')
    return x * np.exp(-t * 45) * 0.5
def shk():
    n = int(0.07 * SR); t = np.arange(n) / SR; x = rng.standard_normal(n); x = x - np.convolve(x, np.ones(4) / 4, 'same')
    return x * np.exp(-t * 60) * np.minimum(1, t / 0.01)
# giriş: yükselen whoosh (−1 → 0 sn) videoda atölyenin son saniyesine biner; 0'da vuruş
gir = int(1.0 * SR); t = np.arange(gir) / SR; w = rng.standard_normal(gir)
w = np.convolve(w, np.ones(20) / 20, 'same') * (t / 1.0) ** 2.5
k['fx'][:0] = 0
WHOOSH = w
bar_sayisi = int(SURE / BAR) + 1
for b in range(bar_sayisi):
    t0 = b * BAR; i = b % 4; son = t0 >= SURE - 4.0
    for n in AKOR[i][1:]:
        ekle('ep', t0, ep(NOTA(n), BAR * 1.2) * 0.5)
        ekle('ep', t0 + 1.5, ep(NOTA(n), 0.6) * 0.25)
    for s in range(8):  # çan arpeji (sekizlik)
        n = AKOR[i][1 + (s * 2) % 4] + 12
        ekle('can', t0 + s * 0.25, can(NOTA(n)) * (0.9 if s % 2 == 0 else 0.55))
    for s in range(4):
        ekle('bas', t0 + s * VURUS, np.sin(2 * np.pi * NOTA(KOK[i]) * np.arange(int(0.45 * SR)) / SR) * np.exp(-np.arange(int(0.45 * SR)) / SR * 3))
    if not son:
        for v in range(4): ekle('kick', t0 + v * VURUS, kick() * (1.0 if v % 2 == 0 else 0.55))
        for v in (1, 3): ekle('snap', t0 + v * VURUS, snap())
        for s in range(8): ekle('shk', t0 + s * 0.25, shk() * (0.6 if s % 2 else 0.3))
ekle('kick', 0, kick() * 1.4)  # giriş vuruşu
def yanki(x, gec=(0.25, 0.5, 0.75), g=(0.35, 0.2, 0.1)):
    y = x.copy()
    for d, gg in zip(gec, g): n = int(d * SR); y[n:] += gg * x[:-n]
    return y
mix = (0.32 * k['ep'] + 0.16 * yanki(k['can']) + 0.35 * k['bas'] + 0.9 * k['kick'] + 0.3 * k['snap'] + 0.12 * k['shk'])[:N]
mix[-int(3 * SR):] *= np.linspace(1, 0, int(3 * SR)) ** 1.5
mix = np.tanh(mix * 1.2) / np.tanh(1.2); mix /= np.max(np.abs(mix)) * 1.05
np.save(CIKTI.replace('.wav', '_whoosh.npy'), WHOOSH / np.max(np.abs(WHOOSH)))
st = np.stack([mix, np.roll(mix, int(0.0005 * SR))], 1)
o = wave.open(CIKTI, 'w'); o.setnchannels(2); o.setsampwidth(2); o.setframerate(SR); o.writeframes((st * 32767).astype(np.int16).tobytes()); o.close()
print('muzik', SURE)
