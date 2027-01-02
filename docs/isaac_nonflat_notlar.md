# Düz olmayan ince nesneler: öğrenilen kenar-kavrama becerisi L

Kullanıcı kararı (2026-12-20):
- Düz olmayan ince nesneler de kavranacak.
- Yaklaşım olabildiğince öğrenmeye dayalı olacak, kural tabanlı tasarım kullanılmayacak.
- Uçtan uca testte bütün nesneler yer alacak.

## Neden yeni beceri
- **push_rim tabağa özgü:** parmak uçlarını tabağın ortasına bastırıp sürüklüyor. Kenar yüksekliğinin 0,42'sinde itiyor, 0,65'inde kavrıyor; kenar ölçümü daire varsayımına dayanıyor.
- **C dilim biçimli nesne varsayıyor:**
  - arka yüzden, masanın 1 mm üstünden itiyor;
  - nesneyi masa kenarından 20 mm taşırıyor;
  - kalınlığın yarısında, parmak uçları masa kenarında kavrıyor.
- **Sonuç:** dış duvarı eğimli bir kabuk arkadan itilince kalkıyor; kavisli bir diskte parmaklar boşa kapanıyor (Disk2, C'de 20/20 başarısız).
- **Kaç nesneyi etkiliyor:** mesh ölçümüne göre (`tools/flatlab_geometry.py`, `results/isaac/geometry/flatlab_rigid.txt`) rijit FlatLab nesnelerinin 34'ü düz değil. Ölçüler yüksekliğe (H) göre:

| tip | nesneler | ölçüm |
|---|---|---|
| tabak / çanak | Plate1–6, Disk3, Clock2/3, Pad2/6, Magazine1 | üst yüzey medyanı H'nin %19–100'ü kadar aşağıda (Pad2: ince levha) |
| kubbe / kavisli kabuk | Disk2, Magazine3–6, Keyboard1–3, Disk_Case1 | alt yüzey de masadan kalkık (Disk2'de H'nin %64'ü) |
| çerçeve, açık kutu | Painting1–4, Board4/6, Box2/5/6/7, Disk_Case2 | yüzeyin %18–64'ü kaplı |
| kapalı kutu (önceden "tepsi" yazılmıştı) | Box3/8 | yükseklik kısa kenarın 0,44'ü |

- **Ölçüt:** üst yüzey medyanı H'nin en az %15'i kadar aşağıda, ya da alt yüzey medyanı H'nin en az %10'u kadar yukarıda, ya da dolu kesit < 0,7, ya da kaplama < 0,9. Bu ölçütle oluşturulan havuz: `nonflat`, `isaac/run_pools.py`.
- **Asset birimleri tutarsız** (kimi mm, kimi m). Bu yüzden ölçüler oransal.

## Taban çizgisi
- I5 sistemi (C + kural izleyici + kurtarma), `nonflat` havuzu, 250 bölüm, tohum 950000+.
- İki koşul: SGBM algı ve oracle algı. Sonuçlar `results/isaac/nonflat/base_rule_{sgbm,oracle}.jsonl`, kesitler `results/isaac/clips/nonflat_base/`.
- Tohumlar kalınlık başına 950000–950049 (2, 3, 5, 7, 10 mm), iki koşul aynı bölümlerde eşli.

| koşul | başarı | %95 Wilson | baskın hata |
|---|---|---|---|
| SGBM | 211/250 (%84.4) | [79.4, 88.4] | object_lost 36 (yeniden itmede düşme) |
| oracle | 144/250 (%57.6) | [51.4, 63.6] | max_steps 103 (itme temas kuramıyor) |

- Eşli: yalnız SGBM başarılı 79, yalnız oracle başarılı 12, McNemar p = 3e-13.
- Kategori bazında SGBM / oracle:

| kategori | SGBM | oracle |
|---|---|---|
| Plate | 46/65 | 2/65 |
| Disk | 3/10 | 0/10 |
| Clock | 12/15 | 2/15 |
| Board | 5/10 | 10/10 |
| Keyboard | 9/10 | 5/10 |
| Box | 43/45 | 39/45 |
| Magazine | 30/30 | 23/30 |
| Painting | 38/40 | 38/40 |
| Disk_Case | 10/10 | 10/10 |
| Pad | 15/15 | 15/15 |

- Kalınlığa göre SGBM: ≤4 mm 85/100, 5–8 mm 87/100, 10 mm 39/50.
- **Oracle neden kötü:**
  - Oracle durumu nesneyi döndürülmüş bir kutu (bbox) olarak verir.
  - Yuvarlak nesnelerde (tabak, disk, saat) bu kutunun arka yüzü gerçek dış hattın arkasında kalır. C, itmeyi bu yüzeye göre hesaplar ve nesneye hiç dokunmadan durur. Aynı itme her turda tekrarlanır ve bölüm max_steps ile biter.
  - SGBM ise gerçek dış hattı ölçer. Yani buradaki fark algı gürültüsünden değil, kutu modelinin düz olmayan geometriye uymamasından gelir.
- **SGBM'de kalan hatalar:**
  - Plate 19, Disk 7, Board 5, Clock 3.
  - Hemen hepsi kavrama ıskasından sonraki yeniden itmede nesnenin masadan düşmesi.
  - L'nin hedefi bu kategoriler.

## Beceri L (`isaac/skill_learn.py`)
Hareket C'ninki: nesneyi masanın serbest kenarından taşır, yeniden ölç, taşan kısmı kenarın ötesinden yatay elle kavra, kaldır. C ve push_rim'in kuralla sabitlediği değerler burada eylem parametresi.

**İtme parametreleri,** a_p ∈ [0,1]^6:
- kip: arkadan itme ya da üstten bastırıp sürükleme;
- x kayması;
- arkadan itmede uç yüksekliği (0 – t̂), bastırmada bastırma noktası (merkezin ±%70'i);
- bastırma derinliği (1–8 mm);
- el eğimi (−10° ile 30°);
- taşma hedefi (10–40 mm).

**Kavrama parametreleri,** a_g ∈ [0,1]^4:
- taşan kenar boyunca x kayması;
- kavrama yüksekliği (−2 mm – t̂ + 4 mm);
- kenardan içeri sokma (−5 ile 20 mm);
- el eğimi (−15° ile 25°).

**Kapalı çevrim:** ölç → eksik taşmayı it → yeniden ölç; en çok 6 tur. Nesneye özgü bir kural içermez.

**Gözlem:**
- Tek stereo çekimden 32 × 32 ızgaralı (5 mm hücre) yükseklik haritası. Kanallar: nesne doluluğu, masa üstü yükseklik, geçerli yükseklik.
- Skalerler:
  - kenara uzaklık ve x konumu;
  - t̂ (yüksekliklerin 95. yüzdeliği);
  - siluet stereo dış çizgi yüksekliği;
  - ayak izi boyutları;
  - geçerli yükseklik oranı;
  - ölçülen taşma.
- Hem SGBM (beceri bunu kullanır) hem işlenmiş derinlik (üst sınır, ablasyon için) kaydedilir.
- Nesne maskesi segmentasyondan gelir, öteki becerilerde olduğu gibi.
- Ayak izi: maske piksellerinden çıkan ışınların, ölçülen medyan yükseklikteki düzlemle kesişimi. Tek renkli yüzeylerde SGBM'in nokta vermemesine dayanıklı.

**Öğrenme** (`isaac/learn_policy.py`, `tools/train_learn.py`):
- Q_g(o1, a_g) = P(başarı | itme sonrası gözlem, kavrama parametreleri). Etiket: bölüm başarısı.
- Q_p(o0, a_p): etiket push_ok × max_a Q_g(o1, a), yani itmenin bıraktığı durumun değeri (iki adımlı Q yedeklemesi). push_ok: itme hedefe ulaştı ve nesne masada, devrilmemiş (eğim < 30°).
- Ağ: yükseklik haritası için küçük bir CNN, skalerler ve eylem için MLP.
- Politika: argmax_a Q, çapraz entropi yöntemiyle (512 aday, 3 tur).
- Doğrulama: tohuma göre %10 ayrılır (AUC, Brier). x eksenine göre ayna büyütmesi.

**Veri** (`isaac/collect_learn.py`, `tools/run_learn_collect.sh`):
- Kalınlık 2–12 mm arasında düzgün dağılımlı.
- Keşif karışımı: %40 düzgün, %30 C'nin parametreleri çevresinde, %30 push_rim'inkiler çevresinde (σ = 0,15). El yazımı beceriler yalnız keşfi besliyor; seçimi öğrenilen tahminciler yapıyor.
- Sonraki turlar politikayla (ε keşifli) toplanacak.

**Nesne ayrımı** (`run_pools.py`):
- learn_train: 62 nesne (22'si düz değil).
- learn_test_instance: her sınıftan görülmemiş bir örnek, 14 nesne.
- learn_test_class: Clock ve Disk_Case, 8 nesne.

**Ön deneme** (12 bölüm, `nonflat` havuzu, rastgele parametre): 6/12 başarılı; bölüm başına ~11 s.
- **Arkadan itmede ilk hata:** temas kuvvetle (> 3 N) algılanıyordu. 5–30 g'lık nesneler bu kuvvete ulaşmadan kaydığı için temas hiç algılanmadı.
  - Düzeltme: itme artık ölçülen arka yüzden komut edilen mesafe kadar.
- **Bastırıp sürüklemede kayma:** 4 tur yetmedi, sınır 6'ya çıkarıldı.

**Veri v1 düzeltmesi** (ilk 456 rastgele bölümden sonra):
- Bölümlerin %34'ü push_short ile bitiyordu. Çoğunda nesne kenardan dışarı çıkmıştı (ör. 35 mm), ama yüksek hedefe ulaşılamadığı için kavrama hiç denenmedi. Bu bölümler kavrama için bilgi taşımıyordu.
- Düzeltme: tur sınırı dolduğunda ölçülen taşma ≥ 3 mm ise kavramaya geçilir. Bu satırlar `push_capped=True, data_v=1` ile işaretlenir.
- Eski (v0) satırlardan yalnız "push_short ve son taşma ≥ 3 mm" olanlar eğitimden çıkarılır. Geri kalan v0 satırlar v1 ile aynı davranışı kaydettiği için geçerli.

## Öğrenme turları

**l0** (1384 rastgele bölüm, tek ağ, CEM ile argmax):
- Doğrulama AUC: kavrama 0.78, itme 0.75.
- Görülmemiş örneklerde (`learn_test_instance`, tohum 2000000+, 100 bölüm): **0/100**. Aynı tohumlarda rastgele parametre 48/100 (`results/isaac/learn_eval/{l0,rand}_inst`).
- **Neden:** CEM, verinin neredeyse hiç olmadığı köşeleri seçti: kavrama en üstte, sokma −5 mm, eğim en büyük; tahmini başarı > 0.9. Veride bu bölgede yalnız 2 örnek var.
  - Ağın kısmi bağımlılığı (partial dependence) eğimde 0.51 → 0.84 doğrusal çıktı. Veride ise düşük eğimde başarı 0.01–0.13, eğim 0.3'ten sonra ~0.75.
  - Ağ eylemi neredeyse doğrusal öğreniyordu. Gözlem yolu (256 boyutlu CNN kodu) önce aşırı uyduğu için erken durdurma, eylem öğrenilmeden eğitimi bitiriyordu.

**Düzeltmeler** (kural eklenmedi):
- **Mimari v2:** Her eylem boyutu RBF ile (10 merkez) kodlanıp ayrı bir MLP'den geçiyor. Gözlem kodu 64 boyuta indirildi ve dropout 0.3 eklendi.
- **Seçim:** Ağ topluluğu (5 ağ, bootstrap). Adaylar veri toplama dağılımından (davranış dağılımı) 1024 örnek. Skor: alt güven sınırı, ortalama − 1·std.
- **İtme etiketi:** push_ok × (kavrama topluluğunun aynı seçimle bulduğu en iyi LCB).
- **Denetim:** Eğitim artık her parametre için modelin kısmi bağımlılığını verinin aynı kutulardaki başarısıyla yan yana yazıyor.

**l2** (1829 bölüm, v2):
- Kavrama AUC 0.909, Brier 0.110. İtme AUC 0.792.
- Kavrama kısmi bağımlılığı veriyle örtüşüyor (eğim: model 0.01/0.78/0.77/0.78/0.82, veri 0.09/0.74/0.79/0.75/0.71).
- **Görülmemiş örneklerde** (aynı 100 tohum): **88/100** (%95 Wilson [80.2, 93.0]); rastgele parametre 48/100 [38.5, 57.7].
  - Eşli: yalnız l2 başarılı 45, yalnız rastgele 5, McNemar p = 4e-9.
  - Kategori: Plate 7/7, Magazine 9/9, Mouse_Pad 8/8, Painting 6/6, Photo_Album 5/5, Cutting_Board 4/4, Pad 2/2; Board 10/12, Box 10/12, Book 8/9, Chessboard 8/9, Keyboard 6/8, Laptop 3/4, Disk 2/5.
  - Hatalar: lost 5, dropped 3, push_short 2, miss 2. Kesitler `results/isaac/clips/learn_eval/l2_*`.
- **Tur 2:** l2 ile ε = 0.3 politika verisi toplanıyor (`results/isaac/learn/onpol_l2`, tohum 1300000+).

**Kural sistemiyle eşli karşılaştırma** (test havuzları; `run_closed_loop.py --cond rule --n 20 --seed0 2100000`):
- `collect_learn.py --match` aynı bölümleri üretir. Nesne, x, yaw ve kenar mesafesi iki koşuda aynı (kontrol edildi).
- I5 kural: örnek 88/100, sınıf 92/100, toplam 180/200. Hataların hepsi object_lost (18) ya da tekil.
- l2: örnek 83/100, sınıf 91/100, toplam 174/200. Eşli: yalnız l2 16, yalnız kural 22, p = 0.42. Fark anlamlı değil.
  - Box8 13/20 (kural 20/20).
- **l2'nin hataları:** dropped 15, lost 8, miss 3.
  - Çoğu düşmede ölçülen taşma 5–12 mm.
  - Kavrama modeli seçtiği eylem için taşmadan bağımsız olarak q ≈ 0.96–0.98 veriyor. Politika verisinde gerçek başarı taşmaya bağlı: 3–8 mm %32, 8–12 mm %66, 12–16 mm %78, 16–22 mm %87, > 22 mm %94.
  - 1024 aday üzerinde en büyüğü almak en iyimser tahmini seçiyor (optimizer's curse). Bootstrap topluluğunun std'si (~0.01) bunu yakalamıyor.
  - Bu iyimser değer itme etiketine geçtiği için itme modeli küçük hedef (≈ 20 mm) seçiyor.
- Not: I5 kurtarmalı (ıska sonrası yeniden itme ve kavrama). L ise tek deneme.

**l3** (5717 bölüm: rastgele + l2 politika verisi):
- Kavrama AUC 0.930, Brier 0.095. İtme AUC 0.777.
- İtmede seçilen hedef büyüdü (a5 ≈ 0.71 ≈ 31 mm). Çoğunlukla bastırıp sürükleme seçiliyor.
- **l2, `nonflat` havuzu** (taban çizgisiyle aynı 250 bölüm): 204/250 [76.3, 85.9]; kural 211/250. Eşli: yalnız l2 28, yalnız kural 35, p = 0.45.
  - l2 daha iyi: Disk 7 vs 3, Board 10 vs 5, Clock 13 vs 12.
  - l2 daha kötü: Box 37 vs 43, Keyboard 6 vs 9, Plate 43 vs 46, Magazine 27 vs 30.
  - Hatalar: dropped 32, lost 8, push_short 4.
- **l3, test havuzları** (aynı 200 bölüm): örnek 87/100, sınıf 97/100, toplam **184/200** [87.4, 95.0].
  - Kurala karşı: yalnız l3 17, yalnız kural 13, p = 0.58.
  - l2'ye karşı: yalnız l3 21, yalnız l2 11, p = 0.11.
  - Düşme 15'ten 4'e indi. Yeni hata türü: safety:robot_table_force 5 (bastırıp sürüklemede).
  - Zayıf kategoriler: Keyboard 1/5 (kural 4/5), Box 16/20 (kural 20/20).
- **l3, `nonflat` havuzu** (taban çizgisiyle aynı 250 bölüm): **233/250 (%93.2)** [89.4, 95.7]; kural 211/250 (%84.4).
  - Eşli: yalnız l3 34, yalnız kural 12, **p = 0.0016**.
  - Plate 62/65 (kural 46/65), Disk 6/10 (3/10), Board 9/10 (5/10), Clock 15/15 (12/15). Geride kalan: Box 40/45 (43/45), Keyboard 6/10 (9/10).
  - Hatalar: lost 10, robot_table_force 4, dropped 2, push_short 1.
  - Not: `nonflat` havuzunun 34 nesnesinden bir kısmı learn_train içinde (görülmüş nesne, yeni poz ve kalınlık). Görülmemiş nesne sonucu test havuzlarından okunmalı: 184 vs 180.

**Tur 3 ve l4** (7230 bölüm: rastgele + l2 + l3 politika verisi):
- Tur 3: l3 ile ε = 0.3, 1500 bölüm (`results/isaac/learn/onpol_l3`, tohum 1400000+). Yalnız modelin seçtiği bölümlerde 668/685 (%97.5), hataların 16'sı dropped.
- l4: kavrama AUC 0.951, Brier 0.076 (l3: 0.930, 0.095). İtme AUC 0.796 (l3: 0.777).
- **Test havuzları** (aynı 200 bölüm): örnek 91/100, sınıf 96/100, toplam **187/200** [89.2, 96.2].
  - l3'e karşı (184/200): yalnız l4 12, yalnız l3 9, p = 0.66.
  - Kurala karşı (180/200): yalnız l4 18, yalnız kural 11, p = 0.26.
  - Hatalar: robot_table_force 4, dropped 4, lost 3, push_no_touch 1, align_unreachable 1. Zayıf: Laptop 5/10 (l3 8/10, kural 10/10), Keyboard 3/5.
- **`nonflat` havuzu** (aynı 250 bölüm): **234/250** [89.9, 96.0]. l3'e karşı (233): 16'ya 15, p = 1. Kurala karşı (211): 35'e 12, p = 0.0011.
- Sonuç: ek politika verisi doğrulama ölçütlerini iyileştirdi ama başarıyı anlamlı değiştirmedi; öğrenme bu veri/mimari ile doygun. robot_table_force azalmadı (test havuzunda 5 → 4), yani başarısızlık etiketi tek başına bu hatayı öğretmeye yetmiyor. Uçtan uca sistemde l3 kaldı (e2e v3 onunla koşuldu; l4 ile fark yok).

## Uçtan uca entegrasyon (`isaac/e2e.py`, sıra `learned`)
- Sahne sınıflandırması aynı (pen_holder: fikstür, cloth: deforme, plate/flat: dış hat yüksekliği).
- `learned` sırasında flat ve plate sınıflarında el yazımı kenar becerilerinin (C, push_rim, rim_lift) yerine L çalışır. pen_holder ve cloth mevcut becerilerini korur.
- `learned_flat`: yalnız flat sınıfı L'ye gider, plate push_rim'de kalır.
  - Neden ikisi: L yalnız C sahnesinde ve 2–12 mm kalınlıkta eğitildi. Plate ailesindeki tabaklar tam yükseklikte (ağız 22–28 mm) ve kenardan 3–50 mm içeride, yani dağılım dışında.
  - Hangisinin kullanılacağına ölçüm karar verecek.
- Tekrar: L başarısız olur ve nesne masada yatıyorsa (z farkı < 3 cm, eğim < 30°), kıskaç açılır, başlangıç pozuna döner ve L ikinci kez denenir (I5'in yeniden kavramasının karşılığı). `L_ATTEMPTS = 2`.
- Flat ailesi artık `--pool` alıyor. Tam test `rigid_all` (84 nesne, düz olmayanlar dahil).

### Uçtan uca sonuçlar (e2e v3, l3, tohum 930000+, önceki e2e ile eşli)
Betik `tools/run_e2e_v3.sh`, çıktılar `results/isaac/e2e_v3/`. Eşleme anahtarı (nesne, kalınlık, tohum).

| aile | L (`learned`) | önceki sıra | yalnız L | yalnız önceki | McNemar p |
|---|---|---|---|---|---|
| flat (250) | **244/250** [94.9, 98.9] | 233/250 (C + direct_pinch) | 16 | 5 | 0.027 |
| plate (50) | 48/50 | 48/50 (push_rim) | 2 | 2 | 1.0 |
| pen (50) | 44/50 | 44/50 | 0 | 0 | 1.0 (aynı beceri, aynı sonuç) |
| cloth (50) | 50/50 (değişmedi, yeniden koşulmadı) | 50/50 | – | – | – |
| **toplam** | **386/400** | 375/400 | 18 | 7 | 0.043 |
| rigid_all (420, 84 nesne × 5 kalınlık) | **393/420** [90.8, 95.5] | 366/420 (`isaac` sırası) | 44 | 17 | 0.0007 |

- flat: önceki sıranın hataları object_lost 9, infeasible:h_e 4, max_steps 3. L'ninkiler lost 4, robot_table_force 2. Kalın (7–12 mm) Book/Disk'te direct_pinch'in "uygulanamaz" dediği durumları L çözüyor.
- plate: eşit. push_rim'in 2 hatası remeasure; L'nin 2 hatası Plate5'te robot_table_force (bastırıp sürüklemede masaya fazla kuvvet). Plate'te ayrı bir el yazımı beceriye gerek kalmadığından `learned` sırası (L flat + plate) seçildi; `learned_flat`'a gerek yok.
- rigid_all, kalınlığa göre (L / isaac): 2 mm 77/72, 5 mm 81/68, 7 mm 77/74, 10 mm 80/75, 12 mm 78/77. L her kalınlıkta önde.
  - L hataları: lost 14, dropped 7, robot_table_force 4, push_no_touch 1, push_short 1. isaac: object_lost 33, max_steps 16.
- Tekrar mekanizması seyrek devreye girdi: 420 bölümün 7'sinde ikinci deneme, 4'ü başarılı.
- Açık sorun: robot_table_force (toplam 8 bölüm) bastırıp sürükleme eylemlerinden geliyor. l4 verisi bunu cezalandırıyor (güvenlik hatası başarısız etiketli).

## Masa kuvveti hatası: tur bazında kuvvet riski (2026-12-24, olumsuz sonuç)
Amaç: robot_table_force durmalarını sabit bir kural eklemeden, seçime ceza olarak katıp azaltmak.

**İlk gözleme dayalı ceza işe yaramıyor.** Kuvvet modeli Q_f(o0, a_p) politikanın seçtiği bastırmalarda durmaları AUC 0,54–0,59 ile sıralıyor (l3 politika verisi, eğitimde yok); Q_p'nin kendisi 0,69.

**Risk tur durumuna bağlı** (`over_log`'dan geri çıkarılan turlar, eğitim verisi):

| önceki tur | bastırıp sürükleme | arkadan itme |
|---|---|---|
| nesne geri kaydı | 839 turda %14,8 durma | 862 turda %0 |
| kaymadı | 14055 turda %0,6 | 7094 turda %0,1 |

**Yöntem** (`learn_policy.ForceAware`, `tools/train_force.py`): her ölçümden sonra a_p = argmax LCB Q_p(o0, a) − λ·P(durma | tur durumu, a). Risk modeli l3 politika verisinde (eğitimde yok) AUC 0,86 ve kalibre. λ = 1, test görülmeden sabitlendi.

**Eşli test** (`tools/run_force_eval.sh`, `tools/summarize_force.py`; l3, yeni tohumlar 3000000+, 3100000+, 3200000+; koşul başına 750 bölüm):

| | l3 | l3 + kuvvet riski | yalnız l3 / yalnız yeni | McNemar p |
|---|---|---|---|---|
| başarı | 684/750 (%91,2) | 684/750 (%91,2) | 30 / 30 | 1,0 |
| kuvvet durması | 13 | 7 | 8 / 2 | 0,11 |

- Havuz bazında başarı (l3 / yeni): örnek 225/223, sınıf 237/237, nonflat 222/224 (her biri 250).
- Kuvvet durması azalırken lost 31'den 36'ya, dropped 12'den 18'e çıktı.
- Kip değiştirilen 20 bölümde başarı 11, aynı bölümlerde l3 13. Eğitim verisinde kip bölüm boyunca sabitti; geri kayma sonrası arkadan itmenin güvenli görünmesi kip değiştirmeye genellenmedi.
- Kalan 7 durmanın 5'i Disk3'te (2–3 mm), 4'ü ilk turda; tahmin edilen risk ~%1.
- En zayıf kategoriler (l3): Disk 25/50, Keyboard 31/45.
- Karar: uçtan uca sisteme bağlanmadı; son sistem l3.
- Not: `--match` koşularında `ep/<tohum>.npz` kalınlıklar arasında üstüne yazılıyor; bu gözlem dosyaları eğitim ya da değerlendirmede kullanılmamalı (satırlar etkilenmez).

## Tur bazlı başarı modeli: RoundQ (2026-12-25, olumlu sonuç)

- Her yeniden ölçümden sonra itme parametreleri `Q_r(tur durumu, a)` ile yeniden seçilir (`learn_policy.RoundQ`, eğitim `tools/train_round.py`, 1600 keşif bölümü). Parametre yalnızca kazancın alt sınırı pozitifse değişir. İlk tur l3 ile aynı.
- İlk test (750 eşli bölüm, ForceAware ile aynı seed'ler): 684 → 717 (%91,2 → %95,6), p = 2,7e-5.
- **Doğrulama (750 yeni eşli bölüm, seed 4000000/4100000/4200000): 692 → 711 (%92,3 → %94,8), p = 0,020.** Raporda bu sayı kullanılacak. Havuzların hiçbiri tek başına anlamlı değil (sınıf 238→241, örnek 229→236, düz olmayan 225→234).
- Nesne kaybı 33 → 22. Masa kuvveti durması değişmedi (8 → 8): bu yöntem kuvvet hatasını çözmüyor.

## El, yeniden ölçümü bozuyor mu? (2026-12-25, hayır)

- Şüphe: yeniden ölçümde el nesnenin kenarını kapatıyor ve taşma eksik ölçülüyor. Kaba hesap (ortanca −4,2 mm) yanlıştı.
- Doğrudan ölçüm (simülasyondaki gerçek pozla, 681 tur): hata ortancası −0,1 mm, 5 mm'den büyük hata %1,2 (el yerinde) ve %1,0 (el çekilmiş).
- El çekilerek ölçme (`--clear`): 259/272, aynı bölümlerde RoundQ 258/272. Fark yok; koşu bu yüzden 272 bölümde durduruldu. Sisteme eklenmedi.

## VLM ile turlar arası hata tahmini (2026-12-25, çevrimdışı)

- Model: qwen3-vl:4b (ollama, yerel). Düşünmesiz evet/hayır olasılığı, simülasyonla aynı anda: ilk soru 0,28 s, aynı görüntüye ek soru 0,04 s; beş soru tur başına 0,42 s. Düşünerek yanıt ortanca 1,9 s, p95 9,6 s.
- 1178 kayıtlı tur (278'i 81 başarısız bölümden), AUC: sayısal RoundQ 0,826 [0,776, 0,869]; VLM "başarısız olur mu" 0,490, "düştü mü" 0,444; en iyi VLM sorusu (çift seed'lerde seçildi, tek seed'lerde ölçüldü) 0,703 [0,606, 0,792].
- Sayısal + VLM: 0,840, sayısal tek başına 0,822; fark +0,018 [−0,004, 0,038].
- Düşünme modu: başarılı bölümlerin 80/80'ine "başarısız olacak", 73/80'ine "masada değil" dedi. Kullanılamaz.
- El çekilmiş net görüntüler VLM'i düzeltmedi (278 tur, yalnızca 10 başarısız bölüm).

### VLM kapalı çevrimde (300 yeni eşli bölüm, 2–3 mm, 3 havuz)
- Alarm (`isaac/vlm_alarm.py`): kayıtlı turlarda öğrenilen lojistik skor, eşik kayıtlarda %5 yanlış alarm. Alarmda itme planı değişir; tepki iki koşulda aynı, fark yalnızca alarmı kimin verdiği.
- Başarı: alarm yok (RoundQ) 274, sayısal alarm 275, sayısal + VLM alarmı 278. VLM / sayısal p = 0,65; VLM / alarm yok p = 0,50. Masa kuvveti durması 9 / 11 / 10.
- Alarm sayısı: sayısal 45 (26 bölüm), VLM'li 20 (14 bölüm). VLM'in eklediği süre tur başına 0,43 s (p95 0,49).
- Karar: VLM sisteme eklenmedi. Test küçük bir katkıyı dışlayamaz; sonuç bu 4B model ve bu sorular için geçerli.

### RoundQ uçtan uca (e2e v4, `tools/run_e2e_v4.sh`, v3 ile aynı bölümler)
| aile | v3 (l3) | v4 (l3 + RoundQ) | yalnız v4 / yalnız v3 | p |
|---|---|---|---|---|
| flat (250) | 244 | 241 | 6 / 9 | 0,61 |
| plate (50) | 48 | 46 | 2 / 4 | 0,69 |
| rigid_all (420) | 393 | 399 | 16 / 10 | 0,33 |
| toplam (720) | 685 | 686 | 24 / 23 | 1,0 |

- Doğrulamadaki +2,5 puan uçtan uca görülmedi. Uçtan uca havuzların çoğu eğitimde görülen nesneler ve l3 orada zaten %95 dolayında.
- Masa kuvveti durması toplam 8 → 8. 8 durmanın 3'ü ilk turda (RoundQ devreye girmeden) oldu.
- Karar: son sistem v3 (l3) kaldı; `--round-q` isteğe bağlı.

### Robometer-4B, turlar arası kareler (2026-12-25, çevrimdışı)
- Robot videolarından ilerleme/başarı tahmini için eğitilmiş model (Qwen3-VL-4B tabanlı; `tools/robometer_model.py`, `~/musa_work/robometer`). Tur başına bir kare, 241 bölüm (81 başarısız), 956 tur.
- AUC: sayısal RoundQ 0,825; Robometer düşük ilerleme 0,579, düşük başarı olasılığı 0,555. Birleşim 0,805, sayısal tek başına 0,814: katkı yok. Ekran kartında bölüm başına 0,28 s.

### Robometer-4B, tam bölüm videosu (2026-12-25)
- 116 bölüm (round_confirm'de l3 ile başarısız 58 + rastgele başarılı 58; yeniden koşuda 32 başarısız, 84 başarılı). 2 s'de bir kare, ortanca 21 kare, video başına 0,92 s. `tools/robometer_video.py`.
- Bölüm sonunda başarısızlığı ayırt etme: AUC 0,875 [0,773, 0,960] (başarı olasılığı), 0,893 [0,796, 0,967] (ilerleme). p > 0,5 eşiğinde başarıların %71'ine, başarısızların %16'sına "başarılı" diyor.
- Bölüm sürerken: 10. saniyede AUC 0,546 (ilerleme) ve 0,391 (başarı olasılığı), 15. saniyede 0,620 ve 0,510. Güven aralıkları rastgele düzeyi içeriyor ya da onun altında: önceden uyarı yok.
- Doğru ayırdığı lost ve safety hatalarını sistem zaten kendisi algılıyor. Kaldırmadan sonra düşürmede (n = 3) başarı olasılığı ortancası 0,72: yanlış.
- Karar: kapalı çevrime eklenmedi.
