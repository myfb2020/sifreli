"""Fuar paketleri broşürü (bayilere, fiyatlı) — HTML üretir; PDF'i brosur_bas.js basar.

Çalıştırma (uretim_takip içinde): ../.venv/bin/python manage.py shell < ../is_belgeleri/fuar_2027/brosur_yap.py
Paket içerikleri ve fiyatlar programdan (Paket, PaketKalemi, UrunFiyati) okunur; resimler resim/ klasöründen
(salon görüntüleri kullanıcının 'Bienna_Fur_Salon_V4' videosundan, telefon ekranları programdan).
"""
import base64
import html
from pathlib import Path

import segno
from django.conf import settings

from uretim.models import Paket, UrunFiyati, para_metni

K = Path("/home/user/sifreli/is_belgeleri/fuar_2027")
R = K / "resim"
YAZI = "file:///home/user/sifreli/uretim_takip/uretim/static/uretim/yazi/yazi.css"
TEL = "0530 716 91 95 · 0530 876 91 95"


def r(ad):
    return (R / ad).as_uri()


def qr(adres):
    import io
    tampon = io.BytesIO()
    segno.make(adres, error="m").save(tampon, kind="png", scale=10, border=2, dark="#1e1b18", light="#ffffff")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode()


def usd(x):
    return para_metni(x, "USD")


def e(x):
    return html.escape(str(x))


paketler = {p.ad: p for p in Paket.objects.prefetch_related("kalemler__urun")}
eko, premium, exclusive = paketler["Eko"], paketler["Premium"], paketler["Exclusive"]


def satirlar(kalemler):
    s = []
    for k in kalemler:
        renk = ", ".join(k.renk_listesi) if k.renk_listesi else ("karışık" if k.adetle else "renkler seçilecek")
        olcu = f"{k.olcu_metni} cm" if k.olcu_metni else "adet"
        s.append(f"<tr><td><b>{k.adet} × {e(k.urun.ad)}</b><small>{e(renk)}</small></td><td>{olcu}</td>"
                 f"<td class='s'>{usd(k.tutar)}</td></tr>")
    return "\n".join(s)


def ek_kalemler(paket, onceki):
    """Bir önceki pakette olmayan (ya da adedi artan) kalemler."""
    once = {(k.urun_id, k.en_cm, k.boy_cm): k.adet for k in onceki.kalemler.all()}
    ekler = []
    for k in paket.kalemler.all():
        anahtar = (k.urun_id, k.en_cm, k.boy_cm)
        if anahtar not in once:
            ekler.append(k)
        elif k.adet > once[anahtar]:
            k.adet_farki = k.adet - once[anahtar]
            ekler.append(k)
    return ekler


def ek_satirlar(kalemler):
    s = []
    for k in kalemler:
        adet = getattr(k, "adet_farki", k.adet)
        tutar = (k.tutar / k.adet * adet) if k.adet else k.tutar
        renk = ", ".join(k.renk_listesi) if k.renk_listesi else ("karışık" if k.adetle else "renkler seçilecek")
        olcu = f"{k.olcu_metni} cm" if k.olcu_metni else "adet"
        ek = " (toplam " + str(k.adet) + ")" if hasattr(k, "adet_farki") else ""
        s.append(f"<tr><td><b>+{adet} × {e(k.urun.ad)}</b>{ek}<small>{e(renk)}</small></td><td>{olcu}</td>"
                 f"<td class='s'>{usd(tutar)}</td></tr>")
    return "\n".join(s)


def fiyat_kutusu(p):
    return f"""<div class="fiyat">
  <div><span>Liste fiyatı</span><s>{usd(p.liste_tutari)}</s></div>
  <div><span>Fuara özel %{p.indirim.normalize():f} indirim</span><em>−{usd(p.indirim_tutari)}</em></div>
  <div class="net"><span>Paket fiyatı</span><b>{usd(p.tutar)}</b></div>
  <small>KDV hariç · {p.hali_sayisi} halı · vade farksız 3 taksit</small>
</div>"""


fiyat_listesi = "".join(
    f"<div><span>{e(u.ad)}</span><b>{usd(u.fiyat)}{' / adet' if u.adetle else ' / m²'}</b></div>"
    for u in UrunFiyati.objects.filter(aktif=True))

HTML = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Bienna Fur · Fuar paketleri</title>
<link rel="stylesheet" href="{YAZI}">
<style>
  @page {{ size: A4; margin: 0; }}
  * {{ box-sizing: border-box; }}
  :root {{ --altin:#c9a45c; --altin2:#e2c992; --koyu:#151311; --krem:#f5ecdc; --soluk:#b9ab95; }}
  body {{ margin:0; font-family:'Plus Jakarta Sans', sans-serif; color:var(--krem); background:var(--koyu); }}
  .sayfa {{ width:210mm; height:297mm; position:relative; overflow:hidden; page-break-after:always; background:var(--koyu); }}
  .serif {{ font-family:'Cormorant Garamond', serif; }}
  h1, h2, h3 {{ font-family:'Cormorant Garamond', serif; font-weight:600; margin:0; }}
  .ust-yazi {{ letter-spacing:.38em; font-size:9pt; color:var(--altin2); text-transform:uppercase; }}
  .cizgi {{ width:46mm; height:1px; background:linear-gradient(90deg, transparent, var(--altin), transparent); margin:5mm auto; }}
  /* kapak */
  .kapak img.arka {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; }}
  .kapak .perde {{ position:absolute; inset:0; background:linear-gradient(180deg, rgba(10,9,8,.72) 0%, rgba(10,9,8,.15) 30%, rgba(10,9,8,.2) 52%, rgba(10,9,8,.92) 78%, #0d0b0a 100%); }}
  .kapak .ust {{ position:absolute; top:14mm; left:0; right:0; text-align:center; }}
  .kapak .ust img {{ width:26mm; }}
  .kapak .alt {{ position:absolute; bottom:16mm; left:14mm; right:14mm; text-align:center; }}
  .kapak h1 {{ font-size:46pt; line-height:1; color:#fff; }}
  .kapak h1 em {{ color:var(--altin2); font-style:italic; font-weight:500; }}
  .kapak .paketler {{ font-size:15pt; letter-spacing:.2em; color:var(--altin2); margin-top:4mm; font-family:'Cormorant Garamond', serif; }}
  .rozetler {{ display:flex; justify-content:center; gap:4mm; margin-top:7mm; }}
  .rozet {{ border:1px solid var(--altin); border-radius:30mm; padding:2.4mm 5mm; font-size:10.5pt; color:#fff; background:rgba(201,164,92,.12); }}
  .rozet b {{ color:var(--altin2); }}
  /* iç sayfalar */
  .ic {{ padding:15mm 14mm; }}
  .ic h2 {{ font-size:32pt; color:#fff; }}
  .giris p {{ font-family:'Cormorant Garamond', serif; font-size:17pt; line-height:1.35; color:#efe3cf; margin:0 0 4mm; }}
  .uc {{ display:grid; grid-template-columns:repeat(3, 1fr); gap:5mm; margin-top:8mm; }}
  .uc .kart {{ background:#1f1b17; border:1px solid #3d3224; border-radius:4mm; overflow:hidden; }}
  .uc img {{ width:100%; height:62mm; object-fit:cover; display:block; }}
  .uc .y {{ padding:4mm; text-align:center; }}
  .uc h3 {{ font-size:21pt; color:#fff; }} .uc .adet {{ color:var(--soluk); font-size:9pt; margin:1mm 0 3mm; }}
  .uc s {{ color:var(--soluk); font-size:9.5pt; display:block; }} .uc b {{ font-size:17pt; color:var(--altin2); }}
  .serit {{ margin-top:8mm; border:1px solid var(--altin); border-radius:4mm; padding:5mm 6mm; display:grid; grid-template-columns:repeat(3, 1fr); text-align:center; gap:3mm; }}
  .serit b {{ display:block; font-family:'Cormorant Garamond', serif; font-size:21pt; color:var(--altin2); }} .serit span {{ font-size:9pt; color:var(--soluk); }}
  /* paket sayfası */
  .pk-ust {{ height:118mm; position:relative; display:grid; grid-template-columns:1.25fr 1fr; gap:2mm; }}
  .pk-ust img {{ width:100%; height:118mm; object-fit:cover; display:block; }}
  .pk-ust .yan {{ display:grid; grid-template-rows:1fr 1fr; gap:2mm; }} .pk-ust .yan img {{ height:58mm; }}
  .pk-ust .etiket {{ position:absolute; left:10mm; bottom:8mm; background:rgba(13,11,10,.82); border:1px solid var(--altin); border-radius:3mm; padding:4mm 6mm; }}
  .pk-ust .etiket h2 {{ font-size:34pt; color:#fff; }} .pk-ust .etiket div {{ color:var(--altin2); letter-spacing:.2em; font-size:9pt; text-transform:uppercase; }}
  .pk-govde {{ padding:8mm 14mm 0; display:grid; grid-template-columns:1.45fr 1fr; gap:8mm; }}
  .pk-govde p.anlat {{ font-family:'Cormorant Garamond', serif; font-size:16pt; line-height:1.3; color:#efe3cf; margin:0 0 4mm; }}
  table {{ width:100%; border-collapse:collapse; font-size:10.4pt; }}
  td {{ padding:2.6mm 1mm; border-bottom:1px solid #3a3025; vertical-align:top; }}
  td small {{ display:block; color:var(--soluk); font-size:8.4pt; margin-top:.5mm; }}
  td.s {{ text-align:right; white-space:nowrap; }}
  tr.dahil td {{ color:var(--altin2); }}
  .fiyat {{ background:#1f1b17; border:1px solid var(--altin); border-radius:4mm; padding:5mm; }}
  .fiyat div {{ display:flex; justify-content:space-between; align-items:baseline; padding:1.6mm 0; font-size:10pt; }}
  .fiyat s {{ color:var(--soluk); }} .fiyat em {{ color:#e7a877; font-style:normal; }}
  .fiyat .net {{ border-top:1px solid #4a3d2c; margin-top:2mm; padding-top:3mm; }}
  .fiyat .net b {{ font-family:'Cormorant Garamond', serif; font-size:26pt; color:var(--altin2); }}
  .fiyat small {{ display:block; color:var(--soluk); margin-top:2mm; font-size:8.5pt; }}
  .not {{ font-size:8.5pt; color:var(--soluk); margin-top:4mm; line-height:1.4; }}
  /* uygulama sayfası */
  .adimlar {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:4mm; margin-top:7mm; }}
  .adim img {{ width:100%; border-radius:4mm; border:2px solid #3d3224; display:block; }}
  .adim b {{ display:block; color:var(--altin2); font-family:'Cormorant Garamond', serif; font-size:15pt; margin:3mm 0 1mm; }}
  .adim span {{ font-size:8.8pt; color:#e2d6c2; line-height:1.4; }}
  .iki {{ display:grid; grid-template-columns:1fr 1fr; gap:8mm; margin-top:8mm; }}
  .kutu {{ background:#1f1b17; border:1px solid #3d3224; border-radius:4mm; padding:5mm; font-size:9.6pt; line-height:1.5; color:#e2d6c2; }}
  .fl {{ columns:2; column-gap:5mm; font-size:8.6pt; margin-bottom:2mm; }}
  .fl div {{ display:flex; justify-content:space-between; gap:2mm; padding:1.1mm 0; border-bottom:1px solid #3a3025; break-inside:avoid; }}
  .fl b {{ color:var(--altin2); font-weight:600; white-space:nowrap; }}
  .kutu h3 {{ font-size:17pt; color:#fff; margin-bottom:2mm; }}
  /* son sayfa */
  .son img.arka {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; opacity:.55; }}
  .son .perde {{ position:absolute; inset:0; background:linear-gradient(180deg, #0d0b0a 0%, rgba(13,11,10,.55) 38%, rgba(13,11,10,.7) 62%, #0d0b0a 100%); }}
  .son .icerik {{ position:absolute; inset:0; padding:18mm 16mm; display:flex; flex-direction:column; align-items:center; text-align:center; }}
  .son h2 {{ font-size:40pt; color:#fff; }} .son .tarih {{ font-family:'Cormorant Garamond', serif; font-size:28pt; color:var(--altin2); margin-top:2mm; }}
  .avantaj {{ display:grid; grid-template-columns:repeat(3, 1fr); gap:4mm; width:100%; margin-top:10mm; }}
  .avantaj div {{ background:rgba(13,11,10,.78); border:1px solid var(--altin); border-radius:4mm; padding:5mm 3mm; }}
  .avantaj b {{ display:block; font-family:'Cormorant Garamond', serif; font-size:22pt; color:var(--altin2); }} .avantaj span {{ font-size:9pt; }}
  .qrlar {{ display:flex; gap:10mm; margin-top:auto; justify-content:center; }}
  .qrlar div {{ background:rgba(13,11,10,.82); border:1px solid #4a3d2c; border-radius:4mm; padding:4mm; font-size:9pt; }}
  .qrlar img {{ width:30mm; height:30mm; display:block; margin:0 auto 2mm; background:#fff; border-radius:2mm; padding:1.5mm; }}
  .iletisim {{ margin-top:8mm; font-size:10pt; color:#e2d6c2; line-height:1.6; }}
  .slogan {{ font-family:'Cormorant Garamond', serif; font-style:italic; font-size:22pt; color:var(--altin2); margin-top:5mm; }}
  .temsili {{ position:absolute; right:6mm; bottom:4mm; font-size:7pt; color:rgba(245,236,220,.55); }}
</style></head><body>

<section class="sayfa kapak">
  <img class="arka" src="{r('kapak.jpg')}" alt="">
  <div class="perde"></div>
  <div class="ust"><img src="{r('logo.png')}" alt="Bienna Fur"><div class="ust-yazi" style="margin-top:4mm">Bayilerimize özel</div></div>
  <div class="alt">
    <h1>Fuar <em>Paketleri</em></h1>
    <div class="paketler">EKO · PREMIUM · EXCLUSIVE</div>
    <div class="rozetler"><span class="rozet"><b>%15</b> fuar indirimi</span><span class="rozet">Vade farksız <b>3 taksit</b></span><span class="rozet"><b>6–9 Ocak 2027</b></span></div>
  </div>
  <span class="temsili">Görseller temsilîdir.</span>
</section>

<section class="sayfa ic giris">
  <div class="ust-yazi">Bienna Fur · Leather Carpet</div>
  <h2 style="margin:3mm 0 7mm">Mağazanıza değer katan üç koleksiyon</h2>
  <p>Bir mekânın karakterini değiştiren, bazen tek bir dokunuştur.</p>
  <p>Doğal dokular, özenle seçilmiş renkler ve ustalıkla işlenen detaylar… Bienna Fur, bayilerine özel hazırladığı üç avantajlı paketle vitrininizi fuar sezonuna hazırlıyor.</p>
  <div class="uc">
    <div class="kart"><img src="{r('eko1.jpg')}" alt=""><div class="y"><h3>Eko</h3><div class="adet">{eko.hali_sayisi} halı · Rono, Bienca, Peluş, Etali</div><s>{usd(eko.liste_tutari)}</s><b>{usd(eko.tutar)}</b></div></div>
    <div class="kart"><img src="{r('premium1.jpg')}" alt=""><div class="y"><h3>Premium</h3><div class="adet">{premium.hali_sayisi} halı · + Toskana, dana patchwork, dana post</div><s>{usd(premium.liste_tutari)}</s><b>{usd(premium.tutar)}</b></div></div>
    <div class="kart"><img src="{r('exclusive1.jpg')}" alt=""><div class="y"><h3>Exclusive</h3><div class="adet">{exclusive.hali_sayisi} halı · + deniz aslanı, SPC, nakış</div><s>{usd(exclusive.liste_tutari)}</s><b>{usd(exclusive.tutar)}</b></div></div>
  </div>
  <div class="serit"><div><b>%15</b><span>fuara özel indirim</span></div><div><b>3 taksit</b><span>vade farksız (4–6 taksitte vade farkı müşteriye)</span></div><div><b>Uygulamadan</b><span>renk seçip tek dokunuşla sipariş</span></div></div>
  <p class="not">Fiyatlar ABD doları, KDV hariçtir; bayilerimize özeldir. Paketlerin içindeki halılar, renklerini seçtiğiniz anda atölyemizde sıraya girer.</p>
  <span class="temsili">Görseller temsilîdir.</span>
</section>

<section class="sayfa">
  <div class="pk-ust"><img src="{r('eko1.jpg')}" alt=""><div class="yan"><img src="{r('eko2.jpg')}" alt=""><img src="{r('detay.jpg')}" alt="" style="object-position:center 30%"></div>
    <div class="etiket"><div>Paket 1</div><h2>Eko</h2></div></div>
  <div class="pk-govde">
    <div><p class="anlat">Rono'nun simli dokuması, Bienca'nın lazer varakları ve peluşun yumuşaklığı: vitrinin en çok dönen ölçülerinde {eko.hali_sayisi} halı.</p>
      <table>{satirlar(eko.kalemler.all())}</table></div>
    <div>{fiyat_kutusu(eko)}<p class="not">Renkleri paketteki renkler arasından halı halı seçersiniz. Etali (yeni seri) renkleri ayrıca belirlenecek.</p></div>
  </div>
  <span class="temsili">Görseller temsilîdir.</span>
</section>

<section class="sayfa">
  <div class="pk-ust"><img src="{r('premium1.jpg')}" alt=""><div class="yan"><img src="{r('premium2.jpg')}" alt=""><img src="{r('premium3.jpg')}" alt=""></div>
    <div class="etiket"><div>Paket 2</div><h2>Premium</h2></div></div>
  <div class="pk-govde">
    <div><p class="anlat">Eko paketinin tamamına Toskana'nın asaleti, dana patchwork'ün doğal dokusu ve dana postu eklenir: {premium.hali_sayisi} parçalık zengin bir koleksiyon.</p>
      <table><tr class="dahil"><td><b>Eko paketinin tamamı</b><small>{eko.hali_sayisi} halı</small></td><td></td><td class="s">{usd(eko.liste_tutari)}</td></tr>
      {ek_satirlar(ek_kalemler(premium, eko))}</table></div>
    <div>{fiyat_kutusu(premium)}<p class="not">Dana post doğal deridir; her parça tektir, renkler karışık gönderilir.</p></div>
  </div>
  <span class="temsili">Görseller temsilîdir.</span>
</section>

<section class="sayfa">
  <div class="pk-ust"><img src="{r('exclusive1.jpg')}" alt=""><div class="yan"><img src="{r('son.jpg')}" alt=""><img src="{r('premium2.jpg')}" alt="" style="object-position:center 70%"></div>
    <div class="etiket"><div>Paket 3</div><h2>Exclusive</h2></div></div>
  <div class="pk-govde">
    <div><p class="anlat">Premium'un üzerine deniz aslanı, SPC, özel nakışlı Rono ve Bienca cam kırığı: {exclusive.hali_sayisi} parçayla mağazanızın en seçkin köşesi.</p>
      <table><tr class="dahil"><td><b>Premium paketinin tamamı</b><small>{premium.hali_sayisi} halı</small></td><td></td><td class="s">{usd(premium.liste_tutari)}</td></tr>
      {ek_satirlar(ek_kalemler(exclusive, premium))}</table></div>
    <div>{fiyat_kutusu(exclusive)}</div>
  </div>
  <span class="temsili">Görseller temsilîdir.</span>
</section>

<section class="sayfa ic">
  <div class="ust-yazi">Bienna Fur uygulaması</div>
  <h2 style="margin:3mm 0 2mm">Siparişiniz dört dokunuşta</h2>
  <p style="color:#e2d6c2;font-size:10.5pt;margin:0">Paketi seçin, renkleri belirleyin, gönderin. Sipariş formu, ödeme ve üretimdeki her aşama uygulamada.</p>
  <div class="adimlar">
    <div class="adim"><img src="{r('ekran1_siparis_ver.png')}" alt=""><b>1 · Sipariş ver</b><span>Alttaki menüden Sipariş ver → <b style="display:inline;font:inherit;color:inherit">🎁 Fuar paketleri</b>.</span></div>
    <div class="adim"><img src="{r('ekran2_paketler.png')}" alt=""><b>2 · Paketi seçin</b><span>Eko, Premium ya da Exclusive: içerik ve indirimli fiyat bir bakışta.</span></div>
    <div class="adim"><img src="{r('ekran3_renk.png')}" alt=""><b>3 · Renkleri seçin</b><span>Her halının rengini paketteki renkler arasından seçin ve gönderin.</span></div>
    <div class="adim"><img src="{r('ekran4_toplu.png')}" alt=""><b>4 · Toplu sipariş</b><span>Paket dışında da birçok ürünü tek siparişte verin; fiyat kendiliğinden hesaplanır.</span></div>
  </div>
  <div class="iki">
    <div class="kutu"><h3>Sonra ne olur?</h3>Atölye onaylar, sipariş formu (PDF) ve ödeme bilgisi uygulamaya gelir. Ödemeniz ulaşınca halılarınız üretime girer; hangi istasyonda olduğunu, termin tarihini ve sevkiyatı telefonunuzdan izlersiniz.</div>
    <div class="kutu"><h3>m² fiyat listesi</h3><div class="fl">{fiyat_listesi}</div><small style="color:var(--soluk)">KDV hariç; paketlerde %15 indirim uygulanır.</small></div>
  </div>
</section>

<section class="sayfa son">
  <img class="arka" src="{r('son.jpg')}" alt="">
  <div class="perde"></div>
  <div class="icerik">
    <img src="{r('logo.png')}" alt="" style="width:24mm">
    <div class="ust-yazi" style="margin-top:5mm">Fuarda görüşelim</div>
    <div class="tarih">6–9 Ocak 2027</div>
    <h2>Standımıza bekliyoruz</h2>
    <div class="avantaj"><div><b>%15</b><span>fuara özel indirim</span></div><div><b>3 taksit</b><span>vade farksız</span></div><div><b>{exclusive.hali_sayisi} halıya</b><span>kadar hazır paket</span></div></div>
    <div class="qrlar">
      <div><img src="{qr(settings.IOS_MAGAZA)}" alt="">iPhone · App Store</div>
      <div><img src="{qr(settings.ANDROID_MAGAZA)}" alt="">Android · Google Play</div>
    </div>
    <div class="iletisim">{TEL}<br>www.biennafur.com · info@biennafur.com<br>15 Temmuz Mah. 1506. Sk. No: 7/31 Bağcılar / İstanbul</div>
    <div class="slogan">Şıklık emek ister.</div>
  </div>
  <span class="temsili">Görseller temsilîdir.</span>
</section>
</body></html>"""

(K / "brosur.html").write_text(HTML, encoding="utf-8")
print("brosur.html yazıldı", eko.tutar, premium.tutar, exclusive.tutar)
