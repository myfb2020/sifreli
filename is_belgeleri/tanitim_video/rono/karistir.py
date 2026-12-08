"""Rono videosu sesi (2026-12-08): girişte MÜZİK YOK, yalnız ağır çekim makine iğnesi + zımba sesi;
halılar başlayınca (GIRIS sn) müzik, son saniyede whoosh ile geçiş.
Kullanım: python3 karistir.py SESSIZ.mp4 MUZIK.wav CIKTI.mp4 [GIRIS_SN]"""
import subprocess, sys, wave, numpy as np
V, M, O = sys.argv[1:4]; GIR = float(sys.argv[4]) if len(sys.argv) > 4 else 8.0
SR = 48000
T = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', V], capture_output=True, text=True).stdout)
N = int(T * SR)
at = np.load(V.replace('.mp4', '_atolye.npy'))
ham = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', M, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True, check=True).stdout
mz = np.frombuffer(ham, np.int16).astype(np.float32) / 32768
k = np.zeros(N)
n = min(len(at), N); k[:n] += np.tanh(at[:n] * 2.6) / np.tanh(2.6) * 0.95  # makine/zımba sesi öne: yumuşak sıkıştırma
k[max(0, n - int(0.4 * SR)):n] *= np.linspace(1, 0.2, n - max(0, n - int(0.4 * SR)))  # makine sesi müziğe yer açar
a = int(GIR * SR); m = min(len(mz), N - a); k[a:a + m] += mz[:m] * 0.75
try:
    wh = np.load(M.replace('.wav', '_whoosh.npy')); wh = np.interp(np.arange(int(len(wh) * SR / 44100)) * 44100 / SR, np.arange(len(wh)), wh)
    b = a - len(wh); k[max(0, b):a] += wh[max(0, -b):] * 0.25
except FileNotFoundError:
    pass
k = np.tanh(k * 1.05) / np.tanh(1.05)
w = wave.open(O + '.wav', 'w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(k, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', V, '-i', O + '.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1',
                '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-shortest', O], check=True)
print('tamam', round(T, 1))
