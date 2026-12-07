"""Tanıtım videosuna Türkçe anlatım + hafif fon müziği.
Ses: Piper (açık kaynak) tr_TR-dfki-medium, huggingface.co/rhasspy/piper-voices. satirlar.json: [[saniye, cümle], ...]
Kullanım (ses klasöründe: pv/ venv + sesler/ model): python3 seslendir.py satirlar.json video.mp4 cikti.mp4"""
import json, wave, subprocess, sys, numpy as np
SATIR, VIDEO, CIKTI = sys.argv[1:4]
S = json.load(open(SATIR)); SR = 44100
T = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', VIDEO], capture_output=True, text=True).stdout)
N = int(T * SR); ses = np.zeros(N)
for i, (t, m) in enumerate(S):
    f = f'parca_{i:02d}.wav'
    subprocess.run(['pv/bin/piper', '-m', 'sesler/tr_TR-dfki-medium.onnx', '--length-scale', '1.08', '-f', f], input=m.encode(), capture_output=True, check=True)
    w = wave.open(f); sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64) / 32768
    x = np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x)
    a = int(t * SR); ses[a:a + len(x)] += x[:N - a]
ses *= 0.72 / np.max(np.abs(ses))
def nota(f, n):
    t = np.arange(n) / SR; return np.sin(2 * np.pi * f * t) + 0.18 * np.sin(4 * np.pi * f * t) + 0.05 * np.sin(6 * np.pi * f * t)
akorlar = [[130.81, 196.0, 246.94, 293.66, 329.63], [110.0, 164.81, 196.0, 246.94, 261.63],
           [87.31, 130.81, 174.61, 220.0, 261.63], [98.0, 146.83, 196.0, 246.94, 329.63]]
D = 6.0; n = int(D * SR); fon = np.zeros(N + n)
for k in range(int(T / D) + 1):
    s = np.zeros(int(n * 1.5))
    for f in akorlar[k % 4]: s += nota(f, len(s)) * (0.9 if f < 120 else 0.5)
    zarf = np.minimum(1, np.arange(len(s)) / (1.5 * SR)) * np.clip((len(s) - np.arange(len(s))) / (2.5 * SR), 0, 1)
    a = int(k * D * SR); m = min(len(s), len(fon) - a); fon[a:a + m] += (s * zarf)[:m]
fon = fon[:N]
for gec, g in ((0.23, 0.35), (0.41, 0.22), (0.67, 0.12)):
    d = int(gec * SR); fon[d:] += g * fon[:-d]
k = int(SR * 0.004); fon = np.convolve(fon, np.ones(k) / k, 'same'); fon /= np.max(np.abs(fon))
env = np.convolve(np.abs(ses), np.ones(int(SR * 0.3)) / (SR * 0.3), 'same')
kis = np.convolve(np.where(env > 0.01, 0.45, 1.0), np.ones(int(SR * 0.4)) / (SR * 0.4), 'same')
fon *= 0.11 * kis * np.minimum(1, np.arange(N) / (2 * SR)) * np.clip((N - np.arange(N)) / (3 * SR), 0, 1)
k = np.clip(ses + fon, -1, 1)
w = wave.open('anlatim.wav', 'w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((k * 32767).astype(np.int16).tobytes()); w.close()
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', VIDEO, '-i', 'anlatim.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', CIKTI], check=True)
print('tamam', round(T, 1))
