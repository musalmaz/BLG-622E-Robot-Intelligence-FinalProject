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

## Deney 3: planlayıcı karşılaştırması (tam sistem)
Gürültülü derinlik + öğrenilmiş izleyici + kapalı çevrim + planlayıcı. Tohum 600000+, 2/3/5/7/10 mm, kutu+disk. Kural/sabit koşullar 200, VLM koşulları 100 bölüm (aynı tohumların alt kümesi); tablo ortak 100 bölüm üzerinde, eşleştirilmiş (`results/faz7/summary.md`).

| koşul | başarı | ilk strateji = oracle referansı | karar gecikmesi |
|---|---|---|---|
| best (oracle tablosu) | 78% | 100% | – |
| sabit shallow | 79% | 40% | – |
| sabit frac 0,5 | 78% | – | – |
| rule (şekil kuralı) | 79% | 90% | ~0 |
| rule_frac (kalınlık kuralı: <3,5 mm → 0,6, aksi 0,5) | 74% | – | ~0 |
| gemma3 (kütüphane, görüntülü / görüntüsüz) | 73% / 75% | 60% / 55% | 31 / 9 sn |
| qwen2.5-vl 3B (kütüphane, görüntülü) | 73% | 60% | 37 sn |
| gemma3 (sürekli, görüntülü / görüntüsüz) | 73% / 74% | – | 31 / 8 sn |
| qwen2.5-vl 3B (sürekli, görüntülü) | 73% | – | 38 sn |

Gecikmeler CPU'da, medyan.

### Bulgular
1. **Strateji seçimi tam sistemde neredeyse hiç önemli değil.** `best`, sabit shallow, sabit 0,5 ve `rule` aynı (%78–79). Oracle algıyla görülen %93'lük üst sınır tam sistemde yok; kalan hatalar strateji değil: `push_timeout`, `no_contact_budget` (itme/algı tarafı).
2. **Oracle algıda en iyi parametre gürültülü algıya aktarılmıyor.** Sürekli kural oracle plato verisine dayanarak yazıldı ama gürültülü algıda `rule`'dan kötü (74 vs 79, 5'e 0 ayrışık, p=0,06). Strateji referansı algı moduyla birlikte ölçülmeli.
3. **Küçük VLM'ler ayrım yapmıyor.** Kütüphane modunda her iki model 100/100 `mid` seçti (gemma3 görüntüsüz %91 `mid`). "Strateji doğruluğu %60" sabit `mid` politikasının doğruluğuna eşit (referansta hücrelerin %60'ı `mid`); şekle veya görüntüye bakmıyorlar. Sürekli modda gemma3 ince/kalın ayrımını yapıyor (görüntüsüz: kalın 0,51, ince 0,60), ama prompt kuralın gerekçesini anlattığı için bu "fiziği öğrenme" değil, verilen gerekçeyi uygulama; sonuç kuralla aynı.
4. **VLM kuraldan iyi değil, biraz kötü:** kuralla aralarında 6'ya 0 ayrışık (p=0,03), fark kutuda (`mid` kalın kutuda zayıf: oracle taramasıyla tutarlı). **Ancak** aynı stratejiyi seçen koşullar bile hücrede 10/10'a karşı 8/10 çıkıyor (örn. kutu 2 mm: `rule` 10/10, `fixed_shallow` 8/10; ikisi de shallow). Yeniden planlama ve 2400 adım sınırı (sonuç `None`) bölümleri birebir tekrarlanabilir kılmıyor, yani 2–3 bölümlük farklar gürültü sınırında. p-değerleri çoklu karşılaştırma için düzeltilmedi.
5. **Tek örneklem/tek tohum kümesi:** 100 bölüm, hücre başına 10.

## Açık sorun: 3 mm nesneler (strateji dışı)
Kutu 3 mm her koşulda 0/10, disk 3 mm 2–4/10 (oracle algıda 3 mm 30/30). Hatalar itme aşamasında (`push_timeout`, `no_contact_budget`), strateji seçiminden bağımsız. Bu, Faz 6'daki görülmeyen kalınlık düşüklüğüyle (≤3 mm: 3/106 → 14/106) aynı kök neden olabilir; **doğrulamadım**.
Elenenler:
- `thin_threshold` (3,5 mm) tam olarak 3 mm sınıfının ölçüm değerinin (3,46–3,52 mm, gürültülü derinlik +0,46 mm sapmalı) üstüne denk geliyor. Eşiği 4,0 mm yapıp yeni tohumlarla (700000+, rule ve fixed_shallow, 3/5/7 mm) doğruladım: kutu 3 mm yine 0/10, disk 3 mm 1–2/10 (`results/faz7/thr4/`). Eşik değişikliği geri alındı; kod yorumunda not var.
- İtme yüksekliğini 9,9 → 8,5 / 7,5 mm yapmak da işe yaramadı (4 tohum).
Gözlem: başarısız bölümlerde nesne merkezi sık sık kenarın ötesinde bitiyor (`obj_y` 0,30–0,32 > kenar 0,30) ama ölçülen taşma negatif; algı ile itme mesafesi 3 mm'de uyuşmuyor olabilir. Faz 8 öncesi ayrıca incelenmeli; Faz 5/6'nın görülmeyen kalınlık (3 mm) sayıları bu nedenle düşük olabilir, 2/5/10 mm sonuçları etkilenmez.

## Ölçeklenebilirlik notu
Kalınlığa dayalı kural bu ortamda fiziksel gerekçeli (ince → kavrama, kalın → ağırlık merkezi) ama eşikler bu simülasyondaki nesnelere, kavrayıcıya ve algıya göre ayarlı. Yeni nesne/ortamda taşınmaz. Bu yüzden Faz 7b'de parametresiz bir yaklaşım denenecek (aşağıda).

## Faz 7b (sırada): geri besleme tabanlı itme
`control.overhang_mode=feedback`: hedef taşma = `min(overhang_grip, half − 2 mm)`; yani `frac` yok, kavramaya yetecek taşma (`overhang_grip`, kavrayıcıya bağlı) ve ağırlık merkezi payı sert kısıt. Mevcut it-bak doğrulaması ve `best_pinch` (en çok taşan nokta) aynen kullanılır. Kod eklendi (`strategies.py` `grip_<mm>`, `primitives.overhang_goal`, `eval_strategies.py --grips`), ancak sonuçlar bu fazın commit'inde YOK; `tools/run_grip_sweep.sh` taramayı (oracle görülen/görülmeyen boyut, gürültülü algıda grip ve frac karşılaştırması) çalıştırır.
Henüz yok: düzensiz şekil (L şekli gibi), ölçüm belirsizliğine bağlı ağırlık merkezi payı. Düzensiz şekil iddiası test edilmeden yapılmayacak.

## Geçiş ölçütü
"Tam sistem tüm görevlerde hatasız çalışıyor" ölçütü **karşılanmadı**: tam sistem %74–79, en büyük kayıp 3 mm hücreleri. Sonuçlar kaydedildi.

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
