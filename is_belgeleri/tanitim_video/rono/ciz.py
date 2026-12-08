import json, io, time
from PIL import Image
from uretim import parcali, parcali_gorsel, saydam
O='/tmp/claude-0/-home-user-sifreli/1ccdae7b-7b64-5555-9dfa-df34bce82c51/scratchpad/rono_vid/'
liste=[]
for kod in ['RNO-004','RNO-010','RNO-011','RNO-012']:
    for i, f in enumerate([{}] + parcali.SECILI_FIKIRLER.get(kod, [])):
        v = dict(parcali.hazir_degerler(kod)); v.update(f)
        t=time.time(); im = saydam.sekilli(saydam.zemin_kes(Image.open(io.BytesIO(parcali_gorsel.jpeg(v, 1600))), esik=40))
        ad=f'{kod}_{i:02d}.png'; im.save(O+ad); liste.append(ad)
        print(ad, im.size, round(time.time()-t,2), flush=True)
json.dump(liste, open(O+'liste.json','w'))
