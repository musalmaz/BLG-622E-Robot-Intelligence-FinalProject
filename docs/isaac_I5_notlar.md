# I5: FlatLab havuzlarıyla genelleme (C becerisi)

## Düzen
- **Sistem:** C becerisi (kenara kaydırıp tutma), SGBM algı, kapalı çevrim itme/doğrulama. I4'ün iki koşulu:
  - `rule`: kural izleyici + kurtarma, son sistem;
  - `no_recovery`: izleyicisiz.
- **Havuzlar** (`isaac/run_pools.py`):
  - seen: Book1–4, Magazine1–5, Photo_Album1–3;
  - unseen_instance: Book5, Magazine6, Photo_Album4;
  - unseen_class: Painting1–4, Cutting_Board1–6.
- **Bölüm sayısı ve tohumlar:** havuz başına 250 bölüm (50 tohum × kalınlık {2, 3, 5, 7, 10 mm}). Tohumlar 900000+; iki koşulda aynı bölümler, eşli karşılaştırma için.
- **Düz olmayan nesneler:** havuzlardan çıkarılmadı; sonuç "düz / düz değil" diye ayrı verildi.
  - Ölçüt: mesh yüzeyinden üçgen örnekleme, nesne 10 mm kalınlığa ölçeklenmiş. Üst yüzey medyanı sınır kutusunun tepesinden 1 mm'den fazla aşağıdaysa nesne "düz değil" sayılır.
  - Sonuç: Magazine1, 3, 4, 5, 6 ve Painting1, 3, 4 (`tools/summarize_i5.py` NOT_FLAT).
- **Komutlar:**
  - Koşu: `P=2 tools/run_i5.sh`
  - Özet: `python3 tools/summarize_i5.py results/isaac/i5`
  - Sonuçlar: `results/isaac/i5/`
- **Klipler:** `results/isaac/clips/i5/rule_{havuz}_{kalınlık}_900000.mp4`, havuz × kalınlık başına bir klip.

## Sonuçlar

| havuz | rule | no_recovery | yalnız rule başarılı / yalnız no_recovery başarılı | McNemar p |
|---|---|---|---|---|
| seen | 231/250 %92,4 [88,4; 95,1] | 223/250 %89,2 [84,7; 92,5] | 18 / 10 | 0,19 |
| unseen_instance | 234/250 %93,6 [89,9; 96,0] | 226/250 %90,4 [86,1; 93,5] | 16 / 8 | 0,15 |
| unseen_class | 226/250 %90,4 [86,1; 93,5] | 205/250 %82,0 [76,8; 86,3] | 32 / 11 | **0,002** |
| toplam | 691/750 %92,1 [90,0; 93,9] | 654/750 %87,2 [84,6; 89,4] | 66 / 29 | **0,0002** |

Kalınlığa göre başarı (her hücre 50 bölümden, rule / no_recovery):

| havuz | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |
|---|---|---|---|---|---|
| seen | 41/43 | 47/47 | 47/49 | 50/44 | 46/40 |
| unseen_instance | 47/45 | 49/45 | 47/48 | 47/47 | 44/41 |
| unseen_class | 43/38 | 45/41 | 46/44 | 47/44 | 45/38 |

Düz ve düz olmayan nesneler, rule koşulu:

| havuz | düz | düz değil |
|---|---|---|
| seen | 143/155 %92,3 | 88/95 %92,6 |
| unseen_instance | 150/155 %96,8 | 84/95 %88,4 |
| unseen_class | 164/185 %88,6 | 62/65 %95,4 |

## Yorum
- **Genelleme:** C becerisi görülmemiş örnek ve görülmemiş sınıf nesnelerinde de %90'ın üstünde. Bu sınıflar kesme tahtası ve tablo; I4'te kullanılmamışlardı.
  - Görülmemiş sınıfta kayıp en çok 2 puan; Wilson aralıkları örtüşüyor.
  - I4'te seen_flat + disk_flat için rule %95,2 idi. I5'in seen havuzunda dergiler (Magazine) ve Book2 de var.
- **İzleyici + kurtarma:** I4'te kurtarma anlamlı kazanç getirmemişti (+1,8 puan, p = 0,18). I5'te toplamda +4,9 puan, p = 0,0002.
  - Kazanç en çok görülmemiş sınıfta (+8,4 puan, p = 0,002) ve 10 mm'de.
  - Kurtarmasız sistemin hataları `hold` (tutuş kaybı, 57) ve `push_verify_failed` (34). Kural izleyici bunların çoğunu yeniden itme / yeniden kavramayla kurtarıyor.
  - Kuralın kalan hatası çoğunlukla `object_lost` (48/59): nesne masadan düşüyor ya da görüş alanından çıkıyor, kurtarılamıyor.
- **Düzlük:** düz olmayan nesneler tutarlı biçimde daha kötü değil. Yalnız unseen_instance'ta Magazine6 84/95 aldı. Ön çalışmada gözlenen "kenardan düşme" sorunu 250 bölümlük koşuda belirleyici çıkmadı.

## Hatalar ve düzeltmeler
- **Görüntüleme bütün bölümlerde açıktı ve koşu 3 kat yavaştı.**
  - Düzeltme: `isaac/run_closed_loop.py` görüntülemeyi yalnız klip kaydedilen bölümde açıyor (`env.render = rec`).
  - `--max-videos`: havuz × kalınlık başına klip sayısı.
- **no_recovery koşuları ilk turda hiç başlamadı.**
  - Neden: `tools/run_i5.sh`'te `xargs -L 1`, sonu boşlukla biten satırı (klipsiz koşulun boş argümanı) bir sonraki satırla birleştirdi.
  - Düzeltme: satırlar artık sonda boşluk bırakmıyor.
