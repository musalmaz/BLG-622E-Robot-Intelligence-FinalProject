# Isaac'te uçtan uca beceri seçimi (Faz 9'un Isaac karşılığı)

## Boru hattı (`isaac/e2e.py`, `isaac/run_e2e.py`)
Bölüm başına tek bir üstten stereo çekim. Akış: sahne sınıfı → sınıfa özgü ölçüm → her becerinin uygulanabilirlik denetimi → sabit öncelikli seçici → beceri + kapalı çevrim.

1. **Sınıf** (`classify`):
   - **pen_holder:** görüntüde bir fikstür (segmentasyonda `/World/Holder`) var ve nesne piksellerinin en az %30'u fikstürün görüntü sınır kutusunun içinde.
   - **cloth:** `/World/Thin` deformable şemalı.
     - Bu, simülatörün malzeme etiketidir. MuJoCo'daki fikstür adları gibi bir varsayım olarak kabul edildi; görüntüden kumaş tanıma yapılmadı.
   - **plate:** siluet stereo ile ölçülen dış çizgi (kenar) yüksekliği 17 mm'den büyük.
     - Kameralar paralel olduğundan satırlar epipolar doğrudur. Sol ve sağ maskenin satır uçları disparite verir.
     - Sonuç, üst bandın (97. yüzdelik − 6 mm) medyanı.
     - Tabak kenarları masadan 21–25 mm yüksekte okunuyor, düz nesneler en çok 12 mm.
   - **flat:** geri kalan her şey.
   - MuJoCo'daki çanak testi (SGBM noktalarının dış bandı merkezden ≥ 6 mm yukarıda) burada çalışmadı. Tek renkli tabak merkezleri SGBM noktası vermedi ya da yanlış nokta verdi. Ön denemede 15 tabağın 7'si düz okundu, 53 kitabın 2'si tabak okundu.
2. **Ölçüm:**
   - flat: SGBM kutu/disk;
   - plate: `perceive_plate`;
   - pen_holder ve cloth: sahnenin kendi ölçümü.
3. **Uygulanabilirlik:** becerilerin kendi denetimleri, `S.applicable`. C için koşul: düz kesitli rijit nesne (kutu/disk).
4. **Seçici:** listede uygulanabilir olan ilk beceri seçilir.
   - Formülasyon sırası: direct_pinch, rim_lift, push_rim, axial_extract, cloth_pinch, edge_slide.
   - **Isaac sırası** (son sistem): push_rim, rim_lift'ten önce gelir.
     - Gerekçe: Isaac beceri testlerinde (tohum 900000+, e2e tohumlarından ayrı) rim_lift FlatLab tabaklarında 2/50, push_rim 42/50 başarı verdi. Neden: FlatLab tabaklarının kenarının altında alt parmağın gireceği boşluk yok (`isaac_beceriler_notlar.md`).

## Düzen
- **Aileler:** her aile kendi sahnesinde koşuyor. Kalemlik sahnesi robot tabanını yükseltiyor, kumaş sahnesi deformable fizik kullanıyor. Bu yüzden aile başına bir süreç.
  - **flat:** seen_flat + disk_flat (Book1–4, Photo_Album1/3, Disk1/4/5/6; 10 nesne), 5 tohum × kalınlık {2, 5, 7, 10, 12 mm} = 250 bölüm.
  - **plate:** FlatLab Plate1/2/3/5/6, 10 tohum = 50 bölüm. Kenar boşluğu 3–50 mm.
  - **pen:** SimReady kalem / kurşun kalem / marker + kupa, 10 tohum = 50 bölüm.
  - **cloth:** FlatLab Fabric, 10 tohum = 50 bölüm.
- **Tohumlar:** 930000+. Bütün koşullar aynı bölümleri kullanıyor, karşılaştırma eşli McNemar ile yapıldı.
- **Yalnız C (karşılaştırma tabanı):** `--force edge_slide`. Seçici ne derse desin her sahnede C koşar.
- **Komutlar:**
  - Koşu: `tools/run_e2e.sh` (ilk tur) ve `tools/run_e2e_v2.sh` (son sistem ve yalnız C). plate_isaac koşusu ayrı başlatıldı: `isaac/run_e2e.py --family plate --n 10 --order isaac`.
  - Özet: `python3 tools/summarize_e2e.py`
  - Sonuçlar: `results/isaac/e2e/`
- **Klipler:** `results/isaac/clips/e2e/`

## Sonuçlar

### Sınıflandırma (son sistem)

| gerçek sınıf | tahmin |
|---|---|
| flat (250) | flat 250 |
| plate (50) | plate 50 |
| pen_holder (50) | pen_holder 50 (ilk turda 40; 10'u plate) |
| cloth (50) | cloth 50 |

### Son sistem ve yalnız C

| aile | son sistem | yalnız C | yalnız son sistem başarılı / yalnız C başarılı | McNemar p |
|---|---|---|---|---|
| flat | 233/250 %93,2 [89,4; 95,7] | 236/250 %94,4 [90,8; 96,6] | 7 / 10 | 0,63 |
| plate | 48/50 %96,0 [86,5; 98,9] | 0/50 [0; 7,1] | 48 / 0 | 7e-15 |
| pen | 44/50 %88,0 [76,2; 94,4] | 2/50* | 42 / 0 | 5e-13 |
| cloth | 50/50 %100 [92,9; 100] | 0/50 | 50 / 0 | 2e-15 |
| **toplam** | **375/400 %93,8 [90,9; 95,7]** | 238/400 %59,5 [54,6; 64,2] | 147 / 10 | 2e-32 |

- Aileler eşit ağırlıklı alınırsa: son sistem %94,3, yalnız C %24,6.
- MuJoCo karşılığı: %97,8 ile %64,7.
- \* Kalemlikte yalnız C'nin 2 "başarısı" güvenlik durmasıyla biten bölümler. Ortamın başarı denetimi muhtemelen kupadan fırlayan kalemi sayıyor. Katı sayımla 0/50.
- **Yalnız C'nin hataları:**
  - Tabakta: itme noktasına ulaşılamıyor (31). 19 bölümde C'nin kenar ölçümü (`skill_c.upper_y`) tabakta tek kenar bulup ValueError veriyor; bunlar başarısız sayıldı.
  - Kalemlikte: robotun kupaya / kaleme çarpması (45).
  - Kumaşta: masaya bastırma kuvveti (49).

### Düz ailede seçici
- Seçilen beceri: 199 C, 50 A (direct_pinch).
  - A çoğunlukla 10–12 mm'de seçildi: 10 mm'de 24, 12 mm'de 22, 7 mm'de 4.
  - A'nın uygulanamama nedenleri: kenar yüksekliği h_e (135) ve genişlik (131). Geniş kitaplar parmak açıklığına sığmıyor.
- Başarı: A 46/50, C 187/199.
  - Seçicinin C'yi seçmediği 51 bölümde yalnız C 47/51 başardı, seçici 46/51 (p = 1).
  - Isaac'te C düz nesnelerde zaten çok iyi olduğundan seçicinin düz sahnelerde kazancı yok.
- Hatalar:
  - 9 `object_lost`;
  - 3 A seçilip yeniden ölçümde h_e yetersiz çıkan bölüm (`fail:infeasible:h_e`, 7 mm Book1/3, Disk4);
  - 1 bölümde hiçbir beceri uygulanamadı: Book2 2 mm. SGBM algısı reddedildi: 2704 nesne pikselinin yalnız 1223'ü geçerli derinlik verdi.

### İlk tur ve son sistem (aynı bölümler)

| aile | ilk tur | son | yalnız son başarılı / yalnız ilk başarılı | p | değişiklik |
|---|---|---|---|---|---|
| plate | 37/50 | 48/50 | 12 / 1 | 0,003 | Isaac sırası: rim_lift 9 seçimde 0/9 → push_rim 50/50 seçim |
| pen | 37/50 | 44/50 | 7 / 0 | 0,016 | sınıflandırıcı: medyan piksel → fikstür kutusundaki piksel payı |

- **Kalemlik sınıflandırıcısı:** eski test, nesnenin medyan pikseli fikstür kutusunda mı diye bakıyordu.
  - Eğik kalemlerde uzun üst kısım kupanın görüntü kutusunun dışına taşıyor ve 10 sahne tabak okundu.
  - Yeni ölçüt, kutunun içindeki piksel payı. Yalnız sınıflandırma koşusunda (`classify_pen.jsonl`) değerler 0,43–1,00 aralığında; eskiden yanlış okunan 10 sahne 0,43–0,50.
  - Eşik (0,3) bu 50 sahneye bakılarak seçildi. Öteki ailelerde fikstür yok, test onlara hiç uygulanmıyor.
- **Seçici sırası:** gerekçe, e2e tohumlarından bağımsız beceri testleri. Ancak değişiklik e2e ilk turundaki hatalar görüldükten sonra yapıldı.
- **Son sistemin kalan hataları:**
  - plate: 2 yeniden ölçüm hatası (Plate1, Plate2).
  - pen: 4 `approach_unreachable` (çoğu watercolor kurşun kalem), 1 `miss`, 1 `jammed_infeasible`.

## Klipler (`results/isaac/clips/e2e/`)
- `flat_Book1_2_930000.mp4`, `flat_Book2_2_930000.mp4`
- `plate_Plate1_0_930000.mp4` (ilk tur), `plate_isaac_Plate1_0_930000.mp4`, `plate_isaac_Plate2_0_930000.mp4`
- `pen_isaac_stationery_pen_metal_a01_0_930000.mp4`, `pen_isaac_stationery_pen_plastic_a01_0_930000.mp4`
- `cloth_Fabric1_0_930000.mp4`, `cloth_Fabric2_0_930000.mp4`
- Yalnız C: `only_c_plate_Plate1_0_930000.mp4`, `only_c_pen_stationery_pen_metal_a01_0_930000.mp4`, `only_c_cloth_Fabric1_0_930000.mp4`
