import json, sys, subprocess, pathlib
def al(u, yol):
    yol.parent.mkdir(parents=True, exist_ok=True)
    if not yol.exists(): subprocess.run(['curl', '-sSfL', u, '-o', str(yol)], check=True)
for kod in sys.argv[1].split(','):
    d = json.loads(subprocess.run(['curl', '-sSfL', f'https://api.polyhaven.com/files/{kod}'], check=True, capture_output=True).stdout)
    g = d['gltf']['1k']['gltf']; hedef = pathlib.Path('indir') / kod
    al(g['url'], hedef / g['url'].rsplit('/', 1)[1])
    for yol, v in g.get('include', {}).items(): al(v['url'], hedef / yol)
    top = sum(p.stat().st_size for p in hedef.rglob('*') if p.is_file())
    print(kod, round(top / 1e6, 2), 'MB', flush=True)
