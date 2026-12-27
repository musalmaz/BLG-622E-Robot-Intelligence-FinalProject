# Isaac Sim beceri testleri (Faz 9 becerileri, FlatLab nesneleri)

Tarih: 2026-12-13. Kod: `isaac/skills_ab.py` (ortam + beceriler + kapalı çevrim), `isaac/run_skills.py` (koşucu), `tools/run_isaac_skills.sh` (3 koşul × 50 bölüm). Sonuçlar `results/isaac/skills/`, kısa klipler `results/isaac/clips/skills/` (koşul başına 2 klip).

## Kapsam: hangi beceriler kuruldu

| beceri | Isaac'te | neden |
|---|---|---|
| A `direct_pinch` (yukarıdan sıkıştırma) | kuruldu | FlatLab: Book5, Box1, Disk_Case1, Board2, Disk1 |
| A2 `rim_lift` (tabak kenarından kaldırma) | kuruldu | FlatLab: Plate1, 2, 3, 5, 6 |
| A2' `push_rim` (tabağı masa kenarından taşırıp kenardan kavrama) | kuruldu (kullanıcı önerisi) | aynı 5 FlatLab tabağı |
| G `cloth_pinch` (kumaşı sıkıştırıp toplama) | kuruldu | FlatLab Fabric1-4, Scarf1 (GPU yüzey-deforme) |
| B `axial_extract` (kalemlikten eksen boyunca çekme) | kuruldu | NVIDIA SimReady (kullanıcı onayı 2026-12-13): 5 kalem + kupa |
| D | kapsam dışı | MuJoCo 9.5'te de kapsam dışı |

Koşullar (MuJoCo 9.6 ile aynı):
- `nominal`: algıdan gelen kavrama noktası.
- `perturb_open`: ilk denemenin kavrama noktası rastgele yatay yönde kaydırılır (A: 50 mm, tabak: 25 mm, kumaş: 60 mm, kalemlik: 20 mm), kurtarma yok.
- `perturb_loop`: aynı kaydırma + kapalı çevrim. Kural izleyici `grasp_lost` (kaldırmada genişlik kapanış genişliğinin yarısının altına 5 adım) veya beceri hatası → aç, 8 cm geri çekil, yeniden ölç, uygulanabilirliği yeniden denetle, yeniden başla (en çok 2 tekrar).

Algı: SGBM stereo (topray ayak izi), tohum 990000+.

## A: direct_pinch (5 nesne × 2 kalınlık {10, 12 mm} × 5 tohum = 50 bölüm/koşul)

7 mm denenmedi: SGBM 7 mm'lik nesneyi eşiğin (h_min 7 mm) hemen altında okuyor, bölümler "uygulanamaz" çıkıyordu. Clock3'ün yüzü çukur olduğundan yerine Disk1 alındı.

| koşul | başarı | hatalar |
|---|---|---|
| nominal | **47/50** | 3 infeasible:width |
| perturb_open (50 mm) | **0/50** | 34 grasp_lost, 12 miss, 2 güvenlik, 2 infeasible |
| perturb_loop (50 mm) | **44/50** | 3 güvenlik, 2 infeasible:width, 1 miss_infeasible; toplam 48 yeniden deneme |

- McNemar perturb_open – perturb_loop: 0'a 44, p = 1e-13. Kapalı çevrim 50 mm'lik sapmayı neredeyse tamamen geri alıyor; nominal – perturb_loop farkı anlamlı değil (4'e 1, p = 0,38).
- Nesne başına (nominal): Board2 9, Book5 10, Box1 9, Disk1 10, Disk_Case1 9 /10.
- Algı hatası: konum medyanı 5,2 mm; kalınlık −3,5 ile 0 mm arası (SGBM yüzeyi hep biraz alçak okuyor).
- "infeasible:width": ölçülen kısa kenar 75 mm'yi (80 mm açıklık − 5 mm pay) geçen büyük ölçekli Box1/Disk_Case1 örnekleri; doğru ret.

Bu turda düzeltilen: ilk koşuda (`results/isaac/skills/v0_fast_descend/`) nominal 43/50, perturb_loop 37/50 idi. Hataların çoğu `safety:robot_table_force`: parmak uçları masaya 1,5 mm/adım hızla iniyor, 3 N temas algılandığında kontrol gecikmesi yüzünden masa kuvveti 40 N sınırını aşıyordu. İnişin masaya son 6 mm'si 0,5 mm/adım yapıldı (`SLOW_ZONE`, `SLOW_STEP`); başarısız 8 bölümün 8'i düzeldi, tam koşu yukarıdaki tablo.

## A2: rim_lift (5 tabak × 10 tohum = 50 bölüm/koşul)

| koşul | başarı | hatalar |
|---|---|---|
| nominal | 2/50 | 11 miss→uygulanamaz, 17 yeniden ölçüm başarısız, 7 grasp_lost→uygulanamaz, 6 güvenlik, 4 lip_gap, 2 grasp_lost, 1 dropped; 58 yeniden deneme |
| perturb_open (25 mm) | 1/50 | 23 miss, 9 güvenlik, 8 grasp_lost, 6 dropped, 3 lip_gap |
| perturb_loop (25 mm) | 1/50 | 19 miss→uygulanamaz, 8 yeniden ölçüm başarısız, 8 güvenlik, 5 grasp_lost→uygulanamaz, 4 lip_gap, 3 dropped, 2 grasp_lost |

- Başarılar yalnızca Plate3 ve Plate5'te (nominal); kapalı çevrim burada yardımcı olmuyor, çünkü hata algıdan değil kavrama geometrisinden geliyor.
- Algı iyi: tabak merkezi medyanı 0,9 mm, kenar yüksekliği hatası −2,8 ile +3,0 mm.
- "yeniden ölçüm başarısız" / "_infeasible": başarısız denemede tabak yerinden oynuyor, eğiliyor ya da kenarı masa kenarından uzaklaşıyor. Yeniden ölçümde ya kenar dairesi oturmuyor ya da uygulanabilirlik koşulu (lip_to_edge, lip_gap) bozuluyor ve döngü doğru biçimde duruyor.
- Bu koşuda iki koşul GPU görüntü hatasıyla (DLSS RenderOp, 6 paralel Isaac süreci) çöktü ve kaldığı yerden 2 paralel süreçle tamamlandı.

### Neden düşük: FlatLab tabaklarının kenar geometrisi

MuJoCo becerisi, masadan 18 mm'den yüksekte sarkan 3 mm'lik bir dudak varsayıyor (alt parmak dudağın altına girer). FlatLab tabakları ise sığ kâse biçiminde: kenar, alt yüzeyi içeri doğru masaya inen 25–38° eğimli bir duvar. Yatay ışın ölçümü (kenardan içeri, mm; çarpışma = convexDecomposition):

| tabak | z=6 mm | z=10 | z=14 | z=18 | z=22 |
|---|---|---|---|---|---|
| Plate1 | 44 | 20 | 7 | 3 | 0 |
| Plate2 | 31 | 29 | 23 | 17 | 6 |
| Plate3 | 44 | 38 | 28 | 17 | 7 |
| Plate5 | 30 | 22 | 16 | 7 | 0 |
| Plate6 | 26 | 17 | 10 | 5 | 1 |

Örneğin Plate1'de alt yüzey kenardan 7 mm içeride masadan yalnızca 14 mm yüksekte. Franka'nın alt parmağı (pad + parmak kalınlığı) bu kamaya girecek kadar ince değil:
- El duvar eğimi kadar eğilince alt parmak ucu masaya çarpıyor (güvenlik durması). Kayıt: ilk masa teması `panda_leftfinger`, TCP masadan ~24 mm yukarıda.
- El düz tutulunca parmaklar duvarın üstünde kalıp boşa kapanıyor (miss).
- Kavrayınca da kenardan tutulan 100–250 g'lık tabak kaldırmada dönüp kayıyor (grasp_lost).

Ayar taramaları (oracle algı, perturb_open ofset 0, tohum 940000–1, 10 bölüm/ayar; test tohumlarından ayrı), toplam 38 ayar:
1. INSERT {12, 22, 32} mm × Z_OFFSET {−4, 0, +4} mm × açıklık {16, 24} mm → en iyi 2/10 (INSERT 12, Z +4, açıklık 16).
2. el eğimi sınırı {0, 10, 20}° × Z_OFFSET {4, 8} mm × INSERT {12, 22} mm → en iyi 2/10.
3. INSERT {4, 8} mm × açıklık {10, 13} mm × Z_OFFSET {0, 4} mm → en iyi 1/10.

Testler en iyi ayarla (varsayılanlar: INSERT 12 mm, Z +4 mm, açıklık 16 mm, eğim sınırsız) koşuldu.

Sonuç: Franka parmaklarıyla FlatLab tabaklarında kenar kaldırma becerisi geometrik olarak uygun değil. Seçenekler:
- (a) Tabağı önce masa kenarından taşırıp (E, itme) alt parmağı masa düzleminin altından sokmak.
- (b) İnce/uzun parmak ucu (gripper değişikliği).
- (c) Becerinin uygulanabilirlik koşuluna ölçülen kenar kesitini eklemek: alt yüzey yüksekliği INSERT derinliğinde ≥ parmak kalınlığı + pay. Bu FlatLab tabaklarının hepsini "uygulanamaz" yapar, bu da doğru karardır.

## A2': push_rim — tabağı kenardan taşırıp kavrama (5 tabak × 10 tohum = 50 bölüm/koşul)

Kullanıcı önerisi: alt parmağın tabakla masa arasına girecek yeri yok; tabak önce masa kenarından taşırılır, sonra C becerisindeki gibi masanın dışından yatay el (parmaklar dikey kapanır, alt parmak masa düzleminin altında) taşan kenarı sıkıştırır. Sahne: tabağın yakın kenarı masa kenarından 10–50 mm içeride (`PUSH_EDGE_GAP`), itme her zaman gerekli.

Geliştirme sırasında ölçülenler (ayar tohumları 940000–1, oracle):
- **İtme:** içten yatay itme (kapalı parmaklar kâsenin içinde, iç duvara) duvarın üstüne biniyordu: tabak komutun %13–54'ü kadar ilerledi. Temas kuvvetiyle duvar algılama da güvenilmezdi (5 tabağın 4'ünde itme yönünde kuvvet > 1 N hiç okunmadı). Sonuç: **sürtünmeyle sürükleme** — kapalı parmak uçları tabak tabanına temas kuvvetiyle (3 N) iner, 3 mm bastırır ve eksik taşma kadar kenara doğru çeker; kaldır, yeniden ölç, en çok 6 tur. Tur başına verim %60–80.
- **Kavrama yeri:** parmak uçları tam masa kenarında (C'nin `pad_tcp_offset`) olunca alt parmak masanın köşesine kapanıyordu; uçlar kenardan 5 mm dışarıda (`GRIP_EDGE_CLEAR`).
- **Eşlenik parmaklar:** Isaac Franka'sında iki parmak eklemi eşit hareket ediyor; önce değen parmak ikisini de durduruyor, bu yüzden kavrama merkezi kenar kesitinin ortasına yakın olmalı. Yükseklik taraması (taşma 40 mm): 0,45·h 4/10, 0,65·h 6/10, 0,8·h 5/10. Taşma taraması (0,65·h): 40 mm 6/10 (2'si ilk denemede), 50 mm 6/10 (hepsi ilk denemede), 60 mm 3/10 (5 bölüm ağırlık merkezi payı yüzünden uygulanamaz). Seçilen: 50 mm, 0,65·h.
- **SGBM:** kenar masadan taşınca SGBM kenarı arkadaki zeminle karıştırıyor; tabak yarıçapı 114,6 mm yerine 139–158 mm okundu. Düzeltme: çember yalnız masa üstündeki dış hat noktalarına uyduruluyor; yarıçap ilk ölçümde (tabak tamamen masadayken) sabitleniyor, sonraki ölçümlerde yalnız merkez bulunuyor (Gauss-Newton). Bundan sonra 5/5 (tohum 941000).
- **Kavrama kuvveti:** ilk tam koşu (20 N, 4 itme turu; `results/isaac/skills/v0_push_rim_20N/`) nominal 17/50, ilk denemede 10/50. İlk denemede başarılı olan tabaklar 0,14–0,22 kg, kayanlar 0,17–0,25 kg; kenardan tutulan tabağın torku 20 N'luk sıkmayı aşıyor. Tabak sahnesinde kuvvet gerçek Franka elinin sürekli kuvveti olan 70 N'a çıkarıldı, itme turu 6'ya çıkarıldı. **Not:** bu ayar test tohumları 990000–1 üzerinde denendi (0/10 → 9/10); aşağıdaki tabloda bu iki tohum ayar için görülmüş sayılmalı, ayrıca 990002+ verildi.

Sonuçlar (SGBM, 70 N, `results/isaac/skills/push_rim_*`):

| koşul | başarı | ilk denemede | hatalar |
|---|---|---|---|
| nominal | **42/50** (990002+: 34/40) | 39 | 6 yeniden ölçüm başarısız, 2 güvenlik |
| perturb_open (25 mm) | **41/50** | 41 | 5 grasp_lost, 2 push_short, 2 güvenlik |
| perturb_loop (25 mm) | **39/50** | 37 | 9 yeniden ölçüm başarısız, 2 güvenlik |

- 20 N'a karşı 70 N (nominal, aynı bölümler): 1'e 26, p = 4e-7.
- 25 mm'lik sapma kavramayı pek bozmuyor (taşan kenar geniş); kapalı çevrim burada katkı vermiyor (açık–kapalı 6'ya 4, p = 0,75). Kapalı çevrimin hatası "yeniden ölçüm başarısız": başarısız denemeden sonra tabak eğik ya da kenardan sarkık kalıyor ve SGBM dış hattı/çemberi bulamıyor. İyileştirme yolu: yeniden ölçümde sarkık tabak için ayrı model ya da ilk ölçümdeki şekli takip etmek.
- Tabak başına (nominal): Plate1 9, Plate2 6, Plate3 9, Plate5 9, Plate6 9 /10. Plate2'nin kenarı kalın kama biçimli (kavrama açıklığı 44–46 mm).

## G: cloth_pinch — kumaşı sıkıştırıp toplama (5 kumaş × 10 tohum = 50 bölüm/koşul)

Kod: `isaac/skill_cloth.py`. FlatLab Fabric1–4 ve Scarf1. Her kumaşın 257×257 ızgarası 8'de bir seyreltilip 33×33'e indirildi, uzun kenar U(16, 20) cm olacak biçimde ölçeklendi. Malzemesi (MDL, doku) varlıktan referansla bağlandı; yeni nesne oluşturulmadı.

Fizik: Isaac 6.2 GPU yüzey-deforme gövde (`PhysxSurfaceDeformableBodyAPI`). Ayarlar: GPU dinamiği + GPU broadphase, kalınlık 2 mm, kütle 10–30 g, sürtünme 0,3, gerilme 1e4, kayma 1, eğilme 1e-3. Robotun CPU tensör API'si GPU dinamiğiyle birlikte çalışıyor (ölçüldü).

Kumaş katı gövde olmadığından:
- parmak–kumaş teması temas raporunda görünmüyor;
- dikey kuvvet eklem torklarından (`get_dof_projected_joint_forces`) Jakobiyen ile kestiriliyor.

Beceri (MuJoCo G ile aynı akış):
1. Yaklaşma: kapanma ekseni kumaşın uzun eksenine dik.
2. Yavaş iniş: dokunuş eşiği, serbest inişin medyanından 6 N sapma ya da masa kuvveti > 3 N.
3. Kapanma: dokunuştan 1 mm yukarıda.
4. 12 cm kaldırma ve tutma.

Başarı ölçütü:
- köşe noktalarının en az %30'u masadan 10 mm yukarıda;
- el masadan en az 8 cm yukarıda;
- parmak açıklığı 15 mm'den az değil.

Algı (SGBM):
- masa düzlemi RANSAC ile kestiriliyor;
- maske ışınları bu düzlemle kesiştiriliyor;
- yönelim PCA ile, boyut 98. yüzdelikle hesaplanıyor.

Konum hatası medyanı 9,4 mm, en çok 16,5 mm.

Geliştirmede ölçülüp düzeltilenler:
- **Erken dokunuş:** iniş hızı komut edilen yüksekliğe göre seçilince kol geride kalıyordu. Yavaşlama dokunuş olarak okundu (36 mm yukarıda). Hız artık ölçülen el yüksekliğine göre seçiliyor.
- **Bastırma kuvveti:** dokunuştan sonra 3,5 mm bastırmak masada 80–90 N verdi. Kapanma dokunuştan 1 mm yukarıda yapılıyor; masa kuvveti medyanı 19 N, en çok 26 N.
- **Yanlış "blocked":** kapanmadan sonra açıklık 40–47 mm kalıyor; kumaş katı ve parmak sürücüsü yumuşak, kaldırmada ~7 mm'ye iniyor. Kapanmadaki "blocked" denetimi kaldırıldı, başarı ölçütündeki 15 mm sınırı duruyor.
- **Kaldırma zaman aşımı:** kumaşı taşıyan el hedefin 1–2 cm altında takılıyordu. El 8 cm üstündeyse kaldırma tamam sayılıyor.
- **Erişim:** kumaş merkezi kenardan 12–16 cm içerideyken (taban 52+ cm uzakta) yaklaşma yüksekliğine ulaşılamıyordu. Kumaş 8–11 cm içeri alındı.
- **Kapalı çevrimde yeniden deneme duruşu:** ilk tam koşuda perturb_loop 30/50 çıktı (`results/isaac/skills/v0_cloth_backoff/`). 16 bölüm güvenlik durmasıydı (masa kuvveti 126–224 N). Hata nesneye değil tohuma bağlıydı: aynı tohum 5 kumaşta da aynı biçimde başarısız oldu.
  - İz (tohum 990007): yeniden ölçüm doğru çıktı (hedef y 0,196). Ancak kol, başarısız denemenin duruşundan (geri çekilme pozu) DLS IK ile indi ve inerken el tabandan uzağa 4 cm kaydı (y 0,188 → 0,152). Bunun sonucunda masaya 185 N ile çarptı.
  - Düzeltme: kumaş ortamında geri çekilmeden sonra kol, eklem uzayında yumuşak bir rampayla başlangıç duruşuna (`home_q`) dönüyor (`ClothEnv.home_joints`). Yeniden ölçüm bu duruştan yapılıyor; kamerayı da kapatmıyor.
  - Diğer becerilerin geri çekilmesi değişmedi.
  - Kurtarma kullanan iki koşul (nominal, perturb_loop) yeniden koşuldu. perturb_open'da kurtarma olmadığından bu değişiklik onu etkilemiyor.

Sonuçlar (SGBM, ofset 60 mm, `results/isaac/skills/cloth_pinch_*`):

| koşul | başarı (Wilson %95) | ilk denemede | hatalar / kurtarma nedenleri |
|---|---|---|---|
| nominal | **50/50** (0,93–1,00) | 46 | 4 bölüm kurtarmayla (6 grasp_lost) |
| perturb_open (60 mm) | **31/50** (0,48–0,74) | 31 | 10 approach_unreachable, 5 miss, 4 grasp_lost |
| perturb_loop (60 mm) | **50/50** (0,93–1,00) | 32 | kurtarılan: 10 approach_unreachable, 5 miss, 5 grasp_lost |

- McNemar, aynı bölümlerde:
  - perturb_open'a karşı perturb_loop: 0'a 19, p = 3,8e-6;
  - nominal'e karşı perturb_open: 19'a 0, p = 3,8e-6.
- Önceki geri çekilmeyle perturb_loop 30/50'ydi; duruş düzeltmesiyle 50/50 oldu.
- Kumaş başına perturb_open sonuçları (/10): Fabric1 7, Fabric2 7, Fabric3 4, Fabric4 6, Scarf1 7.
- 60 mm'lik sapmanın etkileri:
  - kavrama noktası kumaşın dışına düşerse: miss;
  - kumaşın kenarına düşerse: tutulan kat ince kalıyor ve kaldırmada kayıyor (grasp_lost);
  - hedef erişim sınırının ötesine düşerse: approach_unreachable.
- Kapalı çevrim üç hatanın hepsini yeniden ölçümle kurtarıyor. Bu, rijit nesnelerdeki A sonucuyla tutarlı: perturb_open 0'a karşı perturb_loop 44/50.

Klipler: `results/isaac/clips/skills/cloth_pinch_*`. `cloth_pinch_perturb_loop_Fabric1_0_990000.mp4`'te izleyici bir grasp_lost'u yakalıyor ve ikinci denemede kumaş kaldırılıyor.

## B: axial_extract — kalemlikten eksen boyunca çekme (5 kalem × 10 tohum = 50 bölüm/koşul)

Kod: `isaac/skill_pen.py`; SimReady yardımcıları `isaac/sr_assets.py`.

### Nesneler

FlatLab'de kalem ve kalemlik olmadığından kullanıcı onayıyla NVIDIA SimReady (huggingface `nvidia/simready-assets`, CC-BY-4.0) nesneleri kullanıldı. Hepsi gerçek boyutlarında, yerel kopya `~/musa_work/assets/SimReady/`:
- `stationery_pen_metal_a01` (160 mm)
- `stationery_pen_plastic_a01` (178 mm)
- `stationery_pen_regular_a01` (149 mm)
- `stationery_pencil_watercolor_azure_a01` (199 mm)
- `stationery_marker_large_a01` (122 mm, çap 18,6 mm)
- kalemlik: `dishware_mug_a01`. Yükseklik 80 mm, ağız iç yarıçapı 40 mm. Sabit çarpışan nesne olarak eklendi (MuJoCo'nun kalemliği de sabitti) ve tam üçgen ağ kullanılıyor.

SimReady nesnelerinin kendi fizik katmanı kapatılıyor (`sr_assets.neutralise`):
- fizik varyantları "Disabled" seçiliyor;
- instance'lar açılıyor (geometri instance proxy olduğu için çarpışma şekli eklenemiyordu);
- iç rijit gövdeler kaldırılıyor. Yalnız devre dışı bırakmak yetmedi: devre dışı gövde altındaki çarpışma şekillerini sahiplenmeye devam etti, kalemin statik bir kopyası kupada kaldı ve gövde masadan aşağı düştü;
- eklemler ve yardımcı geometri (`grasp_identifier` eğrileri) kapatılıyor.

Kalem tek rijit gövde: her ağ parçası için dışbükey zarf, kütle olarak SimReady değeri.

### Sahne (MuJoCo `pen_holder` gibi)

- Kalem kupaya 15° eğik bırakılıyor ve ağza yaslanarak oturuyor. Ölçülen eğim 28–57°, medyan 41°; MuJoCo'da ~21°'ydi (kupa daha geniş ve daha alçak).
- Robot tabanı 30 cm yükseltildi (MuJoCo HIGH_MOUNT, z 0,52).
- Üstten bakan stereo çift kullanılıyor (MuJoCo `stereo_top`: (0, 0,10, 1,35) → (0, 0,21, 0,80)).
- Kupa merkezi kenardan 5–8 cm içeride. 7–10 cm'de robottan uzağa yaslanan kalemin yaklaşma noktası erişim dışında kaldı.

### Algı: siluet stereo

SimReady kupa ve kalemleri tek renkli. SGBM bu yüzeylerde yanlış ve seyrek nokta verdi:
- ağız yüksekliği 80 mm yerine 72–117 mm;
- merkez 22–29 mm kayık;
- 4/10 sahnede "kalem noktası yok".

MuJoCo bu sorunu kalemliğe gürültü dokusu vererek çözmüştü. Burada nesnenin görünümü değiştirilmedi. Bunun yerine iki kameranın segmentasyon maskeleri kullanıldı (sağ kameraya da segmentasyon eklendi):
- **Ağız yüksekliği:** kameralar paralel olduğundan satırlar epipolar doğrular. Bir satırın en sol ya da en sağ kupa pikseli iki görüntüde aynı noktaya karşılık geliyor (kenarın dik olduğu satırlarda); bu noktanın paralaksı derinliği veriyor. Ağız, bu noktaların üst bandı. Kalemin ağız konturunu kestiği satırlar dışarıda bırakılıyor.
  - Bütün konturu ya da yalnız ağız yayını bir görüntüden ötekine aktarmak işe yaramadı: yatay yaylar yatay paralaksta kendi üzerinde kayıyor ve sonuç 34–200 mm arasında oynadı.
- **Ağız merkezi ve yarıçapı:** sol kontur ağız düzlemine yansıtılıyor, üzerine RANSAC çember oturtuluyor. Kulp ve ağzın altındaki yakın duvar aykırı nokta olarak eleniyor.
- **Kalem ekseni:** her görüntüdeki 2B orta çizgi, kendi kamera merkeziyle bir düzlem tanımlıyor; eksen bu iki düzlemin kesişimi.
  - Kalem görüntüde satırlar boyunca uzanınca (yaslanma yönü taban çizgisine paralel) iki düzlem neredeyse çakışıyor: |n1 × n2| < 0,1, ve 0,05'in altında eksen hatası 90°'ye varıyordu.
  - Bu durumda yedek yöntem kullanılıyor: uç derinliği, siluet ucunun paralaksından bulunuyor; eksen, kalemin dayandığı ağız noktasından geçiriliyor.
- **Uç:** siluet ucu eksene geri yansıtılıyor. Uç diskinin görüntüdeki taşması (r |d·v| f / derinlik) çıkarılıyor; düzeltmesiz kalın marker 10–25 mm uzun okunuyordu.
- **Masa yüksekliği:** kalibre değer. SGBM bu kameradan masa düzlemini bulamadı (~800 nokta, eğik düzlem), çünkü ahşap damarları görüntü satırları boyunca uzanıyor.

Ölçülen algı hatası (50 nominal bölüm):
- kupa merkezi medyan 0,5 mm, en çok 2,4 mm;
- ağız üstü yükseklik h_e: hata medyanı −0,2 mm, mutlak hatanın 90. yüzdeliği 8,4 mm. Sivri uçlu metal kalemde uç düzeltmesi fazla geliyor ve h_e 4–11 mm düşük okunuyor; bu güvenli yönde, parmaklar ağızdan uzak kalıyor.

### Beceri (MuJoCo B gibi)

Akış: kalem ekseni boyunca yukarıdan yaklaşma (kapanma ekseni yatay ve yaslanma düzlemine dik), eksen boyunca inme, kapanma, eksen boyunca ağız yüksekliği / cos(eğim) + 5 cm çekme, 5 cm kalkma, 2 s tutma. Başarı: kalemin en alt noktası ağzın en az 1 cm üstünde.

Isaac'te ölçülerek değiştirilenler (geliştirme tohumları 940000–3 ve 980000–1):

| ayar | MuJoCo | Isaac | ölçülen neden |
|---|---|---|---|
| ağız payı RIM_CLEAR | 5 mm | 12 mm | açık parmaklar yanlara 40 mm açılıp ağza kondu; kapanmadan sonra açıklık 37 mm kaldı, grasp_lost |
| en büyük derinlik DEPTH_MAX | 100 mm | 50 mm | 55° eğik uzun kalemde parmaklar 8 cm aşağıda kalemi itti; eksen kapanmadan önce 16° döndü |
| el eğimi sınırı | eksen eğimi | en çok 30° | robottan uzağa 54° yaslanan kalemde elin tabana dönük yönelimine ulaşılamadı. Kapanma ekseni yaslanma düzlemine dik kaldığı sürece bu düzlem içindeki her eğim kalemi kavrıyor; derinlik, parmak uçları ağzın 12 mm üstünde kalacak biçimde yükseklikten hesaplanıyor |
| yeniden deneme duruşu | geri çekilme | başlangıç duruşuna dönüş (kumaştaki gibi) | 8 cm yukarıda bekleyen kol üstteki kameranın önünü kapattı; yeniden ölçüm başarısız oldu |

Bu değişikliklerle geliştirme tohumlarında nominal sonuç 6/10'dan 19/20'ye çıktı.

Sapma büyüklüğü (perturb_open, tohum 980000–1, 10 bölüm): 15 mm 9/10, 20 mm 4/10, 25 mm 4/10. MuJoCo ölçütüne göre (kurtarmasız koşuda yaklaşık yarısı başarısız) **20 mm** seçildi; MuJoCo'da 15 mm'ydi.

### Sonuçlar

Algı siluet stereo, test tohumları 990000+ (geliştirmede kullanılmadı); dosyalar `results/isaac/skills/axial_extract_*`.

| koşul | başarı (Wilson %95) | ilk denemede | hatalar |
|---|---|---|---|
| nominal | **43/50** (0,74–0,93) | 41 | 2 miss, 2 grasp_lost (1'i sonra uygulanamaz), 2 uygulanamaz (exposed), 1 erişilemez |
| perturb_open (20 mm) | **23/50** (0,33–0,60) | 23 | 16 miss, 8 grasp_lost, 2 uygulanamaz, 1 erişilemez |
| perturb_loop (20 mm) | **43/50** (0,74–0,93) | 23 | 3 grasp_lost→uygulanamaz, 2 uygulanamaz, 1 miss, 1 erişilemez |

- McNemar, aynı bölümlerde:
  - perturb_open'a karşı perturb_loop: 0'a 20, p = 1,9e-6;
  - nominal'e karşı perturb_loop: 3'e 3, p = 1.
- Kapalı çevrim kalemlikte de sapmanın etkisini tümüyle geri alıyor (MuJoCo: 40,0 → 96,7 %).
- Nesne başına (nominal, /10): metal 9, plastik 8, normal 10, suluboya kalemi 8, marker 8.
- Kalan hatalar:
  - marker'da algılanan h_e (ağız üstü yükseklik) gereken 25 mm'nin altında kaldı ("uygulanamaz"). Gerçek değer 33–34 mm; algı 9–16 mm düşük okudu;
  - 53–56° eğik uzun kalemlerde miss ya da grasp_lost;
  - bir sahnede ulaşılamayan yaklaşma noktası (robottan uzağa yaslanan suluboya kalemi).
- Robot–masa ve robot–kupa kuvvetinde güvenlik durması olmadı.

Klipler: `results/isaac/clips/skills/axial_extract_*`. `axial_extract_perturb_loop_stationery_pen_metal_a01_0_990000.mp4`'te ilk denemede miss oluyor, ikinci denemede kalem çekiliyor.

## Ek: SimReady tabaklarıyla kenar kaldırma (keşif, test değil)

FlatLab tabaklarının altında kama (25–38°) var, parmak giremiyordu. SimReady tabaklarında gerçek taban halkası bulunuyor. Mesh çözümlemesi, kenardan 4/8/12/20 mm içeride alt yüzeyin masadan yüksekliği (mm):

| tabak | çap | yükseklik | boşluk 4/8/12/20 mm içeride |
|---|---|---|---|
| plate_a01 | 267 | 20,2 | 17,8 / 17,1 / 18,6 / 14,6 |
| plate_a02 | 241 | 34,7 | 32,2 / 31,3 / 30,6 / 28,9 |
| plate_a03 | 253 | 28,3 | 25,5 / 23,8 / 22,8 / – |
| plate_medium_b01 | 210 | 20,2 | 17,8 / 17,1 / 16,0 / 13,2 |
| plate_small_b01 | 169 | 20,2 | 17,1 / 16,0 / 14,6 / 11,9 |
| teaset_plate_ceramic_old_a01 | 160 | 19,4 | 14,4 / 12,7 / 11,2 / 8,2 |

SimReady'nin verdiği kütleler gerçekçi değil (25 cm tabak 2,6 kg); denemelerde önceki aralık (0,10–0,25 kg) kullanıldı.

Oracle algıyla, tohum 940000+ (`results/isaac/skills/explore_sr_plates/`):
- 20 mm yüksekliğindeki tabaklarda uygulanabilirlik denetimi (dudak − 4 mm ≥ 18 mm boşluk) doğru biçimde "lip_gap" veriyor: alt parmak 15–17 mm'lik boşluğa sığmıyor.
- Derin plate_a02 ve plate_a03'te parmak dudağın altına giriyor ve kavrama oluyor (açıklık 13–16 mm).
  - 20 N'da kaldırmada tabak kaydı: 2/8 başarı (9 kez dropped).
  - 70 N'da 2/8: hata türleri değişti (lift, grasp_lost, 2 masa kuvveti durması).
- Klip: `results/isaac/clips/skills/explore_sr_plates/rim_lift_oracle_70N_plate_a02_940000.mp4`.

Sonuç: gerçek dudak boşluğu olan tabakla kenar kaldırma Isaac'te geometrik olarak mümkün. Güvenilir hale getirmek için kaldırma ve kavrama ayarı gerekiyor; ayrıca SimReady tabakları için algı (tek renkli yüzey: siluet stereo) kurulmalı. Bu adımlar yapılmadı.

### B: ulaşılamayan yaklaşma (2026-12-25, düzeltme yazıldı, simülasyonda henüz denenmedi)
- Neden: robottan uzağa 53–56° yatan uzun kalemlerde el 30° eğikken kolun boyu yetmiyor. Üç deneme de aynı planı yineliyordu (e2e v3'te 4/50).
- Doğrulama (`isaac/pen_reach.py`, simülatörsüz: aynı kontrolcü, Panda kinematiği, 100 kayıtlı bölüm): 87 başarının 87'si ulaşılır, 5 ulaşamama hatasının 4'ü ulaşılamaz çıktı (hedefe 7–23 mm kala). 10 mm payla 5'i de yakalanıyor, başarılarda yanlış alarm yok.
- Düzeltme (`skill_pen._reachable_frame`): 30°, 15°, 0° içinden kolun 10 mm payla ulaştığı ilk eğim seçilir (en çok 0,05 s). Kayıtlı bölümlerde seçim yalnızca 5 ulaşamama ve 1 jammed bölümünde değişiyor (15°).
- Simülasyon testi: `tools/run_pen_fix.sh video` (eski/yeni klipler) ve `test` (yeni tohumlar 960000+). Eski davranış: `PEN_FIXED_PITCH=1`.
- Düzeltmenin kapsamadığı hatalar: miss, grasp_lost, marker'da düşük okunan h_e.
- Simülasyon sonucu (2026-12-25): e2e v3'te hata veren 5 tohum, 25 bölüm: 19 → 23; 4 ulaşamama hatasının 4'ü ilk denemede başarı, bozulan yok (tohumlar hatalı oldukları için seçildi). 50 yeni eşli bölüm (960000+): 45/50 ve 45/50, fark yok; bu tohumlarda ulaşamama hatası hiç oluşmadı. Kalan hatalar: 3 uygulanamaz (2'si marker), 2 miss.
- Klipler: `results/isaac/clips/pen_fix/karsilastirma_*.mp4`, `kalan_hatalar.mp4`.

## A2 yeniden: SimReady tabaklarıyla `rim_lift`, düzeltilmiş fizik (2026-12-27)
Yukarıdaki keşfin 2/8'i 240 Hz fizikle alınmıştı. 480 Hz / 32 yinelemede ön deneme (tohum 995000+): 20 N 8/12, 70 N 12/12. Test: 70 N, tohum 996000+, plate_a02 ve plate_a03 × 25, `tools/run_sr_plates.sh`, `results/isaac/sr_plates/test`.

| koşul | başarı |
|---|---|
| nominal | 48/50 |
| ilk kavrama 25 mm kaydırılmış, yeniden deneme yok | 33/50 |
| ilk kavrama 25 mm kaydırılmış, yeniden ölçüp deneme var | 45/50 (12'ye 0 bölüm, p = 0,0005) |
| nominal, tabak stereo kamerayla ölçülüyor (ilk 20 bölüm) | 13/20 (aynı 20 bölümde simülatör geometrisiyle: 20/20, p = 0,016) |

- Gerçek boşluk olunca beceri çalışıyor; kapalı çevrim verilen hatanın çoğunu geri alıyor.
- Kamera ölçümüyle hataların çoğu kaldırmada ya da sonrasındaki yeniden ölçmede çıktı. Kameralı sistem için henüz hazır değil.
- Kameralı sistem `rim_lift` kullanmıyor, tabağı L ile kenardan taşırıyor. Altı SimReady tabağının hepsinde **48/60**: üç küçük tabakta 30/30, üç büyük tabakta (24–27 cm) 18/30. Büyük tabaklardaki hatalar: itme noktasına kol yetişmedi (4), kuvvet durdurması çalıştı (6; bunların 3'ünde tabak düz nesne sanılmıştı), tabak düştü ya da tutulamadı (2). Bu bölümlerin birinde robot başardığını sandı, ama başarmamıştı.
