# Isaac Sim: durum ve yol haritası (güncelleme 2027-01-01)

İlk plan `docs/isaac_yol_haritasi.md`'de; ayrıntılar aşama notlarında. Bu dosya ne yapıldığını ve sırada ne olduğunu özetler.

Ortak kurallar:
- Nesneler FlatLab'den alınır; FlatLab'de karşılığı yoksa SimReady. Yeni nesne oluşturulmaz.
- MuJoCo bu makinede çalıştırılmaz.
- Testlerden kısa klipler kaydedilir.

## Yapılanlar

| aşama | sonuç | not |
|---|---|---|
| I0 kurulum | Isaac Sim 6.2 (pip, venv `~/musa_work/isaacsim_env`), RTX 5070 Ti | `isaac_notlar.md` |
| I1 sahne + C oracle | kutu 87/90 (MuJoCo 85/90) | `isaac_notlar.md`, `isaac_I0_I1_notlar.md` |
| I2 açık çevrim, oracle, FlatLab | kutu 91/100, disk 63/100 | `isaac_I2_notlar.md` |
| I3 SGBM algı | kalınlık RMSE 0,14–0,71 mm (MuJoCo < 0,5) | `isaac_I3_notlar.md` |
| I4 izleyici + kurtarma (C, 5 koşul × 500 bölüm) | açık çevrim %72,2, kurtarmasız %93,4, **kural %95,2**, GRU Isaac v2 %91,8, GRU sıfır atış %71,4 | `isaac_I4_notlar.md` |
| Isaac hata veri seti + GRU yeniden eğitimi | sıfır atış F1 0,38 (yanlış alarm ~1,0), Isaac v2 F1 0,70–0,72 | `isaac_I4_notlar.md` |
| Beceri A `direct_pinch` | nominal 47/50, sapma açık 0/50, kapalı 44/50 | `isaac_beceriler_notlar.md` |
| Beceri A2 `rim_lift` (FlatLab tabak) | 2/50: FlatLab tabaklarının altında parmağın gireceği boşluk yok | aynı |
| Beceri A2' `push_rim` (tabağı kenardan taşırıp kavrama) | nominal 42/50, sapma açık 41/50, kapalı 39/50 | aynı |
| Beceri G `cloth_pinch` (FlatLab kumaş) | nominal 50/50, sapma açık 31/50, kapalı 50/50 | aynı |
| Beceri B `axial_extract` (SimReady kalem + kupa) | nominal 43/50, sapma açık 23/50, kapalı 43/50 | aynı |
| SimReady tabaklarla kenar kaldırma (keşif) | derin tabaklarda kavrama var, kaldırma 2/8 | aynı, ek |
| I5 FlatLab havuzlarıyla genelleme (C, 3 havuz × 250 bölüm) | kural %92,1 (seen 92,4 / unseen_instance 93,6 / unseen_class 90,4), kurtarmasız %87,2; McNemar p = 0,0002 | `isaac_I5_notlar.md` |
| Uçtan uca beceri seçimi (400 bölüm, 4 aile) | **son sistem %93,8, yalnız C %59,5** (MuJoCo %97,8 / %64,7); sınıflandırma 400/400 | `isaac_e2e_notlar.md` |
| Öğrenilen kenar becerisi L (itme + kavrama parametreleri, Q topluluğu + LCB, 3 politika turu) | düz olmayan havuz l3 233/250, kural 211/250 (p = 0,0016); görülmemiş nesne l3 184/200, kural 180/200 (p = 0,58); l4 ≈ l3 (doygun) | `isaac_nonflat_notlar.md` |
| Uçtan uca, L ile (`learned` sırası, e2e v3, aynı 400 bölüm) | **386/400 (%96,5)**, önceki 375/400 (p = 0,043); 84 katı nesne × 5 kalınlık: 393/420, önceki sıra 366/420 (p = 0,0007) | `isaac_nonflat_notlar.md` |
| Fizik ayarı düzeltmesi (480 Hz, 32 yineleme) | 240 Hz / 255 yineleme itilen nesneyi fırlatıyordu; v5'ten sonraki eski oranlar geçersiz | `isaac_kamera_notlar.md` |
| L – kural – FlatLab itmesi (düzeltilmiş fizik, sert 420 bölüm) | **L 393**, kural 353, FlatLab 5 cm 236, FlatLab 8 mm 369 (p = 3e-6 / 5e-36 / 0,002); tabak L 50/50, kural 44/50 | aynı |
| **Yalnız kamera ve robot algılayıcısı, ana test (452 bölüm)** | simülatör maskesi 440, **kamera 432**, dört bozucuyla 420 | aynı |
| `rim_lift`, gerçek boşluklu 2 SimReady tabağı (düzeltilmiş fizik, 70 N) | nominal 48/50, sapma açık 33/50, kapalı 45/50; stereo ölçümle 13/20 | `isaac_beceriler_notlar.md` |
| Kameralı sistem, 6 SimReady tabağı (geliştirmede kullanılmadı) | 48/60: küçük tabaklar 30/30, 24–27 cm olanlar 18/30 | aynı |
| FlatLab protokolü, kullanılmamış 15 büyük kumaş (75 bölüm) | kameralı ilk sonuç **6/75**; görme düzeltmesinden sonra aynı bölümler 67/75; simülatör maskesiyle 68/75 | `isaac_kamera_notlar.md` |
| Nesneyi VLM ile bulma (`qwen3-vl:4b`, `--locate vlm`) | uzun atkı ve havlu, 35 yeni yerleşim: VLM 32, algılayıcı 28 (p = 0,29); eski sahneler 147 ve 148/154 | `isaac_kamera_notlar.md` |
| Beceriyi VLM ile seçme (`qwen3-vl:4b`, `--select vlm`, varsayılan) | 268 test görüntüsü: VLM 257, kural 250; kumaşta 21/30 ile 26/30 | `isaac_kamera_notlar.md` |
| Sahneyi VLM ile sayma (`--locate scene`, varsayılan; DINO yedek) | iki maske de doğru: 345/358, DINO 334/358; yeni büyük kumaş 30/30 ile 26/30 | `isaac_kamera_notlar.md` |
| Uçtan uca VLM sistemi ve eski sistem (`tools/run_vlm_system.sh`) | 164 yeni yerleşim: VLM 155, eski 151 (p = 0,39); küçük kumaş 15 ve 12/15, büyük kumaş 28 ve 26/30 | `isaac_kamera_notlar.md` |
| π0.5-DROID ile karşılaştırma (aynı 20 yerleşim ve dil komutu; `tools/summarize_vla.py`) | geçerli 19 bölümde nesneyi kaldırma: π0.5 9, bizim sistem 18 (p = 0,012); 2 s tutma şartıyla 4 ve 18; küçük deneme, robot eli farklı | `isaac_vla_notlar.md` |
| Kenarsız sahneler (duvar, üç yanı kapalı, uzak, tepsi; 5 nesne, birer deneme) | geçerli 19 bölümde kaldırma: kenara itme 4, iki yandan kavrama 4 (zorla seçildi), π0.5 4; itme duvara 324 N'a kadar bastırıyordu; kameralı kenar denetimiyle (`isaac/edges.py`) 13/19, en çok 51 N, yeni yerleşimlerde doğrulanmadı | `isaac_kenarsiz_notlar.md` |

Ana bulgular:
- I5: C görülmemiş örnek ve sınıflarda da %90'ın üstünde. Kurtarma burada anlamlı kazanç veriyor (+4,9 puan), en çok görülmemiş sınıfta (+8,4).
- Uçtan uca: seçici düz sahnelerde yalnız C'den iyi değil (233 ile 236/250, p = 0,63). Kazanç bütünüyle tabak, kalemlik ve kumaştan geliyor; C bu ailelerde 0/150.
  - Son sistem iki düzeltme içeriyor: push_rim rim_lift'ten önce (Isaac beceri testlerine göre) ve kalemlik sınıflandırıcısında piksel payı testi.
  - İkisi de ilk turun hataları görüldükten sonra yapıldı; ilk tur notta ayrıca veriliyor (tabak ve kalemlik 37/50).
- C becerisinde kazancın çoğu kapalı çevrim itme/doğrulamadan geliyor (+21 puan). İzleyici + kurtarma, kurtarmasız sistemin üstüne anlamlı kazanç getirmiyor (kural +1,8 puan, p = 0,18).
- MuJoCo'da eğitilen GRU Isaac'e aktarılamıyor; Isaac verisiyle yeniden eğitim bunu çözüyor ama kuralı geçmiyor (p = 0,016, kural lehine).
- Becerilerde kapalı çevrim kavrama noktası sapmasını tümüyle geri alıyor: A, G ve B'de McNemar p < 1e-5.
  İstisnalar: tabak becerileri (A2, A2'). Bunlarda hata algıdan değil geometriden/kavramadan geliyor.

## Yapılacaklar (önerilen sıra)

1. ~~I5~~ ve 2. ~~uçtan uca seçim~~: tamamlandı (2026-12-14).
   - ~~Düz olmayan ince nesneler için öğrenilen beceri L ve uçtan uca entegrasyon~~: tamamlandı (2026-12-21). Açık kalan: L'nin bastırıp sürüklemede robot_table_force hatası (uçtan uçta 8 bölüm), Laptop/Keyboard.
3. **L'nin kalan hataları (ertelendi, 2026-12-21):**
   - robot_table_force: bastırıp sürüklemede masaya fazla kuvvet (uçtan uçta 8 bölüm; test havuzunda l3 5, l4 4). Öneri: kuvveti sabit bir kural yerine ödülde ceza olarak modele katmak (ör. etiket = başarı − λ·kuvvet aşımı, ya da ayrı bir güvenlik Q'su ve LCB'de kısıt).
   - Zayıf kategoriler: Laptop (l4 5/10, kural 10/10), Keyboard (3/5).
   - **Güncelleme (2026-12-25):** tur bazlı kuvvet cezası (ForceAware) başarıyı değiştirmedi (684 / 684, 750 bölüm). Tur bazlı başarı modeli (RoundQ) görülmemiş/düz olmayan havuzlarda 692 → 711 / 750 (p = 0,020), ama uçtan uca kazanç yok (685 / 686, 720 bölüm); son sistem l3 (e2e v3) olarak kaldı. Masa kuvveti hatası hâlâ açık. Turlar arası VLM (qwen3-vl:4b) hatayı öngörmedi, kapalı çevrimde anlamlı fark yok. Ayrıntı: `isaac_nonflat_notlar.md`.
4. **Kalan beceri hataları (ertelendi; isteğe bağlı, kısa):**
   - **Güncelleme (2026-12-25):** B'de ulaşılamayan yaklaşma çözüldü (kolun ulaştığı el eğimi seçiliyor; hata veren 4 bölümün 4'ü başarı, 50 yeni bölümde 45/45). Robometer-4B denendi: bölüm sonunda hatayı ayırıyor (AUC 0,88), önceden uyarmıyor; eklenmedi.
   - B: marker'da ağız üstü boyun düşük okunması (2/50) ve 53–56° eğik kalemler.
   - A2': yeniden ölçüm hatası (kapalı çevrimde 9/50).
   - C: `object_lost` (kural koşusunda 19/500) ve seen_flat'ta 10 mm'deki düşüş.
5. ~~SimReady tabaklarla `rim_lift`~~: tamamlandı (2026-12-27). Açık: kamera ölçümüyle 13/20.
   - Gerekenler: kaldırma ve kavrama ayarı, tek renkli tabak için siluet stereo algı, sonra 3 koşul × 50 bölüm.
   - Getirisi: A2'nin FlatLab'de ölçülemeyen asıl sorusunu (dudak altından kavrama) Isaac'te yanıtlar.
   - **Yeni hedef (kullanıcı kararı, 2026-12-25):** gerçek robota hazır, simülasyonda doğrulanmış sistem. Robot arayüzü, dayanıklılık testi ve düzeltilmiş fizikle ana test tamamlandı (2026-12-27); gerçek robotta denenmedi. Açık: yanlış sınıflandırmada kuvvet tepesi (1 bölüm, 230 N). Ayrıntı: `isaac_kamera_notlar.md`.
6. ~~Rapor~~: Isaac bölümü iki rapora eklendi, PDF üretildi (2026-12-27); FlatLab protokolü ve VLM sonuçları eklendi (2027-01-01). Isaac sonuçlarını `docs/report.md` (İngilizce) ve `docs/rapor.md` (Türkçe) içine yeni bölüm olarak ekle, PDF'i yeniden üret.
   İçerik: simülatörler arası karşılaştırma tablosu, I4 koşulları ve beceri tabloları, SimReady/FlatLab atıfları (CC-BY-4.0).
7. **Kapsam dışı / bekleyen:**
   - D (duvara yaslama): MuJoCo'da da kapsam dışıydı.
   - Faz 10 dil komutlu sahneler: Isaac'e taşınmadı.
   - FlatLab benchmark karşılaştırması: ağırlık ve hazır değerlendirme betiği yok. İtme stratejisi kendi sahnemizde karşılaştırıldı; protokolü kullanılmamış 15 kumaşta uygulandı (`isaac_kamera_notlar.md`). Kalan 89 nesne FlatLab boyutunda denenmedi.
   - Isaac Lab paralel ortamları: gerek görülmedi; tek ortamla 500 bölüm ~2–3 saat.

## Açık kararlar (kullanıcıya)
- I5'te düz olmayan nesneler havuzda bırakıldı, sonuç ayrı verildi. Bu kabul edilebilir mi?
- Uçtan uca seçicinin Isaac sırası (push_rim önce) son sistem olarak kalsın mı, yoksa formülasyon sırası mı raporlansın? İkisi de notta.
- 3, 4 ve 5 not edildi, sonraya bırakıldı (kullanıcı kararı, 2026-12-21).
