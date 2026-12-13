# Isaac Sim: durum ve yol haritası (2026-12-13)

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

Ana bulgular:
- C becerisinde kazancın çoğu kapalı çevrim itme/doğrulamadan geliyor (+21 puan). İzleyici + kurtarma, kurtarmasız sistemin üstüne anlamlı kazanç getirmiyor (kural +1,8 puan, p = 0,18).
- MuJoCo'da eğitilen GRU Isaac'e aktarılamıyor; Isaac verisiyle yeniden eğitim bunu çözüyor ama kuralı geçmiyor (p = 0,016, kural lehine).
- Becerilerde kapalı çevrim kavrama noktası sapmasını tümüyle geri alıyor: A, G ve B'de McNemar p < 1e-5.
  İstisnalar: tabak becerileri (A2, A2'). Bunlarda hata algıdan değil geometriden/kavramadan geliyor.

## Yapılacaklar (önerilen sıra)

1. **I5: FlatLab havuzlarıyla genelleme (C becerisi).** İlk yol haritasının açık kalan tek aşaması.
   - Havuzlar `isaac/run_pools.py`'de tanımlı: seen / unseen_instance / unseen_class.
   - Koşu: 250 bölüm/havuz, kural + kurtarma ve kurtarmasız, tohum 900000+.
   - Açık sorun: düz olmayan nesneler (Disk2/3, bazı Magazine ve Painting) itmede kenardan düşüyordu; havuzlar önce düzlük ölçümüyle elenmeli ya da sonuç "düz / düz değil" diye ayrı verilmeli. Bu karar kullanıcıya bırakılır.
   - Süre: havuz başına ~1 saat (3 paralel süreç).
2. **Isaac'te uçtan uca beceri seçimi (Faz 9'un Isaac karşılığı).**
   - Karışık sahne (A / A2' / B / C / G) → algı → uygulanabilirlik denetimiyle beceri seçimi → beceri + kapalı çevrim.
   - Ölçüt: MuJoCo'daki gibi uçtan uca başarı, ayrıca yalnız C ile karşılaştırma (MuJoCo %97,8'e karşı %64,7).
   - Becerilerin hepsi tek tek kurulu; eksik olan ortak sahne ve seçici.
3. **Kalan beceri hataları (isteğe bağlı, kısa):**
   - B: marker'da ağız üstü boyun düşük okunması (2/50) ve 53–56° eğik kalemler.
   - A2': yeniden ölçüm hatası (kapalı çevrimde 9/50).
   - C: `object_lost` (kural koşusunda 19/500) ve seen_flat'ta 10 mm'deki düşüş.
4. **SimReady tabaklarla `rim_lift` (isteğe bağlı).**
   - Gerekenler: kaldırma ve kavrama ayarı, tek renkli tabak için siluet stereo algı, sonra 3 koşul × 50 bölüm.
   - Getirisi: A2'nin FlatLab'de ölçülemeyen asıl sorusunu (dudak altından kavrama) Isaac'te yanıtlar.
5. **Rapor.** Isaac sonuçlarını `docs/report.md` (İngilizce) ve `docs/rapor.md` (Türkçe) içine yeni bölüm olarak ekle, PDF'i yeniden üret.
   İçerik: simülatörler arası karşılaştırma tablosu, I4 koşulları ve beceri tabloları, SimReady/FlatLab atıfları (CC-BY-4.0).
6. **Kapsam dışı / bekleyen:**
   - D (duvara yaslama): MuJoCo'da da kapsam dışıydı.
   - Faz 10 dil komutlu sahneler: Isaac'e taşınmadı.
   - FlatLab benchmark karşılaştırması: FlatLab'in sahne/baseline kodu yayımlanmadıkça yapılamaz; yayımlanıp yayımlanmadığına yeniden bakılmalı.
   - Isaac Lab paralel ortamları: gerek görülmedi; tek ortamla 500 bölüm ~2–3 saat.

## Açık kararlar (kullanıcıya)
- 1 ile 2'nin sırası, ve I5'te düz olmayan FlatLab nesnelerinin nasıl ele alınacağı.
- 3 ve 4'ün yapılıp yapılmayacağı, yoksa doğrudan rapora mı geçileceği.
