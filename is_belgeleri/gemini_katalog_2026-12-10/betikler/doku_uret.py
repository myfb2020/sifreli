import base64, json, sys, time, urllib.request, pathlib
D=pathlib.Path(__file__).parent
ad, tarif, cm = sys.argv[1], sys.argv[2], sys.argv[3]
P=(f"This is a close-up photo of a real material sample: {tarif}. The image shows an area of about {cm} x {cm} cm. "
 "Create a high-resolution, perfectly SEAMLESS TILEABLE texture of exactly this material, seen flat from directly above, at the same physical scale (same weave / pile size). "
 "Keep the same color and the same structure; do not add patterns, logos, stains, folds or borders. "
 "Even soft diffuse light with no vignette, no light gradient and no hot spots, crisp realistic detail. Output only the texture filling the whole frame.")
img=base64.b64encode((D/'kartela'/f'{ad}.jpg').read_bytes()).decode()
body={"contents":[{"parts":[{"text":P},{"inline_data":{"mime_type":"image/jpeg","data":img}}]}],
      "generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"1:1","imageSize":"2K"}}}
req=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent",
  data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":"dummy"})
t=time.time(); r=json.load(urllib.request.urlopen(req,timeout=300)); n=0
for c in r.get('candidates',[]):
  for p in c.get('content',{}).get('parts',[]):
    d=p.get('inlineData') or p.get('inline_data')
    if d: (D/'kartela'/f'{ad}_yeni.png').write_bytes(base64.b64decode(d['data'])); n+=1
print(ad,n,f'{time.time()-t:.0f}sn')
