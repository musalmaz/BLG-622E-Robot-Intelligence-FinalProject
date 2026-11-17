# Faz 8: ablasyonlar ve genelleme (ilk bölüm)

Tam tablolar: `results/faz8/tables.md` (`python tools/faz8_table.py`). Koşular: `tools/run_faz8_ablations.sh`, `tools/run_faz8_generalization.sh`, `tools/run_faz8_extra.sh`.

## Protokol

- Temel sistem: gürültülü derinlik algısı + öğrenilmiş izleyici (GRU) + kapalı çevrim kurtarma + `grip_20` (feedback itme modu, `overhang_grip` 20 mm).
- Ablasyonlar: kutu ve disk, kalınlık 2/3/5/7/10 mm, her hücrede 50 bölüm = koşul başına 500 bölüm. Tohumlar 800000–800049, her koşulda aynı.
- Kutu = FlatLab `Book1–5` görünümü, fizik kutu. Disk = düz silindir.
- Güven aralığı: %95 Wilson. `full` ile karşılaştırma: aynı (şekil, kalınlık, tohum) bölümlerinde tam McNemar testi.
- Genelleme: yalnızca kutu, FlatLab havuzları, kalınlık başına 50 bölüm = havuz başına 250.

## Ablasyon sonuçları (500 bölüm)

| koşul | başarı [%95 GA] | p (full'a karşı) |
|---|---|---|
| full | 98,6 [97,1–99,3] | - |
| kurtarma yok | 95,0 [92,7–96,6] | <0,001 (20 vs 2) |
| tork gizli | 62,4 [58,1–66,5] | <0,001 |
| gripper açıklığı gizli | 98,2 [96,6–99,1] | 0,63 |
| tork + açıklık gizli | 50,8 [46,4–55,2] | <0,001 |
| kural izleyici | 98,4 [96,9–99,2] | 1,0 |
| kural planlayıcı (şekle göre strateji) | 95,8 [93,7–97,2] | 0,007 |
| planlayıcı şekilsiz (hep `mid`) | 95,0 [92,7–96,6] | 0,001 |
| algı: SGBM stereo | 95,0 [92,7–96,6] | 0,001 |
| algı: oracle + öğrenilmiş izleyici | 18,4 [15,2–22,0] | (aşağıya bak) |
| algı: oracle + kural izleyici | 100 [99,2–100] | 0,016 (0 vs 7) |
| algı: oracle + izleyici yok | 100 [99,2–100] | 0,016 (0 vs 7) |

Bulgular:

1. **Kurtarma** yalnızca kutuda işe yarıyor (kutu %91,2 → %98,4, disk %98,8 → %98,8). Kurtarmanın kurtardığı bölümler çoğunlukla 3 mm (88 → 98).
2. **Gripper açıklığı** tek başına fark yaratmıyor (p=0,63). Kavrama doğrulaması bu sistemde başka sinyallerle de yakalanıyor.
3. **Tork** gizlenince başarı %62'ye düşüyor, kalınlıkla artan biçimde (2 mm 92 → 7 mm 44). Dikkat: maskeleme çıkarım anında yapıldı, model yeniden eğitilmedi. Düşüş, "tork bilgisi gerekli"den çok "model torka bağımlı ve sabit bir değer verilince yanlış alarm veriyor" olarak okunmalı (kayıtta 186 başarısızlığın hepsi `robot_table_force`, yani alarm sonrası kurtarma döngüsü). Torksuz yeniden eğitilmiş bir izleyici yapılmadı.
4. **Kural izleyici** öğrenilmiş izleyiciyle aynı başarıda (p=1,0). Bu sistemde öğrenilmiş izleyici kuraldan üstün değil. Üstünlüğü Faz 5'te görülmemiş sınıflarda hata sınıflandırmasında idi, uçtan uca başarıda değil.
5. **Planlayıcı:** `grip_20` (%98,6), şekle göre kural planlayıcıdan (%95,8) iyi (p=0,007). Şekilsiz planlayıcı (hep `mid`) kuraldan farklı değil (95,0 vs 95,8), fark yalnızca 2 mm hücresinde (81 vs 90). Bu koşuda şekil bilgisinin sınırlı katkısı var.
6. **Algı:** oracle algı + kural izleyici 500/500. Gürültülü derinlik %98,6, SGBM %95,0. Algı gürültüsünün bedeli yaklaşık 1,4 puan (gürültülü derinlik), 5 puan (SGBM, kutuda %91,6).
7. **Oracle algı + öğrenilmiş izleyici %18,4:** yazılım hatası değil. Öğrenilmiş izleyici gürültülü derinlik sinyalleriyle eğitildi, oracle algıda yanlış `grasp_fail` alarmları veriyor (340 başarısızlık `robot_table_force`, kurtarma döngüsü). FFS algısında gördüğümüz sorunla (Faz 7b notları) aynı türden, nedeni doğrulanmadı (yeniden eğitim denenmedi). Algı karşılaştırmasında oracle için `oracle_monrule` kullanılmalı.

Hata düzeltmesi: ilk `planner_nogeom` koşusu `RulePlanner(by_shape={})` boş sözlüğü yanlış sayıp varsayılan tabloya döndüğü için `planner_rule` ile birebir aynı çıktı. Düzeltildi, yeniden koşuldu (`tests/test_ablation_mask.py`). İlk koşu `results/faz8/planner_nogeom_BUGGED_dup_of_rule/` altında duruyor ve kullanılmıyor.

## Açık çevrim temel yöntemi (`control.open_loop`, `eval_planner.py --open-loop`)

Tanım: algı yalnızca başta bir kez ölçülür; itme ölçülen mesafeye göre `grip_20` hedefiyle yapılır; itme sonrası geri çekilip yeniden ölçme, doğrulama, yeniden itme ve kavrama kontrolü yoktur; nesne konumu itici konumundan kestirilir (`eef_y + push_follow_offset`); izleyici ve kurtarma kapalı. Yalnızca geri besleme farklıdır (hedef, algı, planlayıcı aynı). Oracle algıda anlamsızdır (durum hep gerçek), bu yüzden yalnızca gürültülü derinlik ve SGBM koşuldu.

| koşul | başarı [%95 GA] | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |
|---|---|---|---|---|---|---|
| tam sistem (geri besleme + kurtarma) | 98,6 [97,1–99,3] | 97 | 98 | 100 | 100 | 98 |
| kurtarma yok (itme sonrası yeniden ölçme/doğrulama var) | 95,0 [92,7–96,6] | 98 | 88 | 95 | 97 | 97 |
| **açık çevrim, gürültülü derinlik** | 85,8 [82,5–88,6] | 86 | 71 | 89 | 90 | 93 |
| SGBM, tam sistem | 95,0 [92,7–96,6] | 94 | 96 | 95 | 97 | 93 |
| **açık çevrim, SGBM** | 85,0 [81,6–87,9] | 85 | 72 | 88 | 91 | 89 |

- Tam sistem açık çevrimden 12,8 puan iyi (68 vs 4 eşleşmeyen bölüm, p<0,001). SGBM'de aynı: 95,0 vs 85,0.
- Aradaki farkın iki parçası: itme sonrası yeniden ölçme/doğrulama/yeniden itme (~9 puan: 95,0 vs 85,8), kapalı çevrim kurtarma (~3,6 puan: 98,6 vs 95,0).
- Açık çevrimin tüm başarısızlıkları `fail:hold` (75/75 SGBM, 71/71 gürültülü derinlik): nesne kavranıp tutulamıyor. İtme sonrası konum kestirimindeki mm düzeyi hata kavramada ortaya çıkıyor. En zayıf hücre 3 mm (71/100).
- Sınırlama: açık çevrim kestirimi tek bir tasarımdır (itici ofseti sabit). Daha iyi kalibre edilmiş bir kestirim farkı daraltabilir. Sonuç "geri besleme bu tasarıma göre ~9 puan değerli" olarak okunmalı, "açık çevrim en fazla %86" olarak değil.

## FlatLab Slide benzeri temel yöntem (`--cond slide_fixed`)

FlatLab makalesinde (Bölüm 5.3, Ek F) Slide, nesneyi masa kenarına kaydırıp kavrayan **tek sabit strateji**: strateji seçimi, kurtarma ve öğrenilmiş bileşen yok. Bizim ortamımızdaki karşılığı Faz 2'deki özgün denetleyici: sabit 14 mm taşma hedefi (`control.overhang_mode=fixed`). Makaledeki sayılar (%32) farklı robot (çift kollu), nesne kümesi ve başarı tanımıyla alındı, bizimkilerle kıyaslanamaz; yalnızca ortamımızdaki göreli fark anlamlı.

| koşul | başarı [%95 GA] | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm | kutu | disk |
|---|---|---|---|---|---|---|---|---|
| tam sistem (`grip_20`, geri besleme + kurtarma) | 98,6 [97,1–99,3] | 97 | 98 | 100 | 100 | 98 | 98,4 | 98,8 |
| `grip_20`, kurtarma yok | 95,0 [92,7–96,6] | 98 | 88 | 95 | 97 | 97 | 91,2 | 98,8 |
| `grip_20`, açık çevrim | 85,8 [82,5–88,6] | 86 | 71 | 89 | 90 | 93 | 84,0 | 87,6 |
| **Slide: sabit 14 mm, doğrulamalı itme** | 87,2 [84,0–89,8] | 92 | 73 | 89 | 91 | 91 | 80,8 | 93,6 |
| **Slide: sabit 14 mm, açık çevrim** | 73,2 [69,2–76,9] | 73 | 52 | 75 | 82 | 84 | 66,4 | 80,0 |

- Slide'ın iki sürümü arasındaki fark (73,2 vs 87,2) itme doğrulamasından geliyor. Hedefin kendisi (sabit 14 mm vs ölçülen `grip_20`) açık çevrimde 12,6 puan fark yaratıyor (73,2 vs 85,8, aynı geri besleme düzeyi).
- Tam sistem Slide açık çevrime göre 25,4 puan, doğrulamalı Slide'a göre 11,4 puan üstün (eşleştirilmiş: 128'e 1 ve 60'a 3, her ikisi p<0,001).
- Slide en çok kutuda ve 3 mm'de zorlanıyor (kutu %66,4 / %80,8, 3 mm 52–73). Disk daha kolay, bu makaledeki gözlemle uyumlu (Slide kitap ve diskte nispeten iyi).
- Başarısızlıklar: açık çevrimde tamamı `fail:hold` (134/134), doğrulamalıda `fail:hold` 32, `push_verify_failed` 20, `fail:close` 11.
- Hata onarımı: koşu sırasında `config.py`'a geçici olarak yanlış sınıfa alan eklenmesi 39 başarısız süreç başlatmasına yol açtı; koşu betiği yeniden denediği için sonuçlar etkilenmedi (tohum başına satır sayıları 500/500 benzersiz).

## Genelleme (tam sistem, kutu, 250 bölüm/havuz)

| havuz | başarı [%95 GA] | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |
|---|---|---|---|---|---|---|
| görülen (Book1–4, Magazine1–5, Photo_Album1–3) | 87,6 [82,9–91,1] | 47/50 | 34/50 | 44/50 | 45/50 | 49/50 |
| görülmeyen örnek (Book5, Magazine6, Photo_Album4) | 92,4 [88,4–95,1] | 48 | 35 | 49 | 50 | 49 |
| görülmeyen sınıf (Painting, Cutting_Board) | 81,2 [75,9–85,6] | 47 | 31 | 32 | 43 | 50 |
| bıçak (prosedürel) | 28,8 [23,5–34,7] | 34 | 24 | 7 | 3 | 4 |

- Geniş havuz Book1–5'ten zor (%87,6 vs %98,6): dergi ve albümler ve 3 mm hücresi her havuzda en zayıf.
- Havuzlar farklı nesnelerden oluştuğu için karşılaştırmalar eşleştirilmemiş. "Görülmeyen örnek" > "görülen" farkı gürültü ya da nesne farkı, genelleme kazancı değil.
- Görülmeyen sınıflar görülene göre 6 puan düşük. Hata türleri `push_timeout`, `push`, `no_contact_budget`: itme aşamasında, kavrama değil.
- Bıçak: başarı kalınlıkla hızla düşüyor. Kenara paralel yönelim sınırı (Faz 7 bıçak notları) bunun bir nedeni olabilir, bu koşuda yönelime göre ayrıştırılmadı. Bıçakta algı gürültülü derinlik, U-Net bıçak görmedi. 111 başarısızlığın `result` alanı `None` (süre doldu ya da sonuçsuz bitti), nedeni incelenmedi.

## Sınırlamalar ve açık işler

- Tork/açıklık ablasyonu çıkarım anı maskelemesi, yeniden eğitim yok.
- FFS algısı bu tabloda yok (yavaş ve izleyici kayması var, Faz 7b).
- Başarısızlık nedenleri (düşürme, çarpışma) yalnızca `result` alanının dökümü. `robot_table_force` güvenlik sonlandırması, doğrudan "düşürme" değil.
- Genelleme: boyut, sürtünme, kütle ve kamera konumu değişimleri henüz koşulmadı. Temel yöntemler (açık çevrim, FlatLab-slide benzeri itme) ve ACT/diffusion policy baseline'ı yapılmadı.
