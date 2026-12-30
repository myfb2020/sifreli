import sys,base64,json,urllib.request,subprocess,os,numpy as np
k=sys.argv[1]
subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',k+'.mp4','-vn','-ac','1','-b:a','96k',k+'.mp3'])
b={"contents":[{"parts":[{"inline_data":{"mime_type":"audio/mp3","data":base64.b64encode(open(k+'.mp3','rb').read()).decode()}},{"text":"Bu Türkçe kaydı kulağınla dinle. 1) Duyduğunu, hatalı okunan sözcükleri düzeltmeden, harfi harfine yaz. 2) Yanlış, bozuk ya da yabancı aksanla söylenen sözcükleri listele (yoksa 'yok'). 3) Ses kadın mı, tonu nasıl? Kısa cevap ver."}]}]}
r=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",json.dumps(b).encode(),{"Content-Type":"application/json"})
for d in range(3):
    try: print(k,json.load(urllib.request.urlopen(r,timeout=60))["candidates"][0]["content"]["parts"][-1]["text"]);break
    except Exception as e: print(e)
