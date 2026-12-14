"""Poly Haven .gltf + .bin → tek .json (bin base64 gömülü; artifact .bin dosyası yayınlamıyor). Sayfa bunu tarayıcıda GLB'ye çevirip yükler.
Kullanım: model_json.py MODEL_KLASORU (içinde KOD/KOD_1k.gltf)"""
import json, base64, pathlib, sys
for d in pathlib.Path(sys.argv[1]).iterdir():
    g = json.load(open(d / f'{d.name}_1k.gltf'))
    for b in g['buffers']:
        b['uri'] = 'data:application/octet-stream;base64,' + base64.b64encode((d / b['uri']).read_bytes()).decode()
    (d / f'{d.name}_1k.json').write_text(json.dumps(g, separators=(',', ':')))
    for f in list(d.glob('*.gltf')) + list(d.glob('*.bin')): f.unlink()
