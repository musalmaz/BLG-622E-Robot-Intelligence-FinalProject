# Faz 9 notları

Yol haritası: `docs/faz9_yol_haritasi.md`.

**Canlı izleme:** `python run_skills_live.py --scene <sahne>` (ekran gerekir). Her bölümde MuJoCo penceresi açılır. Terminale şunlar yazılır: ölçülen sahne özellikleri, her becerinin uygulanabilir olup olmadığı (değilse sağlanmayan koşullar), seçilen beceri, aşama geçişleri ve sonuç. Hiçbir beceri uygulanamıyorsa sahne `--hold` saniye hareketsiz gösterilir. Tuşlar: SPACE duraklat/devam, N sonraki bölüm, ESC çık. Seçenekler: `--perception oracle|noisy_depth|sgbm|ffs`, `--skill auto|direct_pinch|edge_slide`, `--camera free|frontview|stereo_left|stereo_top_left`, `--speed`. Ekransız: `tools/preview_skill_scenes.py` (PNG).

## 9.0 Altyapı: beceri arayüzü

**Ne yapıldı:** Faz 0–8 sistemi (kenara kaydırma, C) davranışı değiştirilmeden bir beceri arayüzünün arkasına taşındı. Yeni beceriler (A, B, D) aynı arayüzle eklenecek.

| bileşen | dosya | görev |
|---|---|---|
| `Skill` | `thinobj/skills/base.py` | `applicable(özellikler) -> Applicability(ok, reasons, margins)`, `overrides()` (geometriden config parametreleri), `phases()` (durum makinesi aşamaları), `recovery` (kapalı çevrim tanımı) |
| `SceneFeatures` | `thinobj/skills/base.py` | formülasyon §1: L, W, t, h_e, kesit, duruş, d_edge, arka uç, kenar engeli, duvarlar, boşluk, ortam tipi. Algının henüz ölçmediği alanlar `None` (9.2'de doldurulacak) |
| `GripperSpec` | `thinobj/skills/base.py` | w_max 80 mm, b_f, h_f, l_c = 20 mm (Faz 7b `overhang_grip`), h_min = 15 mm **yer tutucu** (9.3'te kalibre edilecek) |
| `probe_features` | `thinobj/skills/base.py` | Bölüm başında sahneyi bir kez ölçer. Ayrı bir rastgele sayı üreteci kullanır ve yürütücünün algı durumuna yazmaz, böylece sonraki beceri yürütmesi değişmez |
| `EdgeSlide` (C) | `thinobj/skills/edge_slide.py` | aşamalar = `slide_pinch`, parametre = feedback modu `overhang_grip = l_c`, kurtarma = Faz 6 tablosu |
| `RecoverySpec` | `thinobj/control/recovery.py` | `ClosedLoopFSM`'in sabit aşama numaraları (itme 0, hizalama 1, sokma 2) ve hata sınıflandırması beceri başına tanımlanır. Varsayılan: kenara kaydırma (eski davranış) |
| seçici | `thinobj/skills/__init__.py` | `select_priority`: formülasyon §3 sırası (A > B > D > C) içinde ilk uygulanabilir beceri. Hiçbiri uygun değilse `infeasible`. 9.7'de VLM ve öğrenilmiş seçiciler eklenecek |
| değerlendirme | `eval_skills.py`, `thinobj/skills/runner.py` | `--skill <ad>`: o beceriyi her sahnede koşar (sahne × beceri matrisi, regresyon). `--skill auto`: seçici. Her satıra sahne özellikleri ve tüm becerilerin uygulanabilirlik sonuçları yazılır |

**C'nin uygulanabilirlik koşulu (`EdgeSlide.applicable`):** formülasyondaki koşullar, çalışan sistemin sabitleriyle yazıldı:

- **Taşma aralığı boş değil:** o_min = l_c (20 mm) ≤ o_max = arka uç − `overhang_max_com` (ağırlık merkezi sınırı, `overhang_goal` ile aynı). Kısa nesneler (örneğin 20 mm yarıçaplı bozuk para) elenir.
- **Erişim:** itici başlangıcı y = merkez − arka uç − 2 cm ≥ 0,13 m. Faz 8 Broad incelemesinde ölçülen dirsek eklemi sınırı (montaj y=0,72, z=0,22 için).
- **Kenar serbest:** algı henüz ölçmüyor, `None` = serbest kabul edilir (9.2).
- **Nesne masada:** d_edge > 0.
- **Bilinçli fark:** formülasyondaki h_e < h_min koşulu C için eleme koşulu yapılmadı. Kalın bir nesne de kaydırılabilir. Kalınsa A'yı tercih etmek seçicinin sıralamasıdır, böylece A başarısız olursa C yedek olarak kalır. h_min − h_e yalnızca bilgi olarak kaydedilir.

**Küçük düzeltme:** `configs/final.yaml`'de `control:` anahtarı iki kez yazılmıştı. YAML ikinciyi alıp ilkini (`strategy: slide_pinch`) siliyordu. Varsayılan değer aynı olduğu için Faz 8 sonuçları etkilenmedi. Anahtarlar birleştirildi.

### Regresyon

Beceri yolu (`eval_skills.py --skill edge_slide`, sahne ölçümü açık), Faz 8 nihai sisteminin (`eval_planner.py --cond fixed_grip`, `results/faz8/final/rule`) aynı tohumlarıyla bölüm bölüm karşılaştırıldı: SGBM, kural izleyici, kurtarma, kutu/disk × 2/3/5/7/10 mm × tohum 900000–900003, toplam 40 bölüm.

- **40/40 bölüm aynı:** sonuç, hata nedeni ve adım sayısı birebir eşleşiyor. 39 başarı (eski 39); tek hata disk 2 mm tohum 900003, iki yolda da `safety:robot_table_force`.
- Sahne ölçümünün yan etkisi yok: adım sayıları aynı olduğu için yürütme değişmemiş.
- Uygulanabilirlik filtresi 40/40 sahnede C'yi uygulanabilir buldu. Birim testi Faz 8 havuzunun tüm boyut, açı ve yerleşim aralığını kapsıyor (`tests/test_skills.py`).
- Betik: `tools/run_faz9_regression.sh`, kontrol: `python3 tools/faz9_regression_check.py`. Testler: 47 geçiyor.

**Sınırlar:** regresyon 40 bölümle sınırlı ve yalnızca SGBM ile kural izleyici yapılandırmasında (nihai sistem) koşuldu. Öğrenilmiş izleyici ve diğer algı modları için arayüz aynı kodu kullanıyor (`ClosedLoopFSM`, `make_monitor`), ama bölüm bölüm karşılaştırılmadı.

## 9.1 Sahneler

Formülasyon §4'teki beş sahne kuruldu (`thinobj/env/scenarios.py`, `SKILL_SCENES`). Her sahnenin config değişiklikleri, beklenen becerisi ve varsayılan kalınlıkları tanımlı. `thickness_mm` şekle göre anlam taşır: kutu/disk için kalınlık, kalem için çap, tabak için taban kalınlığı.

| sahne | nesne / düzenek | beklenen beceri | h_e (erişilebilir kenar yüksekliği) |
|---|---|---|---|
| `flat_table` | kitap veya disk, açık masa (Faz 8 sahnesi, değişmedi) | C kenara kaydırma | kalınlık (2–10 mm) |
| `pen_table` | yatık kalem/pipet: silindir, çap 6–10 mm, uzunluk 14 cm × ölçek | A doğrudan sıkıştırma | çap |
| `plate_table` | servis tabağı (`data/service_plate.jpg`): ayak, düz orta kısım, dışa yükselen kenar; kenarın dudağı masanın üstünde asılı (ilk sürüm: düz taban ve dik halka, aşağıdaki bölüme bakın) | **rim_lift: alttan kaldırma** | dudak üstü 22–28 mm, dudak altı boşluk 19–25 mm |
| `pen_holder` | dik kalem, 16 parçalı kalemlikte (iç yarıçap 22 mm, yükseklik 9 cm) | B eksen boyunca çıkarma | tutucunun üstünde kalan kısım 25–59 mm |
| `card_drawer` | kitap/kart, 4 duvarlı çekmecede (6 cm yüksek, her duvar nesnenin çevrel yarıçapından 1–4 cm uzakta) | D duvara yaslama | kalınlık; serbest kenar yok |

**Uygulama:**
- Nesneler (`thinobj/env/objects.py`) robosuite `CompositeObject` olarak kuruldu: tek gövde ve serbest eklem. Böylece yerleştirme, `cube_body_id` ve nesne maskesi kutudaki gibi çalışıyor.
- Kalemlik ve çekmece, Faz 8 duvarları gibi statik kutular (`_add_walls` / `_place_walls`). Her bölümde nesne konumuna göre yerleştiriliyor.
- Eski sahnelerin rastgele sayı sırası değişmedi. Kısa regresyon (kutu/disk × 2/10 mm, 4 bölüm) Faz 8 sonuçlarıyla adım adım aynı.
- **Başarı ölçütü** genelleştirildi: kalem ve tabakta nesnenin en alt noktası çarpışma geometrilerinden hesaplanıyor (`body_bottom_z`), ölçüt aynı (4 cm yukarıda, 2 s). Kalemlikte referans masanın değil **tutucu kenarının** üstü: kalem tamamen çıkıp kenarın 4 cm üstüne çıkmalı.

**Bulunan ve düzeltilen fiziksel sorunlar:**
- **Yuvarlanan kalem:** varsayılan temas modelinde (condim 3) yuvarlanma sürtünmesi yok. Yuvarlak kalem reset sonrası 2 s'de 4–8 mm yuvarlanıyordu. Kaleme condim 6 ve yuvarlanma sürtünmesi 2e-3 verildi. Kayma artık 0,5 mm, kutu ile aynı ve yalnızca yerleşmeden kaynaklanıyor. Gerçek kalemlerin çoğu da bu yüzden altıgen.
- **Kalemlikteki eğim:** kalem önce rastgele eğimle konuyordu. Hangi açıyla başlarsa başlasın ~21°'ye düşüp 12 mm kayıyordu, çünkü dayanma noktası kalemin ucu değil tutucunun kenarı. Kalem artık doğrudan denge eğimine konuyor: tan θ = (2(r_i − r) − 0,5 mm) / H, azimut rastgele. Yerleşme kayması 0,6–0,7 mm. Bir durumda (8 mm kalem, tohum 1) kalemin tabanı 16-genin köşesine 3,7 mm kayıp duruyor.

**Doğrulama:** `tools/preview_skill_scenes.py` her sahneyi kurup 2–3 s bekletiyor; kaymayı, son hızı ve yüksekliği raporluyor, görüntüleri `results/faz9/scenes/contact_sheet.png` dosyasına yazıyor. `tests/test_skill_scenes.py` beş sahnede şunları kontrol ediyor: yerleşme, h_e, kalemliğin halka sayısı ve kalemin içeride kalması, çekmece duvarlarının nesneyi dört yandan çevirmesi, kalemliğin kalemsiz kurulamaması. Testler: 53 geçiyor.

**Sınırlar ve 9.2'ye kalanlar:**
- Algı yeni şekilleri henüz tanımıyor. `oracle_state` ve stereo tahmincisi yalnızca kutu/disk biliyor. `SceneFeatures` kalem, tabak ve düzenekler için 9.2'de doldurulacak (kesit tipi, ana eksen, kalemlik ve çekmece duvarları, kenar engeli).
- Kalemlik ve çekmece duvarları dokusuz. Stereo eşleştirme için dokuya 9.2'de bakılacak.
- Kalem çapı 6–10 mm. Pipet gibi ince ve hafif nesneler aynı modelle, daha küçük çap ve kütleyle kurulabilir ama ayrıca denenmedi.
- Kalemlikte eğim her zaman denge eğimi (~20–22°). Dik duran kalem fiziksel olarak kararsız olduğu için yok.

## 9.3 A: Doğrudan sıkıştırma ve h_min kalibrasyonu

**Beceri (`thinobj/skills/direct_pinch.py`):** aşamalar sırasıyla:

1. **Yaklaş:** kavrama noktasının üstüne git. El aşağı bakar, kapanma ekseni kaleme veya tabak kenarının duvarına diktir. Gripper simetrik olduğu için el yaw'ı ±90° içinde tutulur.
2. **İn:** parmak masaya ya da nesneye değene kadar 3 cm/s ile in (normal kuvvet > 3 N), sonra 1 mm geri çık.
3. **Kapat:** açıklık nesne genişliğinin yarısından küçükse `miss`.
4. **Kaldır**, sonra **tut**.

Kavrama noktası:
- **Kalem:** merkez.
- **Tabak:** kenarın robota en yakın noktası.
- **Yassı nesne:** merkez, kısa kenar boyunca kapanarak.

Kalem ve tabak özellikleri şimdilik simülasyondan geliyor (`sim_features`); algıları 9.2'de eklenecek. Yassı nesnelerde seçili algı modu (SGBM) kullanılıyor.

**Uygulanabilirlik:**
- h_e ≥ h_min (kesit tipine göre)
- kavrama genişliği ≤ w_max − 5 mm
- nesne yatık olmalı; kalemlikteki dik kalem A değil B'dir
- yan boşluk henüz ölçülmüyor (9.2)

### Kalibrasyon (h_min)

A, giderek incelen nesnelerde uygulanabilirliğe bakılmadan **zorla** koşuldu. Nesne konumu simülasyondan alındı, izleyici ve kurtarma yok, hücre başına 20 bölüm, tohumlar 910000+. Betikler `tools/run_faz9_calibration{,2,3}.sh`, tablo `python3 tools/faz9_calib_table.py`, ham veri `results/faz9/calib/`.

| kenar tipi | 1 mm | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm | 12 mm |
|---|---|---|---|---|---|---|---|
| yassı: Faz 8 kitapları (W 58–78 mm) | 0/20 | 0/20 | 12/20 | 13/20 | 20/20 | 20/20 | |
| yassı: Faz 8 diskleri (Ø 51–69 mm) | 1/20 | 11/20 | 15/20 | 18/20 | 20/20 | 20/20 | |
| yassı: dar şerit (30 × 100 mm) | 0/20 | 6/20 | 13/20 | 18/20 | 20/20 | 20/20 | |
| **yassı toplam** | 1/60 | 17/60 | 40/60 | 49/60 | **60/60** | 60/60 | |
| yuvarlak çubuk (kalem, Ø) | 0/20 | **20/20** | 20/20 | 20/20 | | 20/20 | 20/20 |
| tabak kenarı (15–25 mm, Ø 13–17 cm) | | | | | | | 20/20 |

(Çubukta 4, 6 ve 8 mm de 20/20.)

- **Yassı kenarda h_min = 7 mm** (60/60, Wilson %95 GA alt sınırı ~%94). 5 mm'de %82, 3 mm'de %67, 2 mm'de %28.
  - Başarısız kavramaların hepsi `miss`: açıklık 2,5–3,7 mm'ye kapanıyor. Yani parmak ucu alçak kenarın üstünden kayıp boşa kapanıyor.
  - **Genişlik belirleyici değil.** 30 mm şerit ile 58–78 mm kitap aynı eğilimi gösteriyor; kitaplarda 75 mm'den dar ve geniş olanlar eşit oranda başarısız.
- **Yuvarlak çubukta h_min = 2 mm.** Parmak ucu dokunup 1 mm geri çekildiğinde çubuğu ekseninin üstünden yakalıyor. 1 mm çubuk kavranıyor ama kaldırırken düşüyor (20/20 `dropped`). 1 ile 2 mm arası ölçülmedi.
- **Formülasyonla ilişkisi:** "belirleyici olan kalınlık değil kenar yüksekliği" tezi simülasyonda doğrulandı. Aynı 2 mm'de yuvarlak çubuk 20/20, yassı kitap 0/20 başarılı. C'nin gerekçesi de korunuyor: 2–5 mm yassı nesnede A %28–82 başarı alırken C Faz 8'de %92–98 başarıyordu.
- **Sınır:** bu MuJoCo'nun parmak ve temas modeli. Gerçek Panda'da yumuşak ped ve uç geometrisi h_min'i değiştirir; sayılar simülasyona özgü.
- **Düzeltilen hata:** tabakta ilk kavrama noktası kenarın robottan uzak tarafındaydı. O nokta dirsek sınırı bölgesine düşüyordu (y < 0,13) ve 16/20 bölümde el aşağı inemedi. Robota yakın tarafa alınca 20/20 başarılı. Kaldırma aşaması ayrıca nesnenin yüksekliğine bakıyor: kol hedefe tam varamasa da nesne eşiğin üstündeyse başarı sayılıyor.
- **l_c ölçülmedi.** C için Faz 7b'nin 20 mm değeri kullanılmaya devam ediyor.

`GripperSpec` içine `h_min_flat = 7 mm` ve `h_min_round = 2 mm` yazıldı. C'ye de **yassı kesit** koşulu eklendi: itilen yuvarlak çubuk yuvarlanır ve C hiç çubukta denenmedi. Böylece 1 mm çubukta hiçbir beceri uygulanabilir değil ve bölüm "uygulanamaz" olarak raporlanıyor.

### Seçim doğrulaması: 7 ve 10 mm yassı nesnelerde A mı C mi?

Sabit öncelikli seçici (A > C) Faz 8 nihai doğrulamasının sahnelerinde ve tohumlarında koşuldu: SGBM, C için kural izleyici ve kurtarma, kutu/disk × 7/10 mm × 50 tohum, 200 bölüm. Faz 8'de yalnızca C ile alınan sonuçlarla eşleştirildi (`python3 tools/faz9_pair.py results/faz9/auto_flat/skill_auto_sgbm.jsonl results/faz8/final/rule/plan_fixed_grip_g20_sgbm.jsonl`).

| hücre | seçici (A/C) | yalnızca C (Faz 8) | yalnızca seçici / yalnızca C başarılı | p | seçilen |
|---|---|---|---|---|---|
| kutu 7 mm | 98,0 | 94,0 | 2 / 0 | 0,50 | A 32, C 18 |
| kutu 10 mm | 100 | 96,0 | 2 / 0 | 0,50 | A 34, C 16 |
| disk 7 mm | 100 | 100 | 0 / 0 | 1,0 | A 48, C 2 |
| disk 10 mm | 100 | 100 | 0 / 0 | 1,0 | A 50 |
| **toplam** | **99,5** [97,2–99,9] | 97,5 | 4 / 0 | 0,125 | A 164, C 36 |

- Seçici 200 bölümde 199 başarı aldı, yalnızca C 195. Fark **anlamlı değil** (p=0,125). Doğru okuma: kalın yassı nesnede A en az C kadar iyi ve daha basit (itme yok, 5 aşama). Tek hata C'nin seçildiği bir bölümde `robot_table_force`.
- C'nin seçildiği 36 bölümün nedenleri:
  - **Genişlik (31):** 75 mm'den geniş kitaplar A'nın genişlik koşulunu geçemiyor.
  - **Eşik etkisi (5):** SGBM, gerçekte 7 mm olan nesneyi 6,89–6,99 mm ölçtü. SGBM kalınlık hatası küçük (σ ≈ 0,1 mm) ama tam eşikte seçimi değiştiriyor. C 7 mm'de de çalıştığı için zararsız.
- Kalem ve tabak kalibrasyon sahnelerinde, yeni h_min ile seçici 2–12 mm çubukların ve tüm tabakların hepsinde A'yı seçiyor (160 + 20 bölüm, hepsi başarılı). 1 mm çubukta hiçbir beceri seçilmiyor. Bu **örneklem içi**: h_min aynı koşulardan belirlendi.

**Sınırlar:**
- A'nın kapalı çevrimi yok (9.6).
- Kalem ve tabak algısı yok (9.2).
- Kalabalık sahnede yan boşluk ölçülmüyor.
- 7 mm eşiği yalnızca 5 ve 7 mm ölçümleri arasına konmuş. 6 mm yassı kenar ölçülmedi.

## 9.2 Algı: sahne özellikleri

**Ne yapıldı:** formülasyon §1'deki özellikler tek bir derinlik ölçümünden çıkarılıyor (`thinobj/perception/scene.py`). Bunlar:
- kesit (yassı / silindir), şekil (kutu, disk, tabak, kalem), duruş (yatık / dik)
- L, W, t, h_e, merkez, yön / kalem ekseni
- tabak kenarı (yarıçap, yükseklik, duvar kalınlığı)
- kalemlik (merkez, yarıçap, yükseklik)
- duvarlar (mesafe, yükseklik), kenar engeli (`edge_blocked`), yan boşluk (`clearance`)

Faz 3'teki gibi segmentasyon (hangi piksel nesne, hangisi düzenek) simülasyondan alınıyor; tüm geometri ölçülen derinlikten geliyor (gürültülü derinlik veya SGBM/FFS).

- **Sınıflandırma kuralları:**
  - **Dik kalem:** kalemliğin içinde ve kalemlik yüksekliğinin %80'inden uzun. Görünen noktaların 3B ana ekseni ve eksen boyunca en uç nokta kullanılıyor.
  - **Yatık çubuk:** uzun / kısa kenar > 3 ve yüksekliği genişliğinin yarısından fazla. İkinci koşul dar yassı şeridi ayırıyor.
  - **Tabak:** yüksek noktalar bir halka oluşturuyor, içi alçak.
  - **Diğerleri:** kutu/disk; ayrımı Faz 3'teki doluluk oranı yapıyor.
- **İkinci (tepe) stereo çifti** (`env.thin.stereo_top`): yan kamera çekmecenin içini göremiyor (6 cm duvarlar kartı tamamen gizliyor). Tepe çifti yalnızca yeni beceri sahnelerinde açık; Faz 8 sahnelerinin modeli değişmedi. Algı, nesneyi daha çok piksel gören çifti seçiyor. O görünümde ölçüm başarısız olursa diğer çifti deniyor.
- **Düzeneklere doku:** kalemlik ve çekmece duvarlarına gürültü dokusu eklendi, çünkü SGBM düz yüzde eşleşmiyor. Faz 8 duvarları değiştirilmedi.
- **Probe'a bağlandı (`probe_features`):**
  - `oracle` modunda simülasyon özellikleri kullanılıyor (`sim_features`, artık düzenekleri de içeriyor).
  - Diğer modlarda sahne algısı kullanılıyor.
  - Yan kameradan görülen kutu/diskte nesne alanları Faz 3–8 tahmincisinden geliyor: o tahminci uçtan uca doğrulandı ve konumu biraz daha iyi. Düzenek alanları sahne algısından geliyor.

**İki ölçüm hatası bulundu ve düzeltildi (ilk denemede, SGBM):**
- **Kalemlik yüksekliği:** yüksek yüzdelikle 3–7 mm fazla çıkıyordu (kenardaki stereo aykırı noktaları). Üst bandın medyanına geçildi; hata ±0,5 mm.
- **Kalemin açıkta kalan uzunluğu:** tüm noktaların 97. yüzdeliği ucu kesiyordu (−7 mm). Eksen boyunca en uç noktaya geçildi; hata ±1 mm.

**Değerlendirme** (`tools/eval_scene_features.py`, özet `python3 tools/faz9_perception_table.py`): her sahne, şekil ve kalınlık için 30 tohum (920000+), gürültülü derinlik ve SGBM, toplam 1140 ölçüm, simülasyonla karşılaştırma. Değerler mutlak hatanın medyanı / 95. yüzdeliği.

| kaynak | sahne | n | ölçüm | sınıf | kenar engeli | konum mm | h_e mm | yön ° | L mm |
|---|---|---|---|---|---|---|---|---|---|
| SGBM | kitap, açık masa | 150 | 150/150 | 150/150 | 150/150 | 0,8 / 2,1 | 0,2 / 0,4 | 0,2 / 0,9 | 0,7 / 2,3 |
| SGBM | disk, açık masa | 150 | 150/150 | 150/150 | 150/150 | 3,6 / 5,9 | 0,2 / 0,3 | – | 2,4 / 3,7 |
| SGBM | yatık kalem | 90 | 90/90 | 90/90 | 90/90 | 0,3 / 0,6 | 0,4 / 1,2 | 0,0 / 0,1 | 1,5 / 2,1 |
| SGBM | tabak | 30 | 30/30 | 30/30 | 30/30 | 1,2 / 1,8 | 0,5 / 1,0 | – | 3,2 / 4,3 |
| SGBM | kalemlikte kalem | 60 | 60/60 | 60/60 | 60/60 | 2,9 / 6,3 (kalemlik merkezi) | 0,4 / 2,1 | 1,0 / 9,7 (eksen) | – |
| SGBM | çekmecede kart | 90 | 90/90 | 90/90 | 90/90 | 0,1 / 0,2 | 0,5 / 0,7 | 0,0 / 0,1 | 1,4 / 1,8 |
| gürültülü | (aynı 6 sahne) | 570 | 570/570 | 570/570 | 570/570 | ≤ 4,8 / 7,1 | ≤ 2,2 / 2,4 | ≤ 0,8 / 1,6 | ≤ 2,4 / 7,2 |

- **Sınıflandırma ve kenar engeli iki kaynakta da 1140/1140 doğru**, ölçüm başarısızlığı yok.
- Gürültülü derinlikte yatık kalemin h_e'si (çapı) 2,2 mm fazla çıkıyor: üst yüzdelik gürültüyü topluyor. SGBM'de bu hata 0,4 mm. Kalem çapları 6–10 mm olduğu için yuvarlak h_min'e (2 mm) göre karar değişmiyor.
- Çekmecede yan boşluk (`clearance`) yaklaşık 2 mm az ölçülüyor (24 mm'ye karşı 26 mm).
- Yassı nesnelerde Faz 3–8 tahmincisiyle karşılaştırma (aynı sahneler, SGBM): kitap konumu 0,6 / 1,4 mm (yeni 0,8 / 2,1), disk konumu 2,5 / 4,8 mm (yeni 3,6 / 5,9). Kalınlık ve yön aynı. Probe bu yüzden yan kameradaki kutu/diskte eski tahminciyi kullanıyor.

### Uçtan uca (algılanan özelliklerle)

SGBM, sabit öncelikli seçici, tohumlar 930000+ (`tools/run_faz9_e2e.sh`, `results/faz9/e2e/`):

| sahne | bölüm | seçilen | sonuç |
|---|---|---|---|
| yatık kalem (6/8/10 mm) | 60 | A | **60/60 başarı** |
| tabak | 20 | A | **20/20 başarı** |
| çekmecede kart (2/3/5 mm) | 30 | yok | 30/30 `infeasible` (doğru: D henüz yok) |
| kalemlikte kalem (8/10 mm) | 20 | yok | 20/20 `infeasible` (doğru: B henüz yok) |

**Ret nedenleri doğru:**
- **Çekmece:** C için `edge_blocked`, A için `h_e` (kenar < 7 mm). Ayrıca bazı sahnelerde A için `clearance` veya `width`.
- **Kalemlik:** A için `pose_upright`, C için `cross_section_cylinder`.
- **D için not:** çekmece sahnelerinin 24/30'unda C'nin erişim koşulu da sağlanmıyor. Çekmece masa kenarından daha uzakta. D'nin robota en yakın (ön) duvarı kullanması gerekecek.

**Test altyapısı:** `tests/conftest.py` artık `MUJOCO_GL=egl`'i robosuite yüklenmeden önce ayarlıyor. `thinobj.env`'i `runner`'dan önce içe aktaran bir test modülü başka bir GL arka ucuyla açılıyordu ve ekran dışı `mujoco.Renderer` süreci sessizce öldürüyordu. Yeni algı testleri: `tests/test_skill_scenes.py::test_scene_perception` (6 sahne, gürültülü derinlik). Testler: 61 geçiyor.

**Sınırlar:**
- Segmentasyon simülasyondan geliyor (Faz 3 varsayımı). Gerçek RGB bölütleme (Faz 3'teki U-Net) yeni şekiller için eğitilmedi.
- FFS ile değerlendirilmedi.
- Kalem ve tabak tek nesneli sahnelerde ölçüldü. Kalabalık sahne ve nesneler arası boşluk yok.
- Ortam tipi (çekmece mi, kalemlik mi) geometrik olarak düzenek gövde adlarından çıkıyor. Bu anlamsal etiketi VLM'in vermesi 9.7'nin işi.

## Servis tabağı ve alttan kaldırma (rim_lift)

Kullanıcı isteği: tabak `data/service_plate.jpg`'deki gibi olmalı ve yandan değil **alttan** kaldırılıp tutulmalı. 9.1–9.3'teki ilk tabak (düz taban, dik halka kenar, A ile yukarıdan kenar duvarı sıkıştırma) bununla değiştirildi. O bölümlerdeki tabak sonuçları (A 20/20) eski modele ait.

**Model (`thinobj/env/objects.py: plate_object`):**
- **Gövde:** ayak halkası (0,45 R, 5 mm), üstünde düz orta kısım (0,55 R, 3 mm) ve dışa doğru 19–24° eğimle yükselen 24 parçalı kenar (3 mm kalınlık).
- **Boyutlar:** R = 10 cm × ölçek (çap 17–23 cm). Dudak üstü masadan 22–28 mm, dudak altı boşluk 19–25 mm. Kütle 100–250 g (melamin ile hafif porselen arası; ince nesnelerin 5–30 g'ı yerine).
- **Görünüm:** krem sır, kenarda mavi fırça izleri. Doku stereo eşleştirme için ince benek de içeriyor.
- **Yerleşim:** yakın dudak masa kenarından 3–12 mm içeride (`plate_edge_gap`); gerekçesi aşağıda.

**Beceri (`thinobj/skills/rim_lift.py`):** el, kenara kaydırmanın kavramasındaki gibi yatay; parmaklar düşey kapanıyor. Sıra:

1. El, ölçülen kenar eğimi kadar aşağı eğilir. Böylece parmaklar kenar yüzeyine paralel kayar. Yatay giren alt parmak, ayağa doğru alçalan kenar altına çarpardı.
2. Parmaklar ~16 mm açılır. Gripper'da kısmi açıklık komutu yok: tam açıktan 8 kapama adımı verilip tutuluyor.
3. El, dudağın robota en yakın noktasından kenar boyunca 12 mm içeri girer: alt parmak dudağın altına, üst parmak üstüne.
4. Kapat, kaldır (yukarı ve hafifçe kenardan dışarı), tut.

**Uygulanabilirlik:**
- **Dudak altı boşluk ≥ 18 mm.** Dudağın alt yüzü üstten görünmüyor. Ölçülen dudak üstünden 4 mm (varsayılan dudak kalınlığı) düşülüyor.
- **Yakın dudak serbest kenara ≤ 15 mm.** Panda el gövdesi kavrama noktasının 26 mm arkasından başlıyor ve kapanma ekseni boyunca ±10 cm uzanıyor. Yatay kavramada gövde ancak masa kenarından taşarak masaya çarpmıyor. Daha içerideki bir tabak için önce hazırlık becerisi (E: kenara itme) gerekir; yapılmadı.
- **Kenar engelsiz.**
- A (yukarıdan sıkıştırma) artık tabaklara uygulanmıyor. Öncelik: A > rim_lift > B > D > C.

**Bulunan sorun: gripper kuvveti.** robosuite'un Panda parmakları konum kontrollü (kp = 1000 N/m, sınır 20 N). Kuvvet "kapanmaya kalan mesafe × kp" kadar: 3 mm'lik dudakta parmak başına yalnızca ~1,6 N. 145 g'lık tabak kaldırmanın başında kayıp düşüyordu (5/5 `dropped`). Gerçek Franka eli ~70 N ile kavrar. `env.thin.gripper_kp` ayarı eklendi (varsayılan 0 = robosuite değeri). Tabak sahnesinde 20000 kullanılıyor: 1 mm sıkıştırmada parmak başına 20 N sınırına ulaşıyor (toplam 40 N). Faz 8 sahneleri değişmedi.

**Ayar** (6 tabak, tohum 940000–940005, simülasyon pozu, 12 ayar):
- ~8 mm açıklıkta üst parmağın çarpışma ağı uçta pedin ötesine uzanıyor ve kenarın üstüne basıyor (`miss`).
- ~24 mm açıklıkta alt parmak masaya çarpıyor (`robot_table_force`).
- Seçilen ayar: ~16 mm açıklık, 12 mm giriş, kavrama noktası dudak merkezinin +4 mm üstü. Yükseklik ofseti +0 / +2 / +4 mm için sırasıyla 3/6, 5/6, 6/6.

**Doğrulama** (yeni tohumlar 950000–950039, 40 tabak, ayarda kullanılmadı; `tools/run_faz9_rim_lift.sh`, `run_faz9_rim_lift2.sh`, `results/faz9/rim_lift/`):

| özellik kaynağı | seçilen | başarı |
|---|---|---|
| simülasyon (oracle) | rim_lift 40/40 | **40/40** |
| SGBM algısı | rim_lift 39/40 | **39/40** |

- SGBM'deki tek hata kavrama hatası değil. Ölçülen dudak yüksekliği eşiğin 0,1 mm altında kaldı ve beceri uygulanamaz sayıldı (`lip_gap`). Eşik, ayarda ve doğrulamada denenen en alçak dudakta (22 mm) duruyor; daha alçak tabaklar denenmedi.
- **Algı düzeltmesi:** ilk geçişte SGBM 30 tabağın 30'unu 17 mm kalınlığında disk olarak okudu. Eski tabak testi ("yüksek noktalar ince bir halka") yeni tabakta tutmadı, çünkü yükselen kenar alanın ~%70'i. Yeni test radyal yükseklik profili: dış bandın medyanı merkezden 6 mm yüksekse tabak. Sonrasında:

| kaynak | n | sınıf | konum mm | dudak üstü (h_e) mm | kenar eğimi ° |
|---|---|---|---|---|---|
| SGBM | 30 | 30/30 | 0,3 / 0,6 | 0,2 / 0,4 | 0,3 / 0,5 |
| gürültülü | 30 | 30/30 | 0,3 / 0,5 | 0,1 / 0,2 | 0,0 / 0,1 |

**Sınırlar:**
- **Kütle:** yalnızca 100–250 g denendi. Ağır porselen (400–600 g) denenmedi.
- **Parmak kuvveti:** 20 N sınırı simülasyon modelinden geliyor.
- **Konum:** dudağın masa kenarına yakın olması gerekiyor. Masanın ortasındaki tabak için E becerisi (kenara itme) yok.
- **Kapalı çevrim yok:** dudak kaçarsa (`miss`) yeniden deneme yapılmıyor (9.6).
- **Ayar örneklemi küçük:** 6 tabakla seçildi, doğrulama 40 tabakla yapıldı.

## 9.4 B: Eksen boyunca çıkarma (kalemlikteki kalem)

**Beceri (`thinobj/skills/axial_extract.py`):**
1. El kalemin ekseni boyunca yukarıdan gelir (yaklaşma = −eksen). Kapanma ekseni eğim düzlemine dik ve yatay: parmaklar kalemin dayandığı kenara değil yanlara açılır. Gripper yarım dönüşe göre simetrik olduğu için iki kapanma yönünden mevcut el yönelimine yakın olan seçiliyor; diğeri bilek sınırlarına takılıyordu.
2. **Kavrama noktası alçakta,** tutucu kenarına yakın: parmak uçları (kavrama noktasının 12,5 mm ötesi) kenarın 5 mm üstünde kalıyor ve uçtan en fazla 10 cm aşağı iniliyor.
3. Kapat. Açıklık 3 mm'den küçükse `miss`.
4. Eksen boyunca tutucu derinliği / cos(eğim) + 5 cm çek, sonra 5 cm düşey kaldır, tut.
5. Kalem yükselmediyse `jammed` (parmaklar hâlâ kalemdeyse) ya da `slipped` olarak raporlanıyor.

**Uygulanabilirlik:** nesne dik ve kalemlikte, eksen boyunca açıkta kalan uzunluk ≥ 22 mm (parmak ucu erişimi + kenar payı + en az kavrama derinliği), genişlik gripper açıklığının içinde. Öncelik: A > rim_lift > **B** > D > C.

**Montaj sorunu ve karar:** Faz 8 montajında (taban masanın 58 cm altında, kenara kaydırmanın kenar altı kavraması için) el kalemlik üstünde masanın ancak ~10–14 cm yukarısına ulaşıyor. Kalem ucu 12–16 cm yükseklikte (ilk denemede 8 bölümün 6'sı `approach_unreachable`). Kalemliği 7 cm'ye indirmek ve alçaktan kavramak kenara yakın sahnelerde 4/8 verdi; kenardan uzaktakiler yine erişim dışındaydı.

**Kullanıcı kararı: sahneye özgü montaj.** Kalemlik sahnesinde robot tabanı 30 cm yukarıda (`robot_base_z = 0,52`, `scenarios.HIGH_MOUNT`). Diğer sahneler ve Faz 8 sonuçları değişmedi. Kalemlik 9 cm ve başarı ölçütü (4 cm, 2 s) ilk haline döndü. Sonuçlar kendi montajlarıyla raporlanıyor; bu tek fiziksel robotla birebir uyuşmuyor.

**Diğer düzeltmeler:**
- **Kavrama kuvveti:** kalemlik sahnesinde de `gripper_kp = 20000` kullanılıyor. Varsayılanla 8 mm kalemde parmak başına ~4 N kalıyordu; kol 14 cm çektiğinde kalem 3 cm çıkıyor ve kayıyordu.
- **Algılanan çap:** SGBM'de dik kalemin çapı, eğik kalemin üstten izdüşümünün kısa kenarından alınıyordu (8–10 mm kalem için 12–30 mm). Bu, kavrama kontrolünde yanlış `miss` üretiyordu (40'ta 15). Çap artık noktaların eğim düzlemine dik yöndeki yayılımından ölçülüyor (medyan 8 mm kalem için 6,2, 10 mm için 9,0 mm). Yine de 95. yüzdelik 16–25 mm. Bu yüzden B'nin kavrama kontrolü çaptan bağımsız (açıklık > 3 mm).

**Doğrulama** (yeni tohumlar 960000–960019, 8 ve 10 mm kalem, 40 sahne; `tools/run_faz9_axial.sh`, `results/faz9/axial/`):

| özellik kaynağı | seçilen | başarı | hatalar |
|---|---|---|---|
| simülasyon (oracle) | B 40/40 | **38/40** | 2 `dropped`: çekme tamamlanamadı (kalem 3,6 ve 8 cm çıktı) |
| SGBM | B 40/40 | **38/40** | 1 `dropped` (çekme tamamlanamadı), 1 gerçek `miss` |

- SGBM'deki `miss` bölümünde kavrama derinliği 9 cm hesaplandı. Açıkta kalan uzunluk h_e / cos(eğim) ile bulunuyor, yani algılanan eksenin eğimi yanlışsa kavrama derinliği şişiyor.
- Ara sonuçlar (çap ve kontrol düzeltmesinden önce; 25/40 ve 36/40) `*.before_*.jsonl` dosyalarında.

**Sınırlar:**
- **Montaj:** sahneye özgü.
- **Sıkışma:** tutucu içi sürtünme düşük (kalem tutucuya yalnızca kenardan dayanıyor), gerçek bir sıkışma testi yok.
- **Kalem boyu:** yalnızca 12–16 cm, Ø 8–10 mm kalemler denendi.
- **Kapalı çevrim yok:** `miss` ya da `slipped` olunca yeniden deneme yapılmıyor (9.6).
- **Tohum seti:** doğrulama tohumları ilk denemedeki 900000–900003'ten farklı. Düzeltmeler bu doğrulama koşusunun sonuçlarına bakılarak yapıldı; temiz bir tutma (holdout) testi değil.

## 9.5 D: Duvara yaslama, fizibilite denemesi (sonuç: bu kurulumda olumsuz)

Yol haritası D için önce bir fizibilite denemesi öngörüyordu: ince rijit nesne MuJoCo'da Panda ile duvara karşı döndürülebiliyor mu? Simülasyon pozu kullanıldı. Nesne kenarları duvarlara hizalı (yaw 0). Çekmece x yönünde genişletildi (`drawer_gap_x`, iç genişlik ~25 cm), böylece el gövdesi duvarlar arasına sığıyor.

**Deneme 1: yakın kenardan açılı itme** (`tools/faz9_wall_lean_feasibility.py`)
- Parmak ucu masa seviyesinde nesnenin robota yakın kenarına değiyor ve nesneyi arka duvara kadar itiyor.
- Sonra duvara doğru ve φ açısıyla yukarı devam ediyor. Amaç, yakın kenarın sürtünmeyle kalkması ve uzak alt kenarın duvar–masa köşesinde mafsal olması.
- Izgara: t ∈ {2, 5} mm, φ ∈ {20, 35, 50}°, uç yüksekliği ∈ {0,5, 1,5} mm, 2 tohum (24 deneme). 6 cm duvar.
- **En büyük eğim 0,4°**, hiçbir denemede nesne yaslanmadı. Parmak 2–5 mm'lik yan yüzün üstünden kayıp geçiyor. İnce nesnede itme kuvvetinin çizgisi uzak temas noktasından geçtiği için tork oluşmuyor.

**Deneme 2: duvar tarafından bastırıp sürükleme** (`tools/faz9_wall_lean_feasibility2.py`)
- Nesne duvara dayalı. Parmak üst yüzeye duvar kenarından 4–10 mm içeride 2–6 mm bastırıp duvara doğru sürüklüyor.
- Fikir: sürtünme kuvveti uzak alt köşenin t kadar üstünde etki eder ve yakın ucu kaldıran bir tork üretir. 30 g, 2 mm'lik nesne için ~6 N itme gerekiyor.
- **6 cm duvar:** parmak nesneye hiç değemedi (16 denemenin 16'sında temas kuvveti ≈ 0). Panda el gövdesi parmak uçlarının ~4 cm üstünde başlıyor ve 6,3 cm kalın. 6 cm'lik duvarda el, duvar üstüne çarpmadan parmak ucunu duvarın ~3 cm yakınına, masa seviyesine indiremiyor. Duvara dayalı uç bu yüzden erişilemez.
- **3 cm duvar** (el duvar üstünden geçebiliyor; 24 deneme): 5 mm nesnede temas var (6–14 N bastırma, 2–5 N itme), ama **eğim en fazla 0,8°**. 2 mm nesnede yine temas yok.

**Sonuç:** formülasyondaki D (duvara it, döndürüp yasla, kavra) bu kurulumda (Panda paralel gripper, 2–5 mm rijit nesne, MuJoCo) basit itme primitifleriyle çalışmadı. Toplam 64 denemede en büyük eğim 0,8°. Nedenler:

1. **Geometri:** derin bir çekmecede (6 cm) el gövdesi parmak ucunun duvar–taban köşesine ulaşmasını engelliyor. Alçak duvarda ise kararlı yaslanma aralığı dar: L = 8,4 cm, 3 cm duvar için θ yaklaşık 37–45° arası.
2. **Mekanik:** 2–5 mm'lik rijit nesnede kenardan ya da üstten uygulanan itme, döndürmeye yetecek torku üretmiyor. Moment kolu nesnenin kalınlığı kadar. Ya parmak kayıyor ya da nesne yalnızca öteleniyor.

Formülasyonun dayandığı çalışmada (Zhou & Held) bu hareket pekiştirmeli öğrenmeyle öğrenilmiş bir politikayla ve daha kalın kutularla elde ediliyordu. Bu iki fark burada da belirleyici görünüyor. Denenmeyenler: öğrenilmiş politika, esnek nesne (kart bükülür), vantuz veya ince uçlu parmak, nesneyi önce dikleştirecek bir yardımcı düzenek (rampa).

**Deneme 3: açık gripperla alttan kepçeleme** (kullanıcı önerisi; `tools/faz9_scoop_feasibility.py`)

Fikir: nesne duvara dayalı. El açık ve aşağı doğru β açısıyla eğik; parmaklar dikey düzlemde kapanıyor. Parmak masaya değene kadar inip duvara doğru kayıyor. Alt parmak ucu yakın kenarın altına kama gibi girmeli, duvar nesnenin kaçmasını önlemeli. Sonra kapat ve kaldır.

- **Çekmecede** (β ∈ {25, 40, 55}°, açıklık 80 / 48 mm, 3 ve 6 cm duvar, düşük ve yüksek montaj; 48 deneme): **el çekmeceye inemedi.** Eğik elin gövdesi robota bakan ön duvarın üstüne çarpıyor (`robot_contact_force: wall_front|hand`). Çarpmadığı durumlarda da parmaklar masanın 3–8 cm üstünde takıldı.
- **Tek duvar, ön duvar yok** (Faz 8 `basic` sahnesi, 3 cm arka duvar; mekanizmayı tek başına test etmek için; 24 deneme): el masaya iniyor, ama masaya ilk değen yer **parmağın gövdesi** (`finger1_collision`). O anda ped masanın 15–23 mm üstünde. Panda parmak gövdesi pedin altında kalın, eğik tutulunca parmak ucu masa seviyesine inemiyor ve 2–5 mm'lik kenarın altına giremiyor. **Hiçbir denemede nesne kalkmadı** (en büyük eğim 3°, kapanınca açıklık 1,3–1,7 mm, yani boşa kapandı). β = 25°'de ayrıca masa kuvveti sınırı aşıldı.

Formülasyondaki "kepçeleme standart Panda parmaklarıyla kapsam dışı" notu böylece ölçümle doğrulandı. Bu hareket ancak parmak ucunda ince bir kama ya da tırnak (≤ 1–2 mm) olsaydı denenebilirdi. Bu bir uç efektör değişikliği.

**Deneme 4: geniş, dört tarafı kapalı çekmece** (kullanıcı önerisi; sahne `wide_drawer`, `tools/faz9_scoop_feasibility.py --scene wide`)

- **Sahne:** dört tarafı kapalı, 6 cm duvarlar. Arka duvar nesnenin 1,5–3 cm gerisinde (durdurucu), yan duvarlar 7–8 cm, ön (robot tarafı) duvar 10–12 cm uzakta. El ön duvarın üstünden eğik uzanabiliyor; yükseltilmiş montaj (erişim için).
- **Hareket:** deneme 3'teki kepçeleme. Ek olarak dik eğimler denendi (β = 65, 75, 80°): parmaklar dikleştikçe masaya ilk değen yer parmak ucu olabilir. 48 deneme: β ∈ {25, 40, 55, 65, 75, 80}°, açıklık 80 / 48 mm, t ∈ {2, 5} mm, 2 tohum.
- **Sonuç: 48'de 0 kaldırma**, en büyük eğim 0,3°.
  - Geniş çekmece ön duvar çarpmasını çözdü: artık `wall_front` teması yok.
  - Ama parmak geometrisi engeli sürüyor. Masaya değildiği anda alt ped β = 25°'de 36–50 mm, 40°'de 21–32 mm, 55–80°'de 14–16 mm yukarıda.
  - Dik açıda masaya parmak ucu değiyor, ama Panda'nın parmak ucu küt ve yuvarlak. Pedin 14 mm altında, 2–5 mm'lik kenarın altına kama gibi giremiyor; duvara dayalı nesneyi yalnızca yatay itiyor.
  - 48 mm açıklıkta (`open=4`) β = 40°'de masa kuvveti sınırı aşıldı (3 deneme). β = 65°'de bir denemede parmak arka duvara çarptı.
- **Kitabın duvara ulaştığı doğrulandı.** Sahne `yaw 0` ile kurulduğunda kitap 90° dönük yerleşiyor; betik yanlış yarı-boyutu kullandığı için duvara mesafeyi −6,7…−9,4 mm gösteriyor. Fark tam olarak iki yarı-boyutun farkı (~8 mm), yani kitap duvarda.

**Bütün D denemelerinin özeti** (184 deneme, 0 kaldırma): iki itme varyantı, iki çekmece boyutu, tek duvar, β 25–80°. Bu kurulumda engel çekmece genişliği değil, Panda parmağının kalın gövdesi ve küt ucu. D'yi mümkün kılacak tek değişiklik bir uç efektör değişikliği: parmak ucunda ≤ 1–2 mm'lik ince bir kama ya da tırnak.

**Karar (kullanıcı): D kapsam dışı.** Çekmece sahnesi "uygulanamaz" olarak raporlanıyor ve seçicinin bunu doğru söyleyebildiğini gösteren örnek olarak kalıyor. Deneme 3 `--live` ile canlı izlenebiliyor (`tools/faz9_scoop_feasibility.py` başındaki örnek komut). Seçicide D yok; A, rim_lift, B ve C'nin hiçbiri uygulanamıyor ve bu doğru. `drawer_gap_x` ayarı eklendi (varsayılan boş, mevcut çekmece sahnesini değiştirmiyor).

## 9.6 Yeni beceriler için kapalı çevrim

**Yapı (`thinobj/skills/closed_loop.py`, `SkillLoop`):** A, rim_lift ve B için. C, Faz 6'nın `ClosedLoopFSM`'ini kullanmaya devam ediyor.

- **Hata kaynakları:**
  1. Becerinin kendi kontrolleri: bir aşama başarısız dönüyor (`miss`, `dropped`, `slipped`, `jammed`, `lift`, erişilemeyen yaklaşma, zaman aşımı).
  2. **Kural izleyici** (`ablation.monitor = rule`): kaldırma, çekme ve tutma aşamalarında gripper açıklığı, kapanma anındaki değerin yarısının altına 5 adım üst üste düşerse `grasp_lost`. Yalnızca gözlenebilir sinyal kullanılıyor ve becerinin tutma sonundaki kontrolünden önce yakalıyor.
- **Düzeltme:**
  1. Gripper'ı aç, 8 cm yukarı çekil, nesnenin yerleşmesini bekle.
  2. Sahneyi **yeniden ölç**.
  3. Uygulanabilirliği yeniden kontrol edip **yeniden seç** (nesnenin durumu değiştiyse başka bir beceri ya da hiçbiri seçilebilir).
  4. Seçilen beceriyi baştan başlat.
- **Bütçe:** bölüm başına 2 yeniden deneme. Güvenlik durmaları sonlandırıcı. Hiçbir beceri uygulanamazsa bölüm `fail:<neden>_infeasible` ile biter.

**Deney:** bu becerilerin kendi hata oranı çok düşük (A 60/60, rim_lift 39/40, B 38/40). Bu yüzden Faz 4/6'daki gibi **ilk denemenin kavrama noktasına kasıtlı yatay sapma** eklendi (`eval_skills.py --perturb-grasp`, yön her bölümde rastgele). Faz 6 varsayımıyla aynı şekilde hata geçici: yeniden deneme sapma olmadan, yeni ölçümle yapılıyor.

Sapma büyüklüğü, kurtarmasız koşuda yaklaşık yarısı ya da daha fazlası başarısız olacak şekilde seçildi (tarama 980000+, `results/faz9/perturb_sweep/`):

| sahne | denenen sapma (kurtarmasız başarı, 10 tohum) | seçilen |
|---|---|---|
| yatık kalem (A) | 30 mm 10/10, 40 mm 7/10, 50 mm 4/10 | 50 mm |
| tabak (rim_lift) | 15 mm 7/10, 25 mm 5/10; dikey 3 mm 9/10, 5 mm 6/10 | 25 mm yatay |
| kalemlik (B) | 15 mm 1/10, 25 ve 35 mm 0/10 | 15 mm |

Tabakta dikey sapma seçilmedi: çoğunlukla masaya çarpıp güvenlik durmasıyla bitiyor ve döngüyü test etmiyor.

**Sonuç** (simülasyon özellikleri, yeni tohumlar 990000–990029, aynı tohumlarla eşleştirilmiş; `tools/run_faz9_recovery.sh`, `results/faz9/recovery/`):

| sahne | kurtarmasız | kapalı çevrim [%95 GA] | yalnızca kapalı / yalnızca kurtarmasız başarılı | McNemar p |
|---|---|---|---|---|
| yatık kalem (A, 50 mm) | 56,7 | **100** [88,6–100] | 13 / 0 | < 0,001 |
| tabak (rim_lift, 25 mm) | 40,0 | **76,7** [59,1–88,2] | 11 / 0 | 0,001 |
| kalemlik (B, 15 mm) | 40,0 | **96,7** [83,3–99,4] | 17 / 0 | < 0,001 |

- **Tetikleyiciler:** kalemde 13 `miss` (ve 1 erişilemeyen yaklaşma), tabakta 15 `miss` ve 1 izleyici `grasp_lost`, kalemlikte 17 `miss` ve **4 izleyici `grasp_lost`**. İzleyicinin katkısı küçük; düzeltmelerin çoğunu becerinin kendi kavrama kontrolü başlatıyor.
- **Yeniden deneme sayısı:** çoğu bölümde 1. İkinci yeniden deneme kalemde 1, kalemlikte 3 bölümde gerekti.
- **Tabakta kalan hatalar:** 7 bölüm. 5'i `miss_infeasible`: ıskalayan parmak tabağı içeri itiyor, dudak masa kenarından 15 mm'den fazla uzaklaşıyor ve rim_lift artık uygulanamıyor (yeniden koşuyla doğrulandı: neden `lip_to_edge`). Tabağı kenara geri itecek hazırlık becerisi (E) bunları kurtarabilirdi. Diğer 2 hata güvenlik durması (masa kuvveti), iki koşulda da aynı.
- **Okuma:** bu sonuçlar, enjekte edilen hataya karşı ölçülen kurtarmayı gösteriyor. Hata tekrarlansaydı (kalıcı kalibrasyon hatası gibi) aynı yeniden deneme yetmeyebilirdi. Faz 6 ile aynı sınır.

**Testler:** `tests/test_skill_loop.py` (izleyici kuralı ve bütçe, simülatörsüz). Toplam 65 test geçiyor.

**Sınırlar:**
- Algı yerine simülasyon özellikleri kullanıldı (döngüyü algıdan ayırmak için). SGBM ile kapalı çevrim koşulmadı.
- Sapma büyüklüğü sahne başına tek seviye.
- Öğrenilmiş izleyici yok. Faz 8'de kural izleyici öğrenilmişle eşitti; burada eğitilmedi.
- Yeniden seçim beceri değiştirebiliyor, ama bu deneylerde hiç değiştirmedi (hep aynı beceri ya da hiçbiri).

**Sıradaki:** 9.7 (seçici: VLM, kural, lojistik regresyon, oracle).

## 9.7 Seçici karşılaştırması

**Yöntem: sahne×beceri matrisi** (`tools/run_faz9_matrix.sh`, `results/faz9/matrix/`):
- Her sahnede çalıştırılabilir her beceri **zorla** koşuldu. Aynı tohumlar kullanıldı (1000000+, 15 tohum), algı SGBM, kapalı çevrim açık (kural izleyici; zorlanan beceri yeniden seçim yapmadan kendini yeniden başlatıyor).
- Her (sahne, şekil, kalınlık, tohum) için bir sahne görüntüsü kaydedildi (VLM girdisi).
- Böylece bir seçicinin seçimi, aynı sahnede o becerinin gerçek sonucuna bakılarak puanlanıyor. Seçiciler çevrimdışı ve eşleştirilmiş karşılaştırılıyor (`tools/faz9_selectors.py`).
- "Hiçbiri" (görev yapılamaz) cevabı yalnızca kategori bazında yapılamaz sahnelerde doğru sayılıyor. Kategori yapılamaz = hiçbir sahnesinde hiçbir beceri başaramadı.

**Matris** (başarı / 15):

| sahne | A (direct_pinch) | C (edge_slide) | rim_lift | B (axial_extract) |
|---|---|---|---|---|
| düz kutu 2 mm | 0 (15 `miss`) | 13 | – | – |
| düz kutu 5 / 7 / 10 mm | 14 / 15 / 15 | 15 / 15 / 14 | – | – |
| düz disk 2 mm | 12 | 13 | – | – |
| düz disk 5 / 7 / 10 mm | 15 / 15 / 15 | 15 / 15 / 15 | – | – |
| masada kalem | **15** | 0 (7 masa kuvveti, kalem yuvarlanıyor) | – | – |
| tabak | 0 (14 `grasp_lost`) | 0 | **15** | – |
| kalemlik | 0 (8 erişilemeyen yaklaşma) | – | – | **15** |
| çekmece (kart 3 mm) | 2 (13 robot temas kuvveti) | 1 | – | – |

- Kalem, tabak ve kalemlikte tek bir beceri çalışıyor, diğerleri 0/15. Beceri ayrımı gerçekten gerekli.
- Düz nesnelerde A ve C 5 mm ve üstünde eşdeğer. 2 mm'de C güvenilir. A kutuda hiç çalışmıyor, diskte 12/15.
- Çekmecede 3/15 şans eseri başarı var (D kapsam dışı). Bu yüzden kategori "yapılabilir" sayılıyor ve reddetmek yanlış karar olarak puanlanıyor.

**Seçiciler:**
- `rule`: sabit öncelik, uygulanabilir beceriler arasından (A > rim_lift > B > D > C).
- `random`: uygulanabilirler arasından rastgele. Tohum sahne anahtarının crc32'si; önceki sürümde Python `hash()` kullanılıyordu ve süreçten sürece değişiyordu.
- `lr`: beceri başına lojistik regresyon P(başarı | özellikler), bir tohumu dışarıda bırakan çapraz doğrulama. `lr_nofilter` filtresiz.
- `vlm_<model>`: yerel Ollama modeli. Girdi: sahne görüntüsü, ölçülen özellikler, beceri açıklamaları; aday listesinden JSON ile seçiyor.
  - Filtreli: adaylar yalnızca uygulanabilir beceriler, hiçbiri yoksa sorulmuyor.
  - `_nofilter`: tüm beceriler aday.
  - Modeller gemma3 (4B) ve qwen2.5vl:3b; CPU'da, sıcaklık 0, yanıtlar önbellekte.
- `oracle`: o sahnede başarılı olan bir beceri (üst sınır).

**Sonuç** (180 sahne, `results/faz9/selectors.json`):

| seçici | doğru karar % [%95 GA] | kaldırma | rule'a göre yalnızca bu / yalnızca rule doğru | McNemar p |
|---|---|---|---|---|
| oracle | 92,2 [87,4–95,3] | 166 | 5 / 0 | 0,062 |
| rule | 89,4 [84,1–93,1] | 161 | – | – |
| random | 88,9 [83,5–92,7] | 160 | 0 / 1 | 1,0 |
| lr | 88,9 [83,5–92,7] | 160 | 0 / 1 | 1,0 |
| lr_nofilter | 88,3 [82,8–92,2] | 159 | 0 / 2 | 0,5 |
| vlm_gemma3 | 89,4 [84,1–93,1] | 161 | 0 / 0 | 1,0 |
| vlm_qwen2.5vl | 88,9 [83,5–92,7] | 160 | 0 / 1 | 1,0 |
| vlm_qwen2.5vl_nofilter | 88,9 [83,5–92,7] | 160 | 1 / 2 | 1,0 |
| **vlm_gemma3_nofilter** | **77,2** [70,6–82,7] | 139 | 4 / 26 | **< 0,001** |

VLM çağrıları: 4 koşuda hata 0, geçersiz yanıt 0 (her model 165 filtreli + 180 filtresiz karar).

**Bulgular:**
1. **Uygulanabilirlik filtresi seçimin büyük kısmını yapıyor.** Filtre kalemde, tabakta ve kalemlikte tek beceri bırakıyor, çekmecede hiç bırakmıyor. Düz nesnelerde kalan iki beceri (A, C) 5 mm ve üstünde eşdeğer. Seçicinin hata yapma alanı kalmadığı için filtreli tüm seçiciler rule'dan en fazla 1 sahne ayrılıyor.
2. **Filtresiz VLM filtrenin değerini gösteriyor.**
   - gemma3 filtresiz olunca 22 sahne kaybediyor (p<0,001): tabakların 10/15'inde A seçiyor (0/15 çalışıyor), 2 mm kutuların 29/30'unda A seçiyor (yalnız 14/30 çalışıyor).
   - qwen2.5vl filtresizde de neredeyse hep aynı yerde: düz nesnelerde hemen hep C, kalemlikte B, tabakta rim_lift, masada kalemde A. Bu, görüntüden çok "in_a_holder", "cross_section" gibi ölçüm alanlarına dayanan, kurala benzer bir davranış. Kalınlığa bakmadan C seçtiği için düz nesnelerde de doğru çıkıyor.
   - Sonuç: VLM tek başına güvenilir bir seçici değil; filtreyle birlikteyken zararsız ama katkısız.
3. **Oracle'ın 5 sahnelik farkı:**
   - 3'ü çekmecedeki şans eseri başarılar.
   - 2'si ince disklerde (<7 mm): C başarısız, A başarılı. Filtre bunlarda A'yı h_min = 7 mm yüzünden dışarıda bırakıyor.
   - Kapalı çevrimde A 5 mm'de 29/30, 2 mm diskte 12/15 başarıyor; h_min kapalı çevrim için muhafazakâr. Ancak 2 mm kutuda 0/15. Eşiği 5 mm'ye indirmek bu matriste 5 mm kutuda 1 kayıp, diskte 0 kayıp getirirdi.
   - Fark anlamlı değil (p=0,062), eşik değiştirilmedi.
4. **Öğrenilmiş seçici (lr) filtreye bir şey eklemiyor.** Özellikler beceri sonucunu ayırıyor, ama filtre zaten aynı ayrımı yapıyor. Filtresiz lr de 159/180: sahne türü özelliklerinden (tutucu, duvar, şekil) aynı kuralı öğreniyor.
5. **Çekmece:** filtreli tüm seçiciler reddediyor (doğru davranış, ama 3/15 şans eseri başarı yüzünden puanda yanlış). Filtresiz VLM'ler A ya da C seçip 2/15 ve 1/15 tutturuyor. A'nın 13 başarısızlığı robot temas kuvveti güvenlik durması.

**Pratik maliyet:**
- CPU'da (4 GB GPU MuJoCo'ya ayrılmış) VLM çağrısı 40–50 s sürüyor, kural seçici milisaniye.
- gemma3'ün Ollama CPU çalıştırıcısı görüntülü çağrı başına ~300 MB sızdırıyor: 25 çağrıda 9,8 GB'a çıkıp OOM ile öldürüldü. Çözüm: 10 çağrıda bir model boşaltılıyor (`reload_every`), bağlantı hatasında 3 kez bekleyip yeniden deneniyor. qwen2.5vl'de sızıntı yok.

**Sonuç:** Bu beceri kümesi ve sahnelerde sistemin başarısı seçiciden değil, uygulanabilirlik filtresi φ_k ve becerilerin kendisinden geliyor. Kural seçici aynı doğrulukta, hızlı ve açıklanabilir olduğu için varsayılan olarak kalıyor. VLM'nin değer katabileceği durumlar, filtrenin karar veremediği (birden çok uygulanabilir, sonuçları farklı) sahneler; bu matriste böyle bir kategori yok.

**Sınırlar:**
- Tek beceri sonucu, tek tohum. Zorlanan becerinin o sahnedeki sonucu bir kez ölçüldü; şans eseri başarı ya da başarısızlık seçiciyi yanlış puanlayabilir.
- VLM'ler küçük (3–4B) ve CPU'da. Daha büyük modeller (bulut) kullanıcı kararıyla kullanılmadı.
- D kapsam dışı olduğu için çekmece kategorisinde gerçek bir seçim yok.

**Sıradaki:** 9.8 deneyler.

## 9.8 Uçtan uca deneyler ve kapsam dışı nesneler

**Kurulum** (`tools/run_faz9_e2e98.sh`, `results/faz9/e2e98/`, tablo `python3 tools/faz9_e2e_table.py`):
- Yeni tohumlar 1100000+, hücre başına 20 bölüm, SGBM algı, kural izleyici ve kapalı çevrim.
- **Sistem (auto):** algı → uygulanabilirlik filtresi → kural seçici → beceri → kapalı çevrim (yeniden ölç, yeniden seç).
- **Yalnız C (Faz 8 sistemi):** aynı sahne ve tohumlarda kenara kaydırma zorla koşuldu. Beceri kütüphanesinin katkısı eşleştirilmiş olarak ölçülüyor.
- **Kapsam dışı beklenen sahneler:** çekmece, yeni `coin_table` (Ø 21–29 mm bozuk para) ve `small_card` (26–35 × 17–23 mm). Reddin doğru olup olmadığını görmek için buralarda C ve A da zorla koşuldu. `short_card` (34–46 × 21–29 mm) sınır vakası.

**Kapsamdaki sahneler** (sistem ile yalnız C):

| sahne | sistem % | yalnız C % | yalnız sistem / yalnız C başarılı | seçilen |
|---|---|---|---|---|
| düz kutu 2 / 3 / 5 mm | 95 / 85 / 95 | 95 / 85 / 95 | 0 / 0 | C |
| düz kutu 7 / 10 mm | 100 / 100 | 95 / 95 | 2 / 0 | A 28, C 12 |
| düz disk 2 / 3 / 5 mm | 90 / 100 / 100 | 90 / 100 / 100 | 0 / 0 | C |
| düz disk 7 / 10 mm | 100 / 100 | 100 / 100 | 0 / 0 | A |
| masada kalem 6 / 8 / 10 mm | 100 / 100 / 100 | 30 / 25 / 25 | 44 / 0 | A |
| tabak | 100 | 0 | 20 / 0 | rim_lift |
| kalemlik 8 / 10 mm | 100 / 100 | 0 / 0 | 40 / 0 | B |
| **toplam (320)** | **97,8** [95,6–98,9] | 64,7 [59,3–69,7] | **106 / 0** (p < 10⁻¹⁹) | |

- **Düz nesnelerde sistem Faz 8 ile aynı** (193 ve 191/200). Sistemin bütün hataları ince nesnelerde C'den geliyor: masa kuvveti güvenlik durması, itme hatası, adım sınırı. Faz 8'in bilinen hata türleri.
- **Yeni sahnelerde fark tamamen beceri kütüphanesinden:** sistem 120/120, yalnız C 16/120.
  - Kalemde C yalnızca bazen başarıyor (kalem yuvarlanıyor).
  - Tabakta C 0/20 (12 itme hatası, 8 masa kuvveti).
  - Kalemlikte C 0/40 (28 robot temas kuvveti).
- Kapalı çevrim 27 bölümde yeniden denedi. Hiçbirinde başka beceriye geçmedi.

**Kapsam dışı beklenen sahneler (eski filtre):**

| sahne | sistem | zorla C | zorla A |
|---|---|---|---|
| çekmece 2 / 3 / 5 mm | ret 60/60 | 0/60 | 0, 3, 3 /20 |
| bozuk para 2 / 3 mm | ret 40/40 | 2, 6 /20 | **20, 20 /20** |
| küçük kart 2 / 3 mm | ret 40/40 | 4, 4 /20 | **13, 20 /20** |
| kısa kart 2 / 3 mm | ret 24, C 16 | 11, 8 /20 | **10, 20 /20** |

- **Çekmecede ret doğru.** Zorlanan becerilerin 6/120 başarısı şans eseri; A'nın başarısızlıklarının çoğu robot temas kuvveti güvenlik durması.
- **Bozuk para ve küçük kartlarda ret yanlış.** Yol haritası bunları kapsam dışı sanıyordu (C'nin taşma aralığı boş). C için doğru, ama **A bu nesnelerde 2–3 mm'de de çalışıyor.** Parmaklar nesneyi bütünüyle kavrıyor: kapanma açıklığı nesne genişliğinde (~20 mm) kalıyor.
- 9.3'teki h_min = 7 mm uzun nesnelerle ölçülmüştü (kitap, Ø 51–69 mm disk, 30×100 mm şerit). Orada parmak ucu alçak kenarın üstünden kayıyordu. A'nın başarısı nesnenin boyuna bağlı (zorla A, SGBM, kapalı çevrim, 1100000+ ve matris):
  - **3 mm:** boy ≤ 50 mm 60/60 (kitapta 9.3'te 12/20).
  - **2 mm:** boy < 30 mm 27/30, 30–50 mm ~%50, daha uzun ~%25.
  - Nedenin, kısa ve hafif nesnenin parmaklar arasında kayıp kenarından sıkışması olduğu bir hipotez, doğrulanmadı.

**Filtre değişikliği:** `GripperSpec.h_min(cross_section, length)`.
- Yassı nesnede boy ≤ 30 mm ise h_min = 1,8 mm, boy ≤ 50 mm ise 2,8 mm, daha uzunsa 7 mm (değişmedi).
- Eşikler ölçülen kalınlığın 0,2 mm altında, çünkü SGBM kalınlık hatası σ ≈ 0,1 mm. 9.3'te bu yüzden tam eşikte seçim değişiyordu.
- Düz masadaki 320 bölümün hiçbirinde karar değişmiyor (algılanan boy > 50 mm), o sahneler yeniden koşulmadı.

**Doğrulama** (yeni filtre, eşiklerin belirlenmediği tohumlar 1200000+, `tools/run_faz9_short_verify.sh`, `results/faz9/short_verify/`):

| sahne | eski filtre (1100000+) | yeni filtre (1200000+) | seçilen (yeni) |
|---|---|---|---|
| bozuk para 2 / 3 mm | 0 / 0 (ret) | **17 / 20** | A |
| küçük kart 2 / 3 mm | 0 / 0 (ret) | 4 / **19** | 2 mm: A 8 (4 başarılı), ret 12; 3 mm: A |
| kısa kart 2 / 3 mm | 6 / 1 | 3 / **18** | 2 mm: C 6, ret 14; 3 mm: A |
| **toplam (120)** | **7** | **81** | |

- Yeni filtre bu nesnelerin çoğunu kaldırılabilir yaptı.
- **2 mm ve 30–50 mm boydaki kartlar hâlâ çoğunlukla reddediliyor.** A orada ~%50, C %20–55 başarıyor. Hiçbiri güvenilir değil; ret sınırı bilerek temkinli bırakıldı.
- Kalan A hatalarının çoğu `miss_infeasible`: ıskalama nesneyi itiyor veya eğiyor, yeniden ölçümde A artık uygulanamıyor.
- Karşılaştırma farklı tohumlarda (eşleştirilmiş değil). Eski filtre bu nesnelerde zaten ret ettiği için fark açık.

**Düzeltilen hatalar:**
- Kart sahnelerinde boyut ayarı ilk koşuda uygulanmadı. Varsayılan `object_style=book` her kutuyu kitap boyutunda (`book_half_xy`) üretiyor. İlk kart sonuçları kitapla aynı çıkınca fark edildi; sahnelere `object_style=plain` eklendi, geçersiz satırlar `results/faz9/e2e98_invalid/` altında.
- 9.8 betiği ilk başta 9.2'nin `tools/run_faz9_e2e.sh` dosyasının üzerine yazıldı. Eski betik git'ten geri alındı, eski sonuç dosyaları etkilenmedi.

**Sınırlar:**
- Sahne türleri ayrı koşuldu; aynı sahnede birden çok nesne yok.
- Kalemlik ve çekmece için robot tabanı sahneye göre ayarlı (9.4 kararı).
- Kısa nesne eşikleri tek bir kalibrasyondan; 1 mm ve 4–6 mm ölçülmedi.
- VLM seçici uçtan uca koşulmadı: 9.7'de filtreli kural seçiciyle eşit çıktı, karar başına ~45 s.
