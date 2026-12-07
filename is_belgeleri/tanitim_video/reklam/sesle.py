"""Reklam videosuna müzik (+ isteğe bağlı Piper anlatımı, müzik konuşurken kısılır).
Kullanım (ses klasöründe: pv/ venv + sesler/): python3 sesle.py video.mp4 muzik.wav cikti.mp4 [satirlar.json]
satirlar.json: [[saniye, cümle], ...]"""
import json, wave, subprocess, sys, numpy as np
VIDEO, MUZIK, CIKTI = sys.argv[1:4]; SATIR = sys.argv[4] if len(sys.argv) > 4 else None
SR = 44100
T = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', VIDEO], capture_output=True, text=True).stdout)
N = int(T * SR)
def oku(f):
    w = wave.open(f); sr = w.getframerate(); k = w.getnchannels()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64).reshape(-1, k) / 32768
    if sr != SR: x = np.stack([np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x[:, i]) for i in range(k)], 1)
    return x if k == 2 else np.repeat(x, 2, 1)
m = oku(MUZIK)[:N]; m = np.pad(m, ((0, N - len(m)), (0, 0)))
ses = np.zeros(N)
if SATIR:
    son = 0.0
    for i, (t, metin) in enumerate(json.load(open(SATIR))):
        if metin.endswith('.wav'):  # hazır ses dosyası (ör. kadın yapay zekâ sesi)
            f = metin
        else:
            f = f'r_{i:02d}.wav'
            subprocess.run(['pv/bin/piper', '-m', 'sesler/tr_TR-dfki-medium.onnx', '--length-scale', '0.86', '--noise-scale', '0.75', '--noise-w', '0.9',
                            '--sentence-silence', '0.05', '-f', f], input=metin.encode(), capture_output=True, check=True)
        x = oku(f)[:, 0]
        e = np.nonzero(np.abs(x) > 0.01)[0]  # baştaki / sondaki sessizliği kırp
        if len(e): x = x[max(0, e[0] - int(0.03 * SR)):e[-1] + int(0.08 * SR)]
        t = max(t, son + 0.15); son = t + len(x) / SR  # üst üste binmesin
        a = int(t * SR)
        print(f'{t:5.1f}–{son:5.1f}  {metin}')
        ses[a:a + len(x)] += x[:N - a]
    ses *= 0.9 / np.max(np.abs(ses))
    # sese parlaklık: hafif yüksek geçiren + sıkıştırma
    if not all(m.endswith('.wav') for _, m in json.load(open(SATIR))):  # yalnız robot sesi doyurulur; gerçek ses zaten işlendi
        ses = np.tanh(ses * 1.6) / np.tanh(1.6)
    env = np.convolve(np.abs(ses), np.ones(int(SR * 0.15)) / (SR * 0.15), 'same')
    kis = np.convolve(np.where(env > 0.01, 0.42, 1.0), np.ones(int(SR * 0.25)) / (SR * 0.25), 'same')
    m *= kis[:, None]
k = np.clip(m + 0.95 * ses[:, None], -1, 1)
k[-int(SR * 0.6):] *= np.linspace(1, 0, int(SR * 0.6))[:, None]
w = wave.open('karisim.wav', 'w'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((k * 32767).astype(np.int16).tobytes()); w.close()
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', VIDEO, '-i', 'karisim.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                '-af', 'loudnorm=I=-14:TP=-1:LRA=9', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-shortest', CIKTI], check=True)
print('tamam', round(T, 1))
