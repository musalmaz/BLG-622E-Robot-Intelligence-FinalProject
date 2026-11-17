# Faz 8: DexDiff benzeri senaryolar (Basic, Empty, Broad, Surround)

Kaynak: DexDiff (`../Papers/DexDiff.pdf`, Bölüm 4.1, Ek A.1). Dört robosuite senaryosu: **Basic** (solda destek duvarı, sağda masa kenarı), **Empty** (duvar yok), **Broad** (masa çok geniş, kenar nesneden uzak), **Surround** (nesne duvarlarla çevrili). DexDiff'te Basic/Empty için beklenen strateji "kenara it, yandan kavra", Broad/Surround için "duvara it, kaldır". Kodu yayımlanmadığı için senaryolar **yaklaşık** kuruldu.

Başarı ölçütü (DexDiff tanım vermiyor, FlatLab'deki gibi): nesne alt yüzü masadan en az 4 cm yukarıda **2 saniye kesintisiz** kalmalı; düşerse sayaç sıfırlanır (`ThinLift._check_success`, `lift_height=0,04`, `hold_time_s=2`).

## Kurulum (`env.thin.scenario`, `thinobj/env/thin_lift.py`, `scenarios.py`)

| senaryo | bizdeki karşılığı |
|---|---|
| empty | varsayılan sahne: +y kenarı duvarsız masa |
| basic | nesnenin arkasında (kenarın karşı tarafında) tek alçak duvar; nesnenin çevrel arka ucu ile duvarın iç yüzü arası 7–10 cm |
| broad | duvar yok; nesne merkezi kenardan 9–12 cm (varsayılan band 6–8 cm) |
| surround | arkada ve iki yanda duvar, ön (kenar tarafı) açık; yan duvarlar nesne merkezinden en az çevrel yarıçap + 1,5 cm (≥7,5 cm), masa kenarından 3 cm önce biter |

Duvarlar 3 cm yüksekliğinde ve 1 cm kalınlığında statik kutular, her bölümde nesne yerleştirildikten sonra konumlandırılır (`_place_walls`). Önizleme: `python tools/preview_scenarios.py` -> `results/faz8/dexdiff_preview/contact_sheet.png`.

**Yaklaşıklık ve sınırlamalar:**
- DexDiff'in nesneleri büyük ve düz (alet kutusu, tava vb.). Burada 2/5/10 mm ince kitap (kutu) ve disk kullanıldı.
- Sistemin tek stratejisi "kenara it ve tut". "Duvara it, duvarla kaldır" stratejisi yok. Bu yüzden Broad ve Surround'da DexDiff'in beklediği strateji uygulanmıyor; duvarlar yalnızca engel/kısıt olarak etki ediyor. Sonuçlar DexDiff'in sayılarıyla doğrudan kıyaslanamaz (başarı tanımı, nesneler, robot montajı ve eğitim verisi farklı).
- **Broad** tam kurulamadı. Panda `y=0,72 m`'de aşağı monte ve itici başlangıcı `y ≥ ~0,15 m` olmalı (kol menzili). Nesne kenardan 0,10–0,13 m uzaklaşınca başlangıç noktası menzil dışında kalıyor (`fail:push`). Bu yüzden Broad, kolun ulaşabildiği en uzak aralık (9–12 cm) olarak kuruldu. Robot tabanını 10 cm yaklaştırmak itmeyi çözdü ama hizalama aşamasında zaman aşımı verdi (`home_q` bu montaja göre ayarlı), bu yol bırakıldı.
- Duvarlar ince nesne algısını etkileyebilir (masa düzlemi referansı). Bu koşuda algı sorunu görülmedi (Basic/Surround başarısızlıkları yalnızca `robot_table_force`), ama kalınlık hatası ayrıca ölçülmedi.

## Sonuçlar (tam sistem: gürültülü derinlik + öğrenilmiş izleyici + kurtarma + feedback modu `grip_20`)

Her hücrede 50 bölüm (kutu/disk × 2, 5, 10 mm × 4 senaryo = 1200 bölüm), tohumlar 800000–800049. Tam tablo: `results/faz8/tables.md`, ham veri `results/faz8/dexdiff/<senaryo>/`.

| senaryo | başarı [%95 GA] | 2 mm | 5 mm | 10 mm | kutu | disk |
|---|---|---|---|---|---|---|
| basic | 98,7 [96,6–99,5] | 99 | 99 | 98 | 98,0 | 99,3 |
| empty | 98,3 [96,2–99,3] | 97 | 100 | 98 | 98,7 | 98,0 |
| broad | 66,3 [60,8–71,4] | 63 | 67 | 69 | 36,0 | 96,7 |
| surround | 97,0 [94,4–98,4] | 93 | 99 | 99 | 96,7 | 97,3 |

Eşleştirilmiş karşılaştırma (aynı şekil, kalınlık, tohum; Empty'e karşı, McNemar): Basic 1 / 2, p=1,0; Surround 7 / 3, p=0,34; Broad 100 / 4, p<0,001.

- **Basic ve Surround Empty'den farklı değil.** Alçak duvarlar bu stratejiyi engellemiyor (itici, duvarların üstünden ve aralarından geçiyor). Sonuç "sistem duvarlı sahnelerde de çalışıyor" olarak okunmalı, "duvar stratejisi başarılı" olarak değil.
- **Kalınlık:** Basic ve Empty'de kalınlığa bağlı eğilim yok. Surround'da 2 mm biraz düşük (93 vs 99; tek hücre, eşleştirilmiş test yapılmadı).
- **Broad'un düşüşü şekle bağlı:** kutuda %36, diskte %96,7. Kutunun çevrel yarıçapı disk yarıçapından büyük (kitap 5,4 cm, disk 3 cm), itici başlangıç noktası arkasında daha geride ve menzil sınırına daha çok takılıyor. Başarısızlık nedenleri: `fail:push` 57, `fail:no_contact_budget` 38 (itici başlangıcı ulaşılamıyor ya da nesneye temas kurulamıyor), `robot_table_force` 5. Bu strateji hatası değil, kurulum ve kol menzili sınırı. Kalınlıkla ilişkisi zayıf (63 / 67 / 69).
- Broad'daki düşüş, DexDiff'in aynı senaryoda düşük başarı (%63) bildirmesiyle yön olarak uyumlu, ama nedenleri farklı (onlarda strateji, bizde menzil). Bu eşleştirme tesadüf olabilir, bir doğrulama değil.

## Açık işler
- Aynı senaryoları baseline'larla (açık çevrim, Slide benzeri, kurtarma yok) koşmak. Geri beslemenin senaryo bazında katkısı görülür.
- Duvara it/kaldır stratejisi (Broad ve Surround için DexDiff'in asıl stratejisi): ayrı bir primitif gerektirir, yapılmadı.
- Broad için robot montajını ya da `home_q`'yü yeniden ayarlayıp gerçek uzak kenar kurmak.

## Baseline'larla karşılaştırma (aynı senaryolar, kalınlıklar, şekiller ve tohumlar; her hücre 300 bölüm)

Başarı % (eşleştirilmiş McNemar p'si tam sisteme karşı; ayrıntı `results/faz8/tables.md`). `grip_20` = feedback modu. Slide benzeri = sabit 14 mm taşma (FlatLab Slide'ın karşılığı, `docs/faz8_notlar.md`).

| koşul | basic | empty | surround | 3 senaryo birlikte (900) | broad |
|---|---|---|---|---|---|
| **tam sistem** (geri besleme + kurtarma) | 98,7 | 98,3 | 97,0 | **98,0** | 66,3 |
| `grip_20`, kurtarma yok | 97,7 (p=0,45) | 96,7 (p=0,18) | 96,3 (p=0,73) | 96,9 | 63,7 (p=0,077) |
| Slide, doğrulamalı itme | 90,3 (p<0,001) | 90,7 (p<0,001) | 92,0 (p=0,006) | 91,0 | 60,0 (p<0,001) |
| `grip_20`, açık çevrim | 89,0 (p<0,001) | 89,3 (p<0,001) | 88,0 (p<0,001) | 88,8 | 42,7 (p<0,001) |
| Slide, açık çevrim | 77,3 (p<0,001) | 77,3 (p<0,001) | 81,3 (p<0,001) | 78,7 | 34,7 (p<0,001) |

Yorum:

1. **Sıralama her senaryoda aynı** ve Faz 8'in genel sonucuyla uyumlu: tam sistem ≳ kurtarmasız > Slide doğrulamalı ≈ açık çevrim `grip_20` > Slide açık çevrim. Duvarlar bu sıralamayı değiştirmiyor.
2. **Geri besleme (itme sonrası yeniden ölçme/doğrulama) en büyük katkı:** açık çevrimden kurtarmasız sürüme +8 puan (88,8 → 96,9). Hedefin kendisi de katkı yapıyor: ölçülen `grip_20` sabit 14 mm'ye göre açık çevrimde +10 (88,8 vs 78,7), doğrulamalıda +6 (96,9 vs 91,0).
3. **Kurtarma katkısı küçük ve sınırda:** üç duvarlı/duvarsız senaryoda birlikte 17'ye 7 eşleşmeyen bölüm, p=0,064; tek tek senaryolarda anlamlı değil. Faz 8'de anlamlı çıkmıştı (p<0,001, 500 bölüm) çünkü orada 3 mm vardı; bu ızgarada 3 mm yok (2, 5, 10 mm), kurtarmanın katkısı 3 mm'de yoğundu. Sonuç tutarlı, ama bu ızgara kurtarmayı iyi ayıramıyor.
4. **Broad'da sıralama aynı ama fark daha büyük:** tam sistem ile açık çevrim arasında 24 puan (66,3 vs 42,7), diğer senaryolarda 9 puan. Olası neden: uzun itme mesafesinde kestirim hatası birikiyor ve geri besleme bunu düzeltiyor. Bu bir hipotez, ayrıca test edilmedi. Başarısızlık dökümü: tüm koşullarda yaklaşık 87–89 bölüm `fail:push` (kol menzili, itici başlangıcına ulaşılamıyor) ortak bir taban oluşturuyor; yalnızca tam sistemde bu 57'ye düşüyor (kurtarma 31 bölümü kurtarıyor), açık çevrimlerde ek olarak `fail:hold` (70–94) çıkıyor. Yani Broad'un %66'sının üst sınırı kol menzilinden geliyor.
5. **Kalınlık:** açık çevrim ve Slide 2 mm'de en zayıf (open_loop: basic %85, surround %80, broad %18), tam sistemde kalınlığa bağlı belirgin eğilim yok (Surround 2 mm dışında).
6. **Şekil:** tüm baseline'lar kutuda diskten kötü (örn. Slide doğrulamalı basic: kutu 86, disk 94,7). Tam sistem kutuda da 96–99.

DexDiff'in Tablo 1'deki sayıları (öğrenilmiş politikalar; GCAD Basic 0,85, Empty 0,80, Broad 0,63, Surround 0,51) başka robot montajı, nesneler, eğitim verisi ve (belirsiz) başarı tanımıyla alındı, bu sayılarla doğrudan kıyas yapılmadı. Bizim sistemin Surround'da yüksek çıkması, Surround'umuzun ön tarafı açık, alçak duvarlı ve bizim stratejimizi engellemeyen bir yaklaşıklık olmasından kaynaklanıyor; DexDiff'in Surround'u daha zor olabilir.
