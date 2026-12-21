# Isaac Sim: durum ve yol haritası (2026-12-21)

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
4. **Kalan beceri hataları (ertelendi; isteğe bağlı, kısa):**
   - B: marker'da ağız üstü boyun düşük okunması (2/50) ve 53–56° eğik kalemler.
   - A2': yeniden ölçüm hatası (kapalı çevrimde 9/50).
   - C: `object_lost` (kural koşusunda 19/500) ve seen_flat'ta 10 mm'deki düşüş.
5. **SimReady tabaklarla `rim_lift` (ertelendi; isteğe bağlı).**
   - Gerekenler: kaldırma ve kavrama ayarı, tek renkli tabak için siluet stereo algı, sonra 3 koşul × 50 bölüm.
   - Getirisi: A2'nin FlatLab'de ölçülemeyen asıl sorusunu (dudak altından kavrama) Isaac'te yanıtlar.
6. **Rapor.** Isaac sonuçlarını `docs/report.md` (İngilizce) ve `docs/rapor.md` (Türkçe) içine yeni bölüm olarak ekle, PDF'i yeniden üret.
   İçerik: simülatörler arası karşılaştırma tablosu, I4 koşulları ve beceri tabloları, SimReady/FlatLab atıfları (CC-BY-4.0).
7. **Kapsam dışı / bekleyen:**
   - D (duvara yaslama): MuJoCo'da da kapsam dışıydı.
   - Faz 10 dil komutlu sahneler: Isaac'e taşınmadı.
   - FlatLab benchmark karşılaştırması: FlatLab'in sahne/baseline kodu yayımlanmadıkça yapılamaz; yayımlanıp yayımlanmadığına yeniden bakılmalı.
   - Isaac Lab paralel ortamları: gerek görülmedi; tek ortamla 500 bölüm ~2–3 saat.

## Açık kararlar (kullanıcıya)
- I5'te düz olmayan nesneler havuzda bırakıldı, sonuç ayrı verildi. Bu kabul edilebilir mi?
- Uçtan uca seçicinin Isaac sırası (push_rim önce) son sistem olarak kalsın mı, yoksa formülasyon sırası mı raporlansın? İkisi de notta.
- 3, 4 ve 5 not edildi, sonraya bırakıldı (kullanıcı kararı, 2026-12-21).
