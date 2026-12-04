# manage.py shell -c "exec(open('.../onceson.py').read())" ; ÇIKIS ortam değişkeni = klasör
import os, io
from uretim import parcali, parcali_gorsel, hali_gorsel, tasarim_cizim
C = os.environ['CIKIS']; os.makedirs(C, exist_ok=True)
desenler = tuple(hali_gorsel.desen_bilgisi())
def suni(ad, kod, **deg):
    v = parcali.hazir_degerler(kod); hm = deg.pop('hepsi', None)
    if hm:
        for i in range(1, 5):
            if v.get(f'h{i}_tur') and f'h{i}_malzeme' in v: v[f'h{i}_malzeme'] = hm
    v.update(deg); v = parcali.temizle(v, desenler)
    open(f'{C}/{ad}.jpg', 'wb').write(parcali_gorsel.jpeg(v, 700))
def kurk(ad, kod, **deg):
    v = tasarim_cizim.hazir_degerler(kod); v.update(deg); v = tasarim_cizim.temizle(v, desenler)
    open(f'{C}/{ad}.jpg', 'wb').write(hali_gorsel.jpeg(v, 700))
suni('R1_RNO-004_RN03_RN06', 'RNO-004', zemin='krem_keten', hepsi='kahve_keten')
suni('R2_RNO-010_RN07_RN04', 'RNO-010', zemin='beyaz_keten', hepsi='antrasit_keten')
suni('R3_RNO-012_RN01_RN02', 'RNO-012', zemin='acik_gri_keten', hepsi='gri_keten')
suni('R4_RNO-011_RN05_RN03', 'RNO-011', zemin='vizon_keten', hepsi='krem_keten')
suni('B1_BNA-019_BN04_altin', 'BNA-019', zemin='bienca_bn04', kenar_renk='altin', hepsi='altin')
suni('B2_BNA-018_BN04_gumus', 'BNA-018', zemin='bienca_bn04', kenar_renk='gumus', hepsi='gumus')
suni('P1_IPS-476_pelus_siyah', 'IPS-476', zemin='pelus_siyah')
kurk('K1_TOS-035_kahve', 'TOS-035'); kurk('K2_TOS-050_tilki', 'TOS-050'); kurk('K3_LTS-003_vizon', 'LTS-003')
if os.environ.get('YENI'):
    kurk('N1_TOS-050_taba', 'TOS-050', zemin='taba_kurk', halka_zemin='taba_kurk')
    kurk('N2_LTS-003_bej', 'LTS-003', zemin='bej_kurk', halka_zemin='bej_kurk')
print('tamam', sorted(os.listdir(C)))
