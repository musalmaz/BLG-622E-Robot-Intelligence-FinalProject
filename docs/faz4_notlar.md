# Faz 4 notları: hata veri seti

Kod: `collect_failures.py`, `thinobj/data/{perturb,signals,labels}.py`, betik `tools/collect_failure_dataset.sh`.
Sahne: FlatLab (kitap/dergi/albüm + ahşap masa), algı `noisy_depth`, toparlama kapalı, kontrol bilerek bozuluyor.

## Toplanan veri (`data/failure/*.npz`, 154 MB, git'te yok)

| Bölme | Bölüm | Adım | Başarı | no_contact | overshoot | miss | other | exc_rot | slip |
|---|---|---|---|---|---|---|---|---|---|
| train_a | 400 | 169677 | 238 | 53 | 34 | 45 | 30 | 0 | 0 |
| train_b | 400 | 172619 | 248 | 57 | 38 | 29 | 25 | 2 | 1 |
| train_c | 400 | 173888 | 243 | 54 | 41 | 36 | 23 | 3 | 0 |
| val | 200 | 84507 | 120 | 25 | 16 | 20 | 18 | 1 | 0 |
| test_seen | 200 | 86085 | 126 | 26 | 21 | 17 | 9 | 1 | 0 |
| test_unseen | 200 | 87196 | 70 | 33 | 83 | 6 | 8 | 0 | 0 |

Tohumlar: train 100000/110000/120000, val 200000, test_seen 300000, test_unseen 400000. X: 32 özellik, G: 13 (yalnız etiket).
Etiket sınıfları: normal, no_contact, excess_rotation, overshoot, miss, slip, drop, other.

## Gözlemler / açık noktalar
- Sınıf dengesizliği: `slip` (1) ve `excess_rotation` (6) eğitimde neredeyse yok, `drop` hiç yok. Faz 5'te bu sınıflar ya birleştirilmeli ya da hedefli toplama yapılmalı.
- `other` eğitimde ~%6-7: etiketleyicinin zayıf noktası (çoğu `push_verify_failed`).
- test_unseen dağılımı kaydı: görülmemiş varlık/kalınlık/boyutta `overshoot` 83/200, yani alan kayması belirgin (başarı %35 vs %60-63).

## Toplama altyapısı (öğrenilen)
- Süreç bölüm başına ~100 MB bellek sızdırıyor (RSS 3.5 GB, 7 GB'ta OOM-killer exit 137 ile sessizce öldürüyor).
  Çözüm: her bölüm `data/failure/parts/<split>_<shard>/<seed>.npz` olarak atomik kaydediliyor, süreç 30 yeni bölümden sonra çıkıyor (`--max-new`), betik shard bitene kadar yeniden başlatıyor. Yeniden başlatma/çökme sonrası betiği tekrar çalıştırmak yeterli.
- Bölüm başına rastgelelik seed'den türetiliyor (devam etmek sonucu değiştirmiyor).
- Aynı anda 2 iş, `nice -n 19`; oturumdan bağımsız başlatmak için `setsid nohup`.
