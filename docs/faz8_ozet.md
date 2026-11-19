# Faz 8: birleşik sonuç özeti

Bu dosya Faz 8'in tüm koşularını tek yerde toplar: ablasyonlar, açık çevrim ve Slide benzeri baseline'lar, genelleme, DexDiff benzeri senaryolar (Broad yeniden koşusu dahil) iki kameralı algı + planlayıcı koşuları ve izleyicinin SGBM verisiyle yeniden eğitimi. Ayrıntılı yorumlar ve sınırlamalar kaynak dosyalarda: `faz8_notlar.md`, `faz8_dexdiff_notlar.md`, `faz8_stereo_notlar.md`. Ham tablolar: `results/faz8/tables.md`, `tables.csv`.

**Ortak ölçüt:** nesne alt yüzü masadan en az 4 cm yukarıda 2 saniye kesintisiz kalırsa başarı (`ThinLift._check_success`, FlatLab'deki ölçüt). Bölüm sayıları "n". Hücreler arasında tohumlar aynı (800000'den), eşleştirilmiş testler McNemar (kesin, iki yönlü). Aralıklar %95 Wilson. Kutu = FlatLab kitap görseli, kutu fiziği. Disk = düz silindir.

## 1. Test edilen bileşenler (kısaca ne demek)

| terim | tanım |
|---|---|
| **tam sistem** (`full`) | gürültülü derinlik algısı + öğrenilmiş izleyici + kapalı çevrim kurtarma (`ClosedLoopFSM`) + feedback modu `grip_20`. Planlayıcı yok, tek strateji. |
| **feedback modu / `grip_20`** | itme, algılanan taşma 20 mm'ye ulaşınca durur (kenara göre sınırlı: yarı boy − 2 mm). Bu bir itme hedefidir, tutma kuvveti geri beslemesi değildir. |
| **öğrenilmiş izleyici** | GRU, ölçülen sinyallerden (eklem torkları, gripper açıklığı, itici/nesne konumları) hata sınıfı tahmin eder: temas yok, aşma, ıskalama, kavrama hatası. Gürültülü derinlik sinyaliyle eğitildi. |
| **kural izleyici** | aynı hataları eşik kurallarıyla bulur (ör. temas yok: itici nesnenin arkasından merkezine birkaç kez süpürür, algılanan nesne kımıldamaz). Eğitim gerektirmez. |
| **kurtarma** | izleyici bir hata bulunca FSM'in düzeltmesi (geri çekil ve yeniden it, aç-hizala-yeniden kavra, yeniden planla). `no_recovery` bunu kapatır. |
| **doğrulamalı itme** | itme sonrası itici geri çekilir, temiz görüntüyle taşma yeniden ölçülür, yetersizse yeniden itilir (itme yeniden denemesi + kavrama kontrolü). |
| **açık çevrim** (`open_loop`) | algı yalnızca başta bir kez, itme mesafesi bir kez hesaplanır; geri çekilip yeniden ölçme, doğrulama, kavrama kontrolü, izleyici ve kurtarma yok. Nesne konumu `itici_y + takip ofseti` ile kestirilir. |
| **Slide benzeri** | FlatLab'deki "Slide" baseline'ının karşılığı: tek sabit strateji, 14 mm sabit taşma hedefi (`fixed_14`). İki varyant: `slide_open` (açık çevrim) ve `slide_verify` (doğrulamalı itme, izleyici ve kurtarma yok). FlatLab'in %32'si bizimkiyle karşılaştırılamaz. |
| **kural planlayıcı** | ölçülen şekil/kalınlığa göre strateji seçer (`slide_pinch_shallow` / `mid`). |
| **VLM planlayıcı** | gemma3 (CPU), kütüphane modu: sahne görüntüsü + bilgi ile strateji seçer. Gerçekte her bölümde `mid` seçti (Faz 7 bulgusuyla tutarlı). |
| **şekilsiz planlayıcı** (`planner_nogeom`) | ölçülen şekil bilgisi olmadan her nesne için varsayılan `mid`. |
| **gürültülü derinlik** | simülasyon derinliğine gerçekçi gürültü + simülasyondan maske. Ana algı kipi. |
| **yeniden eğitilmiş izleyici** | aynı GRU, SGBM algısıyla toplanan hata verisiyle (`data/failure_sgbm`, train 1200 bölüm) yeniden eğitildi, geri kalan her şey aynı. |
| **SGBM / FFS** | iki kameralı (stereo) algı: klasik SGBM eşleştirme / FoundationStereo (FFS), maske simülasyondan. |
| **oracle** | gerçek durum (algı yok). Üst sınır / izleyici testi için. |
| **tork/gripper gizleme** | izleyiciden torklar ve/veya gripper açıklığı çıkarım anında maskelenir, model yeniden eğitilmedi (bilgi değeri değil, model bağımlılığını da içerir). |

## 2. Ablasyonlar ve baseline'lar (ana ızgara)

Sayım: 5 kalınlık (2, 3, 5, 7, 10 mm) × kutu/disk × 50 tohum = **500 bölüm/koşul**, tohum 800000–800049, gürültülü derinlik, öğrenilmiş izleyici (aksi belirtilmedikçe), `grip_20`. Hiçbir koşu tekrarlanmadı (her bölüm bir kez, bellek sızıntısı nedeniyle işlem yeniden başlatıldı ama sonuçlar benzersiz bölümler).

| koşul | ne değiştirildi | n | başarı % | `full`'a karşı p |
|---|---|---|---|---|
| tam sistem | – | 500 | 98,6 | – |
| kurtarma yok | izleyici var, düzeltme yok | 500 | 95,0 | <0,001 (kutuda 91,2, diskte 98,8) |
| tork gizli | torklar izleyiciden gizli | 500 | 62,4 | <0,001 |
| gripper açıklığı gizli | açıklık izleyiciden ve kavrama kontrolünden gizli | 500 | 98,2 | 0,63 |
| tork + açıklık gizli | ikisi gizli | 500 | 50,8 | <0,001 |
| kural izleyici | öğrenilmiş yerine kural | 500 | 98,4 | 1,0 |
| kural planlayıcı | şekle göre strateji | 500 | 95,8 | 0,007 |
| şekilsiz planlayıcı | hep `mid` | 500 | 95,0 | 0,001 |
| SGBM | stereo algı | 500 | 95,0 | 0,001 |
| SGBM, izleyici SGBM verisiyle yeniden eğitilmiş | SGBM algı, yeniden eğitilmiş öğrenilmiş izleyici | 500 | 97,0 | 0,115 (SGBM'e karşı 14 / 6) |
| oracle + öğrenilmiş izleyici | gerçek durum | 500 | 18,4 | <0,001 (izleyici yanlış alarmı, 340 `robot_table_force`) |
| oracle + kural izleyici | | 500 | 100 | 0,016 |
| oracle + izleyicisiz | | 500 | 100 | 0,016 |
| açık çevrim | tek ölçüm, doğrulama/kurtarma yok | 500 | 85,8 | <0,001 |
| açık çevrim, SGBM | | 500 | 85,0 | <0,001 |
| Slide, açık çevrim | sabit 14 mm, açık çevrim | 500 | 73,2 | <0,001 |
| Slide, doğrulamalı | sabit 14 mm, doğrulamalı itme | 500 | 87,2 | <0,001 |

Notlar: `planner_nogeom` ilk koşuda `planner_rule` ile aynı çıktı (boş sözlük yanlış yorumlandı), hata düzeltilip yeniden koşuldu, hatalı sonuç `planner_nogeom_BUGGED_dup_of_rule/` altında saklı (500 bölüm, rapora girmez). Kurtarmanın katkısı 3 mm'de yoğun (kurtarmasız 88/100, tam 98/100).

## 3. Genelleme (tam sistem, yalnızca kutu, havuz başına 250 bölüm)

Sayım: 5 kalınlık × 50 tohum = **250 bölüm/havuz**, FlatLab varlık havuzları.

| havuz | n | başarı % |
|---|---|---|
| görülen (seen) | 250 | 87,6 |
| görülmemiş örnek | 250 | 92,4 |
| görülmemiş sınıf | 250 | 81,2 |
| bıçak (yalnızca genelleme satırı, çok üzerinde durulmadı) | 250 | 28,8 |

Havuzlar farklı nesneler olduğundan fark eşleştirilmemiş, yalnızca oran farkı.

## 4. DexDiff benzeri senaryolar (feedback modu, gürültülü derinlik)

Sayım: 2/5/10 mm × kutu/disk × 50 tohum = **300 bölüm / senaryo / koşul**, 5 koşul × 4 senaryo = **6000 bölüm**. Senaryolar: **empty** (duvar yok), **basic** (nesnenin arkasında alçak duvar), **surround** (arkada + iki yanda duvar, ön açık), **broad** (nesne kenardan, kolun ulaşabildiği en uzak bantta: itici başlangıcı y ≥ 0,14 m). Duvarlar 3 cm yüksek, 1 cm kalın, statik.

| koşul | basic | empty | surround | broad | 3 senaryo birlikte (900) |
|---|---|---|---|---|---|
| tam sistem | 98,7 | 98,3 | 97,0 | 99,0 | 98,0 |
| kurtarma yok | 97,7 | 96,7 | 96,3 | 96,7 | 96,9 |
| Slide, doğrulamalı | 90,3 | 90,7 | 92,0 | 89,3 | 91,0 |
| `grip_20`, açık çevrim | 89,0 | 89,3 | 88,0 | 73,7 | 88,8 |
| Slide, açık çevrim | 77,3 | 77,3 | 81,3 | 60,3 | 78,7 |

n her hücrede 300. Tam sisteme karşı: Slide ve açık çevrim p<0,001 (yalnızca Surround'da Slide doğrulamalı p=0,006); kurtarmasız p=0,45 / 0,18 / 0,73 / 0,092 (basic / empty / surround / broad), 3 senaryo birlikte 17'ye 7, p=0,064.

**Broad hakkında:** ilk Broad bandı (nesne–kenar 9–12 cm) kutularda itici başlangıcını kolun menzili dışına (y < ~0,13 m, dirsek eklemi sınırda) taşıdı. İtici nesneye hiç dokunmadı (temas 0), izleyicinin `no_contact` alarmı doğruydu. Bu band 5 koşul × 300 = **1500 bölüm** koşuldu (tam 66,3, açık çevrim 42,7 vb.), geçersiz sayıldı, `broad_oldband/` altında saklı, tabloya girmedi. Yeni bant 300/koşul yeniden koşuldu. Kutuda bu band varsayılan sahneye yakın, yani Broad gerçekte "çok uzak kenar" değil. DexDiff'in sayıları (GCAD 0,85 / 0,80 / 0,63 / 0,51) başka robot montajı, nesne, eğitim verisi ve başarı tanımıyla alındı, doğrudan karşılaştırılmadı.

## 5. İki kameralı algı + planlayıcı + izleyici (DexDiff benzeri senaryolar)

Sayım: 4 senaryo × 2/5/10 mm × kutu/disk × 20 tohum (800000–800019) = **480 bölüm/koşul**, 12 yeni koşul = **5760 bölüm**. Referans: gürültülü derinlik tam sistemi, aynı 20 tohum (480 bölüm, §4'ten, yeniden koşulmadı).

| algı | planlayıcı | öğrenilmiş izleyici | kural izleyici |
|---|---|---|---|
| gürültülü derinlik (referans) | yok (`grip_20`) | 99,4 | – |
| FFS | yok (`grip_20`) | 69,0 | 96,7 |
| FFS | kural | 65,6 | 95,8 |
| FFS | VLM | 65,2 | 94,0 |
| SGBM | yok (`grip_20`) | 93,8 | 96,5 |
| SGBM | kural | 92,5 | 95,6 |
| SGBM | VLM | 92,9 | 93,5 |

Yeniden eğitilmiş SGBM izleyicisi ile aynı ızgara (SGBM, `grip_20`): **96,7** (n=480; eski öğrenilmiş izleyiciye karşı 14 / 0, p<0,001; kural izleyiciye karşı 1 / 0, p=1,0; gürültülü derinlik referansına karşı 3 / 16, p=0,004).

Her hücre n=480. Algı etkisi: referansa karşı FFS ve SGBM p<0,001. İzleyici etkisi: FFS'te öğrenilmiş → kural +27,7 puan (134 / 1), SGBM'de +2,7 (13 / 0). Planlayıcı etkisi: kural planlayıcı `grip_20`'den farksız, VLM planlayıcı kural izleyicide `grip_20`'den kötü (FFS p=0,015, SGBM p=0,007). **Çekince:** planlayıcılı ve planlayıcısız koşuların stratejileri farklı (`grip_20` / kural: `shallow`+`mid` / VLM: hep `mid`), fark planlama kararından çok stratejiyi içeriyor. Kalan çekinceler `faz8_stereo_notlar.md`'de.

### 5b. İzleyicinin SGBM verisiyle yeniden eğitilmesi

Veri: orijinal hata veri setiyle aynı bölmeler, tohumlar ve bozulmalar, algı SGBM (train 1200, val 200, test_seen 200, test_unseen 200 bölüm; toplama ~4 s/bölüm). Çevrimdışı (SGBM test verisi, k=5): eski model test_seen F1 0,858 ve yanlış alarm 0,07, yeni model F1 0,714 ve yanlış alarm 0,06. Yani eski izleyici SGBM verisinde zaten çalışıyordu, çevrimdışı ölçüm "dağılım kayması" hipotezini desteklemedi. Çevrimiçi:

| test | n | eski izleyici | yeniden eğitilmiş | kural izleyici |
|---|---|---|---|---|
| ana ızgara `sgbm` | 500 | 95,0 | 97,0 (p=0,115) | – |
| stereo ızgarası `sgbm/grip` | 480 | 93,8 | 96,7 (p<0,001) | 96,5 |

**FFS'e aktarım:** SGBM'de eğitilmiş izleyici FFS'te (stereo ızgarası, `grip_20`, n=480, FFS verisi hiç görülmedi) **96,9** verdi: eski izleyiciye (69,0) karşı 135 / 1 (p<0,001), kural izleyiciye (96,7) karşı 3 / 2 (p=1,0), gürültülü derinlik referansına (99,4) karşı 3 / 15 (p=0,008). Alarmlı bölüm 180 → 41, `robot_table_force` hataları 139 → 10. Yani yanlış alarm sorunu gürültülü derinlik sinyaline özel eğitimdendi, herhangi bir gerçek stereo sinyaliyle eğitilmiş izleyici FFS'e de aktarılıyor.

Kazanç yanlış alarmdan: `robot_table_force` hataları 22 → 8, `miss` alarmı 64 → 23, `grasp_fail` 17 → 3 (stereo ızgarası). Kalan fark gürültülü derinliğe karşı (99,4) algıdan. Çevrimdışı/çevrimiçi çelişkinin olası nedeni: hata verisi `adaptive` itme modunda ve kontrollü bozulmayla, test `grip_20` modunda toplandı (test edilmedi). Tek eğitim tohumu, FFS için yeniden eğitim yapılmadı.

## 6. Her testin kaç kez koşulduğu (özet)

| bölüm | koşul sayısı | bölüm/koşul | toplam bölüm |
|---|---|---|---|
| §2 ablasyon + baseline | 16 | 500 | 8000 |
| §3 genelleme | 4 | 250 | 1000 |
| §4 DexDiff senaryoları (geçerli) | 5 koşul × 4 senaryo = 20 hücre | 300 | 6000 |
| §5 stereo + planlayıcı + izleyici | 12 | 480 | 5760 |
| §5 ek: SGBM, yeniden eğitilmiş izleyici | 1 (stereo ızgarası) | 480 | 480 |
| §2 ek: SGBM, yeniden eğitilmiş izleyici | 1 (ana ızgara) | 500 | 500 |
| §5 ek: FFS, SGBM'de eğitilmiş izleyici | 1 (stereo ızgarası) | 480 | 480 |
| **geçerli toplam** | | | **22 220** |
| geçersiz, saklı: hatalı `planner_nogeom` | 1 | 500 | 500 |
| geçersiz, saklı: eski Broad bandı | 5 | 300 | 1500 |

Her bölüm bir kez koşuldu (aynı tohumlarla koşullar arası eşleştirme var, tekrar yok). Tek koşullar için güven aralığı: n=500'de başarı %98'de ±~1 puan, %50'de ±~4 puan, n=300'de ±~1,5 ile 6 puan, n=480'de ±~1 ile 4,5 puan. Her sayı tek tohum kümesi üzerinden, tohumlar arası tekrar yok.

## 7. Ana çıkarımlar

1. **Geri besleme (itme sonrası yeniden ölçme/doğrulama) en büyük katkı:** açık çevrim 85,8 → doğrulamalı/kurtarmasız 95,0 → tam 98,6 (ana ızgara); DexDiff senaryolarında 88,8 → 96,9 → 98,0.
2. **Hedefin ölçülmesi katkı yapıyor:** `grip_20` sabit 14 mm'den iyi (açık çevrimde +10, doğrulamalıda +6 puan, DexDiff senaryolarında).
3. **Kurtarma küçük ama gerçek katkı:** özellikle 3 mm ve kutuda; senaryolarda tek başına anlamlı değil (p=0,064 birleşik).
4. **Öğrenilmiş izleyici torka bağımlı** (62,4'e düşüş, inferans-anı maskelemesi, yeniden eğitim yok) ve **gürültülü derinlik dışı algıda yanlış alarm veriyor** (oracle %18,4, FFS 69,0, SGBM 93,8). SGBM verisiyle yeniden eğitim SGBM'i 96,7'ye çıkardı (kural izleyiciyle aynı), aynı izleyici FFS'e de aktarıldı (69,0 → 96,9). Kural izleyici her algıda sorunsuz, öğrenilmiş izleyiciyle aynı başarı (98,4 vs 98,6).
5. **İki kameralı algı bu kurulumda gürültülü derinliği geçmiyor** (yalnızca sonuç değil, gerçekçilik farkı). Planlayıcı (kural ve VLM) `grip_20`'ye bir şey katmıyor, VLM hep `mid` seçiyor.
6. **Duvarlı senaryolar sistemi zorlamıyor** (stratejimiz kenara itme; duvar üstünden geçiyor). Broad gerçek uzak kenar değil.

## 8. Nihai sistem
Seçilen sistem ve yeni tohumlarla doğrulaması `faz8_nihai_sistem.md`'de: SGBM + `grip_20` + doğrulamalı itme + kural izleyici/kurtarma, planlayıcı yok. Yeni tohumlar (900000+, 500 bölüm): kural izleyici 96,4 [94,4–97,7], öğrenilmiş izleyici (SGBM'de eğitilmiş) 96,0 (eşleştirilmiş 4 / 2, p=0,69). Geçerli toplam 22 220 + 1000 = 23 220 bölüm.

## 9. Yapılmayanlar
Boyut/sürtünme/kütle/kamera genellemesi, FFS verisiyle ayrı izleyici eğitimi (SGBM'de eğitilmiş izleyici FFS'e aktarıldı), duvara it ve kaldır stratejisi, ACT/diffusion policy baseline'ı, tohumlar arası tekrar.
