import json,urllib.request,base64,sys
P="""Studio photograph of an entirely fictional, invented Turkish businessman who does not resemble any real or famous person. About 45 years old, warm confident friendly expression, short neatly combed dark hair greying at the temples, clean-shaven, brown eyes, natural skin texture. He wears a well-fitted deep navy blazer over a plain ivory open-collar shirt, no tie, charcoal trousers, no jewellery, no logo, no lettering. Standing facing the camera straight on, framed from mid-thigh to just above the head with clear space above the head and at both sides, both arms fully inside the frame, hands relaxed and lightly held together in front of the waist. Behind him a perfectly flat, evenly lit solid chroma-key green studio backdrop, no shadow on it, no green spill. Soft warm key light from the upper left, soft fill. Realistic photo, sharp face, 9:16 vertical."""
r=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent",data=json.dumps({"contents":[{"parts":[{"text":P}]}],"generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"9:16","imageSize":"2K"}}}).encode(),headers={"content-type":"application/json"})
try: d=json.load(urllib.request.urlopen(r,timeout=100))
except urllib.error.HTTPError as e: print(e.code,e.read()[:500]); sys.exit(1)
for p in d["candidates"][0]["content"]["parts"]:
    if "inlineData" in p: open(sys.argv[1],"wb").write(base64.b64decode(p["inlineData"]["data"]))
print(d["usageMetadata"].get("totalTokenCount"))
