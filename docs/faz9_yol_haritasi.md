# Faz 9: Beceri tabanlı ince nesne kavrama (yol haritası)

Kaynak: `İnce Nesne Kavrama Beceri Tabanlı Formülasyon.md`. Faz 0–8 bu formülasyondaki **C becerisini (kenara kaydırma)** kurdu ve değerlendirdi. Faz 9 kalan becerileri (A doğrudan sıkıştırma, B eksen boyunca çıkarma, D duvara yaslayıp kaldırma, isteğe bağlı E hazırlık) ekler ve sahneye göre beceri seçen bir üst katman kurar.

## Başlangıç noktası (Faz 8'den)

- En iyi C sistemi: SGBM stereo, feedback modu `grip_20`, itme sonrası doğrulama, izleyici ve kapalı çevrim kurtarma (`configs/final.yaml`). Yeni tohumlarda kural izleyiciyle %96,4, SGBM verisiyle eğitilmiş öğrenilmiş izleyiciyle %96,0 (p=0,69, ayırt edilemez).
- **VLM planlayıcı C içinde katkı yapmadı.** Her bölümde `slide_pinch_mid` seçti ve `grip_20`'den biraz kötüydü. Neden: seçim aynı becerinin parametre değerleri arasındaydı ve feedback modu bu kararı zaten ölçümle veriyordu. Faz 9'un ana iddiası buradan çıkar: VLM'in yeri parametre seçimi değil, **sahneye göre farklı beceriler arasında seçim**.
- Kural izleyici öğrenilmiş izleyiciyle eşit çıktı. Yeni becerilerde önce kural izleyici kurulur.
- Öğrenilen ders: izleyici verisi dağıtımdaki modla toplanmalı. Eski monitör `adaptive` modda toplanan veriyle eğitildi, `grip_20`'de çalıştırıldı ve yanlış alarmlar üretti (hipotez, test edilmedi).
- Kol menzili: itici başlangıcı y < ~0,13 m olduğunda dirsek eklemi sınıra dayanıyor (Broad incelemesi). Uygulanabilirlik filtresinde bu sınır kullanılır.

## Mimari

```
stereo (SGBM) -> sahne özellikleri (h_e, L/W/t, kesit, d_edge, duvarlar h_w, boşluk c_i)
              -> uygulanabilirlik filtreleri phi_k (geometri, kural)     # fiziksel olarak imkansız becerileri eler
VLM (RGB + özellik metni) -> ortam tipi + uygulanabilir beceriler arasından seçim
              -> beceri durum makinesi (aşamalar) -> beceriye özgü izleyici -> kurtarma / yeniden seçim
```

VLM yalnızca filtreden geçen beceriler arasından seçim yapar. Böylece fiziksel olarak imkansız bir plan üretemez.

## Fazlar

| Faz | İş | Risk | Kaba süre |
|---|---|---|---|
| **9.0 Altyapı** | Beceri arayüzü (`Skill`: uygulanabilirlik, parametreler, aşamalar, kurtarma tanımı), sahne özellikleri, beceri kaydı. C becerisi bu arayüze taşınır. Regresyon: aynı tohumlarda eski yolla birebir aynı sonuç | düşük | 1–2 gün |
| **9.1 Sahneler** | Robosuite varlıkları: kalem/pipet (silindir), kenarı yüksek tabak (disk ve halka), kalemlik (içi boş silindir, dik veya eğik kalem), çekmece (4 duvarlı kutu; yükseklik ≥ L·sin θ* + δ, mevcut 3 cm'lik duvarlar yetmez). Karışık sahne havuzu ve tohumlar | düşük | 2 gün |
| **9.2 Algı özellikleri** | Stereo noktalarından h_e, kesit tipi (yassı/silindir), ana eksen, d_edge, duvar mesafe ve yükseklikleri, c_i. Kalemlikte kalemi tutucudan ayıran maske. Ölçüm hatası oracle'a karşı raporlanır | orta | 2–3 gün |
| **9.3 A: Doğrudan sıkıştırma** (+ tabak için A2 rim_lift: alttan kaldırma) | Hizalan, kuvvetle temas edene dek in, kapat, kaldır. **h_min ve l_c kalibrasyonu**: giderek incelen nesnelerde doğrudan kavrama denenir, başarının düştüğü sınır ölçülür. Bu kalibrasyon A ile C arasındaki sınırı belirler | düşük | 2 gün |
| **9.4 B: Eksen boyunca çıkarma** | Eksene hizalı yaklaşma (eğik kalem için tam yönelim), açıkta kalan kısmı kavrama, eksen boyunca çekme. Sıkışma kontrolü: tork var ama yükselme yok | orta | 2–3 gün |
| **9.5 D: Duvara yaslama** | Duvara it, yakın uçtan bastırıp duvara doğru sürükle (uzak uç duvara tırmanır), bırak ve açının kararlı olduğunu doğrula (θ ≥ ~37°, μ=0,5), plakaya dik kavra, kaldır. **En riskli iş.** Önce 1–2 günlük fizibilite denemesi: 2–10 mm nesne MuJoCo temasında gerçekten dönüyor mu? Dönmüyorsa D'nin kapsamı daraltılır (örneğin yalnızca ≥5 mm) | **yüksek** | 4–6 gün |
| **9.6 İzleyiciler** | Önce her beceri için aşama bazlı kural izleyici. Öğrenilmiş izleyici gerekirse ayrı modeller yerine **tek GRU, beceri kimliği ve aşama girdisiyle** (veri paylaşılır, beceri başına ~2000 bölüm toplamak gerekmez). Veri dağıtımdaki modla toplanır | orta | 3–4 gün |
| **9.7 Seçici** | VLM seçici (gemma3, yalnızca uygulanabilir becerilerle sınırlı). Temel yöntemler: sabit öncelik kuralı (A > B > D > C), lojistik regresyon (sahne özellikleri -> başarı), oracle seçici (her sahnede en iyi beceri, üst sınır) | düşük | 2 gün |
| **9.8 Deneyler** | Sahne × beceri başarı matrisi, seçim doğruluğu, uçtan uca başarı. Ablasyonlar: filtresiz VLM, filtre ve kural, filtre ve VLM, oracle seçici. C sonuçları (Faz 8) ana tablo olarak kalır | düşük | 3–4 gün (koşu süresi) |

Toplam kabaca 3–4 hafta, D zorlanırsa bir hafta daha. Önerilen sıra: 9.0 → 9.1 → 9.3 (A ve kalibrasyon) → 9.7'nin sabit öncelikli seçicisi. Böylece erkenden A/C arasında seçim yapan, çalışan bir sistem çıkar. Ardından B, D, izleyiciler ve VLM gelir.

## Dikkat edilecekler

- **VLM'in katkısını gösterecek sahne gerekli.** Çoğu sahnede geometri filtresi tek beceri bırakırsa VLM yine bir şey eklemez. Havuza bilerek anlamsal bilgi gerektiren belirsiz sahneler konmalı: alçak duvarlı tepsi mi çekmece mi, kalemlik mi bardak mı, kırılganlık. Aksi halde sonuç "VLM = kural" olur.
- **Kapsam dışı kalanlar açıkça raporlanmalı.** L < ~45–60 mm olan kısa ve ince nesnelerde (bozuk para) C'nin taşma aralığı boştur, D'de de kavrama boşluğu (s·sin θ) yetmeyebilir. Bunlar "uygulanamaz" olarak raporlanır, bu da filtrenin doğru çalıştığını gösteren bir test olur.
- Tabak kenarının altına parmak sokmak (kepçeleme) Panda parmakları kalın olduğu için kapsam dışıdır (formülasyon belgesi).
- **Hazırlık becerisi (E)** son sıradadır veya isteğe bağlıdır. Dağınık sahne algısı ayrı bir proje kadar iş.
- Faz 8'de yapılmayan öğrenilmiş uçtan uca temel yöntem (ACT/diffusion) hâlâ açık. Teslim tarihi kısaysa D ile bu iş arasında seçim yapmak gerekir.
- Teslim tarihi belli değil. Belli olunca süreler sıkıştırılacak.

## Durum

- [x] 9.0 Altyapı (ayrıntı: `docs/faz9_notlar.md`)
- [x] 9.1 Sahneler (`docs/faz9_notlar.md`)
- [x] 9.2 Algı özellikleri (tepe stereo çifti, sınıflandırma ve kenar engeli 1140/1140)
- [x] 9.3 A: Doğrudan sıkıştırma ve h_min kalibrasyonu (yassı 7 mm, yuvarlak 2 mm; l_c ölçülmedi)
- [x] 9.4 B: Eksen boyunca çıkarma (kalemlik sahnesinde yükseltilmiş montaj; 38/40 sim, 38/40 SGBM)
- [x] 9.5 D: Duvara yaslama, fizibilite denemesi: bu kurulumda olumsuz (itme/bastırma 64 denemede en büyük eğim 0,8°; alttan kepçeleme 72 denemede 0 kaldırma). Kullanıcı kararı: D kapsam dışı
- [x] 9.6 Kapalı çevrim (kural izleyici + yeniden ölç / yeniden seç / yeniden başlat): kasıtlı hatayla A 56,7→100, rim_lift 40→76,7, B 40→96,7
- [x] 9.7 Seçici (kural, rastgele, lojistik regresyon, VLM gemma3 / qwen2.5vl, oracle) sahne×beceri matrisinde (180 sahne, SGBM, kapalı çevrim): filtreyle tüm seçiciler eşit (%88,3–89,4; oracle 92,2, p=0,062). Filtresiz gemma3 %77,2 (p<0,001): uygulanabilirlik filtresi asıl katkı
- [x] 9.8 Deneyler: uçtan uca (yeni tohumlar, SGBM, kapalı çevrim) kapsamdaki sahnelerde sistem %97,8, yalnız C (Faz 8) %64,7 (106/0, p<10⁻¹⁹); kalem, tabak, kalemlik 120/120. Bozuk para ve küçük kartlar "kapsam dışı" beklenirken A ile kaldırılabiliyor: A'nın h_min'i boya bağlı yapıldı, yeni tohumlarda kısa nesneler 7/120 → 81/120. Çekmecede ret doğru (zorlanan beceriler 6/120)
