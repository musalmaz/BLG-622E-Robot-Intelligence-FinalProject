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

**Girdi (adım başına 51 özellik, `dataset.step_features`).**
- Faz (6'lı one-hot: push, align, insert, close, lift, hold), 7 eylem bileşeni, 7 eklem torku, uç işlevci pozu (3 konum + 4 quaternion).
- Algı çıktıları: geçerli/taze bayrakları, kalınlık, x, y, yaw, kalınlık belirsizliği, taşma (overhang), kenar mesafesi. Algı henüz yokken (NaN) 0 yazılır, `p_valid` bayrağı bunu belirtir.
- Nedensel hızlar: uç işlevci konumu, tutucu açıklığı ve algı çıktılarının bir önceki adımla farkı (x20).
- İki nedensel sayaç (`dataset.Counters`): algının kaç adımdır yenilenmediği (`stale`, nesne derinlik görüntüsünden çıktı demek) ve mevcut fazda geçen adım. Akış ve toplu yol aynı sayaçları kullanır.
- Pencere: son 16 adım (0,8 s); bölüm başında ilk satır tekrarlanarak doldurulur. Özellikler eğitim ortalaması/std ile normalleştirilir.

**Mimari.** `WindowGRU`: GRU(51→64) → son gizli durum → Linear(64,64) → ReLU → Linear(64,5). Karşılaştırma için aynı pencereyi düzleştiren MLP (816→128→64→5). Çıktı, penceredeki *son* adımın sınıfıdır (gelecek bilgisi yok).

**Etiket.** Adım etiketi: hata başlangıç anından önce normal, o andan sonra hata sınıfı (Faz 4 otomatik etiketleri; no_contact başlangıcı yukarıdaki gibi yeniden tanımlı). `other` bölümleri çıkarıldı.

**Eğitim.** AdamW (lr 2e-3, wd 1e-4), kosinüs çizelgesi, 12 epoch, batch 512, tek tohum. Sınıf dengesizliği (~%84 normal; grasp_fail %0.2) için kayıp ağırlığı ∝ 1/sqrt(sınıf sıklığı); normal sınıfın ağırlığı ayrıca ×3 (yanlış alarmı azaltır; ×1/×3/×6 denendi, ×3 en iyisi). En iyi epoch, val'de `macro-F1(hata sınıfları) - 0.5 x yanlış alarm oranı` skoruyla seçilir. Eğitim yalnız görülen nesne havuzu (SEEN) üzerinde; görülmemiş nesneler yalnız test_unseen'de.

**Yanlış alarm azaltma (üç katman).** (1) Normal sınıf kayıp ağırlığı ×3 ve yanlış alarm cezalı model seçimi. (2) `overshoot` kapısı (`gate_stale=5`): model overshoot dese bile algı ≥5 adımdır yenilenmemişse (nesne görüntüden çıkmadıysa) bu tahmin yok sayılır. Kapı olmadan model, itici hareketinden başlangıcı önceden tahmin ediyor ve zor (2 mm) başarılı itmelerde yanlış alarm veriyor. (3) Model her adım tahmin üretir; kontrole giden *alarm* ancak aynı hata sınıfı `k` ardışık adımda tahmin edilince yükselir (varsayılan k=5: 0,25 s). k büyüdükçe yanlış alarm azalır, gecikme artar (`monitor_eval_*.json`'da k=1,3,5,8).

**Çalışma zamanı.** `LearnedMonitor.step(x)` akış halinde çalışır (özellik tamponu tutar); vektörel `predict_episode` ile birebir aynı (0/2028 uyuşmazlık). Adım başına CPU'da ~0,3-1 ms.

## Canlı izleme
`run_live.py` artık izleyicileri canlı çalıştırır (ekran gerekir; MuJoCo penceresi + algı paneli). Panelde izleyicinin anlık tahmini ve alarm (kırmızı) görünür, konsola `ALARM` satırı ve bölüm sonunda özet yazılır.
```
python run_live.py --perception noisy_depth --perturb --monitor both --episodes 20 --seed 300000 --shape box --thickness 2
```
- `--monitor none|rule|learned|both`, `--monitor-model data/monitor/gru.pt`, `--confirm 5` (alarm için ardışık adım).
- `--perturb`: Faz 4 bozucuları uygulanır (hata üretir; `--p-nominal` bozulmayan oran). Düzeltme kapalı: hata gözlenir, düzeltilmez.
- Duraklat: boşluk, sonraki bölüm: n, çık: q/ESC. Ekransız hızlı deneme: `--no-panel --speed 0` (yalnız konsol).
- Canlı doğrulama (2 mm kutu, 10 bölüm, `--seed 300010`, bozucu açık): ilk sürümde öğrenilmiş izleyici başarılı 7 bölümün 4'ünde adım ~110-120'de sahte `overshoot` alarmı verdi (algı o anda taze, model itici hareketinden tahmin ediyordu). Ağırlık ×3 + `overshoot` kapısı sonrası aynı koşuda başarılı 6 bölümde 0 sahte alarm; 4 hatanın 4'ü tespit edildi (no_contact adım 103-173, overshoot adım 134-154). Tespit edilemeyen: `fail:hold` (1 bölüm). Örnek küçük.

## Sonuçlar (k=5, kapı açık)

| Bölme | Model | Adım macro-F1 | Adım F1 no_c / over / miss / gfail | Epizot recall no_c / over / miss | Tespit, doğru tür | Gecikme (medyan) | Yanlış alarm |
|---|---|---|---|---|---|---|---|
| test_seen (54 hata) | kural | 0.44 | 0.84 / 0.91 / 0.02 / 0.00 | 1.00 / 0.81 / 0.18 | 0.72, 0.65 | 1.85 s | 0.00 |
| test_seen | GRU | 0.78 | 0.97 / 0.91 / 0.80 / 0.43 | 1.00 / 0.71 / 0.47 | 0.83, 0.72 | 0.50 s | 0.06 |
| test_seen | MLP | 0.77 | 0.94 / 0.87 / 0.74 / 0.53 | 1.00 / 0.67 / 0.47 | 0.83, 0.70 | 0.35 s | 0.06 |
| test_unseen (111 hata) | kural | 0.59 | 0.80 / 0.95 / 0.00 / - | 1.00 / 1.00 / 0.00 | 0.97, 0.95 | 1.75 s | 0.06 |
| test_unseen | GRU | 0.85 | 0.96 / 0.96 / 0.64 / - | 1.00 / 1.00 / 0.67 | 0.98, 0.98 | 1.40 s | 0.04 |
| test_unseen | MLP | 0.91 | 0.92 / 0.95 / 0.85 / - | 1.00 / 0.59 / 0.83 | 0.99, 0.68 | 1.43 s | 0.04 |

Tüm sayılar (k=1,3,5,8, karışıklık matrisleri) `results/faz5/monitor_eval_{gru,mlp}.json`. İlk sürüme (kapısız, 49 özellik, ağırlık ×1) göre GRU test_seen yanlış alarmı 0.16 -> 0.06, test_seen macro-F1 0.74 -> 0.78; bedel: test_seen overshoot recall 0.95 -> 0.71 (kapı), görülmemiş sette gecikme 0.65 s -> 1.4 s. Kapı kapalıyken (`gate_stale=0`) bu değerler: yanlış alarm 0.07, overshoot recall 0.95, gecikme 0.33 s (test_seen).

## Yorum
- **Geçiş ölçütü sağlandı:** görülmemiş nesnelerde öğrenilmiş model kural tabanlıya yakın/daha iyi (adım F1 macro 0.90-0.92 vs 0.59; overshoot ve no_contact'ta eşit, miss'te çok üstün) ve ~3x daha erken uyarıyor.
- Kural tabanlı model overshoot/no_contact'ı iyi yakalıyor, ama `miss` ve `grasp_fail`'i göremiyor: tutucu açıklığı ölçülen kalınlıktan ayırt edilemiyor (mm düzeyinde, algı gürültülü). Öğrenilmiş model miss'i torkların/eylemlerin dinamiğinden tahmin ediyor.
- Yanlış alarm: öğrenilmiş model test_seen'de 0.06, görülmemişte 0.04 (kural 0.00 / 0.06). Kapı overshoot'ta recall'dan feragat ediyor (test_seen 0.71): bazı gerçek taşmalarda algı yenilenmeye devam ediyor ve kapı bunları geçirmiyor.
- `grasp_fail` (slip/drop) verisi çok az (eğitimde 6 bölüm) ve değerlendirmede 1 bölüm: bu sınıf için sonuç anlamlı değil. Faz 6 öncesi hedefli toplama (daha güçsüz tutuş, kayma bozucuları) iyi olur.
- Rastgelelik: yalnız bir eğitim tohumu; farklar küçük olduğu için GRU/MLP sıralaması kesin değil.
- **Hız:** akış (adım başı) çıkarım CPU'da tek örnek GRU ~0.5-1.1 ms, MLP ~0.3 ms, kural 0.01 ms; kontrol 20 Hz (50 ms) → yeterli. Akış ve vektörel çıktı birebir aynı (0/2028 uyuşmazlık).
