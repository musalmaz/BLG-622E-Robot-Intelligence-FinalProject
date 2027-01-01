# Yalnızca kamerayla algı: gerçek robota hazır, simülasyonda doğrulanan sistem (2026-12-26)

**Hedef:** Karar verirken yalnızca gerçek robotta bulunan bilgi kullanılacak (stereo kamera, eklem açıları, kıskaç açıklığı, kuvvet). Simülatörün gerçek değerleri yalnızca puanlamada kullanılacak. Gerçek robot yok; sistem "gerçek robotta çalışıyor" diye sunulmaz.

## Yapı
| bilgi | önceki kaynak | yeni kaynak |
|---|---|---|
| nesne maskesi | simülatör segmentasyonu | ilk karede Grounding DINO tiny + SAM 2.1 small, sonraki karelerde SAM 2 video takibi |
| kalemlik var mı | simülatör nesne adı | Grounding DINO "mug/cup" + kupa çevresinde büyütülmüş ikinci bakış |
| kumaş mı, sert mi | simülatör malzeme etiketi | Qwen3-VL-4B'ye (Robometer ağırlıkları, CPU) A/B sorusu; 4 mm'den yüksek nesne kumaş sayılmaz |
| tabak mı | siluet stereo kenar yüksekliği | aynı |
| ikinci deneme kararı (nesne hâlâ masada mı) | gerçek konum | kamera maskesinin masa üzerindeki izi |
| kaldırdım mı | gerçek yükseklik | kıskaç açıklığı + el yüksekliği |
| temas ve güvenlik | masa / nesne ayrı kuvvet | tek toplam kuvvet |

- Kod: `tools/vision_front.py`, `tools/vision_server.py` (port 18765), `isaac/vision_client.py`, `isaac/run_e2e.py --vision`.
- Eşleştirilmiş test: `tools/run_e2e_vision.sh`, özet: `tools/summarize_vision.py <klasör>`. 268 bölüm: kalem 50, tabak 25, kumaş 25, 84 sert nesne × {2, 7 mm}.

## Testler (kamera / simülatör maskesi)
Her test yeni tohumlarla yapıldı. Düzeltmeler bir önceki testin hatalarına bakılarak yazıldı; o testin tohumları sonra yalnızca geliştirme için kullanıldı.

| test | sonuç | ana hata |
|---|---|---|
| v1 (tohum 980000) | 94 / 204 (221 çift, yarım kaldı) | bölüm ortasında robot eli "kupa" sanıldı |
| v2 | 191 / 246 (268) | eli/dirseği nesne sanma; ince sert nesneye "kumaş" deme |
| v3 (981000) | 226 / 247 (268), yalnız kamera 6, yalnız simülatör 27, p < 0,001 | aşağıda |
| v4 (982000) | **234 / 237** (268), yalnız kamera 12, yalnız simülatör 15, p = 0,70 | 2 mm'de kenardan düşme ve masa kuvveti (iki kolda da); sınıf hataları (7) |
| v5 (985000–985009, yeni fizik) | **386 / 384** (436), yalnız kamera 26, yalnız simülatör 24, p = 0,89 | kenardan düşme (iki kolda da); kalem 41 / 47 |

v4 ayrıntısı (kamera / simülatör): kumaş 24/24 (25), kalem 48/49 (50), tabak 23/24 (25), sert 2 mm 69/68 (84), sert 7 mm 70/72 (84).
- Fark −1,1 puan, yaklaşık %95 aralık −4,9 ile +2,7 puan: anlamlı fark yok, ama eşitlik de kanıtlanmış değil.
- Sert nesnelerde her test tek yerleşim tohumu kullanıyor (84 nesne aynı konumda), bu yüzden testler arası karşılaştırma yanıltıcı olabilir. Simülatör maskesiyle v3'te 159/168, v4'te 140/168.
  - Kol kodu ayrımı (`ablation_arm`, simülatör maskesi): tohum 982000'de eski kod 145, yeni kod 140 ve 143 (tekrar); p = 0,33 ve 0,79. Tohum 981000'de eski 159, yeni 156; p = 0,38. Düşüşün çoğu yerleşimden. Üç karşılaştırmada da yeni kod 2–5 bölüm geride, ama hiçbiri anlamlı değil.

### v5 ayrıntısı (kamera / simülatör)
Kamera kolu kararlarını robotun algılayıcılarıyla veriyor, simülatör kolu gerçek durumla. Sert nesnelerde 84 nesne × 2 yerleşim.
- Kumaş 25/25 (25), tabak 25/25 (25), sert 2 mm 148/141 (168), sert 7 mm 147/146 (168), kalem 41/47 (50; p = 0,11).
- Fark +0,5 puan, yaklaşık %95 aralık −2,7 ile +3,6 puan.
- **Başarı kararı:** 436 bölümün 433'ünde gerçekle aynı. Bir kalemde robot yanlışlıkla "kaldırdım" dedi; iki başarısız bölümde karar kaydı yok (biri nesne bulunamadı, biri `believed` alanı eksik kalan kod hatası, düzeltildi).
- **Sınıf:** 23 yanlış; 17'si 2 mm'lik sert nesneye "kumaş" demek. Bu 17'nin 16'sı yine başarılı (önce kumaş kavrama denenip sonra kenar becerisine geçiliyor).
- **Kalem hataları ve düzeltmeleri (985000–985009 artık geliştirme verisi):**
  - Kalemin ucu avuca çarpıyordu: izin verilen kavrama derinliği 50 mm, avuç TCP'nin 45 mm üstünde. İki kolda da 100–120 N; kamera kolunda 120 N sınırı üç bölümü durdurdu. Derinlik 35 mm'ye indi, inerken 15 N temas görülürse el 4 mm geri çekilip orada kapanıyor.
  - İki sahnede robot ayağının beyaz şeridi "kalem" sanıldı. Kalemin en az %10'u kupanın kutusunda olmalı (kayıtlı 83 sahnede gerçek kalemlerde en az %40).
  - Suluboya kaleminin açık renkli ucu maskeye girmiyordu (5 cm'ye kadar kısa). SAM'e kutu kalem ekseni boyunca uzatılarak yeniden soruluyor; ucu 4 px'ten fazla kısa kalan sahne 5 → 0 (83).

### v3'ün hataları ve düzeltmeleri
- **Kaybolan nesne:** beyaz tabak beyaz elin altında algılanmadı, takip eski yerindeki boş masayı nesne diye verdi. Önceki kutunun yakınında arama yerine SAM 2 video takibi kondu. Kayıtlı 128 karede örtüşmesi 0,8'in altında kalan yok; ayrı 72 karede hata 10'dan 3'e indi. Kalan 3'ünde nesne masadan düşmüştü ve model bazen boş masayı takip etti.
- **Baskıdaki kupa:** kutunun üstündeki resim kalemlik sanıldı. Kitap, kutu, dergi gibi bir nesnenin içinde kalan kupa sayılmıyor (84 kalem sahnesinde kayıp yok, diğer 251 sahnede yanlış alarm 3'ten 0'a).
- **Kumaş / sert:** VLM 2 mm'ye ezilmiş 84 sert nesnenin 8'ine kumaş dedi, 25 kumaşın 2'sine sert dedi. Tahmin artık kesin karar değil: şüphede önce kumaş kavrama denenir, başarısız olursa ve nesne masadaysa kenar becerisi denenir.
- **Kolun takılması (görmeden bağımsız, iki kolda da 25 tabağın 7'si):** uzanmış kol hedefin 7–17 mm altında durup "ulaşılamıyor" sayılıyordu. Eve düz çizgiyle dönerken 4. eklem sınırına dayanıp masaya basıyordu.
  - Takılınca eklem komutu biriktiriliyor (`skill_c.move(trim=True)`); denemeler arasında eklem uzayında eve dönülüyor.
  - Aynı tohumlarda tabak 18/25 idi, düzeltmelerle kamerayla 29/29 (geliştirme verisi).

### v4'ten sonraki değişiklikler (v5'te var)
- **Başarı kararı robotta** (`skill_c.SENSORS`, `--vision` ile açılır): kıskaç açık kaldı mı (parmak arasında bir şey var mı), el kapandığı yerden 4 cm yükseldi mi, tutuş süresince bozulmadı mı. Geliştirme tohumlarında (982000) 268 bölümün 268'inde gerçekle aynı; başarı 238/268 (v4: 234).
- **Kupa kuralı:** içinde kalem bulunmayan "kupa" başka bir nesnedir (CD göbeği). Kayıtlı 333 sahnede sınıf 333/333.
- **Fizik düzeltmesi (iki kolu da etkiler):** PhysX varsayılanında (4 konum yinelemesi) bastırılan 2 mm, 5–30 g nesne kuvvet oluşturmadan masanın içine 2–5 mm batıyor, parmak nesnenin içinden geçip masaya çarpıyordu. `robot_table_force` hatalarının izlenen örnekleri buydu. `obj_pos_iters = 255` yapıldı.
  - Seçim ölçütü batma: zor seçilmiş 32 bölümde 0,5 mm'den fazla batan 18 → 4, başarı 12 → 26 (128 yineleme: 4 ve 25).
  - **Sonuç:** önceki Isaac sayıları (I2–I5, e2e v1–v4, L'nin eğitim verisi) eski fizikle üretildi ve yenileriyle doğrudan karşılaştırılamaz. Raporda L ile kural karşılaştırması yeni fizikle tekrarlanmalı.
- **Kuvvet denetimi** (`PRESS_MAX_N = 40`): bastırma kademeli, toplam dikey kuvvet 40 N'u aşınca el hafifçe kalkıyor. Tepe kuvvet medyanı sert nesnelerde 85 → 40 N, tabakta 112 → 42 N.
- **Güvenlik durdurması:** kamera kolunda toplam dikey kuvvet > 120 N (iki adım). Masa/nesne ayrımı kullanılmıyor.

## Hâlâ simülatörden gelenler
- Eklem açıları, kıskaç açıklığı ve toplam temas kuvveti gürültüsüz okunuyor.
- Kamera kalibrasyonu, ışık ve masa dokusu v5'te kusursuzdu; bozucularla deneme aşağıda.

## Dayanıklılık testi (sürüyor)
`isaac/real_noise.py`, `run_e2e.py --noise calib,image,scene,sensor`. Bozucular her bölümde tohumdan yeniden çekilir, robota söylenmez. Büyüklükler varsayımdır, gerçek bir hücrede ölçülmedi. Koşum: `tools/run_robust.sh`, özet: `tools/summarize_robust.py`.
- calib: kamera çifti eksen başına 3 mm ve 0,3° (standart sapma) kaymış.
- image: parlaklık ±%10, renk ±%3, bulanıklık 0–0,8 px, piksel gürültüsü 4/255.
- scene: ışık 0,4–2 kat, 4000–8000 K, dört masa yüzeyi.
- sensor: kuvvet kayması 1,5 N ve gürültüsü 1 N, kıskaç açıklığı kayması 0,2 mm.

İlk geliştirme denemesi (10 tabak, tohum 900100–900101): bozucusuz 10, calib 10, image 10, scene 8, sensor **1**. Bulunan hatalar ve düzeltmeler:
- **Kuvvet kayması:** el havadayken 3 N'luk temas eşiği aşılıyor, robot masaya değdiğini sanıyordu. İnmeden önce kuvvet sıfırlanıyor (`tare`), temas kararı üç adımın ortalamasıyla veriliyor (`felt`). Aynı bölümlerde sensor 1 → 10/10; kumaş 10/10.
- **Robotun eli "kupa":** açık masada beyaz tabak zor seçilince robotun eli kupa, siyah parmak ucu kalem sanıldı. Masanın görüntüdeki yeri kalibrasyondan hesaplanıyor; kutusunun %30'undan azı masada olan algılamalar sayılmıyor (328 sahnede gerçek nesnelerde en az %83). Scene 8/10 → 15/15 (son 5 bölüm yeni).
- **Kalem çekme:** uzağa yatık kalemde kol eksen boyunca 18 mm sonra uzanma sınırına dayanıyor, kuvvet yokken "sıkıştı" deniyordu. Kalan yükseklik dik yukarı kaldırılıyor.

Bütün nesnelerle geliştirme koşusu (tohum 900200–900201, 188 bölüm): bozucusuz 175, dört bozucu birlikte **163** (p = 0,023). Aynı düzeltmelerle 50 kalem bölümünün tekrarı (985000–985009, geliştirme verisi): kamera 49, simülatör 49; tepe kuvvet en çok 22 N. Bulunan hatalar ve düzeltmeler:
- **Kamera kendi yerini masadan buluyor** (`isaac/camera_reg.py`): bölüm başında masa yüzeyinin stereo noktaları bilinen masa düzlemine, görünen ön kenar bilinen kenara oturtuluyor (6 bilinmeyenli en küçük kareler). Masanın yeri ve ölçüsü biliniyor sayılıyor. Kaymanın gerçek değeri bilinen 382 kayıtlı sahnede kenara dik hata yaklaşık 4,7 → 0,2 mm (en çok 1,0), kenar boyunca 9 → 3 mm. Kaymasız 248 sahnede kenara dik en çok 0,25 mm oynatıyor. Üstten bakan kalem kamerasında kötüleştirdi, orada kapalı.
- **Kenar yüksekliği:** en yüksek bant yerine medyan. Kameranın düzeltilmiş konumuyla tabaklar ≥ 19,9 mm, diğerleri ≤ 9,5 mm (eskiden iç içeydi). Eşik 14 mm.
- **Kumaş / sert:** simülasyondaki kumaş kırışıksız, düz renkli bir kare; bozucularla VLM 79 kumaşın 36'sına sert dedi. Görüntüyle ayırmak yerine geri dönüş iki yönlü yapıldı: kenar becerisi başarısız olur ve nesne masada kalırsa kumaş kavrama deneniyor.
- **Hiç algılanmayan nesne** (382 sahnede 3): algılayıcı robot eline odaklanıyor. Masada hiçbir şey bulunmazsa masanın dışı boyanıp yeniden bakılıyor (3'ün 2'si bulundu).

Düzeltmelerden sonra aynı geliştirme koşusu: bozucusuz 174/188 (kumaş 3/5, tabak 5/5, kalem 10/10, sert 2 mm 76/84, 7 mm 80/84), dört bozucu birlikte **168/188** (3/5, 5/5, 10/10, 71/84, 79/84); yalnız bozucuyla 9, yalnız bozucusuz 15 başarı, p = 0,31. Fark 12 bölümden 6'ya indi. Başarı kararı 376 bölümün 375'inde doğru. Aynı tohumla iki koşu arasında tek tek bölümler değişiyor (kumaş kısa denemede 5/5, burada 3/5): az sayıda bölümle tür başına sonuç çıkarılmamalı.

Büyük test: tohum 987000–987003, 6 koşul × 228 bölüm, kod dondurulmuş (`results/isaac/robust/test`).

| koşul | toplam (228) | kumaş (20) | tabak (20) | kalem (20) | sert 2 mm (84) | sert 7 mm (84) | yalnız bu / yalnız bozucusuz | p |
|---|---|---|---|---|---|---|---|---|
| bozucusuz | **212** | 19 | 20 | 16 | 76 | 81 | | |
| calib | 211 | 20 | 19 | 18 | 76 | 78 | 7 / 8 | 1,00 |
| image | 215 | 18 | 20 | 17 | 76 | 84 | 10 / 7 | 0,63 |
| scene | 216 | 20 | 20 | 18 | 76 | 82 | 8 / 4 | 0,39 |
| sensor | 212 | 19 | 20 | 17 | 76 | 80 | 5 / 5 | 1,00 |
| dördü birlikte | **212** | 19 | 20 | 16 | 77 | 80 | 8 / 8 | 1,00 |

- Dört bozucu birlikteyken fark 0; yaklaşık %95 aralık ±3,4 puan. Yani bu büyüklükteki bozucularda ölçülebilir kayıp yok; birkaç puanlık kayıp dışlanamaz.
- Başarı kararı 1368 bölümün 1367'sinde doğru (bir kumaşta robot başarıyı görmedi). 4 bölümde kuvvet 100 N'u aştı (127–139 N), koşulların her birinde en çok 1.
- Sert nesnelerde kalınlık başına tek yerleşim var; bozucular ise nesne başına ayrı çekiliyor.
- **Yeni kalem testi** (tohum 988000–988009, `e2e_vision/test_pen`, bozucusuz): kamera **44/50**, simülatör **48/50**, yalnız simülatör 4, p = 0,125. Kamera kolundaki fazladan 4 hata: 2 "açıkta kalan kısım yetersiz" ölçümü, 2 ıskalama.

### Kalem ölçümünün düzeltilmesi (test_pen ve 987000'lerin hatalarından; bu tohumlar artık geliştirme verisi)
Ölçüt: gerçek kalem geometrisi kayıtlı 120 bozuculu sahne (900500–900527, geliştirme verisi). Kötü ölçülen (uç yüksekliği > 12 mm, yanal > 8 mm, açı > 8° veya kupa kenarı > 8 mm hatalı) sahne: simülatör maskesiyle 7 → **0**, kamera maskesiyle 19 → **2**.
- **Maske:** SAM'in olağan maskesi ile üç seçeneğinden kutuyu en iyi dolduran (kalemde düz çubuk olan) seçiliyor; en büyük bağlı parça alınıyor; bükük maske (kalem + yer çizgisi / kulp) yerine sıradaki aday; kalemin en az %20'si kupa kutusunda; dar kutu kupa sayılmıyor (markörün kendisine "mug" denmişti).
- **Kupa kenarı yüksekliği:** en üstteki birkaç nokta yerine yeterince nokta içeren en yüksek 6 mm'lik bant (birkaç yanlış piksel 80 mm'yi 126–226 mm yapıyordu).
- **Eksen ve uç** (`_refine`): iki görüntüdeki uçlar + kalemin kupa kenarına değmesi ve tabanda durması, birlikte en küçük kareler. Görüntü satırına paralel kalın markörde uç 10–20 mm alçak ölçülüyordu (simülatör maskesiyle de).
- Kalan sınır: 988009 yerleşiminde kol yetişmiyor (iki kolda da 5 kalemin 4'ü).

**Kesin kalem testi** (tohum 989000–989019, 5 kalem × 20 yeni yerleşim, kod dondurulmuş, `e2e_vision/test_pen2`): kamera **98/100**, simülatör maskesi **99/100** (yalnız kamera 1, yalnız simülatör 2, p = 1,00), dört bozucuyla kamera **99/100**. Başarı kararı 300/300 doğru, tepe kuvvet en çok 43 N.

## Robot arayüzü simülatörden ayrıldı
- `isaac/robot_cell.py` Isaac'ı içe aktarmıyor. `RobotCell`: ölçme, temas ve başarı kararı, güvenlik, kol denetimi. `ThinEdgeEnv = RobotCell + Isaac` (sahne, kol, puanlama).
- **Gerçek robot için yazılması gereken** (`Arm`): `joints()`, `command(q)`, `grip_effort(N)`, `wait()` (20 Hz), `external_force()`. El konumu ve Jacobian Panda kinematiğinden hesaplanıyor. Kamera: `LiveRig(env, StereoSetup, grab)`, `grab()` düzeltilmiş stereo çifti verir.
- **Kurulumda ölçülmesi gerekenler:** masa yüksekliği, ölçüsü ve ön kenarı, robot tabanının yeri (`Cfg`), kamera kalibrasyonu (birkaç mm / 0,3° hata düzeltiliyor), StereoSetup değerleri.
- **Isaac'sız deneme** (`tools/cell_dry_run.py`): simülatör modülleri engellenmiş; kinematik kol + kayıtlı görüntüler. Kumaş, tabak, 2 mm, 7 mm ve kalem sahnesinde sistem baştan sona çalıştı. Görüntü sabit olduğu için nesne kaldırılamaz; bu yalnızca arayüz denemesi.
- **Kör kip** (`run_e2e.py --blind`): beceriler simülatörün gerçek değerini sorunca "bilinmiyor" (NaN) yanıtı alıyor; başarı dışarıda gerçekle puanlanıyor.
  - **Sonuç:** dayanıklılık testinin dört bozuculu 228 bölümünde önceki 212, kör kipte **218** (yalnız kör 11, yalnız önceki 5, p = 0,21; kumaş 20/20, tabak 20/20, kalem 20/20, sert 2 mm 81/84, 7 mm 77/84; `results/isaac/robust/blind`). Başarı kararı 228/228 doğru. Sorulan gerçek değerlerin hepsi yalnızca kayda yazılıyor. Bölümler eski testin aynısı, arada kalem düzeltmeleri yapıldı; bu bağımsız yeni bir başarı oranı değil.
- Gerçek robotta denenmedi: sürücü gecikmesi, tork ölçümünün gerçek hatası, yumuşak temas ve kablolar modellenmedi.

## Hazır test ortamları (2026-12-25'te bakıldı)
- **FlatLab:** kodu yayımlandı (Isaac Sim 4.5, iki kollu). Model ağırlığı, eğitim verisi ve hazır uçtan uca değerlendirme betiği görülmedi; depoda lisans dosyası yok. A stratejisinin itmesi nesnenin gerçek konumunu kullanıyor. Öneri: itme yöntemiyle kendi sahnemizde karşılaştırma.
- **RoboLab-120:** Apache-2.0, Franka Panda destekli, Isaac 5.0 (6.0.1 isteğe bağlı); çoğu al-koy görevi.
- **Isaac Lab-Arena v0.4:** Isaac Sim 6.2; hazır test değil, test kurma aracı.
- **BEHAVIOR-1K:** ev işi görevleri; ince nesne kavramayı ölçmüyor.

## Fizik ayarı yeniden: 255 yineleme yanlıştı (2026-12-26)
- **Belirti:** kural tabanlı C'nin başarısı 255 yinelemeli fizikte aynı 168 bölümde (3 ve 5 mm) 146'dan 82'ye düştü. Son commit'in kodu ile bugünkü kod eski fizikte eşit (146 ve 146); yani neden kod değil, fizik.
- **Neden:** itme sırasında el en çok 23 mm/s giderken nesne 1000 mm/s'yi aşan hızla fırlıyor. Komutu ara adımlara yaymak ve `maxDepenetrationVelocity` sınırı bunu gidermedi.
- **Zaman adımı yakınsaması** (seçim ölçütü nesne hızı ve batma, başarı değil; C'nin arkadan itişi, 5 mm, 21 nesne; 1920 Hz 11 nesne):

| ayar | nesne hızı ortanca / en çok (mm/s) | L, 2 mm, 42 nesne: 1,5 mm'den fazla batan |
|---|---|---|
| 4 yineleme, 240 Hz (v5 öncesi) | 78 / 412 | 2 |
| 255 yineleme, 240 Hz (v5) | 495 / 1702 | 0 |
| **32 yineleme, 480 Hz (yeni varsayılan)** | 172 / 393 | 0 |
| 32 yineleme, 960 Hz | 144 / 325 | 0 |
| 32 yineleme, 1920 Hz | 137 / 241 | 0 (11 nesne) |

- Arkadan itilen hafif nesnenin elden hızlı gitmesi ince zaman adımında da kalıyor; L'nin itişinde ortanca hız elin hızına eşit, ama tek tük fırlama her ayarda var.
- **Etkisi:** v5, dayanıklılık, `test_pen2`, kör kip ve ilk L–kural koşusu (`results/isaac/lrule_255iters`) 255 yinelemeyle yapıldı. Eşli karşılaştırmalarda iki kol aynı fiziği kullandı; mutlak oranlar yeni fizikle yeniden ölçülmeli.

### Dört yöntem, düzeltilmiş fizik (tohum 993000+, her nesneye ayrı yerleşim, `results/isaac/lrule`, `tools/run_lrule.sh`)
Kuvvet sınırı 120 N, nesne maskesi hepsinde simülatörden. FlatLab itmesi bizim uyarlamamız ve her adımda nesnenin gerçek konumunu okuyor; L ve kural kamera derinliğiyle ölçüyor.

| | L | kural (C / push_rim) | FlatLab, 5 cm adım | FlatLab, 8 mm adım |
|---|---|---|---|---|
| 2 mm | 78/84 | 64/84 | 44/84 | 69/84 |
| 3 mm | 78/84 | 69/84 | 46/84 | 78/84 |
| 5 mm | 79/84 | 75/84 | 55/84 | 78/84 |
| 7 mm | 79/84 | 74/84 | 44/84 | 76/84 |
| 10 mm | 79/84 | 71/84 | 47/84 | 68/84 |
| **sert toplam** | **393/420** | 353/420 | 236/420 | 369/420 |
| tabak | 50/50 | 44/50 | – | – |

- Eşli McNemar, sert toplam: kurala karşı 57–17 (p = 3e-6), 5 cm'ye karşı 170–13 (p = 5e-36), 8 mm'ye karşı 41–17 (p = 0,002). Kalınlıklara tek tek bakınca 8 mm'ye karşı fark yalnız 2 ve 10 mm'de görülüyor (çoklu karşılaştırma düzeltmesi yapılmadı).
- L'nin 27 hatasının 25'i "lost".
- 255 yinelemeli ilk koşudaki büyük farklar (kural 244/420, FlatLab 118/420) geçersiz.

### Ana test, düzeltilmiş fizik (tohum 994000+, 3 koşul × aynı 452 bölüm, `tools/run_final.sh`, `results/isaac/final`)
Kamera koşullarında beceriler kör kipte (simülatör gerçeği yalnız puanlamada). Kuvvet sınırı 120 N.

| | simülatör maskesi | yalnızca kamera | kamera + dört bozucu |
|---|---|---|---|
| kumaş | 50/50 | 48/50 | 46/50 |
| kalem | 100/100 | 95/100 | 96/100 |
| tabak | 50/50 | 50/50 | 49/50 |
| sert 2 mm | 78/84 | 78/84 | 72/84 |
| sert 5 mm | 80/84 | 80/84 | 77/84 |
| sert 10 mm | 82/84 | 81/84 | 80/84 |
| **toplam** | **440 (%97,3)** | **432 (%95,6)** | **420 (%92,9)** |

- Eşli McNemar: simülatör–kamera 14–6 (p = 0,12); kamera–bozuculu 22–10 (p = 0,050); simülatör–bozuculu 25–5 (p = 0,0003). Eski fizikteki "bozucular başarıyı düşürmüyor" sonucu geçersiz.
- Başarı kararı iki kamera koşulunda 904/904 doğru. Yanlış sınıf: 14 (kamera), 35 (bozuculu); çoğu 2 mm nesne–kumaş karışması ve bölüm yine başarılı.
- **100 N üstü tepe kuvvet: 1356 bölümde 7** (simülatör 1, kamera 1, bozuculu 5); 6'sını güvenlik durdurması kesti.
  - En kötüsü 994294: kalın markör + kupa "tabak" sınıflandı, L kalemliğe uygulandı. Algılanan toplam kuvvet 230 N, simülatörün masa kuvveti anlık 1362 N. Durdurma kuvvet oluştuktan sonra çalışıyor.
  - Test verisi olduğu için buna bakarak ayar yapılmadı. Gerçek robotta düşük hız ve robotun kendi çarpışma durdurması gerekir.
- Koşu notu: kumaş 480 Hz'te bölüm başına 400 s'yi aşabiliyor; ilk koşuda süre sınırı iki kamera kolunu 20. bölümde kesti. Kalan 30'ar bölüm aynı tohumlarla, sınır 1500 s yapılarak tamamlandı; bozuculu kolun ilk yeniden başlatması sahne kurulurken çöktü ve hiçbir bölüm üretmeden tekrarlandı.

## FlatLab protokolü, hiç kullanılmamış 15 nesne (2026-12-27, `isaac/flatlab_bench.py`, `tools/run_flatlab_bench.sh`, `tools/summarize_flatlab_bench.py`)
FlatLab'in 104 nesnesinden 89'u bizim test veya eğitimlerimizde vardı ve çıkarıldı (kullanıcı kararı). Kalan 15 nesne: Scarf2–4, Towel1–4, Shorts1–4, Skirt1–4; hepsi kumaş, 15 × 5 = 75 bölüm.

- **FlatLab'den:** nesne boyutu (asset × 0,8), yaw ±10°, nesne başına 5 deneme, ölçüt "kumaşın en yüksek noktası kaldırılmış elin en alçak noktasının üstünde". FlatLab'in 5 denemesi de simülasyonda (ayrıca Baxter ile gerçek test).
- **Bizden:** tek kol (onlarda iki), masa, PhysX yüzey kumaşı (onlarda parçacık), ölçütün 2 s sürmesi. "Sıkı ölçüt": kumaşın en az %30'u kalkmış, açıklık < 15 mm.

| | kamera, ilk sonuç | kamera, düzeltilmiş (v2) | simülatör maskesi + kumaş bilgisi | FlatLab'in yayımladığı |
|---|---|---|---|---|
| Atkı | 0/15 | 11/15 | 15/15 | 14/20 |
| Havlu | 2/20 | 18/20 | 16/20 | 16/20 |
| Şort | 4/20 | 20/20 | 18/20 | 18/20 |
| Etek | 0/20 | 18/20 | 19/20 | 13/20 |
| **Toplam** | **6/75** | **67/75** | **68/75** | 61/80 |
| Sıkı ölçüt | 5/75 | 49/75 | 43/75 | – |

- **Dokunulmamış test sonucu 6/75'tir.** v2, bu testin hataları görüldükten sonra yapılan düzeltmeyle aynı 75 bölümün tekrarıdır. Düzeltme test nesneleriyle ayarlanmadı (Fabric1–4 ve Scarf1 ile geliştirildi), ama gerekli olduğu bu testten öğrenildi.
- İlk → v2: 61 bölüm düzeldi, 0 bozuldu (McNemar p = 9e-19). v2 – simülatör: 5'e 6 (p = 1).
- FlatLab sütunu yalnız yaklaşık karşılaştırma içindir: nesne listesi (Scarf1 dahil), robot, sahne ve kumaş fiziği farklı.
- **Neden:** görüntünün %12'sinden büyük kutular masa sayılıp atılıyordu (`AMAX`); 25 cm'den büyük kumaşlar bulunamıyordu.
- **Düzeltme:** büyük kutu, içindeki maske masa üstünün kenar şeridinin yarısından fazlasını kaplıyorsa masadır (`_large_ok`). Geliştirme görüntülerinde IoU > 0,8: 12/30 → 28/30; eski 144 görüntüde değişiklik yok; geliştirme kumaşlarıyla uçtan uca 15/15.
- **v2'nin 8 hatası:** 4'ü atkıda, 1'i Towel4'te yanlış yere düşen maske; 3'ü doğru maskeyle (Skirt1 iki, Towel1 bir).
- İlk maske 75 bölümün 12'sinde yanlış (IoU < 0,8); bunların 7'sinde robot yine de kaldırdı. Yani başarı oranı görmenin doğruluğunu olduğundan iyi gösteriyor.
- Bir bölümde kuvvet 188 N (Scarf2, kumaş tabak sanıldı). Bir bölümde sistem yanlışlıkla "başardım" dedi (Skirt1: kumaş elde, ama en yüksek noktası parmak ucunun 5 mm altında).
- Değişiklikten sonra eski sahneler, uçtan uca kamerayla (yeni yerleşimler, tohum 995000+): küçük kumaş 15/15, düz nesne 49/50.
- **Açık:** masayı boydan boya kaplayan atkı masayı ikiye bölüyor, kalan masa parçası nesne sanılabiliyor.

## Nesneyi VLM ile bulma (2026-12-27/28, `tools/vlm_locate.py`, `--locate vlm`, `tools/run_vlm_locate.sh`)
VLM (`qwen3-vl:4b`, yerel ollama) nesnenin kutusunu veriyor, maskeyi yine SAM 2 çıkarıyor. Adı kullanılmıyor: atkıya "table" veya "wooden block" dediği oluyor. Kalem ve kupa algılayıcıda (Grounding DINO) kalıyor. Bölüm başında kamera başına bir soru; GPU'da ~0,5 s, CPU'da ~30 s.

- **Kayıtlı görüntüler:** VLM kutusu 219/219 doğru (IoU > 0,8). Kalan hata SAM 2'de: kutu masayı da çevreliyorsa kumaş yerine masa parçasını seçebiliyor. `object_mask` böyle durumda kutunun ortasını kapsayan ve masa olmayan öneriyi alıyor.
- **1. tur** (tohum 998000+, 35 atkı/havlu bölümü): algılayıcı 29/35, VLM 30/35 (6'ya 5, p = 1). Üç havlu tabak sanıldı; sağ kameranın maskesi yanlıştı, stereo yükseklik yanlış çıktı.
- **Düzeltmeler (1. turdan sonra):** SAM 2'ye kutunun içinden noktalar da veriliyor; yükseklik hesabı görüntü kenarında kesilen satırları atlıyor (iki kolu da etkiler).
- **2. tur** (yeni tohumlar 999000+):

| | algılayıcı | VLM |
|---|---|---|
| Atkı | 10/15 | 14/15 |
| Havlu | 18/20 | 18/20 |
| **Toplam** | **28/35** | **32/35** |
| Sıkı ölçüt | 23/35 | 28/35 |
| İlk maske doğru (sol) | 31/35 | 33/35 |
| Kumaş olduğu anlaşıldı | 28/35 | 33/35 |

  Yalnız VLM 6, yalnız algılayıcı 2 bölüm (p = 0,29): fark kesin değil. Algılayıcının 7 hatasının 5'i Scarf2. Nesneler iki turda da aynı, yerleşimler farklı. 100 N üstü kuvvet yok.

- **Eski sahneler** (tohum 1001000+, kol başına aynı 154 bölüm, `tools/run_vlm_regress.sh`): VLM bozmuyor, iyileştirmiyor da.

| | algılayıcı | VLM |
|---|---|---|
| Küçük kumaş | 25/25 | 25/25 |
| Tabak | 25/25 | 25/25 |
| Kalem ve kupa | 19/20 | 19/20 |
| Düz nesne, 84 nesne, 5 mm | 79/84 | 78/84 |
| **Toplam** | **148/154** | **147/154** |

  Yalnız VLM 2, yalnız algılayıcı 3 bölüm (p = 1). Pad5'te iki kolda da yüksek kuvvet (115 ve 201 N), maske ve sınıf doğruyken: itmeden geliyor, açık sorun.
- **Karar (kullanıcı, 2027-01-01):** varsayılan `--locate scene` (aşağıda); bu bölümdeki algılayıcı kolu `--locate detector`.
- FlatLab protokolü tablosu, 1. turdan sonraki iki düzeltmeden önce ölçüldü.

## Beceriyi VLM ile seçme, kayıtlı görüntülerde (2027-01-01, `tools/vlm_select.py`, `tools/summarize_vlm_select.py`)
`qwen3-vl:4b` L, B, G arasından seçiyor; kural = `e2e.classify` + `run_material`'in ilk becerisi. Simülasyon yok, yalnız ilk seçimin doğruluğu. 328 kayıtlı sahne ve yapay bozulmuş kopyaları (ışık 0,5–1,6 kat, renk, bulanıklık, piksel gürültüsü). Kopyalar bağımsız sahne değildir, p değerleri bu yüzden iyimser.

- **Yedi soru biçimi, geliştirme görüntüleri (194 sahne × 2):** "hangi beceri?" sorusunda kumaşların çoğuna L dedi (en iyisi 21/50, kural 50/50). Kırpılmış görüntüyle "bu nesne ne?" sorusu en iyisi (q5: 350/388; kural 368/388). Ölçüleri yazmak az değiştirdi.
- **Ayrılmış görüntüler (134 sahne × 2), q5 bir kez:** `+m` = ölçümün izin vermediği beceri elenir, `+md` = ayrıca şüphede önce kumaş (eşik −4, geliştirmeden).

| | kural | VLM | VLM+m | VLM+md |
|---|---|---|---|---|
| düz | 155/168 | 165/168 | 166/168 | 161/168 |
| kumaş | 26/30 | 21/30 | 21/30 | 27/30 |
| tabak | 30/30 | 30/30 | 30/30 | 30/30 |
| kalem | 39/40 | 40/40 | 39/40 | 39/40 |
| toplam | 250/268 | 256/268 | 256/268 | 257/268 |

- VLM+md – kural: 10'a 3 (p = 0,09); geliştirme görüntülerinde ters yönde, 7'ye 15 (p = 0,13). İkisi birlikte fark yok.
- Kalemde algılayıcının kupayı kaçırdığı tek sahnede VLM doğru seçti, ölçüm denetimi bozdu.
- **Eksik:** büyük kumaş ve simülatörün kendi bozucuları. Görüntü alımı sürücü uyuşmazlığı yüzünden kesildi (çözümü aşağıda).
- **Karar (kullanıcı, 2027-01-01): seçici VLM.** `run_e2e.py --vision` artık varsayılan olarak `--select vlm` (q5; yükseklik > 4 mm ise kumaş elenir, kupa ölçüldüyse B, VLM "kalem" deyip kupa bulunamazsa itme yok). Eski kural `--select rule`; eski test betikleri ona sabitlendi.
- Sistem kodundan geçen aynı 268 görüntü: 257 doğru (düz 166/168, kumaş 21/30, tabak 30/30, kalem 40/40). Uçtan uca sonuç aşağıda.

## Sahneyi VLM ile sayma (2027-01-01, `--locate scene`, `tools/vlm_scene_eval.py`, `results/isaac/vision_select/scene`)
VLM masadaki her şeyi ad ve kutuyla sayıyor (kupa ve kalem dahil), maskeler SAM 2'den; kullanılabilir kutu yoksa DINO, VLM'in adları + sabit listeyle arıyor. Amaç: sabit kelime listesine bağlı kalmamak.
- **VLM adı → DINO denendi, seçilmedi** (114 görüntü, ilk kutu doğru): sabit liste 92/94, VLM adıyla DINO 88/94, VLM'in kendi kutusu 94/94. Adlar tutmuyor (kalem "spoon", kumaş "paper").
- **İlk sürümün hataları** (30 büyük kumaş): atkıya "table" denince kutu eleniyordu; şortun iki paçası iki kumaş sayılıyordu. Düzeltme: liste tek ve açık değilse nesne ayrıca soruluyor.
- **Son sürüm, iki kameranın maskesi de doğru (IoU > 0,8; kalemde kupa dahil):**

| | bugünkü (DINO) | VLM sahne |
|---|---|---|
| büyük kumaş, hataların görüldüğü 30 | 26 | 30 |
| büyük kumaş, yeni 30 yerleşim (1003000+) | 26 | 30 |
| küçük kumaş | 55/55 | 55/55 |
| tabak | 35/35 | 35/35 |
| düz | 165/168 | 167/168 |
| kalem ve kupa | 27/40 | 28/40 |
| toplam | 334/358 | 345/358 |

- Yalnız VLM 12, yalnız DINO 1 (p = 0,003); düzeltmede kullanılan 30 çıkarılınca 8'e 1 (p = 0,04). Büyük kumaşlar iki kümede aynı 15 nesne.
- Kalem hatalarının çoğu ikisinde ortak: ince maskenin IoU'su 0,74–0,80.
- Süre iki kamera için ~1,2 s (bugünkü ~0,6 s), bölüm başında bir kez.
- **Sürücü uyuşmazlığı** (kütüphane 580.196.11, çekirdek modülü 580.196.07): yeniden başlatmadan `~/musa_work/nvidia_580.196.07/run.sh <komut>` ile Isaac Sim görüntü veriyor.

## Uçtan uca: VLM sistemi ve eski sistem (2027-01-01, `tools/run_vlm_system.sh`, `tools/summarize_vlm_system.py`, `results/isaac/vlm_system`)
Eski = DINO + kural, yeni = VLM sahne + VLM seçici (varsayılan). İkisi de yalnız kamera, aynı 164 yeni yerleşim (tohum 1004000+).

| | eski | yeni |
|---|---|---|
| tabak | 15/15 | 15/15 |
| kalem ve kupa | 20/20 | 19/20 |
| küçük kumaş | 12/15 | 15/15 |
| düz, 5 mm, 84 nesne | 78/84 | 78/84 |
| büyük kumaş, 15 nesne x 2 | 26/30 | 28/30 |
| toplam | 151/164 | 155/164 |
| ilk maske doğru (IoU > 0,8) | 157 | 161 |
| nesne türü doğru | 155 | 159 |
| toplam dış kuvvet > 100 N | 1 (Pad5) | 0 |

- **Anlamlı fark yok:** yalnız yeni 8, yalnız eski 4 (p = 0,39). Büyük kumaşta sıkı ölçüt 20'ye 19. Yanlış başarı inancı ikisinde de 0.
- Küçük kumaştaki 3 kazanç: kural kumaşa düz deyip itmeyi seçti, itme noktasına ulaşılamadı; VLM kumaş dedi.
- Yeni sistemin kaybettikleri: kalem (kupa maskesi çok küçük, hiç denemedi), Book5 (kaydı), Scarf2 (kavrama koptu), Towel3 (hizaya ulaşılamadı).
- Disk2, Disk3, Keyboard2, Keyboard5 ikisinde de başarısız, maskeler doğru: sorun beceride.
- Yeni sistemin küçük kumaş grubu ilk çalıştırmada sahne kurulurken çöktü (sonuç yazılmadan), aynı tohumlarla ana testten sonra yeniden çalıştırıldı. Çökmenin nedeni bilinmiyor.
