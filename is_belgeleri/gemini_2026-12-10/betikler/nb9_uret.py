import base64, json, sys, time, urllib.request, pathlib
D=pathlib.Path('/tmp/claude-0/s/390887117506/scratchpad/nb9')
MODEL=sys.argv[1]; kod=sys.argv[2]; tur=sys.argv[3]
KATALOG=("This is a photo of a handmade leather/faux-leather rug. Create a professional e-commerce catalog photo of this EXACT rug. "
 "Keep every border, laser-cut pattern, color, material texture, stitching and proportion IDENTICAL - do not redesign, add, remove or simplify anything, do not add fringe or extra frames. "
 "Fix only the photography: perfectly straight top-down flat view with straight edges, remove wrinkles, folds, glare and uneven lighting, soft even studio light, true natural colors, crisp sharp detail, pure white background with a very subtle soft shadow. Output only the rug.")
_ESKI=("Professional e-commerce catalog photo of this exact rug. Keep the rug's pattern, colors, proportions, borders and every detail EXACTLY the same - do not redesign or invent anything. "
 "Only fix the photo: straighten it to a perfect top-down flat view, even soft studio lighting, true natural colors, remove shadows, wrinkles and glare, pure white background. Output only the rug.")
ODA=("Place this exact rug flat on the floor of an elegant, bright modern living room (light oak parquet, cream sofa, large window with soft daylight, a few plants). "
 "The rug must stay EXACTLY the same: identical pattern, colors, borders and proportions - do not redesign, recolor or simplify it. Realistic perspective, natural soft shadows, photorealistic interior photography, 3:2.")
img=base64.b64encode((D/'giris'/f'{kod}.jpg').read_bytes()).decode()
body={"contents":[{"parts":[{"text":KATALOG if tur=='katalog' else ODA},{"inline_data":{"mime_type":"image/jpeg","data":img}}]}],
      "generationConfig":{"responseModalities":["IMAGE"]}}
req=urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":"dummy"})
t=time.time()
try: r=json.load(urllib.request.urlopen(req,timeout=300))
except urllib.error.HTTPError as e: print(kod,tur,'HATA',e.code,e.read()[:400]); sys.exit()
n=0
for c in r.get('candidates',[]):
  for p in c.get('content',{}).get('parts',[]):
    d=p.get('inlineData') or p.get('inline_data')
    if d: (D/'cikis'/f'{kod}_{tur}_{MODEL}.png').write_bytes(base64.b64decode(d['data'])); n+=1
print(kod,tur,'resim',n,f'{time.time()-t:.0f}sn',r.get('usageMetadata',{}).get('totalTokenCount'), '' if n else str(r)[:300])
