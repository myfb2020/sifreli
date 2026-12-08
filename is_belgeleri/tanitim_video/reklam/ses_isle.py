"""Gerçek kadın sesi kaydını temizler, doyurur ve cümle cümle keser.
Kullanım: python3 ses_isle.py KAYIT_KLASORU CIKTI_KLASORU   (KAYIT_KLASORU'nda k3.wav, k6.wav, k2.wav: mono 48 kHz; k2 = 2026-12-08 eksik satırlar)
Zincir: 75 Hz altı kesme → gürültü azaltma → dolgunluk (+bas) → çamur kesme → parlaklık/varlık → ıslık yumuşatma
→ sıkıştırma → sınırlayıcı; her cümle sessizlikten kırpılır, hafif hızlandırılır (heyecan, ses tonu değişmez)."""
import json, subprocess, sys, os, numpy as np, soundfile as sf
K, O = sys.argv[1], sys.argv[2]; os.makedirs(O, exist_ok=True)
ZINCIR = ('highpass=f=75,afftdn=nr=12:nf=-46,'
          'equalizer=f=170:t=q:w=0.9:g=3.5,equalizer=f=380:t=q:w=1.2:g=-2.5,'
          'equalizer=f=3300:t=q:w=1.3:g=4,treble=g=3:f=9000,deesser=i=0.35,'
          'acompressor=threshold=-24dB:ratio=3.5:attack=4:release=90:makeup=7,alimiter=limit=0.9')
for f in ('k3', 'k6', 'k2'):
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', f'{K}/{f}.wav', '-af', ZINCIR, '-ar', '48000', f'{O}/{f}_isle.wav'], check=True)
# (no, kaynak, baş, son, metin) — baş/son: yazıya dökümdeki sözcük zamanları (sn)
CUMLE = [
    (1, 'k3', 0.00, 2.22, 'Bienna Fur.'),
    (2, 'k3', 2.22, 4.24, 'Her halı bir zanaat.'),
    (3, 'k3', 4.24, 9.90, 'Deri ve kürk halılarımız atölyemizde tek tek el emeğiyle hazırlanır.'),
    (4, 'k3', 9.90, 12.78, 'Her biri kendine özgü bir tasarım.'),
    (5, 'k3', 12.78, 15.54, 'Bütün koleksiyon artık cebinizde.'),
    (6, 'k3', 15.54, 20.40, 'Bir modeli açın, ölçünüzü yazın, halı o ölçüde hazırlanır.'),
    (7, 'k3', 20.40, 25.10, 'Üç boyutlu görünümde halıyı parmağınızla çevirin, yaklaştırın.'),
    (8, 'k3', 25.10, 31.22, 'Üstten bakın, yandan kalınlığını görün, müşterinize her yönden gösterin.'),
    (9, 'k3', 31.22, 38.80, 'Odamda Gör’e dokunun, telefonun kamerası açılır, halı odanızda gerçek ölçüsünde yerine oturur.'),
    (10, 'k3', 38.80, 41.34, 'Almadan önce nasıl duracağını görün,'),
    (11, 'k3', 41.34, 44.62, 'bağlantıyı WhatsApp’tan müşterinize gönderin.'),
    (12, 'k3', 44.62, 47.78, 'Dilerseniz halınızı kendiniz tasarlayın.'),
    (13, 'k3', 47.78, 51.02, 'Zemin rengini, bordürü ve ölçüyü seçin.'),
    (14, 'k6', 0.00, 3.46, 'Tasarımınızı hemen üç boyutlu inceleyin'),
    (15, 'k6', 3.46, 6.46, 've sipariş vermeden önce odanızda görün.'),
    (16, 'k6', 6.46, 10.14, 'Seçiminize ekleyin, tek dokunuşla sipariş verin.'),
    (17, 'k6', 10.14, 99.0, 'Bienna Fur. Halını tasarla, odanda gör.'),
    (18, 'k2', 0.00, 3.92, 'Müşteriniz soruyor: Evimde nasıl durur?'),
    (19, 'k2', 3.92, 6.10, 'Artık cevabı cebinizde.'),
    (20, 'k2', 6.10, 9.80, 'Siparişiniz nerede? Her an bilirsiniz.'),
    (21, 'k2', 9.80, 13.68, 'Onaydan sevkiyata, her adım telefonunuzda.'),
    (22, 'k2', 13.68, 17.54, 'Atölyeye mesaj yazın, fotoğraf gönderin.'),
    (23, 'k2', 17.54, 21.08, 'Daha az anlatın, daha çok satın.'),
    (24, 'k2', 21.08, 99.0, 'Bienna Fur bayisi olun.'),
]
HIZ = float(os.environ.get('HIZ', 1.05))
ses = {f: sf.read(f'{O}/{f}_isle.wav') for f in ('k3', 'k6', 'k2')}
def enerji(x, sr):
    n = int(0.02 * sr); return np.array([np.sqrt(np.mean(x[i:i + n] ** 2)) for i in range(0, len(x) - n, n)]), n
def kes_noktasi(x, sr, t, once=0.35, sonra=0.08):
    """t civarında (önce .. sonra) en sessiz an"""
    a = max(0, int((t - once) * sr)); b = min(len(x), int((t + sonra) * sr))
    if b - a < 100: return int(t * sr)
    e, n = enerji(x[a:b], sr); return a + int(np.argmin(e)) * n + n // 2
rapor = []
for no, kaynak, bas, son, metin in CUMLE:
    x, sr = ses[kaynak]
    a = kes_noktasi(x, sr, bas, once=0.15, sonra=0.25) if bas > 0 else 0
    b = kes_noktasi(x, sr, son, once=0.05, sonra=0.3) if son < len(x) / sr else len(x)
    p = x[a:b]
    e, n = enerji(p, sr); esik = max(e.max() * 0.06, 10 ** (-40 / 20))
    ic = np.nonzero(e > esik)[0]
    p = p[max(0, ic[0] * n - int(0.04 * sr)): min(len(p), (ic[-1] + 1) * n + int(0.12 * sr))]
    p = p * np.minimum(1, np.arange(len(p)) / (0.01 * sr)) * np.minimum(1, (len(p) - np.arange(len(p))) / (0.03 * sr))
    yol = f'{O}/c{no:02d}.wav'; sf.write(yol + '.tmp.wav', p, sr)
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', yol + '.tmp.wav', '-af', f'atempo={HIZ}', yol], check=True); os.remove(yol + '.tmp.wav')
    sure = len(sf.read(yol)[0]) / sr; rapor.append({'no': no, 'sure': round(sure, 2), 'metin': metin, 'dosya': yol})
    print(f'{no:2d} {sure:4.1f} sn  {metin}')
json.dump(rapor, open(f'{O}/cumleler.json', 'w'), ensure_ascii=False, indent=1)
