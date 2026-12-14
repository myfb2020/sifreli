"""Gemini resim üret / düzenle. Kullanım: gem.py cikis.png "komut" [giris1.jpg ...]  (ORAN=3:4 ortam değişkeni)"""
import base64, json, os, sys, time, urllib.request, pathlib, mimetypes
def uret(cikis, komut, girisler=(), oran=None, boyut="2K"):
    parts=[{"text":komut}]
    for g in girisler:
        parts.append({"inline_data":{"mime_type":mimetypes.guess_type(g)[0] or "image/jpeg","data":base64.b64encode(pathlib.Path(g).read_bytes()).decode()}})
    ic={"imageSize":boyut}
    if oran: ic["aspectRatio"]=oran
    body={"contents":[{"parts":parts}],"generationConfig":{"responseModalities":["IMAGE"],"imageConfig":ic}}
    for d in range(3):
        try:
            req=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent",
                data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":"dummy"})
            t=time.time(); r=json.load(urllib.request.urlopen(req,timeout=300))
            for c in r.get('candidates',[]):
                for p in c.get('content',{}).get('parts',[]):
                    v=p.get('inlineData') or p.get('inline_data')
                    if v:
                        pathlib.Path(cikis).write_bytes(base64.b64decode(v['data'])); return f"{cikis} tamam {time.time()-t:.0f} sn"
            return f"RESİM YOK {str(r)[:300]}"
        except urllib.error.HTTPError as e:
            m=e.read()[:300]
            if e.code in (429,500,503): time.sleep(20*(d+1)); continue
            return f"HATA {e.code} {m}"
    return "olmadı"
if __name__=="__main__":
    print(uret(sys.argv[1], sys.argv[2], sys.argv[3:], os.environ.get("ORAN")))
