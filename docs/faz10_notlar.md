# Faz 10: dil komutlu sahneler (VLM'in katkısı)

## Amaç

9.7'de VLM, kurala göre bir şey katmadı. Sebebi: uygulanabilirlik filtresi her sahnede tek bir beceri bırakıyordu, seçilecek bir şey kalmıyordu. Faz 10, VLM'in karar verebileceği bir boşluk açıyor:

- Masada birden fazla nesne var.
- Kullanıcı bir dil komutuyla hangisini istediğini söylüyor.
- **Hedefleme** (hangi nesne) dilden gelir; **beceri seçimi** (nasıl) yine filtre ve kurala kalır.

LIBERO yerine kendi ortamımızda kurulan "mutfak tezgâhı" sahnesi kullanıldı:
- LIBERO robosuite 1.4'e bağlı, bizim ortam 1.5.2.
- LIBERO nesnelerinin çoğu ince değil.

## Kurulum

**Sahne** (`kitchen_<tür>`, `thinobj/env/scenarios.py`): temel sahnenin hedefi ve 3 dikkat dağıtıcı nesne.
- **Türler:** kitap (C), kalem (A), bozuk para (A), küçük kart (A, 3 mm), tabak (`rim_lift`).
- **Aynı türden ikiz:** kalem, para ve kartta her sahnede farklı renkte bir ikiz var, yani isim tek başına yetmez. Kitap ve tabak sahnede tektir.
- **Renkler:** 6 renk (kırmızı, mavi, yeşil, sarı, mor, turuncu), gri gürültü dokusuyla çarpılan ton.
- **Yerleşim:** dikkat dağıtıcılar hedefin x koridorunun dışına konur (yarıçaplar + 3 cm). Hedefin becerisini engellemezler; dağınıklık bu çalışmanın konusu değil.
- **Ayrı rastgele akış:** dikkat dağıtıcılar ve renkler `[seed, 77]` akışından örneklenir. Hedef, aynı tohumda dikkat dağıtıcısız sahnedekiyle birebir aynıdır; bu, eşleştirilmiş kontrolü mümkün kılar.

**Nesne algısı** (`thinobj/language/scene_objects.py`):
- Masanın üstüne geniş açılı yeni bir stereo çifti eklendi (`stereo_wide_left/right`, 65 cm yükseklik, fovy 62°).
- Her nesne için 9.2 sahne algısı SGBM ile çalışır: sınıf (çubuk, küçük disk, küçük dikdörtgen, büyük dikdörtgen, kenarlı tabak), boyut ve yükseklik.
- Renk, sol görüntüdeki piksellerin medyan tonundan adlandırılır.
- Maske, diğer fazlarda olduğu gibi simülasyon segmentasyonundan gelir.
- VLM'e numaralı etiketli bir genel görüntü verilir (set-of-marks).

**Komutlar** (`thinobj/language/commands.py`): tohumlu şablonlar, üç düzey.

| düzey | örnek | içerik |
|---|---|---|
| temel | "pick up the red pen" | temel isim + temel renk |
| eşanlamlı | "grab the crimson marker" | başka isim + renk tonu |
| işlevsel | "hand me the red thing I can write with" | işlev veya görünüş, isim yok; temel renk |

İlk küçük denemeden (4 sahne) sonra sarı–turuncu ve yeşil–sarı arasında kalan tonlar çıkarıldı: mustard, amber, apricot, lime, olive. Sahnede sarı ve turuncu nesne birlikte olabildiği için bu kelimeler tek bir rengi adlandırmıyor. Başka bir şablon değiştirilmedi.

**Seçiciler** (`thinobj/language/grounders.py`). Hepsi aynı ölçülmüş nesne listesini alır; görüntüyü yalnızca görüntülü VLM görür.

| seçici | ne yapar |
|---|---|
| rastgele | dil kullanmaz |
| ayrıştırıcı | sabit sözlük: 5 temel isim → ölçülen sınıf, 6 renk kelimesi → ölçülen renk; geri kalanı rastgele |
| gemma3 / qwen2.5vl | yerel Ollama, CPU; görüntülü ve yalnız metin |
| oracle | gerçek hedef |

**Puanlama:**
- Doğru nesne: seçici hedefi seçti.
- Uçtan uca: doğru nesne seçildi ve hedef üzerinde koşan tam sistem (filtre, kural, kapalı çevrim) nesneyi kaldırdı. Yanlış nesne başarısızlık sayılır.
- Hedef üzerindeki koşu her sahne için bir kez yapıldı; seçiciler çevrimdışı puanlandı. Bu, 9.7'deki matris yaklaşımının aynısı.

**Protokol:** yeni tohumlar 1300000+, tür başına 20 sahne (100 sahne, 300 komut), SGBM, kural izleyici ve kurtarma. Betik `tools/run_faz10.sh`, puanlama `tools/faz10_grounding.py`, tablolar `results/faz10/grounding_tables.md`.

## Sonuçlar

**Algı:** 400 nesnede 16 sınıf hatası, hepsi dikkat dağıtıcılarda: 14 kart diske, 2 para dikdörtgene karıştı. Renkli 300 nesnede renk hatası yok.

**Hedef üzerindeki koşu:** dikkat dağıtıcılı 94/100, aynı tohumlarda dikkat dağıtıcısız 95/100. Eşleştirilmiş: 3 / 4 uyumsuz bölüm, fark yok.

**Doğru nesne (%):**

| seçici | temel | eşanlamlı | işlevsel | toplam [%95 GA] |
|---|---|---|---|---|
| rastgele | 31 | 30 | 19 | 26,7 [22–32] |
| ayrıştırıcı | **99** | 17 | 60 | 58,7 [53–64] |
| gemma3, görüntülü | 92 | 72 | **97** | 87,0 [83–90] |
| gemma3, yalnız metin | 82 | 69 | 84 | 78,3 [73–83] |
| qwen2.5vl, görüntülü | 96 | **78** | 96 | **90,0** [86–93] |
| qwen2.5vl, yalnız metin | 84 | 65 | 84 | 77,7 [73–82] |
| oracle | 100 | 100 | 100 | 100 |

**Uçtan uca (%, tavan = hedefteki koşu 94):**

| seçici | rastgele | ayrıştırıcı | gemma3 | gemma3 metin | qwen2.5vl | qwen2.5vl metin | oracle |
|---|---|---|---|---|---|---|---|
| toplam (300) | 24,3 | 55,3 | 81,7 | 74,3 | **84,7** | 73,7 | 94,0 |

**Eşleştirilmiş karşılaştırmalar** (doğru nesne, kesin McNemar):

| karşılaştırma | düzey | yalnız birinci doğru / yalnız ikinci doğru | p |
|---|---|---|---|
| qwen2.5vl vs ayrıştırıcı | temel | 0 / 3 | 0,25 |
| qwen2.5vl vs ayrıştırıcı | eşanlamlı / işlevsel | 67 / 6, 38 / 2 | < 10⁻⁸ |
| gemma3 vs ayrıştırıcı | temel | 1 / 8 | 0,039 (ayrıştırıcı lehine) |
| qwen2.5vl görüntülü vs metin | toplam | 49 / 12 | 2·10⁻⁶ |
| gemma3 görüntülü vs metin | toplam | 47 / 21 | 0,002 |
| gemma3 vs qwen2.5vl (görüntülü) | toplam | 11 / 20 | 0,15 |

## Yorum

1. **VLM'in katkısı dil anlamada.** Komut sabit sözlüğün dışına çıkınca ayrıştırıcı çöküyor:
   - Eşanlamlıda %17. İşlevselde %60; bunu da komuttaki renk kelimesine borçlu.
   - VLM'ler eşanlamlıda %72–78, işlevselde %96–97.
   - Uçtan uca: qwen2.5vl %84,7, ayrıştırıcı %55,3.
2. **Temel komutta VLM kazandırmıyor.** Sabit sözlük %99, VLM'ler %92–96; gemma3 anlamlı biçimde daha kötü (p = 0,039). Komut dili sınırlıysa kural yeterli; bu 9.7 bulgusuyla tutarlı.
3. **Görüntü katkı yapıyor** (iki modelde de anlamlı). Belirgin örnek kitap:
   - Yalnız metinle kitap sahnelerinde %28–30. Model "book" komutunda "büyük düz dikdörtgen" yerine çoğunlukla tabağı seçiyor.
   - Görüntüyle %95–100; kapak görününce kitap tanınıyor.
   - Kartta ise yalnız metin biraz daha iyi (%88–95'e karşı %78–85); kalemde karışık.
4. **Kalan VLM hataları eşanlamlı düzeyde toplanıyor.** qwen2.5vl'nin 30 hatasından 22'si eşanlamlı düzeyde, bunların 20'si kalem ve kartta.
   - Örnekler: "cherry marker" → gri kitap, "cobalt ballpoint" → sarı para.
   - Küçük modeller "renk tonu + seyrek isim" birleşimini sık kaçırıyor; çoğu zaman ne tonu ne ismi tutturuyor.
5. **İki model arasında anlamlı fark yok** (p = 0,15). Çağrı süresinin medyanı (görüntülü ve metin birlikte): gemma3 ~24 sn, qwen2.5vl ~2 sn.

## Sınırlar

- **Komutlar şablon:** kelime listeleri önceden yazıldı. Sözlüğe eşanlamlılar eklemek ayrıştırıcının eşanlamlı düzeyini düzeltir; bulgu "sabit sözlük, sözlük dışı dili anlamaz" kadarıdır.
- **Sahneler kolay ayrışıyor:** dikkat dağıtıcılar hedefin yanında değil ve sıkışık dağınıklık yok. VLM'in bu sahnede beceri seçimi yapmadığını da hatırlatmak gerek: beceriyi yine filtre ve kural seçiyor.
- **Maske simülasyondan geliyor:** nesneleri sayma ve ayırma işi bedavaya geliyor. Gerçek ortamda nesne bulma da bir hata kaynağı olur.
- **Tek tohum kümesi; yerel ve küçük modeller** (3–4B, CPU).

## Dosyalar

- **Ortam:** `thinobj/env/thin_lift.py` (dikkat dağıtıcılar, renkler, geniş stereo çifti), `thinobj/config.py` (`distractors`, `wide_*`), `thinobj/env/scenarios.py` (`kitchen_*`).
- **Dil modülü:** `thinobj/language/` (`scene_objects`, `commands`, `grounders`).
- **Koşu ve puanlama:** `eval_language.py`, `tools/run_faz10.sh`, `tools/faz10_grounding.py`.
- **Testler:** `tests/test_language.py`.
- **Sonuçlar:** `results/faz10/kitchen_sgbm.jsonl`, `results/faz10/no_distractors/`, `results/faz10/grounding.json`, `results/faz10/grounding_tables.md`.

Görüntüler, VLM önbelleği ve loglar git dışında.

Canlı izleme: `tail -f results/faz10/run.log` (sahne satırları) ve `tail -f results/faz10/grounding.log` (sahne başına seçici sonuçları).
