# Faz 7 Notları — Üst Seviye Planlayıcı (kural / VLM)

## Amaç
Görüntü + ölçülen geometriden strateji seçmek ve hata sonrası yeniden planlamak (RQ4). FSM + primitifler düşük seviye yürütücü olarak sabit kalır, planlayıcı yalnızca **ne kadar itileceğini** (taşma hedefini) seçer.

## Mimari
- `thinobj/planner/strategies.py`: strateji kütüphanesi. `slide_pinch_{shallow,mid,deep}` = `overhang_frac` 0,4 / 0,6 / 0,8. Sürekli mod: `frac_<x>` (0,3–0,8). Geri besleme modu: `grip_<mm>` (Faz 7b, aşağıda).
- `thinobj/planner/planner.py`: `RulePlanner` (şekil kuralı veya sürekli kalınlık kuralı), `VLMPlanner` (backend `ollama` | `anthropic`). Çıktı sabit JSON şeması (`{"strategy"|"overhang_frac", "reason"}`). Geçersiz çıktı / API hatası / zaman aşımı → kural planlayıcıya düşer; aralık dışı sayı sessizce kırpılmaz, geçersiz sayılır. Yanıtlar diske önbelleklenir (`results/faz7/vlm_cache`, git dışı).
- `thinobj/planner/runtime.py`: bölüm başında strateji seçimi, Faz 6'daki `replan` noktasında yeniden sorma (`make_fsm(..., replanner=...)`). Strateji, `cfg.control` üzerinde onaylanır (primitifler her adımda cfg'den okur).
- VLM'ler yerel **Ollama** ile, **CPU'da** çalıştı (4 GB GPU simülasyonda): `gemma3:latest` (4B) ve `qwen2.5vl:3b`. API anahtarı kullanılmadı. `anthropic` arka ucu yalnızca sahte istemciyle birim testlendi, gerçek API ile çalıştırılmadı.
- Sıralama kısıtı: izleyici (torch/CUDA) ilk algı çağrısından ÖNCE kurulmalı, yoksa EGL bağlamı bozulur (`IndexError` segmentasyonda). `eval_planner.py` bunu gözetir.

## Deney 1: oracle strateji taraması (RQ4 referansı)
`eval_strategies.py`, oracle algı, kutu+disk × 2/3/5/7/10 mm × 3 strateji × 30 tohum = 900 bölüm (`results/faz7/strategies.jsonl`).

| hücre | shallow | mid | deep |
|---|---|---|---|
| kutu 2 mm | 30/30 | 29/30 | 28/30 |
| kutu 5 mm | 30/30 | 29/30 | 13/30 |
| kutu 10 mm | 30/30 | 23/30 | 5/30 |
| disk 2 mm | 17/30 | 25/30 | 20/30 |
| disk 3 mm | 24/30 | 30/30 | 30/30 |
| disk 10 mm | 30/30 | 30/30 | 23/30 |

(tam tablo `summarize_strategies.py` çıktısında). Genel: shallow 281/300, mid 279/300, deep 206/300; hücre başına en iyi seçim 295/300 → **planlayıcı için üst sınır payı yalnızca ~%5**.

## Deney 2: ince `frac` taraması (oracle, 15 tohum/hücre, kutu+disk × 2/5/10 mm)
Görülen boyut (ölçek 0,85–1,15), toplam /90: 0,3→80, 0,4→81, 0,5→83, 0,6→84, 0,7→79, 0,8→61.
Görülmeyen boyut (1,2–1,35): 0,3→82, 0,4→85, 0,5→87, 0,6→87, 0,7→81, 0,8→74.
- Başarı bölgesi geniş bir plato (0,3–0,6). Seçimin önemli olduğu yer uçlar: kalın kutuda yüksek `frac` çöker (10 mm, 0,8: 3/15; ağırlık merkezi kenarı aşar); ince diskte düşük `frac` yetmez (2 mm, 0,3: 6/15 görülen, 7/15 görülmeyen).
- Fiziksel okuma: ince nesne → kavrama için yeterli taşma; kalın nesne → ağırlık merkezi payı. `frac` ağırlık merkezi uzaklığını **dolaylı** ayarlar: taşma = `frac × half` (`half` = merkezden kenara bakan uca mesafe), taşma hedefine ulaşınca ağırlık merkezi kenarın `(1−frac)·half` kadar içinde kalır; üst sınır `half − 2 mm`.

## Deney 3: planlayıcı karşılaştırması (tam sistem, `thin_threshold` = 2,5 mm)
Gürültülü derinlik + öğrenilmiş izleyici + kapalı çevrim + planlayıcı. Tohum 600000+, 2/3/5/7/10 mm, kutu+disk, her koşul 100 eşleştirilmiş bölüm (hücre başına 10; `results/faz7/summary.md`). Eski sonuçlar (`thin_threshold` = 3,5 mm) `results/faz7/old_thr35/` altında. Bu tablo 3 mm düzeltmesinden sonra aynı tohumlarla yeniden koşuldu.

| koşul | başarı (yeni) | eski (3,5 mm) | ilk strateji = oracle referansı | karar gecikmesi |
|---|---|---|---|---|
| best (oracle tablosu) | 95% | 78% | 100% | – |
| sabit shallow | 92% | 79% | 40% | – |
| sabit frac 0,5 | 93% | 78% | – | – |
| rule (şekil kuralı) | 96% | 79% | 90% | ~0 |
| rule_frac (kalınlık kuralı: <3,5 mm → 0,6, aksi 0,5) | 89% | 74% | – | ~0 |
| gemma3 (kütüphane, görüntülü / görüntüsüz) | 91% / 92% | 73% / 75% | 60% / 55% | 31 / 9 sn |
| qwen2.5-vl 3B (kütüphane, görüntülü) | 91% | 73% | 60% | 38 sn |
| gemma3 (sürekli, görüntülü / görüntüsüz) | 89% / 91% | 73% / 74% | – | 31 / 8 sn |
| qwen2.5-vl 3B (sürekli, görüntülü) | 90% | 73% | – | 38 sn |

Gecikmeler CPU'da, medyan. Yeniden planlama oranı bölüm başına ~0,27 → ~0,07–0,12'ye indi.

### Bulgular
1. **Asıl kazanç strateji değil, 3 mm düzeltmesi.** Eşik 3,5 → 2,5 mm yapılınca bütün koşullar %73–79'dan %89–96'ya çıktı. Kutu 3 mm `rule`: 0/10 → 9/10, disk 3 mm: 2/10 → 10/10. Yeni tohumlarla (700000+, yalnız `rule`) ayrıca doğrulandı: 96/100 (kutu 3 mm 8/10, disk 3 mm 10/10; `results/faz7/thr25/`).
2. **Strateji seçimi hâlâ ikinci derecede.** `best`, `rule`, sabit shallow ve sabit 0,5 arası 92–96; McNemar'da `rule` bunlardan anlamlı ayrışmıyor (p=0,22–1,0).
3. **Sürekli kalınlık kuralı (`rule_frac`) kural kütüphanesinden kötü** (89 vs 96, 7'ye 0 ayrışık, p=0,016). Oracle verisine göre yazılan sürekli kural gürültülü algıya aktarılmıyor; strateji referansı algı moduyla birlikte ölçülmeli.
4. **Küçük VLM'ler ayrım yapmıyor.** Kütüphane modunda her iki model hep `mid` seçti ("strateji doğruluğu %60" sabit `mid` politikasına eşit); şekle/görüntüye bakmıyorlar. Görüntüsüz gemma3 de aynı seviyede (92), yani görüntünün katkısı yok. Sürekli modda gemma3 ince/kalın ayrımı yapıyor ama bu, prompttaki gerekçeyi uygulamak; sonuç `rule_frac` ile aynı (89–91). VLM'ler `rule`'dan geri: sürekli modda p=0,016–0,06, kütüphanede p=0,125. p-değerleri çoklu karşılaştırma için düzeltilmedi.
5. **Gürültü sınırı:** aynı stratejiyi seçen koşullar bile hücrede 10/10'a karşı 8/10 çıkabiliyor (yeniden planlama ve 2400 adım sınırı bölümleri birebir tekrarlanabilir kılmıyor); 2–3 bölümlük farklar gürültü içinde. Tek tohum kümesi, hücre başına 10 bölüm.
6. **Kalan hatalar:** `rule` için 4 hata (`safety:robot_table_force` 3, `fail:push` 1); en çok kalan hücreler kutu 2 mm / kutu 10 mm / disk 2 mm (VLM/frac koşullarında 7–8/10).

## 3 mm sorunu (çözüldü: `thin_threshold` 3,5 → 2,5 mm)
Eşik 3,5 mm iken kutu 3 mm her koşulda 0/10, disk 3 mm 2–4/10 idi (oracle algıda 30/30). Gürültülü derinlik +0,46 mm sapmalı ölçtüğü için 3 mm nesne 3,46–3,52 mm okunuyor ve eşik tam bu değere denk geliyordu. İlk tahmin "eşiğin altında kalmak için eşiği yükselt" idi; **eşiği 4,0 mm yapmak işe yaramadı** (kutu 3 mm 0/10, disk 1–2/10, `results/faz7/thr4/`). Yani sorun ölçümün eşiğe göre tarafı değil: ince itme modu (üstten sürterek taşıma) yalnız ~2 mm nesneler için çalışıyor, 3 mm'de nesneyi sıkıştırıp masadan fırlatıyor (izleme `config.py` yorumunda; bu oturumda yeniden izlemedim). Eşiği 2,5 mm yapmak 3 mm nesneleri kalın itme moduna alıyor. Sonuç yukarıdaki tablo ve yeni tohumlu doğrulama ile ölçüldü.
Elenen: itme yüksekliğini 9,9 → 8,5 / 7,5 mm yapmak (4 tohum, etkisiz).
Sonuç: Faz 5/6'daki görülmeyen kalınlık (≤3 mm) düşüklüğü (3/106 → 14/106) büyük olasılıkla aynı kök nedendi, ama Faz 5/6 yeniden koşulmadı; **doğrulanmadı**. 2/5/10 mm sonuçları etkilenmez.

## Ölçeklenebilirlik notu
Kalınlığa dayalı kural bu ortamda fiziksel gerekçeli (ince → kavrama, kalın → ağırlık merkezi) ama eşikler bu simülasyondaki nesnelere, kavrayıcıya ve algıya göre ayarlı. Yeni nesne/ortamda taşınmaz. Bu yüzden Faz 7b'de parametresiz bir yaklaşım denendi (aşağıda).

## Faz 7b: geri besleme tabanlı itme (`overhang_mode=feedback`)
Hedef taşma = `min(overhang_grip, yarı_genişlik − 2 mm)`: `frac` yok; kavramaya yetecek taşma (kavrayıcıya bağlı, mm) ve ağırlık merkezi payı sert kısıt. Mevcut it-bak doğrulaması ve `best_pinch` aynen. Kod: `strategies.py` `grip_<mm>`, `primitives.overhang_goal`, `eval_strategies.py --grips`; tarama `tools/run_grip_sweep.sh`. 15 tohum/hücre, tohumlar 500000+ (grip ve frac aynı tohumlar: eşleştirilmiş).

**Oracle algı (toplam /90, kutu+disk × 2/5/10 mm):**
| | 8 | 10 | 12 | 14 | 16 | 20 |
|---|---|---|---|---|---|---|
| grip, görülen boyut | 76 | 79 | 80 | 84 | **87** | 83 |
| grip, görülmeyen boyut (×1,2–1,35) | 79 | 82 | 82 | 83 | **87** | **87** |
Karşılaştırma (Deney 2): frac görülen en iyi 0,6 → 84, görülmeyen 0,5/0,6 → 87. Yani oracle'da grip ≥ 16 mm, frac ile eşit ya da biraz üstte (görülen: grip_20 vs frac_0,6, 90 eşleşmiş bölümde 3'e 4, ayrışmıyor). Fark yalnızca 2 mm hücrelerinde (düşük grip ince nesnede yetersiz taşma bırakıyor); kalınlarda hepsi ~15/15. Grip değeri görülmeyen büyük boyuta aktarılıyor.

**Gürültülü derinlik (toplam /120, kutu+disk × 2/3/5/10 mm, `thin_threshold` = 2,5 mm):**
| grip 10 | grip 14 | **grip 20** | frac 0,4 | frac 0,5 | frac 0,6 |
|---|---|---|---|---|---|
| 82 | 96 | **115** | 98 | 105 | 107 |
Grip 20 en iyi frac'ı geçiyor: frac 0,6'ya karşı 9'a 1 ayrışık (p=0,021), frac 0,5'e karşı 11'e 1 (p=0,006); çoklu karşılaştırma düzeltmesi yok. Kazanç ince/3 mm hücrelerinde: kutu 3 mm 13/15 (frac en iyi 12), disk 2 mm 14/15 (12), disk 3 mm 14/15 (13), kutu 5 mm 14/15. Gürültülü algıda başarı grip ile monoton artıyor (10 < 14 < 20); **20 mm'den büyük değerler denenmedi**, plato görülmedi. Oracle'da grip 16–20 en iyiydi, gürültülü algıda 20; ölçüm gürültüsü gereken payı büyütüyor olabilir (açıklama, doğrulanmadı).

**Sonuç:** parametresiz `feedback` modu (grip 20 mm) gürültülü algıda tuned `frac`'tan iyi ve oracle'da eşit. Bu, Faz 7'deki "oracle'da bulunan en iyi parametre gürültülü algıya aktarılmıyor" bulgusunun çözümü gibi görünüyor, ama (1) yalnızca 15 tohum/hücre, (2) grip değeri bu sürümde kavrayıcı pedine göre seçilmedi, taramayla bulundu (varsayılan `overhang_grip` hâlâ 14 mm), (3) tam sistemde (izleyici + kapalı çevrim + planlayıcı) denenmedi. Varsayılan henüz değiştirilmedi.
**Tam sistemde (gürültülü derinlik + öğrenilmiş izleyici + kapalı çevrim, `overhang_grip` = 20 mm, planlayıcısız):** `eval_planner.py --cond fixed_grip --grip 20` (`tools/run_faz7b_fullsystem.sh`), Deney 3 ile aynı 100 tohum/hücre, eşleştirilmiş. Sonuç **97/100**. Hücreler: kutu 2/3/10 mm 9/10, diğerleri 10/10. Hatalar: 2 bölüm 2400 adım sınırında (`None`), 1 `safety:robot_table_force`.
| karşılaştırma (aynı 100 bölüm) | diğer koşul | yalnız-grip / yalnız-diğer | p |
|---|---|---|---|
| rule (şekil kuralı) | 96 | 3 / 2 | 1,0 |
| best (oracle tablosu) | 95 | 3 / 1 | 0,63 |
| sabit frac 0,5 | 93 | 4 / 0 | 0,13 |
| sabit shallow | 92 | 6 / 1 | 0,13 |
| rule_frac (sürekli kural) | 89 | 8 / 0 | 0,008 |
Yani tek sabit `grip_20` (tek parametre, nesneye göre ayarlı kural yok) `rule` ve `best` ile istatistiksel olarak eşit (97 vs 96/95); yalnız sürekli `frac` kuralını açıkça geçiyor. 97–96 farkı gürültü içinde; bu bir üstünlük değil, "planlayıcı olmadan aynı seviye" sonucu. Gürültülü derinlik taramasındaki fark (115 vs 107) tam sistemde bu kadar büyük çıkmadı, çünkü kapalı çevrim düzeltme ve izleyici frac koşullarının bir kısmını zaten kurtarıyor. Çoklu karşılaştırma düzeltmesi yok; tek tohum kümesi; hücre başına 10 bölüm.
### Doğrulama: yeni tohumlar ve stereo algı (grip_20 vs rule, tam sistem, 100 eşleştirilmiş bölüm)
Tohumlar 700000+ (Deney 3 ve grip taramasından bağımsız), 2/3/5/7/10 mm, kutu+disk, 10 tohum/hücre. Betik `tools/run_faz7b_validation.sh`, sonuçlar `results/faz7/val/`. Maske simülasyondan; izleyici gürültülü derinlik verisiyle eğitilmiş (stereo için yeniden eğitilmedi).
| algı | izleyici | grip_20 | rule | yalnız-grip / yalnız-rule | p |
|---|---|---|---|---|---|
| gürültülü derinlik (tohum 600000+, yukarıdaki koşu) | öğrenilmiş | 97 | 96 | 3 / 2 | 1,0 |
| gürültülü derinlik (700000+) | öğrenilmiş | 98 | 96 | 4 / 2 | 0,69 |
| SGBM | öğrenilmiş | 97 | 91 | 8 / 2 | 0,11 |
| FFS | öğrenilmiş | 63 | 57 | 12 / 6 | 0,24 |
| FFS | yok | 95 | 96 | 2 / 3 | 1,0 |
Sonuç: **grip_20, rule ile her algıda eşit düzeyde** (en iyi ihtimalle hafif üstte, hiçbir fark tek başına anlamlı değil); tek parametre, şekil kuralı gerekmiyor. Bu "daha iyi" değil, "aynı başarı, daha az ayar" sonucu. Çoklu karşılaştırma düzeltmesi yok; hücre başına 10 bölüm.

**Bulgu (ayrı): öğrenilmiş izleyici FFS'te yanlış alarm veriyor.** FFS + öğrenilmiş izleyicide 37/100 bölümde alarm var ve bunların 36'sı başarısız (alarm olmayan 63 bölümün 62'si başarılı); hatalar alarmdan sonraki aç-hizala-yeniden kavra döngüsünden `robot_table_force` ile çıkıyor. Aynı tohumlarda izleyiciyi kapatınca grip_20 63 → 95. SGBM'de 3, gürültülü derinlikte 1 alarm var. Olası neden: izleyici gürültülü derinlik sinyaline göre eğitildi, FFS sinyal dağılımı farklı (dağılım kayması; doğrulanmadı, FFS verisiyle yeniden eğitim denenmedi). Faz 8 ablasyonunda FFS için izleyiciyi yeniden eğitmek ya da bu sonucu sınır olarak raporlamak gerekir.

**Varsayılan:** `control.overhang_grip` 14 → 20 mm yapıldı. `overhang_mode` varsayılanı `fixed` kaldı (eski deneyler değişmesin); feedback modu `control.overhang_mode=feedback` ya da `grip_20` stratejisiyle seçilir.
Henüz yok: düzensiz şekil (L şekli gibi), ölçüm belirsizliğine bağlı ağırlık merkezi payı, 20 mm üstü grip taraması, RGB maske (U-Net) ile doğrulama.

## Teknik not: gürültülü algı taramaları
`eval_strategies.py` içinde `MUJOCO_GL` ayarı import'lardan önce yapılmıyordu (düzeltildi). Ayrıca bazı süreçlerde MuJoCo segmentasyon render'ı başlatılmamış tampon döndürüp `IndexError` veriyordu; `perception/depth.py`'de yeniden deneme eklendi (kök neden bilinmiyor). Bu önlemle ve olmadan aynı tohum aynı sonucu verdi.

## Geçiş ölçütü
"Tam sistem tüm görevlerde hatasız çalışıyor" ölçütü **kısmen karşılandı**: en iyi koşul `rule` %96 (yeni tohumlarda da %96), hatasız değil; kalan kayıp kutu 2/10 mm, disk 2 mm ve güvenlik (`robot_table_force`) hatalarında. Sonuçlar kaydedildi.

## Tekrar üretme
```
bash tools/run_strategy_sweep.sh && python summarize_strategies.py          # Deney 1 -> best_by_cell.json
bash tools/run_frac_sweep.sh && python summarize_frac.py results/faz7/frac_seen.jsonl   # Deney 2 (frac_unseen.jsonl de)
bash tools/run_planner_eval.sh fixed_shallow rule best                      # Deney 3 (sabit/kural)
bash tools/run_faz7_frac_conds.sh                                           # sabit frac, rule_frac, VLM frac
bash tools/run_vlm_eval.sh vlm:gemma3:latest vlm:qwen2.5vl:3b vlm_noimg:gemma3:latest   # VLM (Ollama, CPU)
python summarize_planner.py > results/faz7/summary.md
```
Bellek sızıntısı nedeniyle süreçler 25–40 bölümde çıkar, betikler yeniden başlatır (devam edilebilir). İki render süreci aynı anda çalıştırılamaz (EGL çakışması).
