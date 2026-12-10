import base64, json, sys, time, urllib.request, pathlib
D=pathlib.Path('/tmp/claude-0/s/390887117506/scratchpad/nb9')
MODEL=sys.argv[1]; kod=sys.argv[2]; boyut=sys.argv[3]; ek=sys.argv[4] if len(sys.argv)>4 else ''; ad=sys.argv[5] if len(sys.argv)>5 else MODEL
P=("This is a catalog photo of a handmade faux-leather rug. Create a high-resolution professional product photo of this EXACT rug lying perfectly flat on a light natural oak wood plank floor, "
 "shot straight from above (top-down), rug centered and fully visible with even margins of floor around it, soft natural daylight, gentle realistic contact shadow. "
 "Keep every border, laser-cut pattern, medallion, color, material texture, stitching, edge binding and the rug's proportions IDENTICAL to the input - do not redesign, add, remove, recolor or simplify anything, no fringe, no extra frames. "
 "Crisp sharp detail, true natural colors. "+ek)
img=base64.b64encode((D/'giris'/f'{kod}.jpg').read_bytes()).decode()
gc={"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"3:4"}}
if boyut: gc["imageConfig"]["imageSize"]=boyut
body={"contents":[{"parts":[{"text":P},{"inline_data":{"mime_type":"image/jpeg","data":img}}]}],"generationConfig":gc}
req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":"dummy"})
t=time.time()
try: r=json.load(urllib.request.urlopen(req,timeout=300))
except urllib.error.HTTPError as e: print(kod,'HATA',e.code,e.read()[:300]); sys.exit()
n=0
for c in r.get('candidates',[]):
  for p in c.get('content',{}).get('parts',[]):
    d=p.get('inlineData')
    if d: (D/'ahsap'/f'{kod}_{ad}.png').write_bytes(base64.b64decode(d['data'])); n+=1
print(kod,MODEL,'resim',n,f'{time.time()-t:.0f}sn', '' if n else str(r)[:300])
