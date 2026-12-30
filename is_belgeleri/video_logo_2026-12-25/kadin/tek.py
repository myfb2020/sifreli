import json,base64,urllib.request,sys,subprocess
f,a,t=sys.argv[1:4]
subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-ss',a,'-t',t,'-i',f,'-vn','tek.mp3'])
b={"contents":[{"parts":[{"inline_data":{"mime_type":"audio/mp3","data":base64.b64encode(open('tek.mp3','rb').read()).decode()}},{"text":'Bu kısa kayıtta duyulanı harf harf, doğrusuna düzeltmeden yaz. Yanlış söylenen sözcük varsa duyulan hâliyle belirt. Kısa cevap.'}]}]}
for _ in range(2):
    r=urllib.request.urlopen(urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent',json.dumps(b).encode(),{'Content-Type':'application/json'}),timeout=50)
    print(json.load(r)['candidates'][0]['content']['parts'][-1]['text'],'\n--')
