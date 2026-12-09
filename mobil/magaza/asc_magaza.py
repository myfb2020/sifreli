"""App Store Connect mağaza sayfasını doldurur (Codemagic'te çalışır).

Ne yapar: Türkçe açıklama, tanıtım metni, anahtar kelimeler, destek adresi,
telif yazısı, alt başlık, gizlilik adresi, kategori ve ekran görüntüleri
(iPhone 6,9" + iPad 13"). Yaş derecelendirmesi, Uygulama Gizliliği,
inceleme bilgileri (iletişim + demo hesap) ve dağıtım biçimi elle yapılır.

Anahtar: Codemagic'teki 'Bienna Fur ASC' entegrasyonu ortam değişkenleri
APP_STORE_CONNECT_PRIVATE_KEY / _KEY_IDENTIFIER / _ISSUER_ID.
Birden çok kez çalıştırılabilir: ekran görüntüleri silinip yeniden yüklenir.
"""
import glob
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

import jwt  # PyJWT

API = 'https://api.appstoreconnect.apple.com/v1'
PAKET = 'com.biennafur.uygulama'
DIL = 'tr'
KOK = os.path.dirname(os.path.abspath(__file__))

METIN = {
    'promotionalText': (
        'Bienna Fur bayileri için: halıyı müşterinizle birlikte tasarlayın, telefon kamerasıyla '
        'odada gerçek ölçüsünde gösterin, siparişinizi adım adım izleyin.'),
    'description': """Bienna Fur, deri, kürk ve suni deri halı üreten Bienna Fur atölyesinin bayileri ve ekibi için hazırlanmış uygulamadır.

SHOWROOM – HALINI TASARLA
• Zemin, bordür, desen ve ölçüyü müşterinizle birlikte seçin; halı anında çizilir.
• Gün ışığı ile akşam salon ışığı arasında geçiş yapın.
• Beğenilen halıları "Seçimim"e alın, sonra tek dokunuşla siparişe çevirin.

ODAMDA GÖR
• Halıyı telefonunuzun kamerasıyla odanın zemininde, gerçek ölçüsünde görün.
• Müşterinize süreli bir bağlantı gönderin; giriş yapmadan kendi evinde denesin.

KATALOG VE SİPARİŞ
• Rono, Bienca, İpek Peluş, Peluche ve deri/kürk koleksiyonları.
• Gerçek kartela renkleriyle renk seçimi, birden çok ölçü, fotoğraf ekleme.

SİPARİŞLERİM
• Onay, lazer, dikiş, kenar ve sevk adımlarını canlı izleyin.
• Atölyeye siparişin üstünden mesaj yazın.

Uygulamayı kullanmak için Bienna Fur'un açtığı bir bayi hesabı gerekir. Hesap açmak için: uygulama@biennafur.com""",
    'keywords': 'halı,deri halı,kürk halı,suni deri,tasarım,dekorasyon,AR,odamda gör,bayi,sipariş',
    'supportUrl': 'https://uretim.biennafur.com/gizlilik/',
}
TELIF = '2026 Bienna Halı Dekorasyon Ltd. Şti.'
ALT_BASLIK = 'Halını tasarla, odanda gör'
GIZLILIK = 'https://uretim.biennafur.com/gizlilik/'
KATEGORI = ('SHOPPING', 'LIFESTYLE')
EKRANLAR = {  # Apple ekran türü → klasör
    'APP_IPHONE_67': 'ekran/iphone_69',          # 6,9" (1320×2868)
    'APP_IPAD_PRO_3GEN_129': 'ekran/ipad_13',    # 13" (2064×2752)
}


def _ozel_anahtar(deger):
    """Codemagic anahtarı farklı biçimlerde verebilir: düz PEM, satır sonları '\\n' ya da boşluk,
    '@file:yol', '@env:AD', dosya yolu ya da başlıksız base64. Hepsini düzgün PEM'e çevirir.
    Anahtarın kendisi ekrana yazılmaz, yalnız biçimi."""
    import re
    d = deger.strip().strip('"').strip("'")
    kaynak = 'metin'
    if d.startswith('@file:'):
        d, kaynak = open(os.path.expanduser(d[6:])).read(), 'dosya'
    elif d.startswith('@env:'):
        d, kaynak = os.environ.get(d[5:], ''), 'başka değişken'
    elif len(d) < 300 and os.path.isfile(os.path.expanduser(d)):
        d, kaynak = open(os.path.expanduser(d)).read(), 'dosya yolu'
    d = d.replace('\\n', '\n').replace('\\r', '')
    m = re.search(r'-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----', d, re.S)
    tur, govde = (m.group(1), m.group(2)) if m else ('PRIVATE KEY', d)
    govde = re.sub(r'[^A-Za-z0-9+/=]', '', govde)
    print(f'Anahtar biçimi: {kaynak}, {"başlıklı" if m else "başlıksız"}, {tur}, gövde {len(govde)} harf')
    satirlar = '\n'.join(govde[i:i + 64] for i in range(0, len(govde), 64))
    return f'-----BEGIN {tur}-----\n{satirlar}\n-----END {tur}-----\n'


def _anahtar():
    eksik = [a for a in ('APP_STORE_CONNECT_PRIVATE_KEY', 'APP_STORE_CONNECT_KEY_IDENTIFIER',
                         'APP_STORE_CONNECT_ISSUER_ID') if not os.environ.get(a)]
    if eksik:
        sys.exit('HATA: Apple anahtarı ortamda yok (' + ', '.join(eksik) + '). '
                 'codemagic.yaml iş akışında integrations: app_store_connect satırı olmalı.')
    ozel = _ozel_anahtar(os.environ['APP_STORE_CONNECT_PRIVATE_KEY'])
    simdi = int(time.time())
    return jwt.encode({'iss': os.environ['APP_STORE_CONNECT_ISSUER_ID'], 'iat': simdi,
                       'exp': simdi + 1100, 'aud': 'appstoreconnect-v1'}, ozel, algorithm='ES256',
                      headers={'kid': os.environ['APP_STORE_CONNECT_KEY_IDENTIFIER'], 'typ': 'JWT'})


_JETON = {'deger': None, 'zaman': 0}


def istek(yontem, yol, govde=None):
    if time.time() - _JETON['zaman'] > 900:
        _JETON.update(deger=_anahtar(), zaman=time.time())
    adres = yol if yol.startswith('http') else API + yol
    veri = json.dumps(govde).encode() if govde is not None else None
    r = urllib.request.Request(adres, data=veri, method=yontem, headers={
        'Authorization': 'Bearer ' + _JETON['deger'], 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=120) as y:
            icerik = y.read()
            return json.loads(icerik) if icerik else {}
    except urllib.error.HTTPError as h:
        ayrinti = h.read().decode(errors='replace')
        raise SystemExit(f'HATA {yontem} {yol}: {h.code}\n{ayrinti[:1500]}')


def bul(liste, kosul):
    return next((x for x in liste if kosul(x)), None)


def yukle_ekran(set_id, dosya):
    boyut = os.path.getsize(dosya)
    with open(dosya, 'rb') as f:
        icerik = f.read()
    ss = istek('POST', '/appScreenshots', {'data': {
        'type': 'appScreenshots',
        'attributes': {'fileName': os.path.basename(dosya), 'fileSize': boyut},
        'relationships': {'appScreenshotSet': {'data': {'type': 'appScreenshotSets', 'id': set_id}}}}})['data']
    for op in ss['attributes']['uploadOperations']:
        parca = icerik[op['offset']:op['offset'] + op['length']]
        basliklar = {b['name']: b['value'] for b in op.get('requestHeaders') or []}
        r = urllib.request.Request(op['url'], data=parca, method=op['method'], headers=basliklar)
        with urllib.request.urlopen(r, timeout=300) as y:
            y.read()
    istek('PATCH', f'/appScreenshots/{ss["id"]}', {'data': {
        'type': 'appScreenshots', 'id': ss['id'],
        'attributes': {'uploaded': True, 'sourceFileChecksum': hashlib.md5(icerik).hexdigest()}}})
    return ss['id']


def main():
    app = istek('GET', f'/apps?filter[bundleId]={PAKET}')['data']
    if not app:
        sys.exit(f'HATA: {PAKET} App Store Connect\'te bulunamadı.')
    app_id = app[0]['id']
    print('Uygulama:', app[0]['attributes'].get('name'), app_id)

    surumler = istek('GET', f'/apps/{app_id}/appStoreVersions?filter[platform]=IOS&limit=20')['data']
    surum = bul(surumler, lambda s: s['attributes'].get('appStoreState') in (
        'PREPARE_FOR_SUBMISSION', 'DEVELOPER_REJECTED', 'REJECTED', 'METADATA_REJECTED'))
    if not surum:
        sys.exit('HATA: düzenlenebilir sürüm yok (Prepare for Submission).')
    sid = surum['id']
    print('Sürüm:', surum['attributes'].get('versionString'), surum['attributes'].get('appStoreState'))
    istek('PATCH', f'/appStoreVersions/{sid}', {'data': {
        'type': 'appStoreVersions', 'id': sid, 'attributes': {'copyright': TELIF}}})
    print('✓ Telif')

    yereller = istek('GET', f'/appStoreVersions/{sid}/appStoreVersionLocalizations')['data']
    print('Diller:', [y['attributes']['locale'] for y in yereller])
    yer = bul(yereller, lambda y: y['attributes']['locale'].lower().startswith(DIL))
    if not yer:
        yer = istek('POST', '/appStoreVersionLocalizations', {'data': {
            'type': 'appStoreVersionLocalizations', 'attributes': dict(METIN, locale='tr'),
            'relationships': {'appStoreVersion': {'data': {'type': 'appStoreVersions', 'id': sid}}}}})['data']
    else:
        istek('PATCH', f'/appStoreVersionLocalizations/{yer["id"]}', {'data': {
            'type': 'appStoreVersionLocalizations', 'id': yer['id'], 'attributes': METIN}})
    print('✓ Açıklama, tanıtım metni, anahtar kelimeler, destek adresi')

    bilgiler = istek('GET', f'/apps/{app_id}/appInfos')['data']
    bilgi = bul(bilgiler, lambda b: b['attributes'].get('appStoreState', b['attributes'].get('state'))
                not in ('READY_FOR_SALE', 'READY_FOR_DISTRIBUTION', 'REPLACED_WITH_NEW_INFO')) or bilgiler[0]
    istek('PATCH', f'/appInfos/{bilgi["id"]}', {'data': {
        'type': 'appInfos', 'id': bilgi['id'], 'relationships': {
            'primaryCategory': {'data': {'type': 'appCategories', 'id': KATEGORI[0]}},
            'secondaryCategory': {'data': {'type': 'appCategories', 'id': KATEGORI[1]}}}}})
    print('✓ Kategori', KATEGORI)
    bil_yer = istek('GET', f'/appInfos/{bilgi["id"]}/appInfoLocalizations')['data']
    by = bul(bil_yer, lambda y: y['attributes']['locale'].lower().startswith(DIL))
    if by:
        istek('PATCH', f'/appInfoLocalizations/{by["id"]}', {'data': {
            'type': 'appInfoLocalizations', 'id': by['id'],
            'attributes': {'subtitle': ALT_BASLIK, 'privacyPolicyUrl': GIZLILIK}}})
        print('✓ Alt başlık + gizlilik adresi')
    else:
        print('! Türkçe uygulama bilgisi bulunamadı; alt başlık elle girilmeli.')

    setler = istek('GET', f'/appStoreVersionLocalizations/{yer["id"]}/appScreenshotSets')['data']
    for tur, klasor in EKRANLAR.items():
        dosyalar = sorted(glob.glob(os.path.join(KOK, klasor, '*.png')))
        st = bul(setler, lambda s: s['attributes']['screenshotDisplayType'] == tur)
        if not st:
            st = istek('POST', '/appScreenshotSets', {'data': {
                'type': 'appScreenshotSets', 'attributes': {'screenshotDisplayType': tur},
                'relationships': {'appStoreVersionLocalization': {'data': {
                    'type': 'appStoreVersionLocalizations', 'id': yer['id']}}}}})['data']
        for eski in istek('GET', f'/appScreenshotSets/{st["id"]}/appScreenshots')['data']:
            istek('DELETE', f'/appScreenshots/{eski["id"]}')
        for d in dosyalar:
            yukle_ekran(st['id'], d)
            print('  ↑', tur, os.path.basename(d))
        print(f'✓ {tur}: {len(dosyalar)} ekran görüntüsü')

    print('\nTAMAM. Elle kalanlar: Yaş derecelendirmesi, Uygulama Gizliliği, '
          'App Review Information (iletişim + demo hesap), Build seçimi, Fiyat/Ülke.')


if __name__ == '__main__':
    main()
