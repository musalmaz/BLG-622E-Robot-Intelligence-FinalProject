# Isaac Sim I3 notu: stereo algı (SGBM), FlatLab nesneleri

Tarih: 2026-12-11. Yol haritası: `docs/isaac_yol_haritasi.md` I3. MuJoCo referansı: `docs/flatlab_notlar.md` (algı doğruluğu tablosu).

## Kurulum (`isaac/perception.py`)
- Stereo çift `configs/final.yaml` ile aynı: merkez (-0,55, 0,20, 1,10), hedef (0, 0,2, 0,8), taban çizgisi 12 cm, dikey görüş 45°,
  640x480, iki kamera paralel eksenli (aynı dönüşüm, kamera x ekseni boyunca kaydırılmış).
- Masa üstüne MuJoCo'daki ahşap doku (yalnız görsel yüzey; çarpışma aynı). Dokusuz masada SGBM eşleşme bulamaz.
- Algoritma `thinobj/perception/{stereo,depth}.py`'dan kopyalandı (o paket robosuite'e bağlı, burada kurulu değil):
  SGBM -> geri izdüşüm -> RANSAC masa düzlemi -> üst yüz ortanca yüksekliği = kalınlık -> en küçük alanlı dikdörtgen + zarf
  doluluk oranı (> 0,9 kutu, değilse disk). Nesne maskesi simülatörden (MuJoCo'nun varsayılanı `mask_source=sim`).
- Ölçüm: `isaac/eval_perception.py`; sıfırlamadan hemen sonraki sahne (C'nin başındaki ölçüm), 2 havuz x 5 kalınlık.
  Karşılaştırma için aynı algoritma render derinliğiyle de çalıştırılıyor (stereo eşleştirme hatasını ayırmak için).

## Bulunan sorunlar ve düzeltmeler
1. **Kamera yakın düzlemi:** USD kamerasının varsayılan yakın kırpması 1 m; 1 m'den yakın her şey (masa, nesne, kol) görüntüden
   siliniyordu. 1 cm yapıldı (videolardaki siyah lekeler de buydu).
2. **`world.step(render=True)` fiziği bir denetim adımı kadar fazladan ilerletiyor** (+0,0458 s yerine 1/240 s). Bu yüzden önceki
   videolar test bölümlerinin birebir kopyası değildi. Düzeltildi: fizik hep render'sız, render ayrı `world.render()` ile
   (fiziği ilerletmiyor, ölçüldü). Test sonuçları (I1, I2) render kapalı koşulduğu için etkilenmedi; I3 de `world.render()` kullanıyor.
3. **SGBM modu:** MuJoCo'daki `3way` Isaac görüntülerinde nesneleri 0,47 mm ince okuyor (100 sahne, render derinliğine göre).
   `hh` modunda sapma -0,03 mm, RMSE 0,65 -> 0,51 mm. **Isaac'te varsayılan `hh`** (MuJoCo'dan sapma).
   Blok 5 iki modda da daha iyi değil (`results/isaac/i3/perception_b*.json`).
4. **Bazı FlatLab nesneleri düz değil:** Disk2, Disk3 kavisli/eğik; Magazine1'de bir kenar (sırt) kalkık; Magazine3-5 hafif
   kavisli. Sınırlayıcı kutu yüksekliği kalınlık kabul edildiğinden bu nesnelerde gövde istenen kalınlıktan ince
   (10 mm'de Disk2'nin üst yüzü kutu tepesinin 8,7 mm, Magazine1'in 6,8 mm, Magazine3-5'in ~2,4 mm altında).
   Kitaplar, Photo_Album1/3, Disk1/4/5/6 düz (< 0,5 mm).

## Sonuç (`hh`, blok 3, 10 tohum/hücre = 100 sahne; `results/isaac/i3/perception_b3_hh.json`)
Kalınlık RMSE (mm). Sol: düz nesnelerde gerçek kalınlığa göre. Sağ: tüm nesnelerde render derinliğine göre (yalnız stereo hatası).

| | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |
|---|---|---|---|---|---|
| kutu (FlatLab görülen) | 0,45 / 0,81 | 0,14 / 0,30 | 0,37 / 0,34 | 0,39 / 0,41 | 0,71 / 0,60 |
| disk (FlatLab Disk) | 0,30 / 0,38 | 0,49 / 0,57 | 0,33 / 0,51 | 0,27 / 0,45 | 0,47 / 0,53 |

- MuJoCo SGBM (FlatLab kitap/kutu ve prosedürel disk, 20 tohum): kutu 0,18 / 0,23 / 0,34, disk 0,22 / 0,30 / 0,44 (2 / 5 / 10 mm).
  Isaac biraz daha kötü ama çoğu hücrede 0,5 mm altında; 10 mm kutu ve 2 mm kutu (render derinliğine göre) üstünde.
- Şekil doğruluğu %96,9 (MuJoCo 1,00). Hatalar hep kalın (10 mm) kutularda: yan yüz görüntüde ayak izini şişiriyor, doluluk
  oranı 0,88-0,89 (eşik 0,9).
- Ölçüm reddi (geçerli nesne pikseli < %50): 3/100.
- Merkez konum hatası ortanca 1-3,5 mm (v1, 200 sahne).

## Açık karar
Düz olmayan FlatLab nesneleri (Disk2, Disk3, Magazine1, Magazine3-5) ne olsun? Seçenekler: (a) havuzdan çıkarmak,
(b) kalınlığı gövdenin kalınlığına göre ölçeklemek, (c) olduğu gibi bırakıp ayrı raporlamak. I2'de Disk2 20/20 başarısız.
