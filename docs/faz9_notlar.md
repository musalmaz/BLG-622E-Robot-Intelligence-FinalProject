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

**Sıradaki (9.1, 9.3):** silindir (kalem/pipet), kenarı yüksek tabak, kalemlik ve çekmece sahneleri; A becerisi ve h_min / l_c kalibrasyonu.
