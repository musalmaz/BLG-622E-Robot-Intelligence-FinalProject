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

## Tasma hedefi: fixed ve adaptive (30 tohum, ayni tohumlar)

`control.overhang_mode=fixed` (1,4 cm) ve `adaptive` (hedef = 0,5 x merkezden uca mesafe, en az 1,0 cm,
en fazla merkezden uca mesafe - 2 mm). Sonuc: `results/faz2_fixed.json`, `results/faz2_adaptive.json`.

| Nesne | fixed | adaptive |
|---|---|---|
| kutu 2 mm | 29/30 | 28/30 |
| disk 2 mm | 26/30 | 28/30 |
| kutu 5 mm | 29/30 | 29/30 |
| disk 5 mm | 30/30 | 30/30 |
| kutu 10 mm | 27/30 | 25/30 |
| disk 10 mm | 30/30 | 30/30 |
| toplam | 171/180 | 170/180 |

Fark istatistiksel olarak anlamli degil (guven araliklari buyuk olcude ortusuyor). Adaptive, itici-gecme hatasini
(2 mm disk) azaltti ama ince kutuda (10 mm) kavrama kacirmayi artirdi (close hatasi 5, fixed'de 3).
Varsayilan `fixed` kaldi; adaptive ablasyon anahtari olarak duruyor. Frac/min ayari ayri bir tarama gerektirir.

### 100 tohumluk dogrulama (tohum 0-99, eslestirilmis)

| Nesne | fixed | adaptive | adaptive'in kurtardigi / fixed'in kurtardigi | McNemar p |
|---|---|---|---|---|
| disk 2 mm | 77/100 [68-84] | 85/100 [77-91] | 9 / 1 | 0.021 |
| kutu 10 mm | 90/100 [83-94] | 81/100 [72-87] | 2 / 11 | 0.022 |

Ince diskte adaptive daha iyi (hold hatasi 15 -> 7), kalin kutuda daha kotu (close hatasi 10 -> 19). 30 tohumluk
"fark yok" sonucu orneklem yetersizliginden. Ikisi nesneye gore ters etkili: tek bir hedef iki durumu da karsilamiyor.
Sonraki adim: overhang_min / overhang_frac taramasi (ozellikle kutuda min arttirmak: kutu y-yarisi ~2 cm, hedef ~1.0 cm kaliyor).
Varsayilan fixed kaldi.

## overhang_min x overhang_frac taramasi (adaptive, 100 tohum, seed0=0)

Sonuclar `results/sweep/s0_*.json`, betik `run_sweep.sh`. Basari %:

| nesne | min | frac 0.4 | frac 0.6 | frac 0.8 |
|---|---|---|---|---|
| disk 2 mm | 0.010 / 0.012 / 0.014 | 72 / 72 / 77 | 90 / 90 / 90 | 88 / 88 / 88 |
| kutu 10 mm | 0.010 / 0.012 / 0.014 | 100 / 99 / 90 | 59 / (cokti, 91 tohumda 51) / 58 | 5 / 5 / 5 |

Hata modlari (kutu 10 mm): frac 0.8 -> 58x `com_past_edge` + 37x `close` (3 min degerinde de ayni);
frac 0.6 (min 0.010) -> 16x `com_past_edge` + 25x `close`; frac 0.4 -> neredeyse hic hata yok.
`overhang_min` neredeyse etkisiz; sabit tek frac iki nesneyi birden cozmuyor (disk frac>=0.6, kutu frac=0.4).
`com_past_edge` itme dongusunde `s.pos[1] > edge_y - overhang_max_com` kosulundan geliyor: hedef tasma
(`best_pinch` ile olculen GARANTILI tasma) saglanmadan agirlik merkezi kenara varmis oluyor.
`close` hatasinin nedeni dogrulanmadi.

## ACIK GOZLEM (sonra incelenecek)
Kullanici gozlemi: kutuyu iterken kutunun YAW acisi degisiyor (donuyor); bu yuzden garantili tasma
(`best_pinch`) hedefe ulasmadan agirlik merkezi kenari asip kutu dusuyor. Yani `frac` buyudukce kutuda
com_past_edge artmasi, itme sirasindaki donmeyle aciklanabilir. Henuz dogrulanmadi; incelenecek:
itme sirasinda yaw(t) kaydi, itici temas noktasini (x) nesnenin agirlik merkezine hizalama, adim buyuklugu.
