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

## Öğrenilmiş izleyicinin tasarımı
**Görev.** Her kontrol adımında (20 Hz) "şu an hangi hata sürüyor?" sorusu: 5 sınıflı adım-düzeyi sınıflandırma (normal, no_contact, overshoot, miss, grasp_fail). Model yalnız kontrolün zaten gördüğü sinyalleri kullanır; yer gerçeği (G) girdi değildir, bu yüzden aynı model gerçek robota da bağlanabilir.

**Girdi (adım başına 49 özellik, `dataset.step_features`).**
- Faz (6'lı one-hot: push, align, insert, close, lift, hold), 7 eylem bileşeni, 7 eklem torku, uç işlevci pozu (3 konum + 4 quaternion).
- Algı çıktıları: geçerli/taze bayrakları, kalınlık, x, y, yaw, kalınlık belirsizliği, taşma (overhang), kenar mesafesi. Algı henüz yokken (NaN) 0 yazılır, `p_valid` bayrağı bunu belirtir.
- Nedensel hızlar: uç işlevci konumu, tutucu açıklığı ve algı çıktılarının bir önceki adımla farkı (x20).
- Pencere: son 16 adım (0,8 s); bölüm başında ilk satır tekrarlanarak doldurulur. Özellikler eğitim ortalaması/std ile normalleştirilir.

**Mimari.** `WindowGRU`: GRU(49→64) → son gizli durum → Linear(64,64) → ReLU → Linear(64,5). Karşılaştırma için aynı pencereyi düzleştiren MLP (784→128→64→5). Çıktı, penceredeki *son* adımın sınıfıdır (gelecek bilgisi yok).

**Etiket.** Adım etiketi: hata başlangıç anından önce normal, o andan sonra hata sınıfı (Faz 4 otomatik etiketleri; no_contact başlangıcı yukarıdaki gibi yeniden tanımlı). `other` bölümleri çıkarıldı.

**Eğitim.** AdamW (lr 2e-3, wd 1e-4), kosinüs çizelgesi, 12 epoch, batch 512, tek tohum. Sınıf dengesizliği (~%84 normal; grasp_fail %0.2) için kayıp ağırlığı ∝ 1/sqrt(sınıf sıklığı). En iyi epoch, val bölmesindeki hata sınıfları macro-F1'ine göre seçilir (GRU: epoch 11, val 0.678). Eğitim yalnız görülen nesne havuzu (SEEN) üzerinde; görülmemiş nesneler yalnız test_unseen'de.

**Yanlış alarm azaltma.** Model her adım tahmin üretir; kontrole giden *alarm* ancak aynı hata sınıfı `k` ardışık adımda tahmin edilince yükselir (varsayılan k=5: 0,25 s). k büyüdükçe yanlış alarm azalır, gecikme artar (`monitor_eval_*.json`'da k=1,3,5,8).

**Çalışma zamanı.** `LearnedMonitor.step(x)` akış halinde çalışır (özellik tamponu tutar); vektörel `predict_episode` ile birebir aynı (0/2028 uyuşmazlık). Adım başına CPU'da ~0,5-1 ms.

## Canlı izleme
`run_live.py` artık izleyicileri canlı çalıştırır (ekran gerekir; MuJoCo penceresi + algı paneli). Panelde izleyicinin anlık tahmini ve alarm (kırmızı) görünür, konsola `ALARM` satırı ve bölüm sonunda özet yazılır.
```
python run_live.py --perception noisy_depth --perturb --monitor both --episodes 20 --seed 300000 --shape box --thickness 2
```
- `--monitor none|rule|learned|both`, `--monitor-model data/monitor/gru.pt`, `--confirm 5` (alarm için ardışık adım).
- `--perturb`: Faz 4 bozucuları uygulanır (hata üretir; `--p-nominal` bozulmayan oran). Düzeltme kapalı: hata gözlenir, düzeltilmez.
- Duraklat: boşluk, sonraki bölüm: n, çık: q/ESC. Ekransız hızlı deneme: `--no-panel --speed 0` (yalnız konsol).
- İlk deneme (2 mm kutu, 10 bölüm, seed 300010..): tespitler çalışıyor (örn. no_contact: öğrenilmiş adım 99-138, kural 211-314), ama öğrenilmiş izleyici başarılı 7 bölümün 4'ünde adım ~110-120'de yanlışlıkla `overshoot` alarmı verdi (kural: 0). Küçük örnek, tek kalınlık; bu, offline yanlış alarm oranının (0.16) 2 mm'de daha kötü olabileceğine işaret. Faz 6'dan önce incelenmeli (itme sonrası algının yenilenmemesi `p_fresh=0` normal bölümlerde de görülüyor olabilir).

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
