"""Rono videosu sesi: 0–6 sn atölyenin kendi makine sesi önde, müzik altta; 6. sn'de müzik tam güce çıkar.
Kullanım: python3 karistir.py SESSIZ.mp4 MUZIK.wav CIKTI.mp4"""
import subprocess, sys, wave, numpy as np
V, M, O = sys.argv[1:4]; SR = 48000
at = np.load(V.replace('.mp4', '_atolye.npy'))
ham = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', M, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True, check=True).stdout
mz = np.frombuffer(ham, np.int16).astype(np.float32) / 32768
N = 20 * SR; mz = np.pad(mz, (0, max(0, N - len(mz))))[:N]
t = np.arange(N) / SR
GIR = 6.0
kazanc = np.where(t < GIR - 0.1, 0.2, np.minimum(1, 0.2 + (t - GIR + 0.1) / 0.15 * 0.8))  # atölye bölümünde müzik kısık
k = mz * kazanc; n = min(len(at), N); k[:n] += at[:n] * 0.9
k[-int(1.5 * SR):] *= np.linspace(1, 0, int(1.5 * SR))
k = np.tanh(k * 1.1) / np.tanh(1.1)
w = wave.open(O + '.wav', 'w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(k, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', V, '-i', O + '.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1',
                '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-shortest', O], check=True)
print('tamam')
