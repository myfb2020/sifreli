import json,sys,base64,urllib.request
M=json.load(open('metin.json')); a=sys.argv[1]; L=sys.argv[2:] or [k for k in sorted(M) if k.startswith(a)]
p=[{"text":"Aşağıda numaralı Türkçe seslendirme kayıtları ve olması gereken metinleri var. Aynı kişinin tek video için okuduğu düşünülüyor. Yalnız GERÇEKTEN duyduğun kusurları yaz: yanlış/yutulan/eklenen sözcük, yanlış vurgu, yabancı aksan, öbürlerinden belirgin farklı ses/ton/hız, gürültü. Kusursuzları yazma. Satır: numara – kusur. Sonra bir cümle genel kanaat."}]
for k in L: p+=[{"text":f"{k}: {M[k]}"},{"inlineData":{"mimeType":"audio/wav","data":base64.b64encode(open(f'ham/{k}.wav','rb').read()).decode()}}]
r=urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent",json.dumps({"contents":[{"parts":p}]}).encode(),{"Content-Type":"application/json"})
d=json.load(urllib.request.urlopen(r,timeout=100)); print(a); print("".join(x.get("text","") for x in d["candidates"][0]["content"]["parts"]))
