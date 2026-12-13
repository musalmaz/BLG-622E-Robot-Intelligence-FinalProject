# Isaac Sim yol haritası: C becerisi (kenara kaydırma) ile sert ince nesneler

> Güncel durum ve kalan işler: `docs/isaac_durum.md` (2026-12-13).

**Amaç:** MuJoCo'daki C sistemini (algı + izleyici + kurtarma) Isaac Sim'e taşımak ve aynı protokolle ölçmek.
Böylece sonuçların simülatöre bağlı olup olmadığı görülür. Sonraki aşamada FlatLab benchmark'ıyla karşılaştırma yapılacak (bu, FlatLab'in kodu yayımlanmış ya da kurulabilir olmasına bağlı).

**MuJoCo referansı** (`docs/faz8_notlar.md`): 500 bölüm/koşul = {kutu, disk} x {2, 3, 5, 7, 10 mm} x 50 tohum.
| koşul | başarı |
|---|---|
| tam sistem: öğrenilmiş izleyici + kurtarma | %98.6 |
| kurtarma yok | %95.0 |
| kural izleyici | %98.4 |
| açık çevrim | %85.8 |
| eklem torkları gizli | %62.4 |
| nihai sistem, SGBM, tohum 900000+: kural / öğrenilmiş | %96.4 / %96.0 |

## Bölüm sayısı
| amaç | hücre başına (şekil x kalınlık) | koşul başına | %95 GA yarı genişliği |
|---|---|---|---|
| duman testi (hata ayıklama, süre ölçümü) | 5 | 50 | ölçüm değil |
| geliştirme ve ayar | 20 | 200 | ±%2-3 (tüm koşul) |
| **ana sonuç (MuJoCo ile aynı)** | **50** | **500** | ±%1-2 (tüm koşul), ±%4-6 (tek hücre) |
| FlatLab varlık havuzu (görülen / görülmemiş) | 50 x 5 kalınlık, yalnız kutu | 250 / havuz | ±%3-4 |

- Ana koşullar aynı tohumlarla koşulur (eşli tasarım); farklar iki taraflı kesin McNemar testiyle verilir, raporda yapıldığı gibi.
- Tohum, sahne parametrelerini (kalınlık, konum, açı, sürtünme, kütle) aynı örnekleme koduyla üretirse MuJoCo ile sahne düzeyinde de eşleşme sağlanır.
  Fizik farklı olduğu için bu eşleşme bölüm düzeyinde değil, yalnız sahne düzeyinde olur.
- Tek bir hücrede (örneğin 2 mm disk) 3-5 puanlık farkı görmek 50 bölümle mümkün değil. Böyle bir hücre önemli çıkarsa yalnız o hücre 200 bölüme çıkarılır.

## Aşamalar
**I0. Kurulum ve makine**
- Makineyi kontrol et: GPU, VRAM, RAM, disk, sürücü. Isaac Sim'i (gerekirse Isaac Lab'i) kur. Sürüm kullanıcıyla seçilir.
- Franka örneğini başsız (headless) çalıştırıp adım hızını (gerçek zamana oranı) ölç.
- *Çıktı:* kurulum notu ve bir koşunun ne kadar süreceğine dair kestirim.

**I1. Sahne**
- Masa (kenarlı), ince kutu ve disk (2-10 mm). Rastgeleleştirme aralıkları MuJoCo ile aynı (`thinobj/config.py`).
- FlatLab varlıkları USD formatında; Isaac Sim'e doğrudan yüklenir.
- **Risk:** PhysX'te 2 mm nesnede temas kararlılığı (contact/rest offset, solver iterasyonu, sürtünme birleştirme modu).
  - *Kontrol:* nesne masada titremeden durmalı. Kenara itilip taşınca düşmemeli.
- *Çıktı:* başarı ölçütü (nesne 2 s boyunca masanın 4 cm üstünde) ve güvenlik kontrolleri (temas kuvveti > 40 N, kol > 80 N).

**I2. Kontrol ve açık çevrim (oracle algı)**
- robosuite OSC_POSE yerine Isaac Lab'deki işlem uzayı (OSC) ya da diferansiyel IK denetleyicisi kullanılır.
- Primitifler (`thinobj/control/primitives.py`) aynı mantıkla taşınır: it, hizala, sok, sık, kaldır.
- 20 mm taşırma ile açık çevrim, 20/hücre. MuJoCo'yla karşılaştırılır: açık çevrim %85.8, oracle + kural izleyici %100.

**I3. Algı**
- Tepe stereo kamera çifti Isaac render ile kurulur; SGBM simülatörden bağımsız.
- Kalınlık RMSE ve şekil doğruluğu, MuJoCo değerleriyle (< 0,5 mm) karşılaştırılır.

**I4. İzleyici ve kurtarma: istenen ilk ana deney**
1. Kural izleyici + kurtarma. Eşikler MuJoCo'dan aynen alınır, sonra gerekirse yeniden ayarlanır.
2. **Öğrenilmiş izleyici (GRU), MuJoCo'da eğitilmiş, sıfır atış.**
   - Model eklem torklarına çok dayanıyor (torklar gizlenince %62.4). PhysX torkları farklı olacağı için yanlış alarm beklenir.
   - Ölçülecekler: yanlış alarm oranı, başarı ve uyarının ne kadar erken geldiği.
   - Bu ölçüm başlı başına bir sonuç: simülatörler arası aktarım.
3. **Öğrenilmiş izleyici, Isaac verisiyle yeniden eğitilmiş.**
   - Hata veri seti aynı yöntemle toplanır: hata enjeksiyonu (yanlış itme yüksekliği/hızı, kavrama kayması) ile 1800 bölüm, otomatik etiket (`thinobj/data/`).
4. Kurtarma kapalı (izleyici yalnız uyarır).
- Koşullar: açık çevrim | kural + kurtarma | GRU sıfır atış + kurtarma | GRU yeniden eğitilmiş + kurtarma | kurtarma yok. Her biri 500 bölüm, tohum 900000+.

**I5. Genelleme ve FlatLab**
- FlatLab havuzları (`thinobj/env/pools.py`: seen / unseen_instance / unseen_class), 250 bölüm/havuz.
- FlatLab kodu varsa yayımlanmış baselinelarla aynı sahnelerde karşılaştırma.

## Açık kararlar (kullanıcıya sorulacak)
- Isaac Sim sürümü ve Isaac Lab kullanılıp kullanılmayacağı.
- Paralel ortam (Isaac Lab'in GPU'da çoklu ortamı): koşuları çok hızlandırır, ama kapalı çevrim durum makinesinin ortam başına yeniden yazılmasını gerektirir. Önerim: önce tek ortamla doğru çalıştırmak, süre ölçülünce karar vermek.
