import json,base64,urllib.request,sys
n=sys.argv[1]
b={"contents":[{"parts":[{"inline_data":{"mime_type":"image/png","data":base64.b64encode(open('mat1.png','rb').read()).decode()}},{"text":"Edit this image: remove the small black clip-on microphone and its wire completely; restore the tweed jacket edge and the skin/top behind it naturally. Change nothing else at all: same face, same expression, same hair, clothes, hands, framing, light and flat green background."}]}],"generationConfig":{"responseModalities":["IMAGE"],"imageConfig":{"aspectRatio":"9:16","imageSize":"2K"}}}
r=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent",json.dumps(b).encode(),{"Content-Type":"application/json"})
d=json.load(urllib.request.urlopen(r,timeout=100))
for p in d["candidates"][0]["content"]["parts"]:
    if "inlineData" in p: open(f"mik{n}.png",'wb').write(base64.b64decode(p["inlineData"]["data"])); print('ok')
