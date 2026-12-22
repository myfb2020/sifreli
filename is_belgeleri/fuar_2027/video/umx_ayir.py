import numpy as np, soundfile as sf, onnxruntime as ort, scipy.signal as ss, sys
x, sr = sf.read(sys.argv[1]); x = x.T  # (2, n)
N, H = 4096, 1024
win = ss.get_window("hann", N)
def stft(y): return ss.stft(y, sr, window=win, nperseg=N, noverlap=N-H, boundary="zeros", padded=True)[2]
X = np.stack([stft(c) for c in x])  # (2, 2049, T)
sess = ort.InferenceSession("/tmp/claude-0/s/390887117506/scratchpad/umx/umxl_vocals.onnx")
inp = sess.get_inputs()[0].name
OLCEK = win.sum()  # scipy stft 1/sum(win) ile ölçekler; model torch.stft ölçeği bekler
mag = (np.abs(X) * OLCEK).astype(np.float32)[None]
T = mag.shape[-1]; P = 100; parca = []
for b in range(0, T, P):
    m = mag[..., b:b+P]
    n = m.shape[-1]
    if n < P: m = np.concatenate([m, np.zeros(m.shape[:-1] + (P-n,), np.float32)], -1)
    parca.append(sess.run(None, {inp: m})[0][..., :n])
V = np.concatenate(parca, -1)[0]  # tahmini vokal genliği
# Wiener benzeri yumuşak maske
M = np.clip(mag[0] - V, 0, None)  # (ikisi de aynı ölçekte; maske ölçekten bağımsız)
eps = 1e-8
mask_v = V**2 / (V**2 + M**2 + eps)
def istft(S): return ss.istft(S, sr, window=win, nperseg=N, noverlap=N-H, boundary=True)[1]
vok = np.stack([istft(X[c]*mask_v[c]) for c in range(2)])[:, :x.shape[1]]
muz = np.stack([istft(X[c]*(1-mask_v[c])) for c in range(2)])[:, :x.shape[1]]
sf.write("vokal.wav", vok.T, sr); sf.write("muzik.wav", muz.T, sr)
print("tamam", X.shape)
