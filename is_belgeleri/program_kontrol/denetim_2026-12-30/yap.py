"""Denetim raporu (30.12.2026): python yap.py → rapor.html ; sonra PDF Edge ile basılır."""
import html, os
B=[]  # (bölüm, [(ağırlık, doğrulandı, başlık, ne oluyor, öneri)])
B.append(("A. Önce düzeltilmesi gerekenler","Para, stok, gizlilik ya da kaybolan iş. Hepsini ajanlar gösterdi, ben de ayrıca denedim.",[
("Bayi, başka bayinin fotoğrafını açabiliyor","Adresle oynamayı bilen bir bayi; başka bayinin sipariş ve mesaj fotoğrafını, müşteri isteği fotoğrafını ve fiyatlı kâğıt fişi görebiliyor. Normal kullanımda karşısına çıkmaz.","Adres denetimi düzeltilir. Bayi hiçbir yoldan başkasının dosyasını açamaz."),
("Ölçü ya da adet değişince tutar eski kalıyor","Fiyatı yazılmış, onaylı siparişte adet 1'den 3'e çıkınca satır 552 $ oluyor ama toplam 184 $ kalıyor. Müşteriye giden formda da böyle çıkar. Bugün eklenen “Onaylamadan kaydet”te onaydan önce doğru çalışıyor.","Tutar her durumda m² fiyatından yenilenir, sana da haber verir."),
("“1.000” yazınca 1 $ okunuyor","Toplu siparişte ön ödemeye 1.000 yazınca 1 $, fiyata 1.250 yazınca 1,25 $ kaydediliyor. Fiyat listesinde ve tekli m² fiyatında da aynı.","Bütün para kutuları noktayı binlik sayar."),
("“Form bayiye gönderildi” yazıyor ama gitmiyor","Müşterinin uygulama hesabı yoksa hiçbir yere mesaj gitmiyor. Ekran yine de “gönderildi” diyor.","Hesabı yoksa bunu açıkça yazar ve formu WhatsApp'tan göndermen için açar."),
("Ödeme girince hata sayfası, ödeme iki kez yazılabilir","Ödeme bekleyen siparişte tutar silinmişse ödeme kaydoluyor ama hata sayfası çıkıyor. Yeniden basınca ikinci kez yazılır.","Ödeme beklerken tutar boş bırakılamaz, hata giderilir."),
("Dana post sayısı kayıyor","15 posttan tek tek satınca 4. satışta 11 yerine 10 yazıyor. Sonunda elde 1 post varken program “0 kaldı” deyip satışı engelliyor.","Kalan adet, satılan adetten hesaplanır."),
("Sayım düzeltmesinde boş kutu stoğu sıfırlıyor","Yalnız m² yazarsan kg sıfırlanıyor. İki kutu da boşken kaydedersen bütün stok 0 oluyor.","Boş kutu “değişmesin” demek olur, ikisi de boşsa kaydetmez."),
("İptal edilen iş geri açılınca stok eksiye düşüyor","İptalde dönen malzeme bu arada satılmışsa, iş geri açılınca stok −3 m² oldu. Uyarı çıkmadı.","Stok yetmiyorsa uyarır ve açmaz."),
("Üretimdeyken tamir açılan sipariş hiç bitmiyor","Halı tamirden önce biterse sipariş sonsuza kadar “Üretimde” kalıyor, hiçbir istasyonda da görünmüyor.","İş ya da tamir bitince siparişin durumu yeniden hesaplanır."),
("Yanlış açılan tamir iptal edilince sipariş kilitleniyor","Sipariş “Tamirde” kalıyor. Sen bile sevk ya da iptal edemiyorsun. Çıkışı: yeni tamir açıp bitirmek ya da Düzeltmeler'den geri açmak.","Tamir işi iptal olunca tamir kapanır, sipariş eski durumuna döner."),
("İş iptal edilince halı ortadan kayboluyor","Sipariş “Üretimde” yazıyor ama hiçbir istasyonda halı yok ve kimse uyarılmıyor.","“Bu siparişte halı işsiz kaldı” uyarısı ve yeniden iş açma."),
("Tasarla'da 163×235 gibi ölçü sipariş edilemiyor","5'in katı olmayan ölçüde ekran “Üretilebilir” diyor ama “Siparişi gönder” hiçbir şey yapmıyor, neden de yazmıyor. Bayi siparişi gitti sanabilir.","1 cm adımla her ölçü kabul edilir, yanlış ölçüde sebebi yazar."),
("Kesim listesi siparişteki öbür ölçüleri göstermiyor","Bayi Tasarla'dan birkaç ölçü isterse kesim listesi ve lazer dosyasında yalnız ilk ölçü var. Ofis ölçüyü değiştirirse liste yine eski ölçüde kalıyor. Yanlış kesim tehlikesi.","Liste ve lazer dosyası ölçüleri siparişten alır, her ölçü ayrı yazılır."),
("Bayinin bildirimi hiç açılmıyor","Bayi “bildirimleri aç”a basınca “açık” yazıyor ama kayıt oluşmuyor, telefonuna bildirim gitmez. Android ve tarayıcı için geçerli; iPhone uygulamasında bildirim zaten henüz yok.","Kayıt izni açılır, olmazsa ekranda söyler."),
("Raporda fire çok yüksek görünüyor","3 halılık işte halılar ayrı ayrı bitince bütün malzeme ilk halıya yazılıyor: gerçek fire 1,56 m² iken 8,92 m² çıkıyor.","Malzeme halılara paylaştırılır."),
("Başka istasyonun ekranından başlatınca iş yanlış yere yazılıyor","Lazer 1 hesabıyla Lazer 2 ekranında Başlat'a basınca “Lazer kesim 1” seçili geliyor.","Hangi ekrandan basıldıysa o istasyon seçili gelir."),
]))
B.append(("B. Öbür hatalar","Daha seyrek ya da etkisi daha küçük. Ajanlar deneyerek gösterdi. Yanında ✔ olanları ben de denedim.",[
("Yuvarlak ve oval halı atölyeye yazıyla geçmiyor","Yuvarlak Ø185, istasyonda ve formda “185×185” yazıyor. Kare kesilebilir.","Yazıya “yuvarlak Ø185” ya da “oval” eklenir."),
("Oval halının şekli iki yerde farklı","3B'de tam oval, kesimde kenarları düz oval. Alan farkı %8–20.","Atölyenin kestiği şekil hangisiyse iki yerde o çizilir. Bunu sana soracağım."),
("Ölçü denetimi yok ✔","Tekli siparişte 99999×99999 da, metre yazılan 1,60×2,30 da kaydoluyor. Lazerde boya 2,6 yazılınca halı 0,04 m² sayılıyor.","“Santimetre yazın” uyarısı ve üst sınır."),
("Bitmiş siparişin sevki geri alınınca “Üretimde” oluyor ✔","“Tamamlandı” olması gerekir. Toplu siparişte ise toplu kart “Sevk edildi”de kalıyor.","Durum yeniden hesaplanır."),
("Para birimi değişince alınan para da değişiyor ✔","100 $ alınmışken sipariş TL yapılınca “100 TL” oluyor.","Ödeme varken para birimi değişmez."),
("Türkçe harfli arama ve müşteri adı ✔","“çınar” yazınca “Çınar” çıkmıyor. “DENİZ DEKORASYON”, “Deniz Dekorasyon” varken ikinci müşteri olarak açılıyor.","Büyük, küçük ve Türkçe harf farkı kalkar."),
("Tekli siparişte fazla alınan para söylenmiyor","Tutar, alınan ödemenin altına inerse uyarı yok (toplu siparişte var).","Aynı uyarı eklenir."),
("Uzun duyuruda bağlantı kesiliyor","Yaklaşık 1000 harften uzun duyuruda düğme ve PDF bağlantısı bayinin mesajında çıkmıyor.","Bağlantı hep korunur."),
("Onaylanmayan sipariş bayinin ekranından siliniyor","Bayi siparişine ne olduğunu ancak mesajlarında bulabiliyor. “Onaylanmadı” Düzeltmeler'e de yazılmıyor, geri açılamıyor.","Bir süre “Onaylanmadı” diye nedeniyle görünür, geri açılabilir."),
("Hesabını silen bayinin vitrini açık kalıyor","Müşteri istek gönderip “ulaştı” yazısını görüyor, okuyan yok.","Vitrin de kapanır."),
("Kenar istasyonu yanlış kalabiliyor","Yanlış istasyonda başlatıp geri alınca iş doğru istasyondan kayboluyor. Kenar dikişinde açılan tamir de yeni halının kenarını değiştiriyor.","Geri alınca eski hâline döner, tamir kenarı değiştirmez."),
("Biten siparişe ikinci kez tamir açılınca durum bozulabiliyor","Üretimdeyken de tamir görmüşse sipariş “Üretimde”ye dönüyor. İptal edilen siparişin tamiri de “Açık” kalıyor.","A bölümündeki tamir düzeltmesiyle kapanır."),
("Stokta başka küçük hatalar","Etiketle açılan işte başlatmayı geri alınca malzeme dönmüyor, aynı etiketle yeniden başlatınca hata sayfası çıkıyor. Rono gibi toplu malda adet yazılırsa satış yanlış düşüyor. Excel'den stok yüklemede ölçü çevrilmiyor ve kayıtlar çoğalabiliyor.","Her biri küçük düzeltme."),
("Kolay Sipariş'te fotoğraf düşüyor","Bayi ölçüyü unutursa uyarı çıkıyor ama seçtiği fotoğraf kayboluyor. Fark etmeden fotoğrafsız gönderiyor.","Fotoğraf saklanır."),
("Süresi geçen “evinde gör” bağlantısı","İki günden eskiyse “süresi doldu” sayfası yerine boş “bulunamadı” sayfası çıkıyor.","Anlaşılır Türkçe sayfa çıkar."),
("Saçma giriş yazılınca hata sayfası","Para ya da ölçü kutusuna sayı yerine “nan” yazmak, yardımcı malzemeye 0 girmek hata sayfası açıyor. Çok büyük rulo ölçüsü stok sayfalarını kilitliyor.","Kutular bunları kabul etmez."),
]))
B.append(("C. Mantıksız yerler","Hata değil ama kafa karıştırıyor.",[
("Sipariş formunun yolu zor","Bugün senin de bulamadığın şey. Tekli siparişte form düğmesi Ödeme kutusunun içinde ve tutar yazılmadan görünmüyor, nedeni de yazmıyor. Onay ekranında birbirine benzeyen iki form düğmesi var.","Form düğmesi toplu siparişteki gibi sayfanın üstüne alınır. Tutar yoksa “önce fiyat yaz” der. İki düğmenin adı ayrılır."),
("Telefonda toplu onaylarken toplam görünmüyor","Fiyat kutusu ve toplam sağda ekran dışında kalıyor, onay kutusunda da toplam yazmıyor.","Onay kutusunun üstüne toplam yazılır."),
("Sevkte eksik uyarılar","Toplunun tek halısı sevk edilirken “ödeme eksik” denmiyor. Açık tamiri olan sipariş uyarısız sevk ediliyor.","İki uyarı eklenir."),
("Lazere girmemiş halı Biye'de bitebiliyor","Halı hiç kesilmeden “Tamamlandı” olabiliyor.","“Önceki istasyon yapılmadı” diye sorar."),
("Panodaki iki cümle birbirini yalanlıyor","“Geçiş dönemi” ile “Stok okutma” yazıları ters şeyler söylüyor.","Tek açık cümle olur."),
("Pano ile rapor farklı kişiyi yazıyor","Aynı işi pano bitirene, rapor başlatana yazıyor.","İkisi de bitirene yazar."),
("Bayi gözündeyken Hesabım seni çıkarıyor","Hesabım ve vitrin düğmesi kendi hesabına götürüyor, sarı şerit kayboluyor.","Bayi gözünde bu düğmeler gizlenir."),
("Geri tuşu bütün tasarımı kapatıyor","Tasarla'da küçük pencereyi kapatmak için telefonun geri tuşuna basınca bütün tasarım gidiyor.","Geri tuşu önce pencereyi kapatır."),
("Siparişe çevrilen müşteri isteği listede kalıyor","Bayi aynı isteği ikinci kez siparişe çevirebilir.","“Siparişe çevrildi” yazar."),
("Paketlerde “Resim yüklenecek” yazısı","Deneme kopyasında her satırda var. Canlıda resimleri yüklediysen çıkmaz.","Resim yoksa katalogdan bir resim gelir ya da kutu gizlenir."),
("Fason ve yardımcı malzeme","40 m² gönderilip 999 m² teslim alınabiliyor. Yardımcı malzeme eksiye düşebiliyor. Yanlış stok girişi geri alınamıyor.","Uyarı ve yönetici için geri alma."),
]))
B.append(("D. Fazla ya da yorucu yerler","“Her yerde çok düğme istemiyorum” demiştin, buna göre baktık.",[
("Bayi ana sayfası çok kalabalık","Sipariş vermek için 7, Tasarla için 4 ayrı yol var. Toplam 93 düğme ve bağlantı.","Üstte üç yol kalır: Kolay Sipariş, Katalogdan seç, Toplu sipariş."),
("Lazer bitirme sayfası uzun","14 isteğe bağlı kutu, telefonda yaklaşık 3 ekran.","Yalnız gerekli kutular açık, gerisi “Diğer bilgiler” altında."),
("Telefonda ilk işin Başlat düğmesi görünmüyor","İstasyon ekranında önce aşağı kaydırmak gerekiyor.","Üst kısım küçülür."),
("Pano telefonda 7 ekran","Üstteki üç büyük düğme menüdekilerin aynısı.","O düğmeler telefonda ve ofiste kalkar."),
("Yeni sipariş 17 alan","Hazır ölçü düğmesi yok. “Her ölçü için ayrı iş açılır” yazısı da eski, artık doğru değil.","Hazır ölçüler (80×150, 160×230…) eklenir, az kullanılanlar kapalı gelir, yazı düzelir."),
("Tamirde sipariş numarası uzun yazılıyor","“88” kabul edilmiyor, “SP-2026-0088” gerekiyor.","Kısa numara yeter."),
("İş sayfasında gereksiz tablo","Hep 0 yazan kg sütunları ve deri tabaklamayla ilgili eski not.","Kaldırılır."),
("Hesaplar ve Raporlar telefonda sağdan kesik","Hesaplar'da satırın düğmesi görünmüyor.","Telefonda kart gibi alt alta dizilir."),
("Aynı bordürün iki adı var","Bir yerde “Dış / İç”, bir yerde “1. / 2.” bordür.","Her yerde Dış / İç."),
("Müşteri vitrini çok uzun","170 halı tek sayfada, yüzen düğmeler halının düğmesini örtüyor.","Seri düğmeleri eklenir, düğmeler tek sıraya iner."),
("Kullanılmayan eski kürk stüdyosu","Menüde yok, sipariş de gönderemiyor.","Kaldırılır (onayınla)."),
]))
n=0; g=[]
for ad,acik,l in B:
    g.append(f"<h2>{ad} <small>({len(l)})</small></h2><p class=s>{html.escape(acik)}</p>")
    for b,o,c in l:
        n+=1; g.append(f"<div class=b><b class=n>{n}</b><div><h3>{html.escape(b)}</h3><p>{html.escape(o)}</p><p class=c><b>Öneri:</b> {html.escape(c)}</p></div></div>")
a=[len(x[2]) for x in B]
H=f"""<!doctype html><html lang=tr><meta charset=utf-8><title>Program denetimi</title><style>
@page{{size:A4;margin:15mm 15mm 14mm}} body{{font:11pt/1.42 'Segoe UI',sans-serif;color:#1e1b18;margin:0}} h1{{font:600 25pt Georgia,serif;margin:0}} .ust{{background:#1e1b18;color:#f3ece4;padding:16px 20px;border-radius:10px}} .ust p{{margin:4px 0 0;color:#d9b870}}
h2{{font:600 16pt Georgia,serif;color:#8a6a2c;border-bottom:2px solid #b8924a;margin:20px 0 4px;break-after:avoid}} h2 small{{font-size:11pt;color:#7a6e62}} .s{{color:#6b6056;margin:4px 0 8px;break-after:avoid}}
.b{{display:flex;gap:11px;padding:7px 0;border-bottom:1px solid #e9dfd3;break-inside:avoid}} .n{{flex:0 0 28px;height:28px;line-height:28px;text-align:center;background:#1e1b18;color:#e6c987;border-radius:50%;font-size:10.5pt}} h3{{font-size:11.5pt;margin:3px 0 1px}} .b p{{margin:0}} .c{{color:#5b4a26}}
.k{{background:#fbf6ea;border:1px solid #e2cf9f;border-radius:10px;padding:10px 14px;margin:12px 0;break-inside:avoid}} .k h3{{margin:0 0 4px}} ul,ol{{margin:4px 0;padding-left:20px}} li{{margin:3px 0}} table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #e9dfd3;padding:6px 8px;text-align:left;vertical-align:top}}</style>
<div class=ust><h1>Program denetimi</h1><p>Bienna Fur Üretim Takip · 30 Aralık 2026</p></div>
<div class=k><h3>Kısaca</h3>Program genel olarak sağlam: günlük siparişin girişi, istasyonlardan geçişi, sevki ve yetkiler doğru çalışıyor. Ama düzeltilmesi gereken gerçek hatalar var. <b>{a[0]} önemli hata, {a[1]} küçük hata, {a[2]} mantıksız yer ve {a[3]} fazla ya da yorucu yer</b> bulduk. Denetim uydurma kayıtlarla yapıldı, programda hiçbir şey değiştirilmedi.</div>
<div class=k><h3>Düzeltilene kadar dikkat et</h3><ul>
<li>Fiyatlı siparişte ölçü ya da adet değiştirirsen <b>tutarı da yeniden yaz</b>, sonra formu gönder.</li>
<li>Fiyat ve ön ödemeyi noktasız yaz: <b>1000</b> (1.000 değil).</li>
<li>Uygulama hesabı olmayan müşteriye formu WhatsApp'tan <b>kendin</b> gönder.</li>
<li>Stok sayımında m² ve kg kutularının <b>ikisini de</b> doldur.</li>
<li>Yanlış açılan tamiri iptal etme, istasyonda <b>bitir</b>.</li>
<li>Tasarla'dan gelen siparişte birden çok ölçü varsa ya da ölçüyü değiştirdiysen <b>kesim listesine güvenme</b>, ölçüyü siparişten al.</li></ul></div>
{''.join(g)}
<h2>Sağlam çıkanlar</h2><ul><li>7 halı türü ilk istasyondan sona kadar yürütüldü, adet bölünerek de: halı kaybolmadı, iki yerde görünmedi.</li><li>Toplu sipariş indirimi, paket, kısmi ödeme ve satır iptali hesapları doğru.</li><li>Halı toplamları pano, rapor ve Excel'de aynı.</li><li>1 numaradaki fotoğraf açığı ve küçük bir benzeri (tamir fotoğrafları) dışında bayi başka bayinin siparişini, formunu ya da mesajını göremiyor; stoğu ve ofis sayfalarını açamıyor. Tablet hesapları da para ve sipariş sayfalarına giremiyor.</li><li>203 modelin hepsinde çizim ve 3B açılıyor. Denenen 8 ölçüde evinde gör dosyasının ölçüsü birebir doğru.</li><li>Bayi gözünde verilen sipariş doğru bayiye yazılıyor.</li></ul>
<h2>Bakamadıklarımız</h2><ul><li>Gerçek telefonda evinde gör kamerası, iPhone uygulaması ve gerçek bildirim.</li><li>Etiket yazıcısı, kamerayla QR okutma, lazer programında dosya açma.</li><li>Canlıdaki gerçek kayıtlar. Bu hataların daha önce hangi siparişi ya da stoğu etkilediğine bakmadık.</li></ul>
<h2>Önerdiğim sıra</h2><table><tr><th>Paket</th><th>İçinde ne var</th></tr>
<tr><td><b>1. Önemli hatalar</b></td><td>A bölümünün tamamı (1–{a[0]}) ve form düğmesinin üste alınması ({a[0]+a[1]+1}).</td></tr>
<tr><td><b>2. Öbür hatalar</b></td><td>B bölümü ({a[0]+1}–{a[0]+a[1]}).</td></tr>
<tr><td><b>3. Sadeleştirme</b></td><td>C ve D bölümleri. Kaldırılacak her düğmeyi önce sana gösteririm.</td></tr></table>
</html>"""
open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"rapor.html"),"w",encoding="utf-8").write(H); print(a,n)
