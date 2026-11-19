# Faz 8: iki kameralı algı (FFS, SGBM), planlayıcı (kural, VLM) ve izleyici, DexDiff benzeri senaryolarda

Betikler: `tools/run_faz8_stereo_full.sh`, `tools/run_faz8_stereo_rulemon.sh`. Tablo: `results/faz8/tables.md` (Stereo bölümü), ham veri `results/faz8/stereo/<algı>_<planlayıcı>_<izleyici>/<senaryo>/`.

**Düzen:** algı ∈ {FFS, SGBM} (gürültülü derinlik referansı mevcut `dexdiff/` koşusu), planlayıcı ∈ {yok (`grip_20`), kural, VLM (gemma3, CPU, kütüphane modu)}, izleyici ∈ {öğrenilmiş, kural}. Planlayıcısız koşu iki izleyiciyle, planlayıcılı koşular her ikisiyle de koşuldu (12 koşul). Senaryolar empty, basic, surround, broad (ulaşılabilir bant). Her hücre 2/5/10 mm × kutu/disk × 20 bölüm, tohum 800000–800019, 480 bölüm/koşul (toplam 5760), gürültülü derinlik referansında aynı tohumlar (eşleştirilmiş McNemar). Başarı ölçütü önceki gibi (2 s havada).

## Sonuçlar (başarı %, 480 bölüm)

| algı | planlayıcı | öğrenilmiş izleyici | kural izleyici |
|---|---|---|---|
| gürültülü derinlik (referans) | yok (`grip_20`) | 99,4 | – |
| FFS | yok (`grip_20`) | 69,0 | 96,7 |
| FFS | kural | 65,6 | 95,8 |
| FFS | VLM | 65,2 | 94,0 |
| SGBM | yok (`grip_20`) | 93,8 | 96,5 |
| SGBM | kural | 92,5 | 95,6 |
| SGBM | VLM | 92,9 | 93,5 |

## Yorum

1. **Algı:** gürültülü derinlik en iyi (99,4). Aynı strateji ve izleyiciyle FFS 69,0 ve SGBM 93,8 (ikisi de p<0,001, eşleştirilmiş). Kural izleyiciyle fark küçülüyor ama sürüyor (FFS 96,7, SGBM 96,5). Yani bu kurulumda stereo algı gürültülü derinliği geçmiyor. Gürültülü derinlik simülasyondan gelen maskeyle ve doğrudan derinlikle çalışıyor, FFS/SGBM ise gerçekçi stereo eşleştirme hatasını içeriyor, bu fark beklenen bir şey. İki kameranın "katkısı" algının gerçekçiliği, doğruluk kazancı değil.
2. **İzleyici, algı kaynaklı farkı büyük ölçüde belirliyor:** FFS'te öğrenilmiş izleyici → kural izleyici +27,7 puan (134 / 1, p<0,001), SGBM'de +2,7 (13 / 0, p<0,001). Daha önce bulunan yanlış alarm (izleyici gürültülü derinlikle eğitildi) dört senaryoda ve üç planlayıcıda tekrarlandı. Dağılım kayması nedeni hâlâ doğrulanmadı, yeniden eğitim denenmedi.
3. **Planlayıcı katkısı yok.** Öğrenilmiş izleyicide kural veya VLM planlayıcı `grip_20`'den farklı değil (FFS p=0,12/0,11, SGBM p=0,38/0,65). Kural izleyicide kural planlayıcı da farksız (FFS p=0,48, SGBM p=0,39), VLM planlayıcı `grip_20`'den kötü (FFS 94,0 vs 96,7, p=0,015, SGBM 93,5 vs 96,5, p=0,007) ve kural planlayıcıdan kötü (p=0,035 ve 0,021).
4. **Önemli çekince: bu planlayıcı karşılaştırması strateji farkını da içeriyor.** Planlayıcısız koşu `grip_20` (feedback modu) kullanıyor. Kural planlayıcı `slide_pinch_shallow`/`slide_pinch_mid` seçiyor (480 bölümde 196/284), VLM her bölümde `slide_pinch_mid` seçiyor (Faz 7'deki "küçük VLM'ler şekle bakmıyor ve hep `mid` seçiyor" bulgusuyla uyumlu). Yani "planlayıcı yok" ile "planlayıcı var" arasındaki fark, planlama kararından çok bu stratejilerin kendisinden geliyor. VLM'in kuraldan kötü olması da VLM'in şekil ayrımı yapmayıp hep `mid` seçmesiyle tutarlı, bunu ayrıca test etmedim.
5. **Şekil:** tüm stereo koşullarında kutu diskten kötü (örn. FFS `grip_20` öğrenilmiş izleyici: kutu 57,9, disk 80,0), kural izleyicide fark daralıyor (93,8 vs 99,6).
6. **Senaryo:** senaryolar arasında belirgin fark yok. Surround hücreleri çoğu koşulda biraz düşük (ör. FFS kural izleyici %91,7).

## Sınırlamalar
- Hücre başına 20 bölüm, tek hücreler yorumlanmadı, yalnızca birleştirilmiş ve eşleştirilmiş sayılar.
- Çoklu karşılaştırma için p-değerleri düzeltilmedi.
- VLM yalnızca gemma3, kütüphane modu, CPU. Sürekli (frac) mod ve görüntüsüz varyant koşulmadı.
- Planlayıcılı koşularda strateji farkı planlayıcı etkisiyle karışık (madde 4). Temiz bir karşılaştırma için planlayıcının `grip_20`'yi de seçenek olarak içermesi gerekir.
- Öğrenilmiş izleyici FFS/SGBM verisiyle yeniden eğitilmedi.
- DexDiff'in Surround ve Broad'u yaklaşıktır (`docs/faz8_dexdiff_notlar.md`).

## Ek: öğrenilmiş izleyicinin SGBM verisiyle yeniden eğitilmesi

Veri: `tools/collect_failure_dataset_sgbm.sh` (`collect_failures.py --perception sgbm`), orijinal bölmelerle aynı tohumlar ve bozulmalar (train 3×400, val 200, test_seen 200, test_unseen 200, `data/failure_sgbm/`, git dışı). Eğitim: `train_monitor.py --data data/failure_sgbm --out data/monitor/gru_sgbm.pt` (aynı GRU ayarları, en iyi epoch 6, val macro-F1 0,631). Çevrimdışı karşılaştırma: `results/faz8/monitor_sgbm/eval_{gru,gru_sgbm}.json`. Çevrimiçi testler: `tools/run_faz8_sgbm_retrained.sh`.

| test | n | eski izleyici | SGBM'de yeniden eğitilmiş | kural izleyici |
|---|---|---|---|---|
| ana ızgara `sgbm` | 500 | 95,0 | 97,0 (14 / 6, p=0,115) | – |
| stereo ızgarası `sgbm/grip` | 480 | 93,8 | 96,7 (14 / 0, p<0,001) | 96,5 |

- Kazanç yanlış alarmların azalmasından geliyor: `robot_table_force` hataları 22 → 8 (stereo ızgarası), `miss` alarmı 64 → 23, `grasp_fail` 17 → 3. Yeni izleyici kural izleyiciden ayırt edilemiyor (1 / 0, p=1,0). SGBM hâlâ gürültülü derinliğin altında (96,7 vs 99,4, p=0,004), kalan fark algıdan.
- Çevrimdışı ölçümde eski izleyici SGBM verisinde zaten düşük yanlış alarm veriyordu (test_seen 0,07, yeni 0,06; F1 eski 0,858, yeni 0,714), buna rağmen çevrimiçi alarmlar belirgin fazlaydı. Olası neden: veri `adaptive` itme modunda ve kontrollü bozulmayla toplandı, çevrimiçi koşu `grip_20` modunda (hipotez, test edilmedi).
- Tek eğitim tohumu, FFS için yeniden eğitim yapılmadı.

## Ek: SGBM'de eğitilmiş izleyicinin FFS'e aktarımı

`tools/run_faz8_ffs_sgbmmonitor.sh`: stereo ızgarası (4 senaryo × 2/5/10 mm × kutu/disk × 20 = 480 bölüm), FFS algı, `grip_20`, izleyici `data/monitor/gru_sgbm.pt` (FFS verisi hiç görülmedi, FFS verisiyle yeniden eğitim yapılmadı).

| izleyici (FFS, `grip_20`) | başarı | eşleştirilmiş |
|---|---|---|
| gürültülü derinlikte eğitilmiş (eski) | 69,0 | – |
| SGBM'de eğitilmiş | **96,9** | eskiye karşı 135 / 1, p<0,001 |
| kural | 96,7 | SGBM-eğitilmişe karşı 3 / 2, p=1,0 |
| gürültülü derinlik, referans | 99,4 | SGBM-eğitilmişe karşı 3 / 15, p=0,008 |

Alarmlı bölüm 180 → 41 (kural izleyicide 35); `robot_table_force` hataları 139 → 10; `miss` 270 → 15, `grasp_fail` 265 → 28. Yani yanlış alarmlar gürültülü derinlik sinyaline özgü eğitimden geliyordu, herhangi bir gerçek stereo sinyaliyle eğitilmiş izleyici FFS'e de aktarılıyor. FFS algısının kendisi referansın altında (96,9 vs 99,4). Tek eğitim tohumu.
