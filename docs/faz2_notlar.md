# Faz 2 notlari: oracle sistem

## Strateji (`slide_pinch`)
Durum makinesi: **It (kaydirma) -> Hizalan -> Sok -> Kapat -> Kaldir -> Tut** (+ `retreat` guvenlik durumu).
1. **It:** Kapali parmaklarla (el asagi) nesnenin arkasindan +y'ye, masa kenarina dogru yavasca itilir. Nesne
   kenardan >=1.4 cm tasinca durulur (agirlik merkezi kenarin >=2 mm icinde kalir; tasarsa `com_past_edge`).
2. **Hizalan:** El masa kenarinin disina cikar, `R_DOWN -> R_MID -> R_PINCH` (iki asamali, once dikey eksende 90 derece,
   sonra pitch) yatay yonelime doner; el tabandan hedefe radyal yonde yawlanir.
3. **Sok / Kapat:** Acik parmaklar (biri nesnenin ustunde, biri altinda) -y yonunde tasan seride sokulur, kapatilir.
4. **Kaldir / Tut:** 2 cm disari, sonra 12 cm yukari; nesne 2 s havada kalirsa basari.

## Neden robot taban konumu degisti? (`configs/oracle.yaml`)
Robosuite varsayilani (taban z=0.912, masanin 0.11 m ustunde) bu yatay kavrama pozuna ulasamiyor: Panda'nin 5. eklemi
+-2.9 rad limitine dayaniyor ve dogrudan donusler bilegi ters cevirip `link6`'yi kaide ile carpistiriyor.
Panda'nin yatay (-y'ye bakan, parmaklari dikey kapanan) kavramasi icin TCP'nin tabandan >= ~0.55 m yukarida olmasi
gerekiyor. Cozum: robot masanin +y kenarinin karsisinda, masadan 0.58 m asagida (z=0.22) monte edilir; baslangic eklem
acilari `home_q` ile verilir. Faz 1 testleri varsayilan (eski) yerlesimi kullanmaya devam eder.

## Guvenlik katmani
Robot-masa temas kuvveti > `f_table_max` (40 N) veya nesne disindaki herhangi bir robot temasi > `f_link_max` (80 N)
-> `retreat` (gripper'i ac, 10 cm yuksel) ve bolum `safety:<neden>` ile biter.

## Eksikler / kapsam
- **Egme primitifi yazilmadi.** Kaydirma + yatay kavrama 2/5/10 mm'de yeterli oldu; egme icin ihtiyac dogarsa Faz 6'da
  (hata duzeltme tablosu) eklenir.
- Basari orani her kalinlikta olculdu (`results/faz2_oracle.json`, 30 tohum, %95 Wilson araligi). Basarisizlik nedenleri:
  `close` (kavrama bos), `hold` (nesne dustu), `pusher_passed_object` (2 mm disk ustunden gecti).
- Itme mesafesi sinirli: kol erisimi nedeniyle nesne kenara en fazla ~9 cm baslangic mesafesinde (`edge_dist_range`).
