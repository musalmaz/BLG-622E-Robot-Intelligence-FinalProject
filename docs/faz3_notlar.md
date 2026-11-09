# Faz 3 notlari: algi (gurultulu derinlik)

Durum: `ablation.perception=noisy_depth` modu bitti ve kontrole bagli. Gercek RGB bolutleme ve stereo (Fast-FoundationStereo)
ile algi gecikmesi HENUZ YAPILMADI.

## Ne yapildi
- `thinobj/perception/depth.py`: simulasyon derinligi + segmentasyon -> stereo benzeri gurultu
  (sigma_z = z^2 / (f B) * sigma_d, sigma_d = `perception.sigma_disp_px`, varsayilan 0,25 px) -> masa duzlemi RANSAC ->
  nesne maskesi -> kalinlik (ust yuz yuksekligi, medyan), poz, boyut, sekil -> `ObjectState` (arayuz degismedi).
- `thinobj/control/fsm.py` `Ctx.state()`: `oracle | noisy_depth` ayrimi. Kontrol primitifleri artik `oracle_state` yerine `ctx.state()` cagirir.
- `eval_perception.py`: algi hatasini oracle'a gore olcer (RQ1). `configs/oracle.yaml`: yan algi kamerasi, `env.camera_obs=false`.
- Itme (`primitives.slide`) algi modunda "it-bak" dongusune gecti (asagida). Oracle modu degismedi.

## Algi dogrulugu (RQ1), 20 tohum, yan kamera, sigma_d = 0,25 px
Kalinlik hatasi oracle'a gore (mm), `results/faz3/algi_yan_kamera_sigma0.25.json`:

| nesne | kalinlik RMSE | en kotu |
|---|---|---|
| kutu 2 / 5 / 10 mm | 0,03 / 0,10 / 0,31 | 0,05 / 0,15 / 0,45 |
| disk 2 / 5 / 10 mm | 0,03 / 0,08 / 0,25 | 0,05 / 0,13 / 0,36 |

Yol haritasi olcutu (kalinlik hatasi ~1 mm altinda) saglandi. Sekil siniflandirma %100.
Konum hatasi kutuda ~1 mm, diskte 2,5-5 mm (yan yuz piksellerinin maskeye girmesi; dogrulanmadi). Masa kenari mesafesi RMSE 0,1-0,25 mm.
Eski (on-ust) kamerada, sigma_d = 0,5 px: kalinlik RMSE 0,2-0,4 mm (`algi_eski_kamera_sigma*.json`).
SINIRLAR: maske simulasyon segmentasyonundan; gurultu modeli gercek stereo degil; masa kenari ve yuksekligi kalibrasyondan bilinir.

## Basari: oracle vs noisy_depth (20 tohum, ayni tohumlar, adaptive)
`results/faz3/oracle_n20_v2.json`, `results/faz3/noisy_n20_v2.json`:

| nesne | oracle | noisy_depth |
|---|---|---|
| kutu 2 mm | 20/20 | 18/20 |
| disk 2 mm | 18/20 | 19/20 |
| kutu 5 mm | 19/20 | 19/20 |
| disk 5 mm | 20/20 | 20/20 |
| kutu 10 mm | 15/20 | 16/20 |
| disk 10 mm | 20/20 | 20/20 |
| toplam | 112/120 | 112/120 |

Farklar 20 tohumda gurultu duzeyinde. noisy_depth hatalari: 3 hold, 3 push_verify_failed, 2 push_timeout.
Kutu 10 mm'nin her iki sistemde zayif kalmasi `docs/faz2_notlar.md` sonundaki kutu yaw gozlemiyle uyumlu.
Daha once koşulan ilk oracle karsilastirmasi (93/120) guvenilmez cikti (yapilandirma degismeden once); atildi.

## Ogrenilenler (sirayla karsilasilan sorunlar)
1. **Render onbellegi**: `env.reset()` her bolumde MuJoCo modelini yeniden yukler. Eski sim'e bagli render baglami ikinci bolumden itibaren
   cop derinlik/segmentasyon uretti (robosuite `sim.render` ile belirlenimsiz gorundu). Cozum: algi icin ayri `mujoco.Renderer`,
   model degisince yeniden kurulur (`depth._renderer`). Segmentasyon: kanal 0 = geom id, kanal 1 = tip (geom = 5); maske nesne govdesinin tum geom'larindan.
2. **Yerlesme**: reset hemen sonrasi nesne yerlesmemis; olcum 0,5 mm yanlis kalinlik verir. Algi once ~15-20 adim bekler.
3. **Kapanma**: itme sirasinda kol nesneyi kameradan kapatir. On-ust kamerada nesne gorunurlugu en kotu %0 (maske 2300 -> <150 piksel);
   -x yanindan bakista ortalama %97, en kotu %81 (on-ust: ort. %43; ustten %30; -y %53; +x %82). Kapali kare olcumleri
   konumu +y'ye kaydirir ve sekli yanlis siniflar. Kamera `configs/oracle.yaml`da `stereo_pos: [-0.55, 0.20, 1.10]`.
   Kapanma kontrolu (`Ctx.state`): maske ilk gorunurlugun >= %90'i ise yeni olcum kabul, degilse son tahmin.
4. **Kor takip calismadi**: "nesne iticiyle birlikte ilerler" kestirimi itme sirasinda ~2-2,7 cm saptı (nesne doner, yaw eski kalir; ince nesne
   iticinin gerisinde kalir). `pushing=True` yolu kodda duruyor ama algi modunda kullanilmiyor.
5. **Itici-nesne etkilesimi kalinliga bagli** (oracle ile olculdu): kalin nesnede (>= 5 mm) itme sirasinda nesne merkezi - itici y ~ back_extent + 8,7 mm
   (itici kenara temas eder); 2 mm'de ~0,5-0,9 cm (sd ~5 mm; itici ince nesneyi ustten surtunerek tasir). Nesne iticiyi baslangicta ~3-4 cm gecikmeyle yakalar.
   Komut (`y_cmd`) temasta olculen itici konumunun 2-3 cm onune gecer; durma kosulu olculen konuma baglanmali.
6. **It-bak** (`primitives.slide`, algi modunda): temiz goruntuden kalan tasma (hedef - mevcut) olculur; itici
   `nesne y + push_gain * kalan - takip ofseti`ne kadar ilerler (en az `push_min_travel`), sonra yukari-geri cekilir, temiz olcum alinir
   (`Ctx.fresh`), tasma >= `verify_frac * hedef` degilse yeniden itilir (`push_retries` = 4'e kadar).
   Ilk surumde sabit 3,6 cm ofset kucuk nesnelerde temas noktasinin gerisinde kaldi (kutu 5 mm 5/6 -> 2/6); ofset `back_extent + temas payi` yapildi.
7. Ters yon: bu sistemde algi hatasi basariyi sinirlamiyor; asil sinir itme/kavrama (oracle da 112/120).

## Yeni ayarlar
`perception.{sigma_disp_px, dropout, refresh_every, push_contact_gap, width, height}`,
`control.{push_retries, verify_frac, push_gain, push_min_travel, push_follow_offset_thin, thin_threshold}`, `env.camera_obs`.
`perception.refresh_every` ve `Ctx.state(pushing=True)` oracle disi modda artik itme dongusunde kullanilmiyor (it-bak oncesi tasarimdan kaldi).

## Acik isler
- Algi gecikmesini olcup yapay ekle; sigma_d ve dropout taramasi.
- Gercek RGB bolutleme (simulasyon maskesi yerine) ve stereo (Fast-FoundationStereo, 4 GB VRAM) denemesi.
- Disk konum hatasi (yan yuz) ve kutu yaw gozlemi (Faz 2 notlari).
- Algi icin birim testi yok (`eval_perception.py` ile olculuyor).
