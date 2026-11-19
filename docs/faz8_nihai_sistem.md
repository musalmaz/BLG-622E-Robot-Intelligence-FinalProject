# Faz 8: nihai sistem

Config: `configs/final.yaml`. Doğrulama: `tools/run_faz8_final.sh` (`eval_planner.py --config configs/final.yaml --cond fixed_grip --grip 20 --perception sgbm --monitor <rule|learned>`). Ham veri: `results/faz8/final/<varyant>/`. Kanıtlar `docs/faz8_ozet.md`, `docs/faz8_stereo_notlar.md`.

## Bileşenler ve gerekçe

| bileşen | seçim | gerekçe (kanıt) |
|---|---|---|
| algı | iki kameralı SGBM stereo (maske simülasyondan) | FFS ile eşdeğer (96,9 vs 96,7, eşleştirilmiş 7 / 6, p=1,0), CPU'da çalışır, FFS 4 GB GPU tutar. Gürültülü derinlikten ~2,5 puan düşük ama o algı simülasyondan türetilmiş. |
| itme hedefi | feedback modu `grip_20` (itme, algılanan taşma 20 mm olunca durur) | sabit 14 mm'ye göre +7,8 puan (doğrulamalı, 500 bölüm), +12,6 (açık çevrim) |
| döngü | itme sonrası geri çekil, yeniden ölç, doğrula, gerekirse yeniden it | en büyük katkı: açık çevrim 85,8 → 95,0 |
| izleyici + kurtarma | kural izleyici + `ClosedLoopFSM` | kurtarma 95,0 → 98,6 (özellikle 3 mm ve kutu). Kural izleyici öğrenilmiş izleyiciyle eşit, eğitim gerektirmez, algıya bağımlı değil. |
| planlayıcı | yok | kural ve VLM planlayıcı katkısız (VLM hep `mid`, `grip_20`'den kötü, p<0,02) |

Eşdeğer alternatif: `ablation.monitor=learned` + `recovery.model=data/monitor/gru_sgbm.pt` (SGBM verisiyle eğitilmiş). Gürültülü derinlikte eğitilmiş izleyici stereo algıda kullanılmamalı (FFS'te 69,0).

## Doğrulama (yeni tohumlar 900000–900049, tasarım kararlarında kullanılmadı)

5 kalınlık (2, 3, 5, 7, 10 mm) × kutu/disk × 50 = 500 bölüm/varyant, tek koşu.

| varyant | başarı [%95 GA] | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm | kutu | disk | alarmlı bölüm | ort. adım |
|---|---|---|---|---|---|---|---|---|---|---|
| **kural izleyici** (varsayılan) | 482/500 = **96,4%** [94,4–97,7] | 92 | 97 | 98 | 97 | 98 | 236/250 | 246/250 | 34 | 489 |
| öğrenilmiş izleyici (SGBM'de eğitilmiş) | 480/500 = 96,0% [93,9–97,4] | 92 | 96 | 97 | 98 | 97 | 235/250 | 245/250 | 39 | 492 |

Eşleştirilmiş (aynı bölümler): yalnız kural 4, yalnız öğrenilmiş 2, p=0,69. Varyantlar ayırt edilemiyor.

Başarısızlıklar (kural izleyici, 18): `robot_table_force` 12, algı/sonuç yok 3, `push_verify_failed` 2, `push` 1. Öğrenilmiş: `robot_table_force` 14.

## Yorum
- Sonuç tasarım koşularıyla tutarlı: SGBM + `grip_20` + kurtarma ızgara sonuçları 96,5–97,0, yeni tohumlarda 96,4 / 96,0. Seçimler yeni tohumlara aşırı uydurulmuş görünmüyor.
- En zayıf nokta 2 mm (%92), tek hücre yorumlanmadı. Güvenlik hatası (`robot_table_force`, kurtarma sırasında) hata kaynaklarının çoğu.
- Karşılaştırma için (farklı tohumlar, eşleştirilmemiş): açık çevrim SGBM 85,0, Slide doğrulamalı gürültülü derinlik 87,2, gürültülü derinlik tam sistem 98,6.

## Sınırlamalar
- Tek tohum kümesi, tohumlar arası tekrar yok. Başarı yalnızca benzetimde.
- Yalnızca varsayılan sahne (duvarsız), DexDiff benzeri senaryolar ve genelleme havuzları nihai config ile yeniden koşulmadı (tasarım koşularında SGBM ile 480 bölüm: 96,5–96,7).
- Öğrenilmiş izleyici tek eğitim tohumuyla eğitildi. Kural izleyicinin eşikleri gürültülü derinlik verisiyle ayarlıydı.
- FFS ile nihai config koşulmadı (FFS ile 96,7 stereo ızgarasında).
- Boyut/sürtünme/kütle/kamera genellemesi yok.
