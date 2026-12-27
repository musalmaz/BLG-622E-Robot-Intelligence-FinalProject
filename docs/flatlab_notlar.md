# FlatLab sahnesi (gerçekçi masa ve nesneler)

Kaynak: FlatLab, https://flatlab-web.github.io/ (varlıklar: HuggingFace `Hwsss/FlatLab-Asset`, **CC-BY-4.0, atıf gerekir**). GitHub deposu
(`Han-Wenshuo/FlatLab`) yalnızca başlık içeriyor; ortam kodu yok. Varlıklar USD/Isaac Sim formatında, robosuite/MuJoCo ortamı doğrudan alınamaz;
yalnızca mesh ve dokular çevrildi. Sahne görünümü (koyu ahşap masa + kapak dokulu nesneler) kullanıcı tarafından onaylandı.
**Güncelleme (2026-12-25):** depoda artık kod var (Isaac Sim 4.5, iki kollu); ayrıntı `isaac_kamera_notlar.md`.

## Ne eklendi
- `object_style = plain | book | flatlab` (`thinobj/config.py`, `thinobj/env/thin_lift.py`). **Yalnızca kutu şeklinin görünümü değişir**; çarpışma geom'u,
  kütle ve sürtünme eski kutuyla aynı. Görsel kutu gizlenir, mesh parçaları (`_mesh_visual`) onun boyutuna doğrusal ölçeklenir. Çarpışma kutusu da
  görsel olarak şeffaf yapılır, çünkü ham `mujoco.Renderer` grup 0'ı da çizer (kitap yüzeyiyle z-fighting).
- `table_style = noise | wood`: programla üretilen koyu ahşap doku (`thinobj/env/assets/table_wood.png`). Varsayılanlar artık `book` ve `wood`.
- Nesne havuzu: `env.thin.object_pool=[Book1,Magazine/Magazine2,...]` (boş = hepsi). Havuz tanımları `thinobj/env/pools.py`.
- Varlık boyutu en-boy oranından gelir: çevrel yarıçap kitapla aynı (0,054 m), yani itici başlangıç noktası kolun menzilinde kalır.
- Dönüştürücüler: `tools/convert_flatlab_books.py` (Book1-5) ve `tools/convert_flatlab_objects.py` (Magazine, Photo_Album, Painting, Cutting_Board; mesh'ler
  malzeme grubuna bölünür, texcoord [0,1]'e kaydırılır, tek katmanlı yüzeyler iki yönlü yazılır). Çıktı `thinobj/env/assets/{books,flatlab}/` (manifest.json + OBJ + PNG).
- Önizleme: `tools/preview_scene.py --all` -> `results/flatlab_preview/contact_sheet.png`.

## Bulunan ve düzeltilen sorunlar
1. **Kitap başlangıçta masa kenarından taşıyordu** (merkez-kenar mesafesi 3-9 cm, kitabın yarıçapı 6,6 cm'e kadar). Yerleştirme aralığı artık
   `d >= yarıçap + 5 mm` (test: `test_book_starts_fully_on_table`).
2. **Kol menzili**: itici başlangıç noktası `y = merkez - arka uzunluk - 2 cm` 0,13 m'ye düşünce `move_safe` başarısız (`fail:push`); 0,153'te başarılı.
   Kitap 0,034x0,042 m yarı boyuta küçültüldü ve `d + yarıçap <= 0,13` ile sınırlandı (60 tohumda en düşük başlangıç y = 0,150).
3. Painting2/3: resim yüzeyinin normali aşağı bakıyordu (MuJoCo arka yüzü çizmiyor) ve texcoord negatifti; iki yönlü yazma ve texcoord kaydırma ile çözüldü.
4. Magazine1: kapalı olmayan mesh için `inertia="shell"`.
5. `test_oracle_episode_succeeds` artık `overhang_mode=adaptive` kullanıyor: kitap sahnesinde `fixed` mod 2 mm kutuda tohum 0'da başarısız (19/20), `adaptive` 20/20.

## Başarı oranları (120 koşu = {kutu,disk} x {2,5,10 mm} x 20 tohum, adaptive; eski ortam = kutu + gürültü dokusu)
| algı | eski | FlatLab |
|---|---|---|
| oracle | 112 | 118 |
| noisy_depth | 112 | 116 |
| SGBM | 110 | 114 |
| FFS | 110 | 115 |
| SGBM + RGB maske (U-Net) | 104-108 | 115 |

Kalan hatalar: disk 2 mm tohum 7 ve 8 `pusher_passed_object` (eski ortamda da vardı); noisy/stereo'da `push_timeout`/`push_verify_failed`/`hold`.
Fark gürültü düzeyinde; yeni sahne başarıyı bozmuyor. Sonuçlar `results/flatlab/{oracle,noisy,sgbm,ffs,rgbseg}_n20.json`.

## Algı doğruluğu (kalınlık RMSE mm, 20 tohum, `results/flatlab/acc_*.json`)
Tüm kaynaklarda < 0,5 mm; şekil sınıflandırması 1,00.
| kaynak | kutu 2 / 5 / 10 mm | disk 2 / 5 / 10 mm |
|---|---|---|
| noisy_depth | 0,04 / 0,07 / 0,20 | 0,03 / 0,08 / 0,25 |
| SGBM | 0,18 / 0,23 / 0,34 | 0,22 / 0,30 / 0,44 |
| SGBM + RGB maske | 0,18 / 0,23 / 0,34 | 0,22 / 0,29 / 0,44 |
| FFS | 0,18 / 0,20 / 0,25 | 0,13 / 0,12 / 0,15 |

## RGB bölütleme (U-Net)
- Yeni sahnede yeniden eğitildi (`data/seg_flatlab`, 6676 kare; kare başına 1/8 adım; test IoU 0,961).
- **Genelleme deneyi** (`data/seg_pools`, `tools/retrain_seg_pools.sh`): eğitim = Book1-4, Magazine1-5, Photo_Album1-3 + diskler.
  Görülmemiş örnek = Book5, Magazine6, Photo_Album4. Görülmemiş sınıf = Painting1-4, Cutting_Board1-6.

| test seti (kutu) | IoU |
|---|---|
| görülen nesneler, yeni tohumlar | 0,952 |
| görülmemiş örnek | 0,941 |
| görülmemiş sınıf | 0,922 |

Varlık bazında en zayıf: Painting4 0,878, Painting2 0,901, Painting1 0,905.
- **Kapalı çevrim** (SGBM stereo, kutu, 2/5/10 mm, 20 tohum = 60 koşu/hücre; `tools/run_unseen_control.sh`):

| havuz | sim maske | RGB maske |
|---|---|---|
| görülen | 53/60 | 49/60 |
| görülmemiş örnek | 56/60 | 54/60 |
| görülmemiş sınıf | 51/60 | 46/60 |

RGB maske her havuzda 2-5 koşu kaybettiriyor; kayıp görülen nesnelerde de benzer (-4), yani maliyet çoğunlukla maske gürültüsünden, genelleme eksikliğinden
değil. n=60'ta farklar gürültü düzeyinde. Tohum 14 ve 18 (5 mm) maske türünden bağımsız `push_timeout`: konum SGBM için zor. Tohum 0 (2 mm) RGB maskede
her havuzda `fail:perception`.

## Oracle kontrol testi, sınıf bazında
Magazine, Photo_Album, Painting, Cutting_Board, Book: hepsi 60/60 (2/5/10 mm, 20 tohum). Oracle algıda görünüm rol oynamadığı ve çarpışma şekli kutu
olduğu için beklenen sonuç; genelleme kanıtı değildir.

## Faz 4 ile ilişki
`collect_failures.py`: train/val/test_seen yalnızca `seen` havuzundan, `test_unseen` yalnızca görülmemiş havuzlardan (örnek + sınıf) nesne alır; meta'ya `asset` yazılır.

## Sınırlar / yapılmadı
- Kumaş, şal, şort, etek, havlu (deforme olur), Mouse_Pad (90x40, en-boy 2,25), Keyboard (27 MB), Laptop, Clock, Plate, Box, Disk, Disk_Case, Chessboard, Pad dönüştürülmedi.
- Book6 tek mesh/farklı materyal yapısında; desteklenmiyor. Book7/8 denenmedi.
- Kalınlık yalnızca z ölçeği; kitap geometrisi gerçek kalınlıkta değil. Fizik tüm nesnelerde kutu.
- FFS ve noisy_depth ile görülmemiş havuzlar denenmedi; zor sahneler (parlama, ışık, odak) bu sahnede yeniden ölçülmedi.
- Logların İngilizceye çevrilmesi: konsol/hata metinleri çevrildi; kod yorumları ve `docs/` Türkçe kaldı.
