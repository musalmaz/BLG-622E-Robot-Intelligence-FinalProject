# Faz 3 notlari: algi (gurultulu derinlik)

Durum: `ablation.perception=noisy_depth` ve `stereo` (SGBM + Fast-FoundationStereo) modlari bitti ve kontrole bagli.
Gercek RGB bolutleme (maske hala simulasyondan) ve algi gecikmesi HENUZ YAPILMADI.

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

## Stereo (gercek sol/sag RGB cifti)
`ablation.perception=stereo`; yontem `perception.stereo_method=sgbm|ffs`. Derinlik sol kamera ekseninde `f B / disparite`; geri kalan
hat (RANSAC, kalinlik, poz) noisy_depth ile ayni. Maske hala simulasyon segmentasyonundan. Kod: `thinobj/perception/stereo.py`, `ffs_server.py`.
- **Geometri**: `stereo_left/right` ayni donusum, baseline kamera x ekseni boyunca (12 cm) -> rektifiye cift; f = 579 px (640x480, fovy 45).
  SGBM derinligi simulasyon derinligiyle ortanca 0,2 mm uyustu.
- **Doku sart**: nesneler duz renkliyken SGBM nesne ust yuzunde ozellik bulamayip disparitiyi masadan enterpole etti: kalinlik 1-3 mm dusuk
  (RMSE 1,1-3,3 mm). `env.thin.object_texture=true` (gorsel geom'a 64x64 gurultu dokusu; carpisma/kutle/surtunme ayni) ile 0,14-0,39 mm'ye indi.
  Ilk deneme 512x512 dokuydu; 6 cm'lik yuzde texel ~0,1 mm oldugu icin kamera cozunurlugunde ortalamasi gri cikti -> 64x64 (texel ~1 mm).
  `configs/oracle.yaml`: `table_texture: true`. Not: nesne dokusu masaya cok benziyor; RGB bolutlemede nesneyi masadan ayiran bir gorunum gerekecek.
- **SGBM ayari**: blok 3 > 5 (RMSE 0,13-0,5 vs 0,36-0,5 mm); `hh` modu kotu; erozyon 2-3 px yeterli. Varsayilan: `stereo_block=3`, mod `3way`.
- **Fast-FoundationStereo** (NVlabs, CVPR 2026): `third_party/Fast-FoundationStereo` (git'te YOK, `.gitignore`), agirlik `weights/23-36-37` (71 MB, Google Drive).
  Ayri conda ortami `ffs` (Python 3.12, torch 2.6.0+cu124; robosuite_env bozulmasin diye). Sunucu surec + boru protokolu (`ffs_server.py`).
  Kurulum: `conda create -n ffs python=3.12`; `~/miniconda3/envs/ffs/bin/pip install torch==2.6.0 torchvision==0.21.0 xformers --index-url https://download.pytorch.org/whl/cu124`;
  `pip install timm einops omegaconf scipy scikit-image opencv-contrib-python imageio pyyaml numpy gdown`; depo `git clone https://github.com/NVlabs/Fast-FoundationStereo`;
  agirlik klasoru `https://drive.google.com/drive/folders/1HuTt7UIp7gQsMiDvJwVuWmKpvFzIIMap` icinden `23-36-37/{cfg.yaml,model_best_bp2_serialize.pth}` (`gdown`).
  `.pth` pickle bicimli (`weights_only=False`); resmi NVlabs kaynagindan oldugu icin kabul edildi.
  Cikarim 640x480, 8 iterasyon: ~195 ms (SGBM ~40 ms), ilk cagri 6 s (yukleme). Piksellerin %100'unde gecerli disparite (SGBM: %62).
  Tepe GPU bellegi OLCULMEDI (README 650 MB diyor; is bitince nvidia-smi 288 MiB). 4 GB'a sigdi.
- **Algi dogrulugu** (20 tohum, kalinlik RMSE mm; `results/faz3/algi_stereo_{sgbm,ffs}.json`):

| yontem | 2 mm | 5 mm | 10 mm | sekil dogrulugu (kutu) |
|---|---|---|---|---|
| noisy_depth (sigma_d 0,25 px) | 0,03 | 0,08-0,10 | 0,25-0,31 | %100 |
| SGBM (blok 3) | 0,14-0,15 | 0,25-0,27 | 0,35-0,39 | %100 / %100 / %70 (2/5/10 mm) |
| Fast-FoundationStereo | 0,27-0,32 | 0,12-0,30 | 0,20-0,35 | %30 / %85 / %85 |

  Ikisi de ~1 mm olcutunun cok altinda. FFS kenarlari daha yumusak buluyor: konum hatasi biraz buyuk, kutu 2 mm'de sekil siniflandirma %30.
  Kalinlik hatasi her yontemde eksi yonlu (-0,1..-0,4 mm) ve kalinlikla artiyor.
- **Basari** (20 tohum, ayni tohumlar, adaptive; `results/faz3/stereo_{sgbm,ffs}_n20.json`):

| nesne | oracle | noisy_depth | stereo SGBM | stereo FFS |
|---|---|---|---|---|
| kutu 2 mm | 20 | 18 | 17 | 19 |
| disk 2 mm | 18 | 19 | 19 | 18 |
| kutu 5 mm | 19 | 19 | 19 | 17 |
| disk 5 mm | 20 | 20 | 20 | 20 |
| kutu 10 mm | 15 | 16 | 15 | 16 |
| disk 10 mm | 20 | 20 | 20 | 20 |
| toplam /120 | 112 | 112 | 110 | 110 |

  Farklar 20 tohumda gurultu duzeyinde. Bu sahne kolay (dokulu masa ve nesne, iyi aydinlatma); FFS'nin SGBM'e ustunlugu dokusuz/zor sahnede beklenir ama
  OLCULMEDI. SGBM hata modlari: 4 hold, 2 push_verify_failed, 2 push_timeout, 1 insert, 1 push. FFS: 4 hold, 3 push_timeout, 3 push_verify_failed.

## Dokusuz nesne (stereo icin zor durum): SGBM vs Fast-FoundationStereo
`env.thin.object_texture=false` (nesne duz renk; masa dokulu kalir). Sonuclar: `results/faz3/algi_{sgbm,ffs}_dokusuz.json`, `stereo_{sgbm,ffs}_dokusuz_n10.json`.
- **Kalinlik RMSE (12 tohum, mm)**: SGBM 1,0-1,2 / 1,9-2,0 / 2,0-2,6 (2/5/10 mm; olcutu ~1 mm asiyor);
  FFS 0,74-0,82 / 0,41-0,43 / 0,35-0,42 (olcutun altinda; 2 mm en zayifi). SGBM nesne ustunde ve masada yatay serit hatasi yapiyor (viz_stereo goruntusu).
- **Basari (10 tohum, adaptive, tohum 0-9)**:

| nesne | SGBM | FFS |
|---|---|---|
| kutu 2 mm | 10 | 10 |
| disk 2 mm | 8 | 10 |
| kutu 5 mm | 6 | 10 |
| disk 5 mm | 0 | 10 |
| kutu 10 mm | 10 | 10 |
| disk 10 mm | 10 | 10 |
| toplam /60 | 44 | 60 |

  SGBM hatalari: 12 push_timeout, 2 hold, 2 push_verify_failed; FFS'te hata yok. Nedeni dogrulanmadi: SGBM kalinlik/konumu yanlis olcunce
  it-bak dongusu hedefe varamiyor olabilir. Her biri yalniz 10 tohum; oracle ile dogrudan karsilastirma yok (oracle 20 tohumla 112/120). Dokulu nesneyle fark yoktu (110 vs 110).
- **GPU bellegi**: bir FFS sunucusu ~1 GB tutuyor (nvidia-smi, 1004 MiB). Iki kontrol kosusu birlikte calisirken toplam 3,5/4 GB doldu ve ucuncu bir sunucu
  `CUDA out of memory` verdi. Ayni anda yalniz BIR FFS sureci calistirin (`run_oracle`, `viz_*`, `eval_perception` hepsi kendi sunucusunu acar).
- **Gorsellestirme**: `viz_stereo.py` (tek sahne: sol/sag RGB, gercek derinlik, SGBM ve FFS derinlik hata haritalari, kalinlik tahmini; `--no-object-texture`),
  `viz_perception.py --source noisy|sgbm|ffs` (bolum boyunca mp4/PNG). Robosuite'un canli penceresi (`run_oracle.py --live`) algi renderer'i ile birlikte denenmedi.

## Zor stereo sahneleri (kutu, 12 tohum, kalinlik RMSE mm; `eval_perception.py --light/--cam-noise/--glare/--blur`, `results/faz3/zor/`)
Bozulmalar sol/sag RGB cifti uzerinde (`degrade_pair`, depth.py); fizik ve nesne dokusu ayni. `light`=isik carpani, `cam_noise`=8-bit seviye.

| Sahne | SGBM 2/5/10 mm | FFS 2/5/10 mm |
|---|---|---|
| temel (dokulu masa) | 0.14 / 0.27 / 0.41 | 0.33 / 0.32 / 0.36 |
| masa dokusuz | 0.34 / 0.47 / 0.64 | 0.16 / 0.11 / 0.18 |
| az isik (x0.25) | 0.28 / 0.39 / 0.48 | 0.30 / 0.26 / 0.25 |
| kamera gurultusu 8 | 0.25 / 0.23 / 0.45 | 0.35 / 0.32 / 0.42 |
| az isik + gurultu 6 | 0.68 / 0.62 / 1.43 | 0.76 / 0.49 / 0.72 |
| odak disi (sigma 2 px) | 0.27 / 0.42 / 0.62 | 0.33 / 0.18 / 0.41 |

Parlama (nesne ustunde doymus leke, sol/sag farkli yerde), kutu 5 mm, 12 tohum: SGBM siddet 0.1 -> RMSE 0.29 (red 0/12), 0.2 -> 1.13 (red 1/12), 0.3 -> 1.02 (red 9/12);
FFS 0.1 -> 0.28, 0.2 -> 0.29, 0.3 -> 0.37 (red 0/12). Siddet 0.5-1.0'da (nesnenin buyuk kismi doymus) ilk filtreyle ikisi de olcemiyordu; yeni filtreyle yeniden olculmedi.
- Ilk surumde parlama SGBM'de metre mertebesinde hata uretiyordu (cop derinlik gecerlilik testinden geciyordu). Duzeltme (`saturated`, depth.py): nesne ve 6 px cevresindeki
  doymus pikseller (>=250; sag goruntudeki doygunluk simulasyon disparitesiyle sola kaydirilir) +3 px genisletilip gecersiz sayilir; nesne piksellerinin %50'sinden azi gecerliyse
  `PerceptionError`. Ilk denemelerim iki hataliydi: (1) tum goruntude doymus dokusuz masa nesneyi yutuyordu (0/60 basari), (2) sag goruntude sol maskenin ayni piksel konumuna bakmak yanlis (disparite).
- Ilk olcum alinamazsa `Ctx.state` 5 kez yeniden dener, olmazsa bolum `fail:perception` ile biter (onceden `PerceptionError` ile cokuyordu).
- Parlama modeli basit (gauss leke); gercek yansima nesne yuzeyine ve isik yonune baglidir. Kutu 10 mm sekil dogrulugu temel sahnede bile SGBM'de 0.58 (kaynagi incelenmedi).
- FFS masa dokusuz sahnede dokulu masadan daha iyi cikti (0.11-0.18 vs 0.32-0.36); nedeni dogrulanmadi.

Kontrol basarisi (adaptive, 10 tohum, 6 nesne = /60; `results/faz3/zor/ctrl_*.json`; dokulu masa/nesne temel sahnede ~110/120 = %92):

| Sahne | SGBM | FFS |
|---|---|---|
| masa dokusuz (nesne dokulu) | 58/60 | 57/60 |
| az isik x0.25 + kamera gurultusu 6 | 54/60 | 54/60 |
| parlama 0.2 | 33/60 | 58/60 |

Parlama 0.2'de SGBM'in dusmesi algi tablosuyla tutarli (RMSE 1.13 mm); basarisizlik nedenleri tek tek incelenmedi. Her hucre 10 tohum, farklar kaba.

## Canli izleme
`run_live.py`: MuJoCo viewer penceresi (`launch_passive`) + OpenCV algi paneli (yesil=gercek, sari=kontrol, `--raw` kirmizi=ham algi). Tuslar q/ESC, bosluk, n.
Parlama/isik/gurultu yalniz algi cifti uzerinde oldugu icin canli pencerede gorunmez; gormek icin `viz_stereo.py --glare 0.2` (veya `--light`, `--cam-noise`, `--blur`).
`run_oracle.py --live` dongude `env.render()` cagirmadigi icin pencere bos kalir; robosuite'un kendi penceresi (GLFW) algi renderer'iyla ayni surecte GLX `BadAccess` ile coktu, bu yuzden viewer ayri.
Test: `--perception noisy_depth` bir bolum calisti (basari). Pencerelerin gorunumu ve sgbm/ffs modlari canli denenmedi.

## sigma_d ve dropout taramasi (noisy_depth; `results/faz3/sweep/`)
Algi (kutu, 15 tohum, kalinlik RMSE mm, 2/5/10 mm nesne):

| sigma_d (px) | dropout 0 | dropout 0.3 | dropout 0.6 |
|---|---|---|---|
| 0.25 | 0.03 / 0.11 / 0.32 | 0.03 / 0.10 / 0.34 | 0.05 / 0.12 / 0.33 |
| 0.5 | 0.07 / 0.16 / 0.57 | 0.08 / 0.14 / 0.59 | 0.11 / 0.19 / 0.57 |
| 1.0 | 0.36 / 0.29 / 0.82 | 0.30 / 0.29 / 0.77 | 0.35 / 0.48 / 1.01 |
| 2.0 | 1.54 / 0.87 / 1.31 | 1.36 / 1.40 / 1.26 | 1.23 / 1.67 / 1.51 |
| 4.0 | 2.70 / 2.55 / 2.85 | 2.66 / 2.32 / 2.89 | 3.15 / 3.40 / 2.51 |

Rastgele dropout neredeyse etkisiz (kalan pikseller medyani koruyor); kalinlik hatasini sigma_d belirliyor. Gercek dropout rastgele degil (yansima, kenar, dokusuz bolge), bu model onu temsil etmez.

Kontrol basarisi (adaptive, dropout 0.3, 10 tohum x 6 nesne = /60): sigma 0.25 ~%93 (112/120, dropout 0) | sigma 1.0: 56/60 | sigma 2.0: 40/60 | sigma 4.0: 20/60.
Basarisizliklarin dagilimi: sigma 1.0'da 4 (hold 2, push_verify_failed 1, close 1); sigma 2.0'da 20 (push_verify_failed 12); sigma 4.0'da 40 (push_verify_failed 32).
`push_verify_failed` sigma ile baskin hale geliyor; muhtemel neden olculen kalinlik/asili uzunluk hatasinin dogrulama esigini (`verify_frac` x hedef) tutturamamasi, ama dogrulanmadi.
Kalinlik RMSE ~1 mm (2 mm nesne icin %50) civarinda kontrol belirgin bozuluyor.
Algi gecikmesi MODELLENMEDI (olcum anlik; it-bak dongusu hareketsiz noktada olctugu icin gecikmenin etkisi ayri tasarim ister).

## Gercek RGB bolutleme (`perception.mask_source=rgb`)
Simulasyon maskesi yerine sol kamera RGB'sinden egitilmis kucuk U-Net (`thinobj/perception/segnet.py`, ~0.5 M parametre, ROI 352x256 kirpimi).
Nesne dokusu masaya benzedigi icin klasik renk/doku ayirimi denenmedi; ag egitimi tercih edildi.
- **Veri** (`collect_seg_data.py`): oracle bolumleri, her 8 adimda bir kare (kol kapatmasi ve kaldirma dahil), etiket = simulasyon nesne maskesi. 6 nesne (kutu/disk x 2/5/10 mm);
  train 16 bolum/nesne (4303 kare, tohum 1000+), val 4 (1113 kare, 5000+), test 4 (1004 kare, 9000+): tohum araliklari ayrik. Sahne sabit (ayni masa/isik/kamera): ag yalniz bu sahne icin.
- **Egitim** (`train_seg.py`): BCE+Dice, parlaklik/kontrast/gurultu artirma, 25 epoch, RTX 3050 Ti'de ~25 dk. Agirliklar `data/seg/segnet.pt` (`.gitignore`'da; veri ve agirlik repoda YOK:
  `python collect_seg_data.py --split train|val|test` x3 paralel surec, sonra `python train_seg.py --epochs 25`).
- **Test IoU** (`eval_seg.py`, gorulmemis tohumlar): ortalama 0.948, medyan 0.981; nesneye gore 0.926-0.971. Maske <300 px (cok kapali) yalniz 2 kare, IoU 0.47; 300-800 px: 0.887; >=800 px: 0.959.
- **Algi** (`eval_perception.py --mask rgb`, 20 tohum): kalinlik RMSE ve konum hatasi sim maskesiyle ayni (fark <=0.01 mm kalinlik, ~0.1 mm konum; `results/faz3/rgbseg/acc_*.json`).
- **Kontrol** (adaptive, 20 tohum x 6 nesne = /120, ayni tohumlar):

| | sim maske | RGB maske |
|---|---|---|
| noisy_depth | 112 | 104 |
| SGBM | 110 | 107 |
| FFS | 110 | 108 |

  RGB maskede basarisizlik dagilimi (noisy/sgbm/ffs): hold 5/2/5, push_timeout 4/2/3, push_verify_failed 2/4/2, close 3/2/1; ayrica sgbm'de 1 `fail:perception`, 1 `fail:push`, noisy ve ffs'de 1 `safety:robot_table_force`.
  Dusus 2-8 bolum; her hucre icin binom hatasi ~±3 bolum, yani fark sinirda ve nedeni incelenmedi. Maske hatasinin itme sirasindaki kapanma karelerinde artmasi olasi bir aday ama dogrulanmadi.
- **Kisit**: yalniz egitim sahnesinde gecerli; zor sahnelerde (az isik, parlama) test edilmedi ve ag bu kosullarla egitilmedi. Yeni nesne rengi/sekli icin yeniden egitim gerekir.
- **Hata**: ilk kontrol kosusu `segid2output` IndexError ile coktu (MuJoCo segmentasyon render'i torch/CUDA ile ayni surecte cop deger dondurdu). RGB modunda sim segmentasyonu artik hic render edilmiyor; sonrasinda cokme olmadi.

## Yeni ayarlar
`perception.{mask_source, light, cam_noise, glare, blur_px, sigma_disp_px, dropout, refresh_every, push_contact_gap, stereo_method, stereo_block, stereo_mode, width, height}`, `env.thin.object_texture`,
`control.{push_retries, verify_frac, push_gain, push_min_travel, push_follow_offset_thin, thin_threshold}`, `env.camera_obs`.
`perception.refresh_every` ve `Ctx.state(pushing=True)` oracle disi modda artik itme dongusunde kullanilmiyor (it-bak oncesi tasarimdan kaldi).

## Acik isler
- Algi gecikmesini olcup yapay ekle (sigma_d/dropout taramasi yapildi).
- RGB bolutleme zor sahnelere (isik/parlama) dayaniklilik. FFS hiz-dogruluk dengesi (valid_iters, olcek, kucuk model).
- Disk konum hatasi (yan yuz) ve kutu yaw gozlemi (Faz 2 notlari).
- Algi icin birim testi yok (`eval_perception.py` ile olculuyor).
