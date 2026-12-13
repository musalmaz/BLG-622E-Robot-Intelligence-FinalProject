# Isaac Sim I0 (kurulum, hız) ve I1 (sahne) notu

Tarih: 2026-12-11. Yol haritası: `docs/isaac_yol_haritasi.md`. Kurulum ayrıntıları: `docs/isaac_notlar.md`.
MuJoCo bu makinede çalıştırılmadı (kullanıcı kararı); MuJoCo sayıları depodaki sonuç dosyalarından ve notlardan alındı.

## I0: kurulum ve hız
- Isaac Sim 6.2.0.0 (pip, Python 3.12 venv `~/musa_work/isaacsim_env`), sürücü 580.196.07 (güncellenmedi), RTX 5070 Ti 16 GB.
- **Hız** (tek ortam, başsız, 240 Hz fizik, 20 Hz denetim, render kapalı): gerçek zamanın **3,1-3,8 katı**,
  bölüm başına 8-11 s duvar saati (FlatLab nesneleriyle ~11 s).
- **Koşu süresi kestirimi:** 500 bölümlük bir koşul ≈ 1,5 saat; 5 koşul (I4) ≈ 7-8 saat. 200 bölüm (I2) ≈ 35-40 dk.
  Video kaydıyla (her adım render) yaklaşık 1,2 kat yavaş.
- Isaac Lab ve paralel ortam kullanılmadı (yol haritasındaki öneri: önce tek ortam).

## I1: sahne
- **Nesneler yalnız FlatLab'den** (kullanıcı kararı; `~/musa_work/assets/FlatLab`, HuggingFace `Hwsss/FlatLab-Asset`, CC-BY-4.0).
  - Kutu yerine "görülen" havuz (`thinobj/env/pools.py` SEEN: Book1-4, Magazine1-5, Photo_Album1-3); disk yerine FlatLab Disk1-6.
  - FlatLab USD'lerinde fizik tanımı yok (yalnız görsel mesh). Eklenenler: rijit gövde, kütle (5-30 g, MuJoCo ile aynı aralık),
    her mesh için dışbükey zarf çarpışması, sürtünme malzemesi (0,3-0,8).
  - Boyut MuJoCo FlatLab koşularındaki gibi ölçeklenir: dikdörtgen nesneler en-boy oranı korunarak 0,054 m çevrel yarıçapa
    (x 0,85-1,15), disk yarıçapı 0,030 m (x 0,85-1,15), kalınlık 2/3/5/7/10 mm. Gerçek boyutlarda (kitap 20x25 cm, kesme
    tahtası 75 cm'e kadar) itici başlangıç noktası kolun menzili dışında kalıyor (MuJoCo'da da aynı neden).
- **Masa:** üstü z = 0,8, +y kenarı serbest, sürtünme 0,3. I3 için MuJoCo'daki ahşap doku (`thinobj/env/assets/table_wood.png`)
  yalnız görsel bir üst yüzey olarak eklendi; çarpışma kutusu aynı.
- **Güvenlik kontrolleri eklendi** (`thinobj/control/safety.py` ile aynı eşikler): robot-masa > 40 N veya robot-diğer > 80 N
  -> geri çekil, bölüm `safety:<neden>`. PhysX temas sensörleriyle ölçülüyor. İtme sırasında robot-masa kuvveti 20-27 N.
- **Kararlılık kontrolü** (`isaac/check_scene.py`, 2 havuz x 5 kalınlık x 5 tohum = 50; `results/isaac/i1_scene_check.{json,log}`):
  - masada 2 s: en büyük hız 0,00 mm/s, kayma 0,00 mm (titreme yok);
  - ucu kenardan itme hedefi kadar (20 mm) taşırılmış nesne, 2 s: **0/50 düştü**, en büyük eğilme 0,74°.
  - Not: PhysX duran gövdeleri uyutuyor; hız ölçümü bu yüzden tam sıfır. Taşırma testinde nesne ışınlandığı için uyanık.

## I3'te bulunan ve I1'i ilgilendiren sorun
Bazı FlatLab nesnelerinin ince gövdesinden yükselen bir parçası var: Disk2, Disk3, Magazine1, daha az Magazine3-5.
Sınırlayıcı kutu yüksekliği kalınlık kabul edildiği için bu nesnelerde gövde, istenen kalınlıktan çok daha ince oluyor
(10 mm'de Disk2'nin üst yüzü kutu tepesinin 8,7 mm altında). Dışbükey zarf çarpışması çıkıntıyı da kapsadığından fizik
de etkileniyor olabilir. Kitaplar, fotoğraf albümleri, Disk1/4/5/6 düz (sapma < 0,5 mm). Karar gerekiyor (I3 notuna bakın).
