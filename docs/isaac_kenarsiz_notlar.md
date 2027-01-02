# Kenara çekmenin mümkün olmadığı sahneler

Tarih: 2027-01-02. Kod: `isaac/edgeless.py` (sahneler), `tools/run_edgeless.sh ours|pinch|pi05`, `tools/summarize_edgeless.py`. Sonuçlar: `results/isaac/edgeless/` (`summary.txt` bölüm bölüm).

## Düzen
5 düz FlatLab nesnesi (Book1, Box1, Disk4, Magazine2, Mouse_Pad1), 5 mm kalınlık, sahne başına nesne başına **bir** deneme; iki sistemde aynı nesne, tohum ve "pick up the …" komutu.

| sahne | ne değişti |
|---|---|
| `wall` | robota yakın kenarda 6 cm duvar |
| `closed` | üç kenarda 6 cm duvar |
| `far` | nesne yakın kenardan 20–24 cm uzakta |
| `tray` | nesne sabit bir SimReady tepsisinin içinde (`utensil_servingTray_plastic_a01`, kenar yüksekliği 3 cm) |

Başarı: nesnenin en alt noktası bölümün herhangi bir anında masanın 1 cm (tepside: tepsi kenarının) üstüne çıktı.

## Sonuç

| sahne | kenara itme (bugünkü sistem) | iki yandan kavrama (A, zorla seçildi) | π0.5-DROID |
|---|---|---|---|
| wall | 0/5 | 1/5 | 1/5 |
| closed | 0/5 | 1/5 | 1/5 |
| far | 3/5 | 0/5 | 2/5 |
| tray | 1/4 | 2/4 | 0/4 |
| toplam | 4/19 | 4/19 | 4/19 |
| 2 s tutulan | 4 | 4 | 1 |

- Tepside Mouse_Pad1 üç sütundan da çıkarıldı: π0.5 bölümünde simülatör nesneyi 15 m yukarı fırlattı. A bu nesneyi almıştı.
- π0.5'in `closed` başarısı 1,2 cm ile çizginin hemen üstünde.
- Açık masada aynı nesnelerde bugünkü sistem 5/5, π0.5 1/5 idi.

## Bulgular
1. **Kenara itme duvarı tanımıyor.** Duvarlı 10 bölümün 5'inde dikey kuvvet 120 N sınırını aştı (en çok 324 N), bölüm güvenlik durdurmasıyla bitti.
2. **A becerisi gerçek robot kipinde masaya değdiğini anlamıyordu:** `pinch_descend` temas bilgisini simülatörden okuyordu, kör kipte yanıt "bilinmiyor" oluyordu. Bu hâliyle 20 bölümde 0 başarı, duvar ve tepside 10 bölümde güvenlik durdurması. Artık robotun kuvvet kestirimiyle anlıyor; 120 N aşan bölüm kalmadı. Eski A testinin tek tohumluk tekrarında denenen 6 kavramanın 6'sı başarılı (yalnız simülatör temasını kullanan kip; yeni kipin açık masa testi yapılmadı).
3. **A'nın kalınlık sınırı (7 mm) bu denemede kapatıldı** (`--pinch-h-min 0`). Varsayılan sistemde sınır duruyor, A 5 mm'de kendiliğinden seçilmiyor.
4. A'nın kalan hataları: duvarlarda Box1, Magazine2, Mouse_Pad1 üçer denemede ıskalandı (nedeni bilinmiyor; aynı nesneler tepside alındı), Book1 duvarlarda ve uzakta tutucuya göre geniş, uzak sahnede 4 nesneye erişilemedi, tepside Disk4'ün maskesi yanlış (VLM tepsiyi seçti).
5. Uzak sahnede kenara itmenin iki hatası da erişim.

## Sınırlar
Nesne başına tek deneme, 5 nesne; sistemler arası fark için yeterli değil. A, π0.5 ve itme sonuçlarının en iyisini toplamak ölçülmüş bir sistem değildir. Robot elleri farklı (Panda eli ve Robotiq 2F-85).
