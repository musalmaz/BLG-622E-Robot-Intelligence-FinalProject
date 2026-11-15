# Proje Yol Haritası: İnce Nesne Kavrama

Nov 8, 2026 · @AI

Önce tüm sistem kurulur, ardından ablasyonlar ayar anahtarlarıyla çalıştırılır. Kapalı döngüde ilk olarak öğrenilmiş tespit modeli kullanılır; hata tahmini isteğe bağlı ek iştir.

## Genel bakış

Faz 0–7 tam sistemi kurar, Faz 8 onu değerlendirir. Her faz bir öncekinin çıktısına dayanır.

| Faz | Amaç | Ana çıktı |
| --- | --- | --- |
| 0. Hazırlık | Yazılım ve deney altyapısını kurmak | Ayar ve kayıt sistemi |
| 1. Simülasyon | İnce nesne görevlerini kurmak | Tekrarlanabilir robosuite görevleri |
| 2. Primitifler | Kavramanın fiziksel olarak mümkün olduğunu göstermek | Oracle sistem ve üst sınır |
| 3. Algı | Nesne durumunu kameradan ölçmek | Kalınlık, poz ve kenar tahmini |
| 4. Veri | Etiketli hata örnekleri toplamak | Hata veri seti |
| 5. Tespit | Hataları anında tanımak | Öğrenilmiş tespit modeli |
| 6. Kapalı döngü | Hataya göre düzeltme yapmak | Uygulama sırasında düzeltme yapan sistem |
| 7. VLM | Strateji seçmek ve yeniden planlamak | Tam mimari |
| 8. Deneyler | Sistemin gerçekten işe yaradığını göstermek | Sonuç ve ablasyon tabloları |
| 9. Teslim | Sonuçları raporlamak | Rapor, sunum, kod |
| 10. İsteğe bağlı | Katkıyı genişletmek | Hata tahmini, ek doğrulama |

## Faz 0–2: Kurulum ve oracle sistem

### Faz 0: Hazırlık

- [ ] robosuite ve MuJoCo'yu kur, örnek Panda görevini çalıştır
- [ ] `nvidia-smi` ile RTX 3050'nin VRAM miktarını kontrol et
- [ ] Kod deposunu ve klasör yapısını oluştur: ortam, algı, izleyici, kontrol, planlayıcı, deneyler
- [ ] YAML tabanlı ayar sistemini kur
- [ ] Ablasyon anahtarlarını baştan ekle: `recovery_on`, `use_torque`, `use_gripper_width`, `perception`, `monitor`, `planner`
- [ ] Kayıt sistemini kur: zaman damgalı sinyaller, olaylar, video, rastgele tohum

**Çıktı:** Tek komutla çalışan ve kayıt alan boş deney altyapısı.

### Faz 1: Simülasyon görevleri

- [ ] robosuite `Lift` görevinden ince nesne görevi türet
- [ ] 2, 5 ve 10 mm kalınlıkta kutu ve disk nesneleri ekle
- [ ] Masa kenarına ulaşılabilen, duvarsız sahneyi kur
- [ ] Nesne pozu, boyutu, kütlesi ve sürtünmesi için rastgeleliği ekle
- [ ] Başarı ölçütünü yaz: nesne 2 saniye havada kalır
- [ ] Yan yana iki RGB kamera ekle (örneğin 12 cm baseline) ve masaya doku ver
- [ ] Gripper açıklığını ve eklem torklarını gözlemlere ekle
- [ ] İnce nesnede temas ve sürtünme ayarlarını test et

**Çıktı:** Tekrarlanabilir ince nesne görevleri.

**Geçiş ölçütü:** Elle verilen itme komutlarında nesne gerçekçi kayıyor ve masaya gömülmüyor.

### Faz 2: Primitifler ve oracle sistem

- [ ] Kaydırma, eğme, parmak sokma, kapatma ve kaldırma primitiflerini yaz
- [ ] Her stratejiyi bir durum makinesi olarak tanımla: Yaklaş → İt → Hizalan → Kapat → Kaldır → Tut
- [ ] Güvenlik katmanını ekle: kuvvet sınırı aşılırsa dur ve geri çekil
- [ ] Sistemi simülasyonun gerçek nesne durumuyla çalıştır
- [ ] Her kalınlıkta başarı oranını ölç

**Çıktı:** Oracle sistem ve ulaşılabilecek üst sınır.

**Geçiş ölçütü:** 5 mm nesnede kararlı başarı. 2 mm başarısız olursa kapsamı erkenden daralt.

## Faz 3–4: Algı ve veri

### Faz 3: Algı

- [ ] Önce simülasyon derinliğine gürültü ekleyen basit bir algı modu yaz
- [ ] Fast-FoundationStereo'yu düşük çözünürlükte RTX 3050'de dene
- [ ] Sığmazsa stereo çıkarımı ayrı bir GPU'da veya çevrimdışı çalıştır
- [ ] Disparity haritasını derinliğe ve robot tabanı koordinatına çevir
- [ ] Masa düzlemini RANSAC ile bul
- [ ] Nesneyi bölütle: başta simülasyon maskesi, sonra RGB tabanlı yöntem
- [ ] Kalınlık, poz, kenara mesafe ve belirsizlik tahmini çıkar
- [ ] Algı gecikmesini ölç ve sisteme yapay olarak ekle
- [ ] 2, 5 ve 10 mm için algı hatasını raporla (RQ1)

**Çıktı:** Üç algı modu: oracle, gürültülü derinlik ve stereo.

**Geçiş ölçütü:** 5–10 mm nesnelerde kalınlık hatası yaklaşık 1 mm altında. Bu ilk hedeftir ve sınırlar ölçüme göre güncellenir.

### Faz 4: Hata verisi

- [ ] Düzeltme kapalıyken çok sayıda deneme çalıştır
- [ ] Daha çeşitli hata için itme yüksekliği, hız ve kavrama konumunu bilerek boz
- [ ] Hata türlerini tanımla: normal, temas yok, aşırı dönme, aşırı taşma, ıskalama, kayma, düşme
- [ ] Etiketleri MuJoCo temas bilgisi ve nesne pozundan otomatik üret
- [ ] Model girdilerini kaydet: gripper açıklığı, eklem torkları, uç işlevci pozu, algı çıktıları
- [ ] Gerçek nesne durumunu yalnızca etiket için kullan, model girdisine koyma
- [ ] Veriyi eğitim, doğrulama ve test olarak ayır; testte görülmemiş nesneler olsun

**Çıktı:** Zaman damgalı ve etiketli hata veri seti.

**Geçiş ölçütü:** Her hata türünden yeterli sayıda örnek var.

## Faz 5–7: Kapalı döngü ve planlayıcı

### Faz 5: Tespit modeli

- [ ] Karşılaştırma için kural tabanlı izleyiciyi yaz
- [ ] Son 0,5–1 saniyelik pencereden hata türünü tahmin eden küçük bir MLP veya GRU modeli kur
- [ ] Sınıf dengesizliği için ağırlıklı kayıp kullan
- [ ] Yanlış alarmı azaltmak için hatayı birkaç ardışık adımda doğrula
- [ ] Çevrimdışı ölç: F1, hata türü karışıklık matrisi, tespit gecikmesi, yanlış alarm (RQ2)
- [ ] Modelin kontrol döngüsüne yetecek kadar hızlı çalıştığını ölç

**Çıktı:** Öğrenilmiş ve kural tabanlı iki tespit modülü.

**Geçiş ölçütü:** Öğrenilmiş model, görülmemiş nesnelerde kural tabanlı izleyiciye yakın veya daha iyi.

### Faz 6: Kapalı döngü düzeltme

- [ ] Her hata türü için düzeltme tablosunu yaz: geri çekil ve alçaktan yaklaş, yeniden hizala, nesneyi geri çek, aç ve tekrar kavra
- [ ] Karar sırasını uygula: güvenlik > hata > ilerleme
- [ ] Aynı hata için deneme hakkı koy (örneğin 2)
- [ ] Hak dolunca veya durum tanınmayınca yeniden planlamayı tetikle
- [ ] Önce kural tabanlı planlayıcıyla uçtan uca çalıştır
- [ ] Başarıyı düzeltmeli ve düzeltmesiz karşılaştır

**Çıktı:** Kural tabanlı planlayıcıyla çalışan kapalı döngü sistem.

**Geçiş ölçütü:** Düzeltme, özellikle 2 ve 5 mm nesnelerde başarıyı artırıyor.

### Faz 7: VLM planlayıcı

- [ ] API üzerinden kullanılacak VLM'i seç
- [ ] Girdiyi tanımla: görüntü, ölçülen kalınlık, kenar mesafesi, belirsizlik, son hata türü
- [ ] Çıktıyı sabit bir JSON şemasıyla al: strateji ve parametreler
- [ ] Geçersiz çıktıda kural tabanlı planlayıcıya düş
- [ ] Hata sonrası yeniden planlamayı bağla
- [ ] VLM gecikmesini ölç
- [ ] Strateji doğruluğunu oracle sistemin en iyi stratejisiyle karşılaştır (RQ4)

**Çıktı:** Tüm modülleriyle çalışan tam sistem.

**Geçiş ölçütü:** Tam sistem tüm görevlerde hatasız çalışıyor ve sonuçlar kaydediliyor.

## Faz 8–10: Deneyler ve teslim

### Faz 8: Deneyler ve ablasyonlar

- [ ] Temel yöntemleri çalıştır: FlatLab Slide benzeri kenara itme, açık döngü sistem, kural tabanlı planlayıcı
- [ ] DexDiff benzeri açık döngü karşılaştırmasını belirle: kendi sistemimizin düzeltmesiz sürümü mi, yeniden eğitilmiş diffusion policy mi?
- [ ] Öğrenilmiş uçtan uca temel yöntem: oracle demolarıyla küçük bir ACT / diffusion policy eğit (LeRobot, 4 GB VRAM'e sığar) ve modüler sistemle karşılaştır. OpenVLA / π0 sıfır atış denemesi isteğe bağlı (4 GB'a sığmaz, bulut GPU gerekir; yalnızca negatif sonuç olarak raporlanır)
- [ ] Ablasyonları ayar anahtarlarıyla çalıştır:
  - Düzeltme yok
  - Tork veya gripper açıklığı yok
  - Algı modu: oracle, gürültülü derinlik, stereo
  - Kural tabanlı ve öğrenilmiş izleyici
  - Planlayıcıya ölçülen geometri verilmeden
- [ ] Her nesne ve kalınlık için 50 deneme yap, aynı rastgele tohumları kullan
- [ ] Başarı, düşürme, çarpışma, düzeltme sayısı ve süreyi %95 güven aralığıyla raporla
- [ ] Genellemeyi test et: görülmemiş boyut, sürtünme, kütle ve kamera konumu

**Çıktı:** RQ1–RQ4'ü cevaplayan sonuç tabloları ve grafikler.

### Faz 9: Raporlama ve teslim

- [ ] Sonuç tablolarını, grafikleri ve örnek videoları hazırla
- [ ] Başarısız durumları ve sınırları analiz et
- [ ] Kodu, sahne dosyalarını, rastgele tohumları ve hata etiketlerini yayımla
- [ ] Raporu ve sunumu sonuçlarla güncelle

**Çıktı:** Rapor, sunum ve tekrar üretilebilir kod.

### Faz 10: İsteğe bağlı işler

- [ ] Aynı veriyle hata tahmini başlığı ekle (0,25, 0,5 ve 1 saniye ufuk)
- [ ] Önleyici düzeltmeyi tepkisel düzeltmeyle karşılaştır
- [ ] Güçlü bir GPU varsa Isaac Sim ve FlatLab nesneleriyle doğrula
- [ ] Mümkünse gerçek Panda'da kısa bir test yap

**Açık soru:** Teslim tarihi nedir? Tarih belli olunca fazlara süre eklenebilir.
