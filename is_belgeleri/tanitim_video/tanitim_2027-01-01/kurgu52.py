"""52. iş: 2 dakikalık tanıtım kurgusu (120 sn, müzik 120 vuruş → kesmeler tam/yarım saniyede)."""
A=(226,186,112); K=(250,245,236); C7='cormorant-700.ttf'; CI='cormorant-500i.ttf'; J4='jakarta-400.ttf'; J6='jakarta-600.ttf'
def ad(ust,alt,b=118): return ((ust,J6,34,A,10,0),(alt,C7,b,K,1,4)) if ust else ((alt,C7,b+8,K,1,30),)
def V(t0,t1,k,a=0,h=1,z=(1,1),c=(.5,.5),**e): return dict(t0=t0,t1=t1,k=k,a=a,h=h,z=z,c=c,**e)
def F(t0,t1,foto,v0,v1,**e): return dict(t0=t0,t1=t1,foto=foto,v0=v0,v1=v1,**e)     # v = (x orta, y orta, yükseklik) oran
SUNUCU=dict(bul=9); G=.25
SAHNE=[
 V(0,8,'cDENIZ',.12,1,(1,1.03)),
 V(8,12.25,'st_4380',2.3,.25,(1.12,1.18),bul=9,kisi=('K4',.25,1.32,.5,170),gec=.3),
 V(12.25,17.08,'cC',0,1,(1,1)),
 V(17.08,20,'cC',6.6,0,(1.0,1.09),(.5,.62)),   # halı durur, kamera yavaşça yaklaşır (yana kayınca kavisli kenar dalgalanıyor gibiydi)
 F(20,23,'rono',(.46,.5,1),(.5,.62,.72),gec=.4),
 V(23,31,'st_4379',4.0,.2,(1.15,1.2),(.4,.4),bul=16,serit=['Y1','RNO-025','Y2','RNO-026','RNO-022','RNO-027','RNO-019','RNO-028'],adim=1,gec=.3),
 dict(t0=31,t1=36,duvar=['RNO-014','RNO-020','RNO-033','RNO-018','RNO-024','RNO-017','RNO-023','RNO-030','RNO-016','RNO-015','RNO-021','RNO-025','RNO-032','RNO-019','RNO-026'],gec=.3),
 V(36,44,'cB',0,1,(1,1)),
 V(44,47,'st_4380',.2,1.6,(1.03,1.09)),
 V(47,52,'cMAVI',.4,1.62,(1,1.02)),
 F(52,55,'denizaslani',(.36,.5,1),(.6,.56,.88),gec=.3),
 V(55,60,'st_4380',9.6,.25,(1.15,1.2),(.5,.5),bul=16,serit=['FDA-640','FDA-642','FDA-646','FDA-651','FDA-643','FDA-641','FDA-652','FDA-647','FDA-637','FDA-649'],adim=.5,gec=.2),
 V(60,65.5,'cA1',0,1,(1,1.0)),
 V(65.5,68,'cA',5.67,1,(1,1.02)),
 V(68,73,'cFLAM',2.9,1.0,(1,1.0)),
 F(73,76,'etali',(.35,.5,1),(.62,.55,.9)),
 F(76,79,'bienca',(.64,.5,1),(.38,.55,.9)),
 F(79,81,'ipekpelus',(.4,.5,1),(.55,.55,.9)),
 F(81,83,'toskana',(.62,.5,1),(.45,.57,.86)),
 F(83,85,'danapatchwork',(.47,.5,1),(.5,.58,.84)),
 F(85,87,'hamteks',(.47,.5,1),(.5,.62,.76)),
 F(87,89,'fox',(.4,.5,1),(.58,.57,.86)),
 V(89,97,'cRONO',.05,1,(1,1)),
 V(97,101,'st_4382',1.0,.2,(1.12,1.18),(.5,.35),bul=9,kisi=('K13',5.42,1.32,.5,170)),
 V(101,105,'cRONO',8.3,1,(1,1)),
 V(105,110,'st_4380',13.2,.3,(1.14,1.2),bul=14,ekranlar=['01_showroom','02_studyo','03_model'],adim=1.55,yazi=[(150,.15,(('BIENNA FUR UYGULAMASI',J6,36,A,7,0),)),(208,.25,(('Halını tasarla, odanda gör',C7,84,K,0,0),)),(1650,.9,(('www.biennafur.com',J4,34,K,1,0),))],dugme=[('App Store',320),('Google Play',760)],dy=1518),
 V(110,112,'x4382',0,1,(1.04,1.08)),
 V(112,114,'x4381',0,1,(1.12,1.38),(.5,.42)),
 V(114,116.4,'st_4381',1.2,.6,(1.10,1.16),(.45,.45),bul=9,kisi=('K4',9.99,1.32,.5,170)),
 V(116.4,120,'st_4380',12.6,.3,(1.12,1.2),bul=14,kart=[(850,(('Fuarda buluşalım',CI,74,A,0,0),)),(960,(('6–9 Ocak 2027',C7,124,K,0,0),)),(1135,(('—',None,190,A,0,0),('ICFE 2027',J6,62,K,9,30),('İstanbul Fuar Merkezi · 2. Hol',J4,42,A,0,26))),(1440,(('www.biennafur.com',J4,34,K,1,0),))]),
]
YAZI=[(1590,.6,3.9,(('EVİNİZE ÖZEL ZANAAT',J6,36,A,8,0),('Doğal deri & kürk',C7,112,K,0,4))),
 (1590,4.3,8,(('BIENNA FUR',J6,36,A,9,0),('Yeni koleksiyon',C7,122,K,0,4))),
 (1430,17.1,20,ad('KREM · KAHVE','Dalgalı form')),
 (1590,20.1,23,ad('YENİ MODELLER','Rono')),(1430,23.05,36,ad('YENİ MODELLER','Rono')),
 (1430,40.6,44,ad('EL İŞÇİLİĞİ BORDÜR','Derin lacivert')),
 (1430,44.1,52,ad('','Mariana')),(1590,52.05,55,ad('','Mariana')),(1430,55.05,60,ad('YENİ MODELLER','Mariana')),
 (1430,65.6,68,ad('SİYAH · KAHVE · HARDAL','Zikzak geçiş')),
 (1430,69.3,73,ad('DOĞAL DERİ','Tutkulu kırmızı')),
 (1590,73.05,76,ad('','Etali')),(1590,76.05,79,ad('','Bienca')),(1590,79.05,81,ad('','İpek Peluş')),(1590,81.05,83,ad('','Toskana')),(1590,83.05,85,ad('','Dana Patchwork')),(1590,85.05,87,ad('','Hamteks')),(1590,87.05,89,ad('','Fox')),
 (1430,110.1,112,(('6–9 OCAK 2027',J6,40,A,8,0),('İstanbul Fuar Merkezi',C7,100,K,0,4))),
 (1430,112.05,114,(('ICFE 2027',J6,44,A,9,0),('2. Hol',C7,130,K,0,4)))]
