# Faz 5 notları: hata tespit modülleri (RQ2)

Kod: `thinobj/monitor/{dataset,rules,learned,metrics}.py`, `train_monitor.py`, `eval_monitor.py`, test `tests/test_monitor.py`.
Üretim: `python train_monitor.py --arch gru --out data/monitor/gru.pt` (ağırlıklar `data/` altında, git'te yok), `python eval_monitor.py --model data/monitor/gru.pt --out results/faz5/monitor_eval_gru.json`.

## Kurulum
- Girdi yalnız gözlenebilir X (faz, eylem, tutucu açıklığı, eklem torkları, uç işlevci pozu, algı çıktıları). G (gerçek poz, temas kuvveti) yalnız etiket.
- Sınıflar: normal, no_contact, overshoot, miss, grasp_fail (= excess_rotation + slip + drop; Faz 4'te çok az örnek). `other` bölümleri dışarıda (başlangıç anı = bölüm sonu, tespit edilebilir bir olay değil).
- **no_contact başlangıç anı yeniden tanımlandı:** Faz 4 etiketi bölüm sonunu (zaman aşımı) veriyordu. Burada: itici nesnenin arkasındayken (rel_y>0.03) merkezi geçtiği ilk adım ve o ana dek temas yok. İtici nesneye hiç yaklaşmayan 53 bölüm tespit edilemez sayılıp atıldı.
- Pencere 16 adım (0,8 s, 20 Hz), uyarı = aynı sınıfın `k` ardışık adımda tahmini (k=5 raporlanan değer). Premature = onset-5 adımdan önce uyarı (yanlış alarm sayılır).
- Öğrenilmiş: GRU(64) ve MLP, ağırlıklı CE (1/sqrt sıklık), val macro-F1 ile seçim. 12 epoch ~30 sn (GPU).
- Kural tabanlı (`rules.py`): no_contact = itici nesnenin arkasından merkezin ötesine ≥2 kez süpürüyor ve algılanan nesne yeri değişmiyor; overshoot = algı 10 adım yenilenmiyor (nesne görüntüden kayboldu); miss/grasp_fail = tutucu açıklığı < ölçülen kalınlık - marj. Eşikler train'de küçük ızgarayla ayarlı.

## Sonuçlar (k=5)

| Bölme | Model | Adım F1 no_c / over / miss / gfail | Epizot recall no_c / over / miss | Tespit gecikmesi (medyan) | Yanlış alarm |
|---|---|---|---|---|---|
| test_seen (n_fail 54) | kural | 0.84 / 0.91 / 0.02 / 0.00 | 1.00 / 0.81 / 0.18 | 1.85 s | 0.00 |
| test_seen | GRU | 0.95 / 0.90 / 0.79 / 0.32 | 0.87 / 0.86 / 0.47 | 0.20 s | 0.16 |
| test_seen | MLP | 0.94 / 0.90 / 0.75 / 0.00 | 0.87 / 0.90 / 0.41 | 0.25 s | 0.16 |
| test_unseen (n_fail 111) | kural | 0.80 / 0.95 / 0.00 / - | 1.00 / 1.00 / 0.00 | 1.75 s | 0.06 |
| test_unseen | GRU | 0.88 / 0.97 / 0.84 / - | 0.86 / 0.99 / 0.67 | 0.65 s | 0.04 |
| test_unseen | MLP | 0.89 / 0.97 / 0.90 / - | 0.91 / 0.99 / 0.83 | 1.20 s | 0.01 |

Tüm sayılar (k=1,3,5,8, karışıklık matrisleri) `results/faz5/monitor_eval_{gru,mlp}.json`.

## Yorum
- **Geçiş ölçütü sağlandı:** görülmemiş nesnelerde öğrenilmiş model kural tabanlıya yakın/daha iyi (adım F1 macro 0.90-0.92 vs 0.59; overshoot ve no_contact'ta eşit, miss'te çok üstün) ve ~3x daha erken uyarıyor.
- Kural tabanlı model overshoot/no_contact'ı iyi yakalıyor, ama `miss` ve `grasp_fail`'i göremiyor: tutucu açıklığı ölçülen kalınlıktan ayırt edilemiyor (mm düzeyinde, algı gürültülü). Öğrenilmiş model miss'i torkların/eylemlerin dinamiğinden tahmin ediyor.
- Öğrenilmiş modelin yanlış alarmı test_seen'de yüksek (0.16, k=5; k=8'de ~0.15) ve görülen sette premature oranı 0.13-0.2; Faz 6'da güvenli bir eşik/çok adımlı onay gerekecek. Görülmemiş sette 0.01-0.04.
- `grasp_fail` (slip/drop) verisi çok az (eğitimde 6 bölüm) ve değerlendirmede 1 bölüm: bu sınıf için sonuç anlamlı değil. Faz 6 öncesi hedefli toplama (daha güçsüz tutuş, kayma bozucuları) iyi olur.
- Rastgelelik: yalnız bir eğitim tohumu; farklar küçük olduğu için GRU/MLP sıralaması kesin değil.
- **Hız:** akış (adım başı) çıkarım CPU'da tek örnek GRU ~0.5-1.1 ms, MLP ~0.3 ms, kural 0.01 ms; kontrol 20 Hz (50 ms) → yeterli. Akış ve vektörel çıktı birebir aynı (0/2028 uyuşmazlık).
