import json,base64,urllib.request,sys
n=sys.argv[1]
kare=sys.argv[2:]
P=[{"inline_data":{"mime_type":"image/png","data":base64.b64encode(open(k,'rb').read()).decode()}} for k in kare]
P.append({"text":"""These frames show one fictional, computer-generated presenter from our own video. Make one clean, sharp, photorealistic vertical studio photo of the SAME woman: identical face, dark brown hair pulled back in a ponytail, small gold hoop earrings, thin gold layered necklaces, terracotta-coral tweed cropped jacket with gold buttons and frayed trim, white satin V-neck camisole, brown leather belt with gold buckle, cream tweed pencil skirt, small black lavalier microphone clipped on the jacket. She stands centred, facing the camera straight on at eye level, framed from mid-thigh to a clear margin above her head, both hands loosely together in front of her waist, both arms fully inside the frame, relaxed friendly closed-mouth smile. Backdrop: a perfectly flat, evenly lit solid chroma green (#1FC45A, bright) filling everything behind her, no floor, no rug, no shadow, no text. Lighting: large, soft, even frontal daylight like in the source frames, almost shadowless, natural MATTE skin with no shine and no glossy highlights, light natural makeup, soft rosy-nude lips, gentle warm eyes. No green reflections on her clothes."""})
b={"contents":[{"parts":P}],"generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"9:16","imageSize":"2K"}}}
r=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent",json.dumps(b).encode(),{"Content-Type":"application/json"})
try:
    d=json.load(urllib.request.urlopen(r,timeout=110))
    for p in d["candidates"][0]["content"]["parts"]:
        if "inlineData" in p: open(f"mat{n}.png",'wb').write(base64.b64decode(p["inlineData"]["data"])); print(n,'ok')
        elif 'text' in p: print(p['text'][:200])
except Exception as e: print(n,e,getattr(e,'read',lambda:b'')()[:400])
