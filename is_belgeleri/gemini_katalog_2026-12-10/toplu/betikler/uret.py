import base64, json, sys, time, urllib.request, pathlib
from concurrent.futures import ThreadPoolExecutor
D=pathlib.Path(__file__).parent
B=json.load(open(D/'bilgi.json'))
ORAN={"1:1":1,"2:3":2/3,"3:4":.75,"4:5":.8,"9:16":9/16,"3:2":1.5,"4:3":4/3,"5:4":1.25,"16:9":16/9}
ORTAK=("Absolutely keep the geometry identical: same outline and shape, same border widths and positions, same pattern shapes, sizes and spacing, "
 "same medallion size and position, same colors and materials. Do not redesign, add, remove, move, simplify or invent anything; do not add fringe, frames, logos or text. "
 "Only improve the photography: perfectly top-down flat view, straight edges, no wrinkles, glare or uneven lighting, soft even studio light, true natural colors, crisp sharp material texture and stitching. "
 "The rug fills almost the whole frame on a pure white background with a thin white margin.")
def komut(kod, ek):
    seri=kod[:3]
    if seri in ('BNA','RNO','IPS','PCH'):
        t="This is a photo of a handmade faux-leather rug, seen from directly above. Re-create it as a high-resolution professional catalog photo of this EXACT rug. "
        if seri in ('IPS','PCH'): t+="The plush areas are soft velvet plush fabric with a short dense pile (matte, velvety) - NOT leather, no pebble grain. "
    else:
        t=("This is a photo of a handmade natural leather / fur rug (cowhide or fur patchwork), seen from directly above. Re-create it as a high-resolution professional catalog photo of this EXACT rug. "
           "Keep every patchwork piece, its exact shape, size, position, color and hair texture identical; keep the fur hair direction and length natural. ")
    s=B[kod]['sekil']
    if s!='dikdortgen': t+=f"The rug is {'oval' if s=='oval' else 'round'} - keep exactly this {s.replace('dikdortgen','rectangular')} outline. "
    return t+ORTAK+(" "+ek if ek else "")
def uret(kod, ek="", son=""):
    o=B[kod]['en']/B[kod]['boy']; ar=min(ORAN,key=lambda k:abs(ORAN[k]-o))
    img=base64.b64encode((D/'giris'/f'{kod}.jpg').read_bytes()).decode()
    body={"contents":[{"parts":[{"text":komut(kod,ek)},{"inline_data":{"mime_type":"image/jpeg","data":img}}]}],
          "generationConfig":{"responseModalities":["IMAGE"],"temperature":float(__import__("os").environ.get("SICAKLIK","1")),"imageConfig":{"aspectRatio":ar,"imageSize":"2K"}}}
    for deneme in range(3):
        try:
            req=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent",
              data=json.dumps(body).encode(),headers={"Content-Type":"application/json","x-goog-api-key":"dummy"})
            t=time.time(); r=json.load(urllib.request.urlopen(req,timeout=300))
            for c in r.get('candidates',[]):
                for p in c.get('content',{}).get('parts',[]):
                    d=p.get('inlineData') or p.get('inline_data')
                    if d:
                        (D/'cikis'/f'{kod}{son}.png').write_bytes(base64.b64decode(d['data'])); return f"{kod}{son} tamam {time.time()-t:.0f}sn"
            return f"{kod}{son} RESİM YOK {str(r)[:200]}"
        except urllib.error.HTTPError as e:
            m=e.read()[:200]
            if e.code in (429,500,503): time.sleep(20*(deneme+1)); continue
            return f"{kod}{son} HATA {e.code} {m}"
        except Exception as e:
            time.sleep(10); continue
    return f"{kod}{son} 3 denemede olmadı"
if __name__=='__main__':
    kodlar=sys.argv[1].split(','); ek=sys.argv[2] if len(sys.argv)>2 else ""; son=sys.argv[3] if len(sys.argv)>3 else ""
    with ThreadPoolExecutor(6) as ex:
        for s in ex.map(lambda k: uret(k,ek,son), kodlar): print(s, flush=True)
