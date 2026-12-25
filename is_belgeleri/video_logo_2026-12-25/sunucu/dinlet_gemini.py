import json,base64,urllib.request,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
def f(k):
    subprocess.run(f'ffmpeg -nostdin -v error -y -i {k}.mp4 -vn {k}.mp3'.split())
    b={'contents':[{'parts':[{'inline_data':{'mime_type':'audio/mp3','data':base64.b64encode(open(k+'.mp3','rb').read()).decode()}},{'text':'Bu Türkçe kaydı DUYDUĞUN GİBİ, düzeltmeden, harfi harfine yaz. Altına yalnız yanlış söylenen, yutulan ya da fazla heceli sözcükleri listele; yoksa "yok" yaz.'}]}]}
    r=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent',json.dumps(b).encode(),{'Content-Type':'application/json'})
    return k+': '+json.load(urllib.request.urlopen(r,timeout=80))['candidates'][0]['content']['parts'][0]['text']
with ThreadPoolExecutor(6) as p:
    for x in p.map(f,sys.argv[1:]): print(x,'\n---')
