# Faz 9 notları

Yol haritası: `docs/faz9_yol_haritasi.md`.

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
| `plate_table` | kenarı yüksek tabak: 3 mm taban diski (yarıçap 7,5 cm × ölçek) ve 16 parçalı halka kenar | A doğrudan sıkıştırma (kenardan) | kenar yüksekliği 15–25 mm |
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

**Sıradaki (9.2, 9.3):** yeni sahneler için algı özellikleri; A becerisi ve h_min / l_c kalibrasyonu.
