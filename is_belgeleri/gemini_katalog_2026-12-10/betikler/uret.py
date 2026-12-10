import base64, json, sys, time, urllib.request, pathlib
D=pathlib.Path(__file__).parent
MODEL="gemini-3.1-flash-image"
kod=sys.argv[1]; ek=sys.argv[2] if len(sys.argv)>2 else ""; EKNOT=sys.argv[3] if len(sys.argv)>3 else ""
PROMPT=("This is a photo of a handmade faux-leather rug, seen from directly above. Re-create it as a high-resolution professional catalog photo of this EXACT rug. "
 "Absolutely keep the geometry identical: same outline, same border widths and positions, same laser-cut pattern shapes, sizes and spacing, same medallion size and position, same colors and materials. "
 "Do not redesign, add, remove, move, simplify or invent anything; do not add fringe, frames, logos or text. "
 "Only improve the photography: perfectly top-down flat view, straight edges, no wrinkles, glare or uneven lighting, soft even studio light, true natural colors, crisp sharp material texture and stitching. "
 "The rug fills almost the whole frame on a pure white background with a thin white margin.")
img=base64.b64encode((D/'giris'/f'{kod}.jpg').read_bytes()).decode()
body={"contents":[{"parts":[{"text":PROMPT+" "+EKNOT},{"inline_data":{"mime_type":"image/jpeg","data":img}}]}],
      "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"2:3","imageSize":"2K"}}}
req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":"dummy"})
t=time.time()
try: r=json.load(urllib.request.urlopen(req,timeout=300))
except urllib.error.HTTPError as e: print(kod,'HATA',e.code,e.read()[:400]); sys.exit()
n=0
for c in r.get('candidates',[]):
  for p in c.get('content',{}).get('parts',[]):
    d=p.get('inlineData') or p.get('inline_data')
    if d: (D/'cikis'/f'{kod}{ek}.png').write_bytes(base64.b64decode(d['data'])); n+=1
print(kod,'resim',n,f'{time.time()-t:.0f}sn',r.get('usageMetadata',{}), '' if n else str(r)[:300])
