# Faz 6 Notları — Kapalı Çevrim Düzeltme

## Amaç
Faz 5'teki hata izleyicisinin (kural / öğrenilmiş GRU) alarmını kullanarak yürütmeyi düzeltmek ve başarı oranını artırmak.

## Tasarım
- `thinobj/control/recovery.py` → `ClosedLoopFSM`, `StrategyFSM`'nin yerine geçer. Her adımda izleyiciyi çalıştırır, alarmı k=5 adım üst üste görünce onaylar.
- `StrategyFSM` yeni kancalar aldı: `on_fail`, `jump(idx, pre)`, `finish()`. Kanca hem durum zaman aşımında hem primitif hatasında çağrılır.
- Düzeltme tablosu:

| Hata | Faz | Düzeltme |
|---|---|---|
| no_contact | itme | geri çekil, nominal itme parametrelerini geri yükle, itmeye dön |
| miss, grasp_fail | sokma ve sonrası | gripper'ı aç ve geri çekil, nominal kavrama parametrelerini geri yükle, hizalamaya dön |
| overshoot | itme | **kurtarılamaz**: nesne %95 yere düşüyor. Alarm yalnızca işaretlenir (`flag_unrecoverable`); primitif `com_past_edge` ise `fail:overshoot_unrecoverable` ile sonlandırır |

- Bütçe: tür başına 2, bölüm başına 4 düzeltme; sonra bir kez yeniden planlama (tüm bozulmalar nominal); sonra `fail:<tür>_budget`.
- Konfig: `RecoveryCfg` (`cfg.recovery`), `ablation.recovery_on` artık kullanılıyor.

## Varsayım (önemli)
Düzeltmeler **nominal** yürütme parametrelerini geri yükler. Enjekte edilen `cfg.perturb` hataları geçici sayılır. Yani deney "algılama → karar → düzeltme" zincirini ölçer; kalıcı bir fiziksel yanlılığın giderilmesini ölçmez.

## Deney
`eval_recovery.py`, Faz 4 ile aynı tohum, şekil, kalınlık ve bozulmalar (eşleştirilmiş). Koşullar: `off` (düzeltme yok), `fsm` (yalnız primitif hatalar), `rule`, `learned`. Sonuçlar `results/faz6/`, özet `summarize_recovery.py` → `results/faz6/summary.json`.

### test_seen (200 eşleştirilmiş bölüm)
| koşul | başarı | kurtarılan (74 taban hata) | kaybedilen (126 taban başarı) | adım/bölüm |
|---|---|---|---|---|
| off | 63.0% | – | – | 430 |
| fsm | 87.5% | 49 | 0 | 732 |
| rule | 87.5% | 49 | 0 | 705 |
| learned | 86.0% | 46 | 0 | 674 |

Kalınlığa göre (2 / 5 / 10 mm): off 49/78, 35/56, 42/66 → learned 57/78, 52/56, 63/66. Kapı kriteri (2 ve 5 mm'de iyileşme) sağlandı.

### test_unseen (öğrenilmiş)
off %35.0 → learned %48.0 (130 taban hatadan 26 kurtarıldı, 0 kayıp). 3 mm ve altı: 3/106 → 14/106.

## v1 → v2
v1'de overshoot alarmı bölümü sonlandırıyordu. Öğrenilmiş izleyici 2 mm kutularda 3 yanlış overshoot alarmıyla 3 başarıyı kaybetti (tohum 300047, 300056, 300099). v2'de alarm yalnızca işaretleniyor (`abort_on_overshoot=False`); kayıp 0'a indi. v1 sonuçları `results/faz6/v1_abort_on_overshoot/` içinde.

## Bulgular ve sınırlar
- Kalan hataların çoğu overshoot (kurtarılamaz). Kök neden itme hedefi / Faz 2 tarafında; düzeltme katmanı bunu çözemez.
- Kural ile öğrenilmiş izleyici arasındaki fark anlamlı değil (3 bölüm, 200'de). Öğrenilmiş izleyicinin avantajı: kuralın göremediği `miss` ve `grasp_fail`.
- `fsm` koşulunda 13 bölüm 2400 adım sınırına takıldı (sonuç `None`).
- `safety:robot_table_force`: off 1, fsm 8, rule 8, learned 11. Düzeltme manevraları masaya temas riskini artırıyor. Geri çekilme yörüngesi için yükseklik payı gerekebilir.
- test_unseen'de adım/bölüm 436 → 1365: bütçe tükenene kadar tekrar deneniyor (14 `no_contact_budget`).
- Tek tohum / tek eğitim; grasp_fail örnekleri çok az.

## Canlı izleme
```
python run_live.py --perception noisy_depth --perturb --monitor learned --recovery --episodes 20 --seed 300000
```
Konsolda `>> CORRECTION` satırları, panelde düzeltme metni görünür (panel GUI'siz test edilemedi, başlıksız çalıştırma doğrulandı).

## Tekrar üretme
`bash tools/run_recovery_eval.sh` (kaldığı yerden devam eder; bellek sızıntısı nedeniyle her süreç 25 bölümde çıkar), sonra `python summarize_recovery.py`.
