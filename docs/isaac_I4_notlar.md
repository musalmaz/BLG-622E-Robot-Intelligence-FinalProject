# Isaac Sim I4 notu (ara durum): izleyici + kurtarma

Tarih: 2026-12-12. Yol haritası I4. **Tamamlanmadı**; aşağıdaki sorunlar ve kararlar bekliyor.

## Yapılan
- `isaac/closed_loop.py`: MuJoCo nihai sistemi (`configs/final.yaml`) Isaac ortamına taşındı (thinobj robosuite'e bağlı, kopyalandı):
  SGBM algı döngüde (yalnız MuJoCo'nun ölçtüğü yerlerde, %90 maske kuralı), it-bak-doğrula itme (en çok 4 yeniden itme),
  kural izleyici (`RULE_PARAMS` aynen), `ClosedLoopFSM` (geri çekil + yeniden it / aç + yeniden kavra, bütçe 2/4, 1 replan).
  Koşullar: `open_loop`, `no_recovery`, `fsm`, `rule`. Koşucu: `isaac/run_closed_loop.py` (jsonl, kaldığı yerden devam, video).
- Güvenlik kuvveti MuJoCo'ya uyduruldu: robot-masa kuvveti artık **yalnız normal bileşen** (önceden sürtünme dahil vektör boyu).
  Ayrıca **2 adım süreklilik** şartı (MuJoCo: 1): parmak uçları masaya değerken tek adımlık 42 N sıçramalar oluyordu.
- Video kaydı fiziği değiştirmiyor (I3 notu, `world.render()` düzeltmesi).

## Duman testi sonuçları (kural izleyici, SGBM, tohum 900000+)
- İlk koşu 2/12, düzeltmelerden sonra 4/12; 2 mm ince-itme kapatılınca 2 mm'de 2/8.
- Bulunan Isaac'e özgü sorunlar:
  1. **İnce nesne itme modu** (`thin_threshold` 2,5 mm): MuJoCo'da itici 2 mm nesnenin üstünden sürterek taşıyor (takip ofseti 7 mm).
     Isaac'te el ~1 mm sarkıyor, parmak ucu nesnenin kenarına çarpıp nesneyi masadan fırlatıyor. Kapatınca (`--cl thin_threshold=0`,
     2 mm de kenarından itilir) itme hedefe ulaşıyor (doğrulamada 20,9 mm).
  2. **İtmede masa kuvveti seçime duyarlı:** aynı tohumda, başlangıçtaki 15 adımlık bekleme (MuJoCo'daki "nesne yerleşsin") parmakların
     itmede açılıp açılmamasını değiştiriyor; parmaklar kapalı kalırsa masa normal kuvveti 30-47 N (eşik 40), açılırsa 18-20 N.
  3. **Kurtarmada hizalanma zaman aşımı:** kavrama kaybından sonra `open_and_back` + `align` 450 adımda bitmiyor, bütçe tükeniyor.
  4. Nesne kenardan düştükten sonra (`overshoot` yalnız işaretleniyor, MuJoCo'daki gibi) eski kestirimle itme tekrarlanıyor,
     bölüm 2400 adıma kadar sürüyor (sonuç yine başarısız, yalnız zaman kaybı).
  5. Düz olmayan FlatLab nesneleri (Disk2, Disk3) itmede kenardan düşüyor.

## Engel: öğrenilmiş izleyici (GRU)
- MuJoCo'da eğitilmiş ağırlık (`data/monitor/gru_sgbm.pt`) bu makinede yok (`data/` git'te değil). MuJoCo burada çalıştırılmadığı
  için yeniden üretilemiyor. **"GRU sıfır atış" koşulu için dosyanın bu makineye kopyalanması gerekiyor.**
- "GRU Isaac verisiyle yeniden eğitim": hata enjeksiyonlu 1800 bölüm (~5-6 saat) + tam sinyal kaydı (eklem torkları dahil) gerekir;
  henüz yazılmadı.

## Süre
Bölüm başına 10-13 s (başarılı), 30 s (2400 adıma kadar süren başarısız). 500 bölümlük koşul ≈ 2-3 saat.

## Güncelleme 2026-12-12: GRU ağırlıkları geldi, pilot koşu
Kullanıcı kararları: yalnız düz nesneler (`seen_flat`: Book1-4, Photo_Album1/3; `disk_flat`: Disk1/4/5/6); ince itme modu
açık kalsın, GRU ile denensin.

### Öğrenilmiş izleyici (GRU, MuJoCo'da SGBM verisiyle eğitilmiş, `data/monitor/gru_sgbm.pt`), sıfır atış
- 51 girdi özelliği aynen kuruldu (`closed_loop.py`: `raw_x`, `_core_features`, `Counters`). Isaac karşılıkları:
  eylem = denetimin eşdeğer robosuite OSC eylemi (`ThinEdgeEnv.last_act`), tork = PhysX projected joint forces
  (ev pozunda tau1 -10,8 / tau3 17,2 N·m; MuJoCo eğitim ortalaması -11,2 / 17,3), uç işlevci = TCP.
- Özellik dağılımı kontrolü (bir Isaac bölümü, eğitim ortalaması/sapmasına göre z): en büyük sapma tau2 (ortanca |z| 2,4;
  Isaac 2,9 N·m, eğitim ~0). Neden: IK'nın fazla serbestlik derecesini çözümü robosuite OSC'den farklı, kol duruşu farklı.
  Ölçek/birim hatası yok.

### Pilot (5 tohum x 5 kalınlık x 2 havuz = 50 bölüm/koşul, tohum 900000+; `results/isaac/i4_pilot/`)
| | 2 mm | 3 | 5 | 7 | 10 | toplam |
|---|---|---|---|---|---|---|
| kural izleyici, kutu / disk | 1 / 0 | 2 / 1 | 2 / 4 | 4 / 3 | 3 / 4 | **24/50** |
| GRU sıfır atış, kutu / disk | 0 / 0 | 2 / 0 | 1 / 2 | 1 / 1 | 2 / 3 | **12/50** |

- GRU 50 bölümün 46'sında ilk olayı `no_contact` alarmı, çoğu itme başlamadan (adım ~58): yanlış alarm. Bölüm başına yüzlerce
  adım alarm sınıfı. Sim'ler arası aktarım bu haliyle çalışmıyor (beklenen, yol haritasında yazıyor).
- Kural izleyici de düşük; hataların çoğu izleyiciden değil itme hattından:
  1. **2 mm ince mod:** 10 bölümün 9'unda nesne ilk itmede masadan düşüyor (gerçek taşma 400+ mm = yerde).
  2. **İtme durumu zaman sınırı:** MuJoCo'nun 450 adımlık durum sınırı Isaac'te 3 itme denemesine yetmiyor (deneme başına
     150-200 adım); `push_timeout` -> kurtarma -> yeniden itme döngüsü, bu sırada nesne kenardan düşüyor.
  3. **Kurtarmada hizalanma zaman aşımı** (`align_timeout`, 450 adım) sürüyor.

### Bu turda bulunan ve düzeltilen algı hatası (önemli)
**Render gecikmesi:** `capture()` 3 kare render ediyordu; nesne hareket ettikten sonra segmentasyon maskesi ancak 2-3 kare sonra
yeni pozu gösteriyor. İtmeden hemen sonraki doğrulama ölçümü eski görüntüyü görüyordu (nesne 10-20 mm geride ölçülüyordu,
tam taşınan mesafe kadar). 8 kareye çıkarıldı: kenardaki nesnede y hatası RMSE 1,2 mm, taşma hatası +3,7 mm (ayak izi biraz büyük).
I3 ölçümü (nesne sıfırlamadan sonra duruyor) bundan etkilenmedi.
- Denenen `footprint=ray` (stereo noktası olmayan maske piksellerini üst yüz düzlemiyle kesiştirme): taşma RMSE 4,1 -> 3,5 mm,
  fark küçük; varsayılan MuJoCo yöntemi (`height`) bırakıldı, seçenek kaldı.

### Düz olmayan nesne videoları
`results/isaac/clips/nonflat/` (oracle beceri C, 5 mm, tohum 0): Disk2, Disk3 `fail:close` (parmaklar boş kapanıyor);
Magazine1/3/4/5 başarılı.

## Güncelleme 2026-12-12 (2): itme ve ölçüm düzeltmeleri, pilot 2-5
Kullanıcı kararları: ince itme modu kapalı (kenardan itme, `thin_threshold=0`); itme/hizalama süre sınırları artırıldı;
sürtünme birleştirme kuralı **ortalama** (PhysX/Isaac Lab varsayılanı; MuJoCo `max`).

| pilot | değişiklik | kural + kurtarma | kurtarma yok |
|---|---|---|---|
| 1 | MuJoCo ayarları | 24/50 | – |
| 2 | ince mod kapalı | 34/50 | – |
| 3 | + durum başına süre sınırı (itme 250 × deneme, hizalama 900) | 34/50 | 35/50 |
| 4 | + algı kubbesi ışığı (dome 500) | 37/50 | 34/50 |
| 5 | + arka kenar düzeltmesi, sürtünme ortalama | **41/50** | **41/50** |

Pilot 5 hücreleri (2/3/5/7/10 mm): kural kutu 5/4/4/5/3, disk 3/5/3/4/5; kurtarmasız kutu 4/4/5/2/4, disk 4/5/4/4/5.

- **Gölge:** itmeden sonra kolun gölgesi dokulu masayı karartıyor, stereo masayı kaybediyor (2 mm diskte taşma 25,8 ölçüldü,
  gerçek 12,6 mm). Ortam (dome) ışığı 500: doğrulama taşma hatası RMSE 4,8 -> 2,1 mm. 1500 fazla (bir örnekte ölçüm taze değil).
- **Arka kenar:** itici, nesne merkezinin x'inde iterken durma noktası en geri KÖŞEYE göre (`back_extent`) hesaplanıyordu;
  dönük kutuda iticinin hizasındaki kenar daha önde (0,7 rad'da 17 mm). Ardışık itmeler nesneye değmeden bitiyordu (pilot 4'te
  3 bölüm, taşma 14 mm'de takılı). Artık `ObjectState.back_at(x)`. MuJoCo kodundan bilinçli sapma.
- **Sürtünme:** I2'de 2 mm kutuda `max` ile kavrama kaybı artmıştı; ortalamaya dönüldü.
- Pilot 5 kalan hatalar: kural koşulunda 5 disk itmede masadan düşüyor (ilk itmede; aynı tohum kurtarmasız koşuda
  başarılı: GPU fiziği deterministik değil), 2 kavrama döngüsü, 1 güvenlik, 1 ulaşılamaz. Kurtarmanın net katkısı bu
  pilotta yok (kavrama hatalarını kurtarıyor, ama düşen nesne kurtarılamaz).

## Isaac hata veri seti ve izleyici yeniden eğitimi (sürüyor)
- `isaac/collect_failures_isaac.py`: MuJoCo `collect_failures.py` protokolü. Kurtarma kapalı, 9 bozma ailesi
  (`thinobj/data/perturb.py`; Isaac'te `skill_c.Perturb`, zayıf tutuş = parmak kuvveti × grip_cmd), her adım X (32 sütun) ve
  G kaydı, `thinobj/data/labels.py` ile otomatik etiket. Bölmeler/tohumlar MuJoCo ile aynı: train 3×400, val 200, test_seen 200,
  test_unseen 200 (yalnız görülmemiş kalınlık 3/7 mm; düz havuzlarda ayrılmış nesne yok). Bölüm ~16 s.
- G karşılıkları: `f_pad1/2` = sol/sağ parmak-nesne kuvveti; `f_other` = diğer bağlar-nesne (itme fazında parmaklar itici
  olduğundan dahil); `f_obj_table` ölçülmüyor (etiketlerde kullanılmıyor).
- Kurtarma sırasında düzeltilen becerinin bozması kaldırılıyor (MuJoCo `recovery.py` ile aynı: hata geçici).
- Eğitim/değerlendirme: `isaac/mon_tool.py train_monitor.py --data data/failure_isaac --out data/monitor/gru_isaac.pt`
  (MuJoCo yüklenmeden; yalnız sütun adları gerekiyor).

### Veri seti (tamamlandı, `data/failure_isaac/`, git dışı)
| bölme | bölüm | adım | normal | no_contact | excess_rot | overshoot | miss | slip | drop | other |
|---|---|---|---|---|---|---|---|---|---|---|
| train_a | 400 | 291389 | 189 | 48 | 19 | 42 | 48 | 13 | 0 | 41 |
| train_b | 400 | 292282 | 203 | 53 | 16 | 48 | 34 | 11 | 1 | 34 |
| train_c | 400 | 291497 | 208 | 51 | 9 | 35 | 40 | 14 | 0 | 43 |
| val | 200 | 148070 | 86 | 19 | 9 | 25 | 29 | 7 | 1 | 24 |
| test_seen | 200 | 150563 | 108 | 27 | 5 | 14 | 22 | 7 | 1 | 16 |
| test_unseen | 200 | 147375 | 102 | 27 | 8 | 16 | 24 | 6 | 0 | 17 |

Dağılım MuJoCo'ya yakın (MuJoCo train_a: normal 238, no_contact 53, excess_rot 34, overshoot 45, miss 30). `other` çoğunlukla
`push_verify_failed` ve güvenlik durması. 4 paralel süreçle ~3,5 saat.

### Eğitim (`data/monitor/gru_isaac.pt`, `results/isaac/i4_monitor/train.log`)
Aynı GRU ayarları. En iyi epoch 1 (val skoru 0,675, tespit 0,77, yanlış alarm 0,17); sonrası hızla ezberliyor (kayıp 0,005).
MuJoCo `gru_sgbm`: epoch 6, val 0,631.

### Çevrimdışı değerlendirme (`eval_monitor.py`, onay k=5, `results/isaac/i4_monitor/eval_*.json`)
| bölme | izleyici | adım makro-F1 | tespit | doğru tür | erken | yanlış alarm |
|---|---|---|---|---|---|---|
| test_seen | GRU sıfır atış (MuJoCo) | 0,367 | 0,25 | 0,08 | 0,70 | 0,80 |
| test_seen | GRU Isaac verisiyle | **0,709** | 0,70 | 0,64 | 0,20 | 0,23 |
| test_seen | kural (Isaac train'e oturtulmuş) | 0,519 | 0,82 | 0,56 | 0,08 | 0,06 |
| test_unseen | GRU sıfır atış | 0,375 | 0,34 | 0,08 | 0,51 | 0,84 |
| test_unseen | GRU Isaac verisiyle | **0,650** | 0,71 | 0,62 | 0,17 | 0,23 |
| test_unseen | kural (oturtulmuş) | 0,497 | 0,82 | 0,57 | 0,11 | 0,03 |

Yeniden eğitim sim'ler arası boşluğu büyük ölçüde kapatıyor (F1 0,37 -> 0,71). Kural izleyiciye göre tür sınıflaması daha iyi,
ama yanlış alarm oranı daha yüksek (0,23 vs 0,06). Not: buradaki kural izleyici `eval_monitor.py`'nin Isaac train'e oturttuğu
eşiklerle; kapalı çevrimde MuJoCo eşikleri (`RULE_PARAMS`) kullanılıyor.

### Kapalı çevrim pilot 6 (pilot 5 sistemi, 50 bölüm, `results/isaac/i4_pilot6/`)
| izleyici | kutu 2/3/5/7/10 | disk 2/3/5/7/10 | toplam | izleyici alarmı / bölüm |
|---|---|---|---|---|
| kural (MuJoCo eşikleri; pilot 5) | 5/4/4/5/3 | 3/5/3/4/5 | 41/50 | – |
| kurtarma yok (pilot 5) | 4/4/5/2/4 | 4/5/4/4/5 | 41/50 | – |
| GRU Isaac verisiyle | 5/5/3/4/3 | 3/5/3/4/4 | **39/50** | 0,4 |
| GRU sıfır atış (MuJoCo) | 4/2/3/3/3 | 1/3/3/3/4 | 29/50 | 2,1 |

- Sıfır atış GRU: 50 bölümün 46'sında ilk alarm `no_contact` (yanlış alarm), başarılı 26 bölümde de alarm var; gereksiz
  kurtarmalar 2400 adım sınırını dolduruyor (`max_steps` 18).
- Yeniden eğitilmiş GRU: alarm seyrek (40 bölümde hiç yok), yanlış alarm kaynaklı kayıp yok denecek kadar az (başarılı 3 bölümde
  alarm). 39 vs 41: 50 bölümde fark gürültü düzeyinde (aynı tohum koşular arası değişebiliyor).
- Sonuç: yeniden eğitim aktarım sorununu çözüyor; ancak bu pilotta hiçbir izleyici kurtarmasız sistemin üstüne çıkmıyor, çünkü
  kalan hataların çoğu (masadan düşen disk, güvenlik durması) kurtarılabilir türden değil. Ayrım için 500 bölümlük tam koşu gerekli.

## Güncelleme 2026-12-12 (3): disk fırlatma, eğik itme, pilot 7
Kullanıcı kararı: asıl çalışma Isaac üzerinde yapılacak; Isaac'e özgü iyileştirmeler serbest.

### Disk neden masadan düşüyordu
`fallcatch` tanısı (100 disk bölümü, her adım iz + düşmeden önceki 8 s video): düşmelerin tamamı itme sırasında, parmak diske
değdiği anda. Disk 0,15 s'de 24 mm havalanıyor, dikleşip uçuyor (itici hesaplanan noktada duruyor: fazla itme değil).
Kapalı parmakların yuvarlak alt köşesi 2 mm kenarın altına giriyor (kama). 2 mm diskteki `push_verify_failed` hatalarının çoğu
da aynı olay (ikinci kısa itmede fırlatma, sonra nesne görüş alanı dışında).

2 mm disk, 25 tohum, kurtarma yok (`results/isaac/i4_fall/`):
| varyant | başarı | fırlatma |
|---|---|---|
| mevcut | 12/25 | 8 |
| max depenetration 0,5 m/s | 13/25 | ~3-6 |
| + 16 çözücü iterasyonu | 14/25 | 9 |
| yavaş itme (2 mm/adım) | 12/25 | 8 |
| **el 15° öne eğik** | **23/25** | **0** |
| eğik + yavaş | 22/25 | 0 |

Varsayılan `push_tilt_deg=15` (MuJoCo'dan sapma): el parmak uçlarının önünde, parmağın ön yüzü nesneyi aşağı-ileri bastırıyor.
Fizik ayarları (`obj_max_depen_vel`, `obj_pos_iters`) seçenek olarak kaldı, varsayılan kapalı.

### İtme sırasında görünürlük (`occpush` ölçümü)
SGBM yalnız itmeden önce ve geri çekildikten sonra kullanılıyor. İtme sırasında ölçülen görünür maske: yaklaşırken %100,
ilk temasta %60-80, ortada %25-40, sonda %4-20 (sonda maske/geçerli piksel yetersiz, ölçüm yok); y hatası %25 görünürlüğe kadar
±5 mm. Kör itme gerekçesi Isaac'te de geçerli; itmenin ilk yarısında kısmi geri besleme mümkün.

### Pilot 7 (eğik itme; 50 bölüm/koşul, `results/isaac/i4_pilot7/`)
| koşul | kutu 2/3/5/7/10 | disk 2/3/5/7/10 | toplam |
|---|---|---|---|
| kural + kurtarma | 5/4/3/5/5 | 5/5/5/5/5 | **47/50 (%94)** |
| kurtarma yok | 3/5/0/4/3 | 5/5/5/5/5 | 40/50 |

- Diskler 25/25. Kurtarma artık net katkı veriyor (+7): kurtarmasız koşudaki 9 `fail:hold` kavrama hatasını düzeltiyor.
- Kalan 3 hata (kural): kutularda kavrama döngüsü (grasp_fail -> miss -> miss). Ortak neden: doğrulama taşmayı ~3 mm fazla
  ölçüyor (ör. ölçülen 16,7, gerçek 13,3 mm; hedef 20, kabul eşiği 16), yani sığ kavrama. Sonraki aday: kutularda taşma
  tahminindeki yanlılığın düzeltilmesi ya da kabul eşiği.

## Güncelleme 2026-12-13: kutu ölçümü, kavrama, kurtarma akışı (pilot 8-11)
### Kutu taşma yanlılığı (`results/isaac/i4_bias/`)
Doğrulama kaydına tahmin/gerçek poz ve boyut eklendi. 30 kutu bölümü: konum (+0,5 mm) ve açı iyi, ama boyut şişkin
(yarı boyut +1,3 / +3,9 mm) ve itmeden sonraki tahminlerin 15/60'ı kutuyu disk sınıflıyor: SGBM'nin nesne sınırındaki dağınık
noktaları minAreaRect'i büyütüyor, dolgu oranını düşürüyor. Yeni ayak izi `topray` (üst yüz pikselleri, xy'si piksel ışını ile üst
yüz düzleminin kesişiminden; maske simülasyondan kusursuz): taşma hatası +1,8±1,7 -> +1,1±1,3 mm, disk sanma 15/60 -> 0/54,
disklerde 20/20. Varsayılan yapıldı. Şekil kilidi (ilk tahminin şekli) etkisiz: ilk tahmin de bazen yanlış.

### Kavrama: parmak sertliği ve sürtünmesi
- Isaac Franka parmak sürücüsü 400 N/m: sıkma = 400 × kapanmaya kalan mesafe (2 mm nesnede ~0,4 N). Sertlik 2e4: kutu 11/30,
  disk 0-4; 2e3 (Isaac Lab): 20/40. İkisi de kötü (ince nesne kapanırken itilip kaçıyor); varlık değeri kaldı.
- Parmaklarda fizik malzemesi yoktu (PhysX varsayılanı 0,5). `finger_friction=1,5` (robosuite yastıkları 1-2, Franka uçları
  kauçuk): kurtarmasız 40/50 -> **45/50** (kutu 15 -> 22/25, disk 25 -> 23/25). Varsayılan.

### Kurtarma akışı (kullanıcı geri bildirimi: kavrama sonrası nesne masaya düşünce yeniden itme yapılmıyordu)
- `regrasp_via_push`: kavrama hatasında hizala-kavra yerine: aç, kenar dışına çık, 15 cm'de R_PINCH -> R_MID -> R_DOWN dön
  (`unwind_pinch`; masanın 4 cm üstünde dönmek parmakları masaya çarptırıyordu: pilot 8'de 7 güvenlik durması), itme adımına
  dön; itme önce açık görüşten ölçer (`look`), taşma yeterliyse itmeden kavramaya geçer.
- `regrasp_goal_step=5 mm`: her kavrama hatası taşma hedefini artırır (COM sınırıyla), yeniden girişte tam hedef istenir.
- Yeniden ölçümde nesne görünmüyorsa `fail:object_lost` (boş masayı itip güvenlik durması yerine).

| pilot | değişiklik | kural + kurtarma | kurtarma yok |
|---|---|---|---|
| 7 | eğik itme | 47/50 | 40/50 |
| 8 | + yeniden ölç/it | 43/50 (7 güvenlik) | – |
| 9 | + unwind, topray | 43/50 | 40/50 |
| 10 | + object_lost, hedef artışı | 42/50 (5 object_lost) | – |
| 11 | + parmak sürtünmesi 1,5 | **46/50** (3 object_lost, 1 kavrama döngüsü; diskler 25/25) | 45/50 |

## İzleyici v2 (güncel sistemle yeniden toplanan veri)

Veri: `data/failure_isaac_v2/` — aynı protokol (train 3×400, val 200, test_seen 200, test_unseen 200), güncel sistem (topray, eğik itme, parmak sürtünmesi 1,5). Model: `data/monitor/gru_isaac_v2.pt` (en iyi dönem 6, val makro-F1 0,65).

Çevrimdışı (v2 verisi, k=5 onay):

| izleyici | val F1 | test_seen F1 / yanlış alarm | test_unseen F1 / yanlış alarm |
|---|---|---|---|
| kural | 0,51 | 0,47 / 0,01 | 0,50 / 0,01 |
| GRU sıfır atış (MuJoCo) | 0,33 | 0,38 / 1,00 | 0,37 / 0,98 |
| GRU Isaac v1 (eski sistem verisi) | 0,55 | 0,54 / 0,20 | 0,46 / 0,27 |
| **GRU Isaac v2** | **0,72** | **0,70 / 0,17** | **0,72 / 0,14** |

v2'nin tespit gecikmesi medyanı 0,5–1,2 s (kural 2,7–2,8 s).

Kapalı çevrim pilotu (pilot 11 düzeni, 50 bölüm, aynı tohumlar):

| koşul | başarı | hatalar |
|---|---|---|
| no_recovery | 45/50 | |
| rule | 46/50 | 3 object_lost, 1 max_steps |
| **learned (GRU Isaac v2)** | **47/50** | 1 object_lost, 2 max_steps; toplam 9 düzeltme |
| learned (GRU sıfır atış) | 29/50 | 20 object_lost, 1 max_steps; toplam 83 düzeltme |

Sıfır atış GRU Isaac sinyallerinde neredeyse her bölümde yanlış alarm veriyor; gereksiz "aç-yeniden ölç" düzeltmeleri nesneyi masadan düşürüyor (object_lost). Isaac verisiyle eğitilen v2 bu sorunu gideriyor ve kuralı bir bölüm geçiyor (fark 50 bölümde anlamlı değil; tam koşuda ölçülecek).

## I4 tam koşu (2026-12-13, `results/isaac/i4_full/`, `tools/run_i4_full.sh`)

Düzen: 5 koşul × 500 bölüm (50 tohum × 5 kalınlık {2,3,5,7,10 mm} × 2 düz havuz {disk_flat, seen_flat}), tohum 900000+, SGBM algı, pilot 11 sistemi. Özet: `results/isaac/i4_full/summary.txt`.

| koşul | başarı | Wilson %95 | alarm/bölüm | baskın hata |
|---|---|---|---|---|
| open_loop | 361/500 = %72,2 | [68,1; 75,9] | – | 139 hold |
| no_recovery | 467/500 = %93,4 | [90,9; 95,3] | – | 15 hold, 11 push_verify_failed, 6 close |
| **rule** | **476/500 = %95,2** | [93,0; 96,8] | 0,11 | 19 object_lost, 5 max_steps |
| learned (GRU sıfır atış) | 357/500 = %71,4 | [67,3; 75,2] | 1,72 | 137 object_lost |
| learned (GRU Isaac v2) | 459/500 = %91,8 | [89,1; 93,9] | 0,21 | 32 object_lost, 8 max_steps |

Eşli McNemar (aynı bölüm anahtarı: tohum, kalınlık, havuz; kesin, iki yönlü):

| karşılaştırma | yalnız A başarılı | yalnız B başarılı | p |
|---|---|---|---|
| open_loop – no_recovery | 10 | 116 | 5e-24 |
| no_recovery – rule | 13 | 22 | 0,18 |
| no_recovery – GRU v2 | 24 | 16 | 0,27 |
| rule – GRU v2 | 31 | 14 | 0,016 |
| GRU sıfır atış – GRU v2 | 26 | 128 | 2e-17 |

Yorum:
- Kazancın neredeyse tamamı kapalı çevrim itme/doğrulamadan geliyor (open_loop → no_recovery, +21 puan). Açık çevrimin hatası "hold": doğrulamasız itme yetersiz taşma bırakıyor.
- İzleyici + kurtarma, no_recovery üzerine anlamlı kazanç getirmiyor (kural +1,8 puan, p=0,18). Kalan hatalar az olduğu için tavan etkisi var.
- Pilotta GRU v2 kuralı bir bölüm geçmişti; tam koşuda kural GRU v2'den anlamlı olarak iyi (p=0,016). GRU v2'nin alarm oranı kuralın ~2 katı ve fazladan düzeltmeler object_lost'u artırıyor (32'ye karşı 19).
- Sıfır atış GRU Isaac'e aktarılamıyor: bölüm başına 1,7 alarm, açık çevrim düzeyine iniyor.
- seen_flat havuzu disk_flat'tan zor; fark kalınlık arttıkça açılıyor (10 mm'de rule 43/50'ye karşı 50/50).
