# İnce Nesne Kavrama: Proje Raporu

İTÜ Robot Zekâsı dönem projesi. Simülasyonda (robosuite / MuJoCo) bir Franka Panda kolunun masadaki ince nesneleri (kitap, kart, disk, bozuk para, kalem, tabak) kavrayıp kaldırması.

Bu rapor Faz 0–9'un tamamını özetler. Ayrıntılar, ham tablolar ve her kararın gerekçesi faz notlarında: `docs/faz2_notlar.md` … `docs/faz9_notlar.md`, `docs/faz8_ozet.md`, `docs/faz9_yol_haritasi.md`. Kaynak formülasyon: `İnce Nesne Kavrama Beceri Tabanlı Formülasyon.md`.

## 1. Özet

- **Problem:** ince bir nesnenin kavranabilir kenarı masadan yalnızca birkaç milimetre yüksekte. Panda'nın parmakları bu kenarın üstünden kayıyor. Doğrudan kavrama 7 mm altında güvenilmez; 2 mm'lik bir kitapta hiç çalışmıyor (0/20).
- **Faz 0–8: tek beceri (C, kenara kaydırma).** Nesne masa kenarına itilip taşırılıyor, taşan kısım yandan kavranıyor. Sistem bileşenleri:
  - iki kameralı stereo algı (SGBM)
  - ölçüme dayalı itme hedefi: taşma 20 mm olunca dur
  - itme sonrası yeniden ölçüp doğrulama
  - hata izleyicisi (kural tabanlı veya öğrenilmiş GRU)
  - kapalı çevrim kurtarma

  Nihai C sistemi daha önce kullanılmamış tohumlarda **%96,4** başarılı (500 bölüm). Karşılaştırmalar: açık çevrim %85,8, FlatLab'deki "Slide" benzeri sabit hedefli itme %73,2.
- **Faz 9: beceri tabanlı sistem.**
  - **Beceriler:** A doğrudan sıkıştırma, tabağı kenarının altından kaldırma, B kalemlikten eksen boyunca çekme ve C kenara kaydırma.
  - **Seçim:** her beceri için geometrik uygulanabilirlik filtresi ve bir seçici.
  - **Sonuç:** daha önce kullanılmamış tohumlarda kapsamdaki sahnelerde **%97,8**. Yalnız C kullanan Faz 8 sistemi aynı sahnelerde %64,7 (106'ya 0 bölüm, p < 10⁻¹⁹). Kalem, tabak ve kalemlik 120/120.
- **Isaac Sim (Bölüm 10):** öğrenilmiş kenar becerisi ve yalnızca kamera ile robot algılayıcısı kullanan sistem. Aynı 452 bölümde **%95,6**, dört tür algılayıcı/sahne hatasıyla %92,9. Nesneyi bulan ve beceriyi seçen kısım sonradan VLM'e geçti: aynı 164 yeni yerleşimde VLM 155, eski sistem 151 (fark anlamlı değil, p = 0,39). Gerçek robotta denenmedi.
- **Ana bulgular:**
  1. Başarının asıl kaynağı geri besleme (ölç, it, yeniden ölç) ve geometrik uygulanabilirlik filtresi.
  2. VLM ne strateji seçiminde (Faz 7–8) ne beceri seçiminde (9.7) kurala bir şey katmadı. Filtresiz kullanılınca zarar verdi. Isaac Sim'de daha yeni bir VLM kuralla eşit çıktı (Bölüm 10.8).
  3. Öğrenilmiş izleyici kural izleyiciyle eşit. Eğitim verisinin algısından farklı bir algıda yanlış alarm veriyor.
  4. Duvara yaslayıp kaldırma (D) standart Panda parmaklarıyla bu simülasyonda yapılamadı. Kapsam dışı bırakıldı.

## 2. Problem ve yaklaşım

İnce nesnede belirleyici olan kalınlık değil, **parmağın tutabileceği kenarın yüksekliği** (h_e). Formülasyon belgesi bunu beş beceriyle ele alıyor:

| beceri | ne zaman | nasıl |
|---|---|---|
| A doğrudan sıkıştırma | kenar yeterince yüksek (kalın nesne, yatık kalem, kısa nesne) | üstten yaklaş, masaya değene dek in, kapat, kaldır |
| A2 kenar altından kaldırma (`rim_lift`) | kenarı yükseltilmiş tabak | bir parmak tabak kenarının altına, diğeri üstüne |
| B eksen boyunca çıkarma | kalemlikte dik / eğik kalem | eksene hizalan, açıkta kalan kısmı kavra, eksen boyunca çek |
| C kenara kaydırma | yassı, ince, masa kenarına itilebilir nesne | kenara it, taşan kısmı yandan kavra |
| D duvara yaslama | çekmecede, itilemeyen nesne | duvara dayayıp eğ, sonra kavra (**yapılamadı**) |
| E hazırlık | dağınık sahne | (yapılmadı) |

Faz 0–8 C'yi kurup ayrıntılı olarak değerlendirdi. Faz 9 kalan becerileri ekledi ve sahneye göre beceri seçen üst katmanı kurdu.

## 3. Deney ortamı

- **Simülasyon:** robosuite + MuJoCo, 20 Hz kontrol, OSC kol denetleyicisi.
- **Robot:** Panda, masanın serbest (+y) kenarının karşısına, masadan 58 cm aşağıya monte. Robosuite'in varsayılan montajı yatay kavrama pozuna ulaşamıyordu: 5. eklem sınıra dayanıyordu (Faz 2).
  - Kalemlik ve geniş çekmece sahnelerinde taban 30 cm yukarıda. Kalemin tepesine ulaşmak için gerekti; kullanıcı kararı, 9.4.
  - Kalem ve kalemlik sahnelerinde gripper sertliği artırıldı (`gripper_kp=20000`, ~20 N parmak kuvveti). Tabak ağır ve kalem kayıyordu.
- **Nesneler:**
  - FlatLab kitap görselli kutular (çarpışma kutu fiziği) ve diskler, 2/3/5/7/10 mm.
  - Kalem (silindir, yuvarlanma sürtünmeli).
  - Servis tabağı: `data/service_plate.jpg`'deki gibi ayaklı, çukur gövdeli, eğimli kenarlı.
  - Bozuk para (Ø 21–29 mm), küçük kart (26–35 × 17–23 mm), kısa kart (34–46 × 21–29 mm).
  - Boyut, kütle, sürtünme ve yönelim her bölümde rastgele.
- **Sahneler:**
  - `flat_table`: açık masa. Faz 8'de ek olarak duvarlı senaryolar basic, surround ve broad.
  - `pen_table`, `plate_table`, `pen_holder` (dokulu kalemlik), `card_drawer` (dört duvarlı çekmece), `wide_drawer`.
  - `coin_table`, `small_card`, `short_card`.
- **Başarı ölçütü:** nesnenin alt yüzü masadan en az 4 cm yukarıda 2 saniye kesintisiz kalırsa başarılı (FlatLab ölçütü).
- **Güvenlik katmanı:** robot-masa temas kuvveti > 40 N veya robotun nesne dışında bir şeye temas kuvveti > 80 N olursa geri çekilir ve bölüm `safety:` ile biter.
- **Gözlemler:** gripper açıklığı, eklem torkları, uç işlevci pozu ve algı çıktıları. Gerçek nesne durumu yalnızca etiket ve oracle karşılaştırması için kullanıldı.

## 4. Yöntem

### 4.1 C: kenara kaydırma (Faz 2, 7b)

Durum makinesi: **İt → Hizalan → Sok → Kapat → Kaldır → Tut**.
1. Kapalı parmaklar nesneyi arkasından masa kenarına doğru iter.
2. El kenarın dışına çıkıp yatay kavrama yönelimine döner.
3. Açık parmaklar, biri üstte biri altta olacak şekilde taşan kısma sokulur.
4. Parmaklar kapanır, nesne kaldırılır.

- **İtme hedefi (Faz 7b, `grip_20`):** itme, algılanan taşma 20 mm'ye ulaşınca durur. Ağırlık merkezi kenarın en az 2 mm içinde kalır. Bu tek parametre, nesneye göre ayarlanan taşma oranı kurallarını gereksiz kıldı.
- **It-bak döngüsü:** itici geri çekilir, temiz görüntüyle taşma yeniden ölçülür, yetmezse yeniden itilir (4 deneme). Gerekçe: itme sırasında kol nesneyi kameradan kapatıyor, "nesne iticiyle birlikte gider" varsayımı 2–3 cm sapıyordu.

### 4.2 Algı (Faz 3, 9.2)

- **Gürültülü derinlik:** simülasyon derinliğine stereo benzeri gürültü. Faz 3–7'nin ana algı modu.
- **Gerçek stereo:**
  - Sol/sağ RGB çifti, 12 cm baz çizgisi.
  - Eşleştirme klasik **SGBM** (CPU, ~40 ms) veya **Fast-FoundationStereo** (GPU, ~195 ms).
  - Derinlikten sonra masa düzlemi RANSAC ile bulunur. Kalınlık, poz, boyut ve şekil buradan çıkar.
  - SGBM için nesne ve masa dokulu olmalı. Dokusuz yüzeyde kalınlık hatası 1–3 mm, dokuyla 0,14–0,39 mm.
- **Kamera:** yan bakış (-x). Önden-üstten bakışta itme sırasında nesne tamamen kapanabiliyordu; yandan ortalama %97 görünürlük.
- **Maske:** simülasyon segmentasyonundan. Ayrıca RGB'den eğitilmiş küçük bir U-Net var; ölçüm farkı ≤ 0,01 mm. Ana deneylerde simülasyon maskesi kullanıldı.
- **Faz 9 sahne özellikleri (`thinobj/perception/scene.py`):**
  - Ölçülenler: nesne sınıfı (kutu, disk, kalem, tabak), kesit (yassı / silindir), poz (yatık / dik), h_e, L/W/t, eksen, kalemlik ve duvarlar, kenara giden yolun kapalı olup olmadığı, yan boşluk.
  - Üstten bakan ikinci bir stereo çifti eklendi; iki çiftten daha iyi görüneni seçiliyor.
  - Tabak, radyal yükseklik profilinden ayırt ediliyor.
  - SGBM ile 1140 ölçümde sınıf ve kenar engeli 1140/1140 doğru.

### 4.3 Hata verisi ve izleyici (Faz 4–5)

- **Veri:** düzeltme kapalıyken kontrol bilerek bozuldu (itme yüksekliği, hız, kavrama konumu). 1800 bölüm toplandı. Etiketler MuJoCo temasından otomatik üretildi: normal, temas yok, aşma, ıskalama, kavrama hatası.
- **Öğrenilmiş izleyici:**
  - GRU(64), girdi son 0,8 saniyelik pencere, adım başına 51 gözlenebilir özellik.
  - Sınıf ağırlıklı kayıp; yanlış alarmı azaltmak için 5 ardışık adım onayı.
  - Görülmemiş nesnelerde macro-F1 0,85 (kural tabanlıda 0,59). Kuraldan ~3 kat erken uyarıyor.
- **Kural izleyici:** eşik kuralları. Temas yok: itici nesnenin arkasından birkaç kez geçiyor, nesne kımıldamıyor. Aşma: algı yenilenmiyor. Iskalama: açıklık kalınlıktan küçük.

### 4.4 Kapalı çevrim kurtarma (Faz 6, 9.6)

- **C için (`ClosedLoopFSM`):**
  - Temas yok → geri çekil, yeniden it.
  - Iskalama veya kavrama hatası → aç, geri çekil, yeniden hizala.
  - Aşma kurtarılamaz: nesne düşüyor.
  - Bütçe: hata türü başına 2, bölüm başına 4 düzeltme, ardından bir kez yeniden planlama.
- **Faz 9 becerileri için (`SkillLoop`):**
  - Hatayı ya becerinin kendi kontrolü ya da kural izleyici yakalar. İzleyicinin kuralı: tutma sırasında gripper açıklığı kapanış değerinin yarısının altına düşerse tutuş kayboldu.
  - Düzeltme: aç, 8 cm yukarı çekil, sahneyi yeniden ölç, uygulanabilirliği yeniden kontrol et, yeniden seç, baştan başlat.

### 4.5 Strateji planlayıcı (Faz 7)

Kural planlayıcı ve VLM planlayıcı itme hedefini seçiyordu. VLM'ler gemma3 4B ve qwen2.5-vl 3B, yerel Ollama ile CPU'da çalıştı. Oracle algıyla bütün stratejiler tarandı: hücre başına en iyi seçim yalnızca ~%5 kazanç sağlıyor. Ölçüme dayalı `grip_20` hedefi planlayıcıyı gereksiz kıldı.

### 4.6 Beceri tabanlı sistem (Faz 9)

```
stereo (SGBM) → sahne özellikleri → uygulanabilirlik filtreleri φ_k (geometri) → seçici → beceri durum makinesi → izleyici → kurtarma / yeniden seçim
```

- **A (`direct_pinch`):** h_e ≥ h_min, kavrama genişliği ≤ açıklık − pay, nesne yatık.
  - h_min, 9.3 kalibrasyonunda zorla A koşularıyla ölçüldü:
    - yuvarlak kesit (çubuk): 2 mm
    - uzun yassı nesne: 7 mm
    - kısa yassı nesne (9.8): boy ≤ 30 mm ise 1,8 mm, boy ≤ 50 mm ise 2,8 mm
- **`rim_lift`:** tabak kenarının altına bir parmak sokulur. El kenar eğimine göre eğilir, kenar ile masa arasında en az 18 mm boşluk aranır.
- **B (`axial_extract`):** eksen tepe noktasından ve kalem eğiminden hesaplanır. Açıkta kalan kalem kısmı ≥ ~22 mm olmalı. Kalem eksen boyunca çekilir, sonra 5 cm yukarı kaldırılır.
- **C (`edge_slide`):** taşma aralığı boş olmamalı (geri uzantı ≥ 22 mm). Kenara giden yol açık, nesne yassı ve kol erişiminde olmalı.
- **Seçiciler (9.7):** sabit öncelik kuralı (A > rim_lift > B > D > C), rastgele, lojistik regresyon, VLM (filtreli / filtresiz) ve oracle.

## 5. Deney protokolü

- Her koşul aynı tohum kümesiyle koşuldu; koşullar bölüm bölüm eşleştirildi.
- Tasarım kararları ve doğrulama ayrı tohumlarla yapıldı. Nihai sayılar karar alınırken hiç kullanılmamış tohumlardan: C için 900000+, 9.8 için 1100000+, kısa nesne filtresi için 1200000+.
- Aralıklar %95 Wilson. Eşleştirilmiş farklar kesin McNemar testiyle (iki yönlü) verildi. Çoklu karşılaştırma düzeltmesi yapılmadı.
- Her bölüm bir kez koşuldu; tohumlar arası tekrar yok.
- Faz 8 toplamı 23 220 geçerli bölüm. Geçersiz koşular silinmedi, ayrı klasörlerde saklandı ve tablolara girmedi.

## 6. Sonuçlar

### 6.1 C sistemi: ablasyonlar (Faz 8, gürültülü derinlik, 500 bölüm / koşul)

| koşul | başarı % | tam sisteme göre p |
|---|---|---|
| **tam sistem** (öğrenilmiş izleyici, kurtarma, `grip_20`) | **98,6** | – |
| kurtarma yok | 95,0 | < 0,001 |
| izleyiciden torklar gizli | 62,4 | < 0,001 |
| gripper açıklığı gizli | 98,2 | 0,63 |
| kural izleyici | 98,4 | 1,0 |
| kural planlayıcı | 95,8 | 0,007 |
| SGBM algı | 95,0 | 0,001 |
| SGBM, izleyici SGBM verisiyle yeniden eğitilmiş | 97,0 | 0,115 |
| oracle algı + öğrenilmiş izleyici | 18,4 | < 0,001 (yanlış alarm) |
| oracle algı + kural izleyici | 100 | 0,016 |
| açık çevrim | 85,8 | < 0,001 |
| Slide benzeri (sabit 14 mm), açık çevrim | 73,2 | < 0,001 |
| Slide benzeri, doğrulamalı | 87,2 | < 0,001 |

- **En büyük katkı geri beslemenin:** açık çevrim 85,8 → doğrulamalı 95,0 → kurtarmalı 98,6.
- **Ölçülen hedef sabit hedeften iyi:** `grip_20` sabit 14 mm'ye göre açık çevrimde +12,6, doğrulamalı itmede +7,8 puan.
- **Öğrenilmiş izleyici torka bağımlı ve algı değişince yanlış alarm veriyor.** Gürültülü derinlikle eğitilmiş izleyici FFS'te %69,0. SGBM verisiyle yeniden eğitilince FFS'te %96,9.

### 6.2 C sistemi: senaryolar ve genelleme (Faz 8)

- **DexDiff benzeri senaryolar** (basic / empty / surround / broad, her hücre 300 bölüm): tam sistem 97–99. Slide doğrulamalı 89–92, Slide açık çevrim 60–81. Duvarlar sistemi zorlamadı: strateji kenara itmek, kavrama duvarın üstünden oluyor.
- **Genelleme** (kutu, havuz başına 250 bölüm): görülen nesneler 87,6, görülmemiş örnek 92,4, görülmemiş sınıf 81,2.
- **İki kameralı algı:** SGBM ve FFS kural izleyiciyle 96,5–96,7. Gürültülü derinlik referansı 99,4.

### 6.3 Nihai C sistemi (`configs/final.yaml`)

SGBM, `grip_20`, doğrulamalı itme, kural izleyici ve kurtarma; planlayıcı yok. Daha önce kullanılmamış tohumlarda (900000+, 500 bölüm):

| varyant | başarı [%95 GA] | 2 / 3 / 5 / 7 / 10 mm |
|---|---|---|
| **kural izleyici** | **96,4** [94,4–97,7] | 92 / 97 / 98 / 97 / 98 |
| öğrenilmiş izleyici (SGBM'de eğitilmiş) | 96,0 [93,9–97,4] | 92 / 96 / 97 / 98 / 97 |

İki varyant ayırt edilemiyor (eşleştirilmiş 4'e 2, p=0,69). Hataların çoğu kurtarma sırasında masa kuvveti güvenlik durması.

### 6.4 Faz 9: beceriler tek tek

- **h_min kalibrasyonu (9.3, oracle algı, açık çevrim):**
  - Uzun yassı kenar: 2 mm %28, 3 mm %67, 5 mm %82, 7 mm 60/60.
  - Yuvarlak çubuk: 2 mm'den itibaren 20/20.
  - Sonuç: "belirleyici olan kenar yüksekliği" tezi doğrulandı. Aynı 2 mm'de çubuk 20/20, kitap 0/20.
- **Düz nesnede A mı C mi (7–10 mm, 200 bölüm):** seçici 199, yalnız C 195 (p=0,125).
- **`rim_lift` (tabak):** simülasyon özellikleriyle 40/40, SGBM ile 39/40.
- **B (kalemlik):** simülasyon özellikleriyle 38/40, SGBM ile 38/40.
- **Kapalı çevrim (9.6):** ilk kavramaya bilerek konum hatası eklendi, kurtarmasız ve kurtarmalı koşular aynı tohumlarla eşleştirildi.
  - A: %56,7 → **100**
  - `rim_lift`: %40 → **76,7**
  - B: %40 → **96,7**
  - Hepsi p ≤ 0,001.
- **D (9.5):** 184 deneme yapıldı: itme, bastırıp sürükleme, kepçeleme, geniş çekmece. Kaldırma sayısı 0. Engel parmak kalınlığı ve küt uç. Kullanıcı kararıyla kapsam dışı.

### 6.5 Faz 9: seçici karşılaştırması (9.7)

- **Yöntem:** her sahnede her beceri zorla koşuldu (180 sahne, SGBM, kapalı çevrim). Seçicinin seçimi, o becerinin aynı sahnedeki gerçek sonucuyla puanlandı.
- **Matrisin gösterdiği:** kalem, tabak ve kalemlikte tek bir beceri çalışıyor, diğerleri 0/15. Düz nesnelerde 5 mm ve üstünde A ile C eşdeğer.

| seçici | doğru karar % [%95 GA] | rule'a göre +/− | p |
|---|---|---|---|
| oracle (üst sınır) | 92,2 [87,4–95,3] | 5 / 0 | 0,062 |
| kural (rule) | 89,4 [84,1–93,1] | – | – |
| VLM gemma3 (filtreli) | 89,4 | 0 / 0 | 1,0 |
| VLM qwen2.5-vl (filtreli / filtresiz) | 88,9 / 88,9 | 0/1, 1/2 | 1,0 |
| lojistik regresyon / rastgele | 88,9 | 0 / 1 | 1,0 |
| **VLM gemma3, filtresiz** | **77,2** [70,6–82,7] | 4 / 26 | < 0,001 |

- **Filtre seçimin büyük kısmını yapıyor.** Filtreyle bütün seçiciler eşit.
- **Filtresiz gemma3 belirgin biçimde kötü:** tabakların 10/15'inde A seçiyor, oysa A tabakta 0/15.
- **VLM'in faydası sınırlı:** filtrenin karar veremediği, anlamsal bilgi gerektiren sahnelerde yararlı olabilir; bu sahne havuzunda öyle bir sahne yok. Ayrıca CPU'da karar başına 40–50 saniye sürüyor.

### 6.6 Faz 9: uçtan uca (9.8)

Daha önce kullanılmamış tohumlar (1100000+), hücre başına 20 bölüm, SGBM, kapalı çevrim. Karşılaştırılan iki sistem:
- **Sistem:** algı, filtre, kural seçici, beceri ve kurtarma.
- **Yalnız C:** aynı sahnelerde zorla koşulan Faz 8 sistemi.

| sahne | sistem % | yalnız C % | seçilen beceri |
|---|---|---|---|
| düz kutu 2 / 3 / 5 / 7 / 10 mm | 95 / 85 / 95 / 100 / 100 | 95 / 85 / 95 / 95 / 95 | C; 7 mm üstü çoğunlukla A |
| düz disk 2 / 3 / 5 / 7 / 10 mm | 90 / 100 / 100 / 100 / 100 | aynı | C; 7 mm üstü A |
| masada kalem 6 / 8 / 10 mm | 100 / 100 / 100 | 30 / 25 / 25 | A |
| tabak | 100 | 0 | `rim_lift` |
| kalemlik 8 / 10 mm | 100 / 100 | 0 / 0 | B |
| **toplam (320)** | **97,8** [95,6–98,9] | 64,7 [59,3–69,7] | 106 / 0, p < 10⁻¹⁹ |

- **Çekmecede ret doğru:** sistem 60/60 bölümde görevi reddetti. Zorla koşulan becerilerin 6/120 başarısı şans eseri.
- **Kısa nesneler:**
  - Bozuk para ve küçük kartı "kapsam dışı" bekliyorduk; zorla koşulan A bunları kaldırdı (bozuk para 40/40, küçük kart 33/40).
  - A'nın h_min'i nesnenin boyuna bağlandı.
  - Eşikleri belirlerken kullanılmamış tohumlarda (1200000+) kısa nesnelerde başarı 7/120'den **81/120**'ye çıktı. Kalan hata 2 mm ve 30–50 mm boydaki kartlarda; orada hiçbir beceri güvenilir değil.

### 6.7 Faz 10: dil komutlu sahneler (VLM'in katkısı)

Ayrıntılar: `docs/faz10_notlar.md`.

- **Sahne:** masada hedef ve 3 renkli dikkat dağıtıcı nesne. Kalem, para ve kartta farklı renkte bir ikiz de var.
- **Görev:** kullanıcı bir komutla nesneyi seçiyor. Seçici nesneyi bulur; beceriyi yine filtre ve kural seçer.
- **Protokol:** 100 sahne, 300 komut, yeni tohumlar (1300000+), SGBM, kapalı çevrim.
- **Hedef üzerindeki koşu:** 94/100. Dikkat dağıtıcısız aynı tohumlarda 95/100; dağınıklık yürütmeyi etkilemiyor.

| seçici | temel | eşanlamlı | işlevsel | doğru nesne, toplam | uçtan uca |
|---|---|---|---|---|---|
| rastgele | 31 | 30 | 19 | 26,7 | 24,3 |
| sabit sözlüklü ayrıştırıcı | **99** | 17 | 60 | 58,7 | 55,3 |
| gemma3 (görüntülü / metin) | 92 / 82 | 72 / 69 | 97 / 84 | 87,0 / 78,3 | 81,7 / 74,3 |
| qwen2.5vl (görüntülü / metin) | 96 / 84 | 78 / 65 | 96 / 84 | **90,0** / 77,7 | **84,7** / 73,7 |
| oracle | 100 | 100 | 100 | 100 | 94,0 |

- **VLM'in katkısı dil anlamada:** eşanlamlı ve işlevsel komutlarda ayrıştırıcıdan anlamlı biçimde iyi (p < 10⁻⁸).
- **Temel komutta katkı yok:** sabit sözlük %99; gemma3 anlamlı biçimde daha kötü (p = 0,039).
- **Görüntü katkı yapıyor:** iki modelde de görüntülü sürüm daha iyi (p ≤ 0,002). En büyük fark kitapta: metinle %28–30, görüntüyle %95–100.

## 7. Tartışma

1. **Ölçmek ve doğrulamak, karar vermekten önemli.** C'de en büyük kazançlar itme sonrası yeniden ölçme (+9,2 puan) ve ölçüme dayalı itme hedefinden (+8–13 puan) geldi. Strateji seçimi ise hücre başına en iyi seçimle bile ~%5 kazandırıyordu.
2. **Beceri tabanlı sistemin katkısı yeni sahne türlerinden geliyor.** Düz nesnelerde Faz 8 ile aynı başarı, kalem / tabak / kalemlikte 120/120. Bunu mümkün kılan beceri kütüphanesi ve geometrik uygulanabilirlik filtresi; seçici değil.
3. **VLM bu kurulumda kurala bir şey katmadı.**
   - Faz 7–8: her bölümde aynı stratejiyi (`mid`) seçti.
   - 9.7: filtreyle kurala eşit, filtresiz anlamlı biçimde kötü.
   - Seçimi yalnızca uygulanabilir becerilerle sınırlamak gerekli; bu kısıt formülasyondaki tasarımı doğruluyor.
   - Faz 10: VLM'in yeri beceri seçimi değil, hedefleme. Komut sabit sözlüğün dışına çıkınca VLM uçtan uca başarıyı %55'ten %82–85'e çıkarıyor. Komut dili sınırlıysa kural yeterli.
   - Isaac Sim: beceri seçimi daha yeni bir modelle yeniden denendi, yine kuralla eşit (Bölüm 10.8).
4. **Öğrenilmiş izleyici kural izleyiciden iyi değil.** Çevrimdışı daha erken ve daha iyi tespit ediyor, ama çevrimiçi başarıda eşit (98,4 / 98,6). Gürültülü derinlik dışı bir algıda yanlış alarm veriyor; eğitim verisini aynı algıyla toplamak bunu düzeltti.
5. **Beklentiyle çelişen bulgular:**
   - D (duvara yaslama) MuJoCo'da Panda parmaklarıyla yapılamadı.
   - Kısa ince nesneler, beklenenin tersine, A için en kolay nesneler çıktı.
   - İkisi de zorla koşulan beceri deneyleriyle ortaya çıktı. Uygulanabilirlik koşulları varsayımla değil ölçümle belirlenmeli.

## 8. Sınırlar

- **Yalnız simülasyon:** h_min ve temas davranışları MuJoCo'nun parmak ve temas modeline özgü. Gerçek Panda'da yumuşak ped ve parmak ucu geometrisi bu sayıları değiştirir.
- **Maske:** algıdaki nesne maskesi simülasyon segmentasyonundan geldi. RGB U-Net'i var ama ana deneylerde kullanılmadı.
- **Tohumlar:** her sayı tek bir tohum kümesinden; tohumlar arası tekrar yok. Öğrenilmiş modeller tek eğitim tohumuyla eğitildi.
- **Montaj:** kalemlik ve geniş çekmece sahnelerinde robot tabanı yükseltildi; bu sahneye özgü bir ayar.
- **Sahneler:** Faz 9'da her sahnede tek nesne. Faz 10'da birden fazla nesne var, ama dikkat dağıtıcılar hedefin koridoru dışında; sıkışık dağınıklık ve hazırlık becerisi (E) yok. Faz 10 komutları şablondan üretildi.
- **VLM'ler:** küçük (3–4B) ve CPU'da. Bulut modelleri bilerek kullanılmadı.
- **Kapsam dışı:** D ve öğrenilmiş uçtan uca politika (ACT / diffusion).

## 9. Gelecek iş

- **Hazırlık becerisi (E):** 9.6'da tabak masa kenarından uzaklaşınca `rim_lift` artık uygulanamıyordu (5 hata). Tabağı kenara geri iten bir adım bu hataları kurtarabilir.
- **Sıkışık dağınıklık:** hedefin hemen yanında nesneler; dil komutu ile beceri seçimi birlikte (ör. "tabağı kaydırmadan al").
- **Öğrenilmiş uçtan uca karşılaştırma:** sistemin başarılı bölümlerinden gösterim toplayıp ACT eğitmek. En anlamlı dar kapsam: kenara kaydırma ve kalem.
- **Gerçek robot:** kısa bir doğrulama; h_min ve l_c'nin yeniden ölçülmesi.

## 10. Isaac Sim: gerçek robota hazır sistem

### 10.1 Hedef ve düzen

Projenin ikinci yarısında sistem NVIDIA Isaac Sim 6.2'ye (PhysX) ve FlatLab nesnelerine taşındı. Hedef: **gerçek robota hazır, simülasyonda doğrulanmış sistem**. Bütün kararlar yalnızca kameralardan ve robotun kendi algılayıcılarından gelir; simülatörün gerçek değerleri yalnız puanlamada kullanılır. Gerçek robot yoktu, buradaki hiçbir şey gerçek robotta denenmedi.

- **Nesneler:** FlatLab (kitap, levha, disk, klavye, dizüstü, tabak, kumaş, ...) ve NVIDIA SimReady (kalemler, kupa, taban halkalı tabaklar); ikisi de CC-BY-4.0. Proje için yeni nesne oluşturulmadı.
- **Başarı:** nesne kaldırılıp 2 saniye tutuluyor (FlatLab'deki gibi).
- **Beceriler:** A, `rim_lift`, B ve C yeniden yazıldı. Üç beceri eklendi: `push_rim` (tabağı kenardan taşırıp kavrama), kumaş kıstırma (G) ve **öğrenilmiş kenar becerisi (L)**.
- **L becerisi:** nesneyi kenara iter (arkadan ya da üstten bastırıp sürükleyerek), her itişten sonra yeniden ölçer, taşan kısmı kıstırır. İtme ve kavrama parametrelerini, 5717 simülasyon bölümüyle eğitilmiş 5'er ağlık iki başarı modeli alt güven sınırına göre seçer.

![Isaac Sim'deki kameralı sistem. Beceri kutularındaki sayılar ana testten (10.5); o test önceki görme (Grounding DINO) ve seçim kuralıyla yapıldı. Buradaki VLM'li sürümün sonuçları 10.8'de.](figures/isaac_sistem.png)

### 10.2 Önceki Isaac sonuçları (10.3'teki fizik düzeltmesinden önce)

| deney | sonuç |
|---|---|
| C becerisi, 5 koşul × 500 bölüm | açık çevrim %72,2; kurtarmasız kapalı çevrim %93,4; kural izleyici %95,2; Isaac verisiyle eğitilmiş GRU %91,8; MuJoCo'dan gelen GRU %71,4 |
| C becerisi, üç FlatLab havuzu (750) | kural izleyici ve kurtarma %92,1; kurtarmasız %87,2 (p = 0,0002) |
| elle yazılmış beceri kütüphanesi, 4 sahne ailesi (400) | %93,8; yalnız C %59,5 (MuJoCo: %97,8 ve %64,7) |
| aynı bölümler, L ile | %96,5 (elle yazılmış kütüphaneye karşı p = 0,043) |

MuJoCo'daki gibi en büyük kazanç itme sonrası yeniden ölçmeden geliyor, kapsamı ise beceri kütüphanesi genişletiyor. MuJoCo'da eğitilen hata izleyicisi Isaac'e aktarılamadı.

### 10.3 Geç bulunan fizik hatası ve düzeltmesi

Geliştirme sırasında kullanılan bir çözücü ayarı (240 Hz'te 255 konum yinelemesi) itilen nesneleri fırlatıyordu: el en çok 23 mm/s giderken nesnelerin tepe hızının ortancası 495 mm/s idi. Zaman adımı, nesne hareketi az değişene kadar inceltildi:

| ayar | nesnenin tepe hızı, ortanca / en çok (mm/s) |
|---|---|
| 255 yineleme, 240 Hz (bırakıldı) | 495 / 1702 |
| **32 yineleme, 480 Hz (aşağıda kullanılan)** | 172 / 393 |
| 32 yineleme, 960 Hz | 144 / 325 |
| 32 yineleme, 1920 Hz | 137 / 241 |

Ayar başarı oranına göre değil, nesne hızına ve masaya batmaya göre seçildi. 10.4–10.8'deki bütün sonuçlar bundan sonra, yeni yerleşimlerde ölçüldü; bırakılan ayarla alınan sonuçlar raporlanmıyor.

### 10.4 Öğrenilmiş beceri, kural tabanlı beceri ve FlatLab itmesi

84 sert ince nesne × 5 kalınlık, bütün yöntemlerde aynı bölümler. Nesne maskesi hepsinde simülatörden. FlatLab itmesi, yayımlanan stratejinin **bizim uyarlamamız**, özgün kodu değil. Her adımdan sonra nesnenin gerçek konumunu okuyor; L ve kural tabanlı beceri kamerayla ölçüyor.

| kalınlık | L (öğrenilmiş) | kural tabanlı | FlatLab, 5 cm adım | FlatLab, 8 mm adım |
|---|---|---|---|---|
| 2 mm | 78/84 | 64/84 | 44/84 | 69/84 |
| 3 mm | 78/84 | 69/84 | 46/84 | 78/84 |
| 5 mm | 79/84 | 75/84 | 55/84 | 78/84 |
| 7 mm | 79/84 | 74/84 | 44/84 | 76/84 |
| 10 mm | 79/84 | 71/84 | 47/84 | 68/84 |
| **toplam** | **393/420 (%93,6)** | 353/420 (%84,0) | 236/420 (%56,2) | 369/420 (%87,9) |
| L'ye karşı p (McNemar) | – | 3 × 10⁻⁶ | 5 × 10⁻³⁶ | 0,002 |
| L'nin eğitiminde olmayan 22 nesne | **104/110** | 94/110 (p = 0,03) | 57/110 (p < 10⁻¹²) | 97/110 (p = 0,09) |

- 84 nesnenin 62'si L'nin eğitiminde kullanıldı. Diğer 22 nesnede başarısı aynı (%94,5), ama 8 mm adımlı itmeye üstünlüğü orada artık anlamlı değil.
- 8 mm adımlı itmeyle fark 2 ve 10 mm'den geliyor; 3–7 mm'de iki yöntem yaklaşık eşit.
- FlatLab tabakları: L 50/50, kural tabanlı 44/50 (p = 0,03).

### 10.5 Ana test: yalnızca kamera ve robot algılayıcıları

Simülatör bilgisinin yerini alanlar:

- **Nesne sınırı:** hazır eğitilmiş Grounding DINO ve SAM 2. Beceriyi, ölçülen sahneye bakan bir kural seçiyor. Bölüm 10.8'de Grounding DINO'nun ve kuralın yerini VLM alıyor.
- **Kamera yeri:** görülen masaya göre düzeltiliyor.
- **Temas, kavrama ve başarı kararı:** eklem torkundan gelen kuvvet, parmak açıklığı ve el yüksekliği.

İki kamera koşulunda da yalnız simülatörün bilebileceği değerler becerilerden gizlendi. Son koşula her bölümde yeniden çekilen dört tür hata eklendi: kamera yeri (eksen başına standart sapma 3 mm ve 0,3°), görüntü (parlaklık, renk, bulanıklık, gürültü), sahne (ışık ve masa yüzeyi) ve robot algılayıcıları (kuvvet ve parmak açıklığı).

| sahne | simülatör maskesi | yalnızca kamera | kamera + dört hata |
|---|---|---|---|
| kumaş | 50/50 | 48/50 | 46/50 |
| kalemlikteki kalem | 100/100 | 95/100 | 96/100 |
| tabak | 50/50 | 50/50 | 49/50 |
| sert 2 mm | 78/84 | 78/84 | 72/84 |
| sert 5 mm | 80/84 | 80/84 | 77/84 |
| sert 10 mm | 82/84 | 81/84 | 80/84 |
| **toplam** | **440/452 (%97,3)** | **432/452 (%95,6)** | **420/452 (%92,9)** |

- Kamera ile simülatör maskesi arasında anlamlı fark yok (14'e 6 bölüm, p = 0,12).
- Dört hata birlikte 2,7 puan kaybettiriyor (22'ye 10, p = 0,050).
- L'nin hiç görmediği 22 nesnede: 63/66, 63/66 ve 60/66.
- Robotun kendi başarı kararı 904 kameralı bölümün hepsinde doğru.
- **Kuvvet:** 1356 bölümün 7'sinde ölçülen kuvvet 100 N'yi aştı. En kötüsünde kupadaki keçeli kalem tabak sanıldı ve kol üstüne bastırdı: ölçülen 230 N, simülatörde robot–masa kuvveti anlık 1362 N. 120 N'lik durdurma ancak kuvvet oluştuktan sonra çalışıyor.

### 10.6 Kenarının altında gerçek boşluk olan tabaklar

FlatLab tabaklarının kenarı altında boşluk yok; `rim_lift` bu yüzden orada 2/50'de kaldı. İki derin SimReady tabağında boşluk var. 70 N kavrama ve simülatörden gelen tabak geometrisiyle:

| koşul | başarı |
|---|---|
| nominal | 48/50 |
| ilk kavrama 25 mm kaydırılmış, yeniden deneme yok | 33/50 |
| ilk kavrama 25 mm kaydırılmış, yeniden ölçüp deneme var | 45/50 (12'ye 0 bölüm, p = 0,0005) |
| nominal, tabak stereo kamerayla ölçülüyor (ilk 20 bölüm) | 13/20 (aynı 20 bölümde simülatör geometrisiyle: 20/20, p = 0,016) |

- Gerçek boşluk olunca beceri çalışıyor; kapalı çevrim verilen hatanın çoğunu geri alıyor.
- Kamera ölçümüyle hataların çoğu kaldırmada ya da sonrasındaki yeniden ölçmede çıktı. Kameralı sistem için henüz hazır değil.
- Kameralı sistem `rim_lift` kullanmıyor, tabağı L ile kenardan taşırıyor. Altı SimReady tabağının hepsinde **48/60**: üç küçük tabakta 30/30, üç büyük tabakta (24–27 cm) 18/30. Büyük tabaklardaki hatalar: itme noktasına kol yetişmedi (4), kuvvet durdurması çalıştı (6; bunların 3'ünde tabak düz nesne sanılmıştı), tabak düştü ya da tutulamadı (2). Bu bölümlerin birinde robot başardığını sandı, ama başarmamıştı.

### 10.7 Kullanılmamış nesnelerde FlatLab protokolü

FlatLab'in 104 nesnesinden 89'u eğitimimizde veya testlerimizde geçmişti, bunlar çıkarıldı. Kalan 15 nesnenin hepsi büyük kumaş: atkı, havlu, şort, etek. FlatLab'den alınanlar: nesne boyutu, yön aralığı (±10°), nesne başına 5 deneme ve başarı ölçütü (kumaşın en yüksek noktası, kaldırılmış elin en alçak noktasının üstünde). Tek kol, masa ve kumaş fiziği bizim; ölçüt ayrıca 2 saniye sürmeli.

| | kamera, ilk sonuç | kamera, görme düzeltmesinden sonra | simülatör maskesi | FlatLab'in yayımladığı |
|---|---|---|---|---|
| atkı | 0/15 | 11/15 | 15/15 | 14/20 |
| havlu | 2/20 | 18/20 | 16/20 | 16/20 |
| şort | 4/20 | 20/20 | 18/20 | 18/20 |
| etek | 0/20 | 18/20 | 19/20 | 13/20 |
| **toplam** | **6/75** | **67/75** | **68/75** | 61/80 |
| sıkı ölçüt | 5/75 | 49/75 | 43/75 | – |

- **Dokunulmamış test sonucu 6/75'tir.** Büyük kutular "masa" sayılıp atılıyordu, bu yüzden yaklaşık 25 cm'den büyük kumaşlar bulunamadı. Düzeltme başka kumaşlarla geliştirildi, ama gerektiği bu testten öğrenildi; ikinci sonuç aynı 75 bölümün tekrarıdır.
- **Sıkı ölçüt** (kumaşın en az %30'u kalkmış, parmaklar neredeyse kapalı) başarıların önemli kısmının kısmi kaldırma olduğunu gösteriyor.
- **FlatLab sütunu yalnız yaklaşık bir karşılaştırma.** Onlarda iki kol, başka bir sahne ve başka bir kumaş modeli var; atkı satırlarında bizim daha önce kullandığımız dördüncü bir atkı da bulunuyor. Havlu, şort ve etekte nesneler aynı: düzeltmeden sonra 56/60, yayımlanan 47/60. Bu, sistemimizin daha iyi olduğunu göstermez.
- **Kuvvet ve başarı kararı:** ikinci koşunun bir bölümünde kuvvet 188 N'ye çıktı (atkı tabak sanıldı), bir bölümünde robot yanlışlıkla başardığını sandı.

### 10.8 Nesneyi bulan ve beceriyi seçen VLM

Grounding DINO sabit bir kelime listesi, kural ise elle ayarlanmış eşikler istiyor. İkisinin yerini yerel bir VLM aldı (qwen3-vl 4B, 3,3 GB):

1. VLM masadaki her şeyi ad ve kutuyla listeliyor. SAM 2 kutulardan maske çıkarıyor. Grounding DINO yedekte.
2. Nesnenin büyütülmüş görüntüsünde VLM'e bunun ne olduğu soruluyor, cevap beceriyi belirliyor. Ölçüm yalnız olanaksız olanı eliyor; örneğin 4 mm'den yüksek nesnede kumaş kıstırma.

**Kayıtlı görüntülerde:**

| | Grounding DINO / kural | VLM |
|---|---|---|
| iki kamerada da maske doğru (358 sahne) | 334 | **345** (p = 0,003) |
| ilk beceri doğru (ayrılmış 268 görüntü) | 250 | 257 |
| – bunun kumaş kısmı | 26/30 | 21/30 |

- 358 sahnenin 30'u VLM akışını düzeltmekte kullanıldı. Onlar çıkarılınca maskeler 9 sahnede ayrışıyor, 8'i VLM lehine (p = 0,04).
- Beceri seçiminde tutarlı bir fark yok: geliştirme görüntülerinde kural öndeydi. 268 görüntünün yarısı, diğer yarısının yapay bozulmuş kopyası.
- Doğrudan "hangi beceri?" diye sormak kumaşta başarısız oldu (50 geliştirme görüntüsünde en iyi 21). En iyisi "bu nesne ne?" sorusu.
- VLM'in verdiği adları Grounding DINO'ya aktarmak (ilk kutu 94'te 88 doğru), VLM'in kendi kutularından (94'te 94) kötü çıktı.

**Uçtan uca, yalnızca kamera, aynı 164 yeni yerleşim:**

| sahne | Grounding DINO + kural | VLM + VLM |
|---|---|---|
| tabak | 15/15 | 15/15 |
| kalemlikteki kalem | 20/20 | 19/20 |
| küçük kumaş | 12/15 | 15/15 |
| sert 5 mm (84 nesne) | 78/84 | 78/84 |
| büyük kumaş (10.7'deki 15 nesne, ikişer kez) | 26/30 | 28/30 |
| **toplam** | **151/164 (%92,1)** | **155/164 (%94,5)** |

- **Anlamlı fark yok** (ayrışan bölümler 8'e 4, p = 0,39). VLM ile bir kayıp ölçülmedi, ama daha iyi olduğu da gösterilmedi. Sabit kelime listesi gerektirmediği için artık varsayılan.
- Küçük kumaşta kazanılan üç bölümde kural, kumaşı düz nesne sanmıştı.
- Büyük kumaşta 10.7'deki sıkı ölçütle sonuç 20/30 ve 19/30.
- İki disk ve iki klavye, maskeleri doğru olduğu halde iki sistemde de başarısız: orada sınırı görme değil beceri koyuyor.
- Robotun kendi başarı kararı 328 bölümün hepsinde doğru.
- Görme, bölüm başında bir kez, 0,6 s yerine yaklaşık 1,2 s sürüyor.

### 10.9 Hata önleme için VLM

- Turlar arasında sorulan qwen3-vl (4B) hatayı öngörmedi (AUC 0,49), kapalı çevrimde de anlamlı fark yaratmadı.
- Robometer-4B bölüm sonunda hatayı tanıyor (AUC 0,88), ama önceden uyarmıyor.
- İkisi de sistemde bu amaçla kullanılmıyor.

### 10.10 Genel bir robot modeliyle karşılaştırma: π0.5-DROID

Açık ağırlıklı π0.5-DROID, uçtan uca testin 20 yerleşiminde, kendi robot düzeniyle (Robotiq tutucu, yan ve bilek kamerası) denendi. İki sistem de aynı dil komutunu aldı; bizim sistemde komut yalnızca VLM'in sorularına giriyor. Başarı, nesnenin herhangi bir anda kaldırılmasıdır (kalemde en alt nokta kupanın ağzının üstünde); komut "tut" demediği için süre şartı yok.

| | π0.5-DROID | bizim sistem |
|---|---|---|
| düz nesne, 5 mm | 1/5 | 5/5 |
| tabak | 1/5 | 5/5 |
| kupadaki kalem | 4/4 | 3/4 |
| küçük kumaş | 3/5 | 5/5 |
| toplam | 9/19 | 18/19 |

- Eşli fark 10'a 1 (p = 0,012). Kalemde model önde; bizim kazancımız düz nesne ve tabaktan geliyor.
- Ölçüt sonuçlar görüldükten sonra değişti: önceki 2 s havada tutma şartıyla 4/19'a 18/19 (p = 0,0005). Simülatörün kolu savurduğu bir kalem bölümü iki sistemden de çıkarıldı.
- Kurulum, modelin hazır sahnelerinde doğrulandı: 15 bölümde 13 başarı.
- İlk sonuçlardan sonra eklenen "kaldır ve havada tut" kalem komutuyla model 3/5, bizim sistem 5/5.
- **Sınırlar:** küçük bir deneme. Bizim beceriler bu nesne türleri için geliştirildi, model bu nesnelere uyarlanmadı. Nesneler serbest kenara yakın duruyor, tutucular ve kameralar farklı. Sonuç, genel modelin başka işlerde kötü olduğunu göstermez.

### 10.11 Gösterilen ve gösterilmeyen

- **Gösterilen:** simülasyonda, yalnızca gerçek robotta bulunan algılayıcıları kullanan sistem dört ince nesne ailesinde %95,6, kalibrasyon, görüntü, sahne ve algılayıcı hatalarıyla %92,9 başarılı. Sabit kelime listesi ve kural yerine VLM kullanılınca başarı aynı düzeyde kalıyor (10.8). Robot arayüzü simülatörden ayrı; bütün akış simülatör modülleri engellenmişken, kayıtlı görüntüler ve kinematik kolla da baştan sona çalıştı.
- **Gösterilmeyen:** gerçek robotta çalıştığı. Sürücü gecikmesi, tork ölçümünün gerçek hatası, yumuşak temas ve kablolar modellenmedi. VLM'li sürüm dört eklenen hatayla tam simülasyonda denenmedi, yalnız yapay bozulmuş görüntülerde denendi.
- **Nesne örtüşmesi:** ana testteki tabak, kalem ve kumaş nesneleri geliştirmede de kullanıldı; yalnız yerleşimler yeni. Başka nesnelerle test sert ailede (başarı aynı) ve tabakta (daha düşük: 48/60, Bölüm 10.6) yapıldı.
- **Kapsam:** sistem masada tek nesne (ya da kalemliğinde bir kalem) olduğunu varsayıyor. Dağınık masa desteklenmiyor.
- **Gerçek denemeden önce:** masa ve robot tabanı ölçülmeli, kameralar kalibre edilmeli, düşük hızda ve robotun kendi çarpışma durdurması açıkken başlanmalı, yukarıdaki yanlış sınıflandırmaya karşı koruma eklenmeli.

## 11. Tekrar üretme

Ortam: conda `robosuite_env`, komutlar repo kökünden `PYTHONPATH=.` ile. Testler:

```bash
PYTHONPATH=. conda run -n robosuite_env python -m pytest -q -p no:cacheprovider tests      # 69 test
```

| sonuç | betik → çıktı | tablo |
|---|---|---|
| Faz 8 ablasyonlar | `tools/run_faz8_ablations.sh` → `results/faz8/` | `tools/faz8_table.py` |
| Faz 8 nihai C | `tools/run_faz8_final.sh` → `results/faz8/final/` | `docs/faz8_nihai_sistem.md` |
| 9.3 h_min | `tools/run_faz9_calibration{,2,3}.sh` → `results/faz9/calib/` | `tools/faz9_calib_table.py` |
| 9.6 kapalı çevrim | `tools/run_faz9_recovery.sh` → `results/faz9/recovery/` | `docs/faz9_notlar.md` |
| 9.7 matris + seçiciler | `tools/run_faz9_matrix.sh`, `tools/faz9_selectors.py` → `results/faz9/matrix/`, `selectors*.json` | betik çıktısı |
| 9.8 uçtan uca | `tools/run_faz9_e2e98.sh` → `results/faz9/e2e98/` | `tools/faz9_e2e_table.py` |
| 9.8 kısa nesne doğrulaması | `tools/run_faz9_short_verify.sh` → `results/faz9/short_verify/` | `tools/faz9_e2e_table.py --dir results/faz9/short_verify` |

**Pratik notlar:**
- Simülasyon süreci bölüm başına bellek sızdırıyor. Betikler süreci `--max-new` bölümde bitirip yeniden başlatıyor; kaldığı yerden devam ediyorlar.
- 4 GB GPU nedeniyle aynı anda tek bir render süreci çalışmalı (EGL çakışması).
- VLM koşularında Ollama'nın gemma3 CPU çalıştırıcısı görüntülü çağrı başına ~300 MB bellek sızdırıyor. Seçici modeli 10 çağrıda bir boşaltıyor (`reload_every`). Uzun koşularda bilgisayar uykuya geçmemeli.

## 12. Canlı izleme

İki tür izleme var: robotu bir pencerede **canlı izlemek** ve uzun koşuların **ilerlemesini takip etmek**.

### 12.1 Robotu canlı izlemek

Ekran gerekir (`DISPLAY` ayarlı olmalı). Komutlar repo kökünden `PYTHONPATH=.` ile, `robosuite_env` ortamında çalışır.

**Faz 9 beceri sahneleri: `run_skills_live.py`.**
Her bölümde MuJoCo penceresi açılır. Terminale yazılanlar:
- ölçülen sahne özellikleri
- her becerinin uygulanabilir olup olmadığı (değilse sağlanmayan koşul)
- seçilen beceri, aşama geçişleri ve sonuç

```bash
python run_skills_live.py --scene pen_table                               # masada kalem: A seçilir
python run_skills_live.py --scene plate_table --perception sgbm           # tabak, stereo algıyla: rim_lift
python run_skills_live.py --scene pen_holder --camera stereo_top_left     # kalemlik: B
python run_skills_live.py --scene flat_table --shape box --thickness 2    # 2 mm kitap: C (Faz 8 sistemi)
python run_skills_live.py --scene flat_table --shape disk --thickness 10  # kalın disk: A
python run_skills_live.py --scene coin_table --thickness 2                # bozuk para: A (9.8 filtresi)
python run_skills_live.py --scene card_drawer                             # çekmece: uygulanamaz, sahne gösterilir
python run_skills_live.py --scene pen_table --skill edge_slide            # beceriyi zorla (ör. C'nin kalemde yuvarlanması)
```

- **Seçenekler:**
  - `--perception oracle|noisy_depth|sgbm|ffs` (varsayılan oracle; deneylerdeki koşul `sgbm`)
  - `--skill auto|direct_pinch|rim_lift|axial_extract|edge_slide`
  - `--camera free|frontview|stereo_left|stereo_top_left`
  - `--speed` (1 = gerçek zaman, 0 = olabildiğince hızlı), `--episodes`, `--seed`
- **Tuşlar:** SPACE duraklat / devam, N sonraki bölüm, ESC çık. Fare ile döndür / yakınlaştır.
- **Bir deney bölümünü birebir izlemek için:** sonuç dosyasındaki `seed` değerini `--seed` ile, aynı sahne, kalınlık ve `--perception sgbm` ile verin.

**Faz 3–6 C sistemi: `run_live.py`.**
- İki pencere açılır: MuJoCo görünümü ve algı paneli.
- Panelde gerçek durum (yeşil), kontrolün kullandığı tahmin (sarı) ve ham algı (kırmızı, `--raw`) çizilir.
- İzleyicinin anlık tahmini ve alarmı da panelde görünür. Düzeltmeler konsola `>> CORRECTION` olarak yazılır.

```bash
python run_live.py --perception sgbm --thickness 2 --shape box --raw                        # stereo algı + panel
python run_live.py --perception noisy_depth --perturb --monitor both --episodes 20 --seed 300000   # hata üret, iki izleyiciyi izle
python run_live.py --perception noisy_depth --perturb --monitor learned --recovery            # kapalı çevrim düzeltme
python run_live.py --perception sgbm --mask rgb --raw                                       # RGB U-Net maskesi (mor kontur)
```

Tuşlar: boşluk duraklat, n sonraki bölüm, q / ESC çık.

**Diğer araçlar:**
- **D fizibilite denemesi (kepçeleme):**
  ```bash
  python tools/faz9_scoop_feasibility.py --live --scene wall --beta 40 --open 0 --wall 0.03 --thick 5 --seeds 1 --out /tmp/scoop.jsonl
  ```
- **Ekransız sahne önizlemesi (PNG):** `python tools/preview_skill_scenes.py`
- **9.7 matrisinin sahne görüntüleri:** `results/faz9/matrix/images/` (repoda tutulmuyor, matris betiği yeniden üretir).

### 12.2 Uzun koşuların ilerlemesini izlemek

Deney betikleri arka planda çalışır. Her bölüm bitince `results/.../*.jsonl` dosyasına bir satır yazılır; konsol çıktısı `run.log`'a gider.

```bash
# canlı akış: her bölüm için bir satır (sahne, kalınlık, tohum, OK/FAIL, sonuç, seçilen beceri, uygulanabilirlik)
tail -f results/faz9/e2e98/run.log | grep -E " (OK|FAIL) "

# kaç bölüm bitti (dosya başına ve toplam)
wc -l results/faz9/e2e98/*.jsonl

# başarı / hata sayımı
grep -cE " OK " results/faz9/e2e98/run.log; grep -cE " FAIL " results/faz9/e2e98/run.log

# koşu bitti mi: betikler sona bir bitiş işareti yazar
grep -E "^done|E2E_DONE|MATRIX_DONE|VERIFY_DONE" results/faz9/e2e98/run.log | tail -3

# ara tablo: tablo betikleri koşu sürerken de çalışır (o ana kadar biten bölümlerle)
python3 tools/faz9_e2e_table.py
python tools/faz9_selectors.py --no-vlm          # 9.7 seçicileri, VLM'siz

# çalışan süreçler
pgrep -af "eval_skills|faz9_"
```

- **VLM koşuları:**
  - Önbellek klasöründe her yanıt bir dosya: `ls results/faz9/selector_cache | wc -l`.
  - Log'da her 20 sahnede bir `calls / cached / invalid / errors` satırı var: `results/faz9/selectors_<model>.log`.
  - Ollama'nın bellek kullanımı: `ps -C llama-server -o rss=`.
- **Uyarılar:**
  - Log'daki `EGLError` satırları süreç kapanırken çıkan zararsız mesajlar.
  - Betikler kaldığı yerden devam eder; durdurulan bir koşu aynı betik yeniden çalıştırılarak sürdürülür.
  - `pkill -f <desen>` komutu, deseni içeren kendi kabuğunu da öldürebilir. Durdurmak için süreç kimliğiyle `kill` kullanın.

## Ek: kod haritası

| klasör / dosya | içerik |
|---|---|
| `thinobj/env/` | ThinLift ortamı, nesneler (kalem, tabak), sahneler (`scenarios.py`), FlatLab varlıkları |
| `thinobj/perception/` | gürültülü derinlik, stereo (SGBM / FFS), U-Net maske, Faz 9 sahne özellikleri (`scene.py`) |
| `thinobj/control/` | kol denetleyicisi, primitifler, durum makinesi, güvenlik katmanı, C kurtarma (`recovery.py`) |
| `thinobj/monitor/` | kural ve öğrenilmiş (GRU / MLP) izleyiciler |
| `thinobj/planner/` | Faz 7 strateji kütüphanesi, kural ve VLM planlayıcı |
| `thinobj/skills/` | Faz 9 beceri arayüzü, A, `rim_lift`, B, C, `SkillLoop`, bölüm çalıştırıcı |
| `thinobj/selector/` | 9.7 seçiciler (kural, rastgele, LR, VLM) |
| `eval_*.py`, `run_*.py` | değerlendirme ve canlı izleme giriş noktaları |
| `tools/` | deney betikleri, tablo üreticileri, fizibilite denemeleri |
| `configs/` | `oracle.yaml`, `final.yaml` (nihai C sistemi) |
| `results/` | ham sonuçlar (jsonl / json) |
| `docs/` | faz notları ve bu rapor |
