# İnce Nesne Kavrama: Beceri Tabanlı Formülasyon

Nov 19, 2026 · @AI

Kenara itme, ince nesne kavramanın yalnızca bir yoludur. Masadaki bir pipet doğrudan kavranmalı, kalemlikteki bir kalem ekseni boyunca çekilmeli, çekmecedeki bir kart ise kenara itilemediği için altından kaldırılmalıdır. Bu belge, bu durumları tek çatı altında toplayan uygulanabilir bir formülasyon önerir: **sahneyi ölçülebilir özelliklerle tanımla, her kavrama becerisinin ne zaman uygulanabileceğini koşullarla yaz ve uygulanabilir beceriler arasından birini seç.**

Bu yapı mevcut mimariye doğrudan oturur: stereo algı özellikleri ölçer, VLM seçimi yapar, durum makinesi ve izleyici beceriyi uygular ve denetler.

Önemli bir ayrım: belirleyici olan nesnenin kalınlığı değil, **parmakların ulaşabildiği kenar yüksekliğidir**. Bir tabak ince olsa da kenarı masadan yükselebilir ve doğrudan kavranabilir. Bir kart ise 0,5 mm'lik kenarıyla doğrudan kavranamaz.

## 1. Sahne tanımı

| Grup | Özellik | Kaynak |
| --- | --- | --- |
| Nesne | Boyutlar L ≥ W ≥ t, kesit tipi (yassı, silindir, düzensiz), duruş (yatık, dik, eğik), poz | Stereo |
| Erişilebilir kenar yüksekliği | h\_e: parmağın temas edebileceği en yüksek yan yüzey noktasının destek yüzeyine yüksekliği | Stereo |
| Ortam tipi | Açık masa, çekmece veya kutu, kalemlik gibi tutucu, dağınık sahne | VLM |
| Geometrik bağlam | Serbest kenara mesafe d\_edge, duvar mesafeleri ve yükseklikleri h\_w, nesne çevresindeki boşluk c\_i, üst boşluk H\_o | Stereo |
| Gripper | En büyük açıklık w\_max (Panda'da yaklaşık 80 mm), parmak genişliği b\_f ve kalınlığı h\_f, gerekli temas derinliği l\_c, en düşük kavrama yüksekliği h\_min | Sabit değerler ve kalibrasyon |

h\_min ve l\_c simülasyonda kalibre edilir: giderek incelen nesnelerde doğrudan kavrama denenir ve başarının düştüğü sınır ölçülür.

## 2. Beceri kütüphanesi

Her beceri için **uygulanabilirlik koşulu**, **geometriden hesaplanan parametreler** ve **izleyicinin denetleyeceği aşamalar** tanımlanır.

### A. Doğrudan sıkıştırma

Örnekler: masadaki pipet veya kalem, kenarı yüksek tabak.

- **Koşul:** h\_e ≥ h\_min, kavrama genişliği ≤ w\_max − δ ve iki yandaki boşluk c\_i ≥ b\_f + δ
- **Parametreler:** Kapama ekseni nesne eksenine dik; kavrama noktası ağırlık merkezine yakın. Parmaklar masaya hafifçe değene kadar iner; temas kuvvet eşiğiyle algılanır.
- **Aşamalar:** Hizalan → Masaya in → Kapat → Kaldır
- **Hata kontrolleri:** Açıklık sıfıra yakınsa ıskalama; açıklık h\_e veya çapa yakın değilse nesne yuvarlanmış veya kaymıştır.

### B. Eksen boyunca çıkarma

Örnek: kalemlikteki kalem.

- **Koşul:** Tutucunun üstünde kalan uzunluk h\_exp ≥ l\_c + δ
- **Parametreler:** Yaklaşma yönü kalemin ekseni α boyunca; yalnızca açığa çıkmış kısım kavranır. Kaldırma mesafesi, tutucu içindeki uzunluk + δ kadardır.
- **Aşamalar:** Eksene hizalan → Kavra → Eksen boyunca çek
- **Hata kontrolleri:** Tork artarken nesne yükselmiyorsa sıkışma vardır; yanal kuvvet sınırlanır ve eksen yeniden hizalanır.

### C. Kenara kaydırma

Örnekler: açık masadaki kart veya kitap.

- **Koşul:** h\_e < h\_min, serbest kenar ulaşılabilir ve yol üzerinde engel yok
- **Taşma aralığı:**
  - Parmağın girebilmesi için en az `o_min = l_c + δ`
  - Düzgün yoğunluklu nesnenin düşmemesi için en çok `o_max = L/2 − δ_s`
  - Bu nedenle beceri ancak `L > 2(l_c + δ + δ_s)` ise uygulanabilir. Örneğin l\_c = 20 mm, δ = δ\_s = 5 mm ise L > 60 mm olmalıdır. Bozuk para gibi kısa nesneler bu beceriyle alınamaz.
- **Aşamalar:** Üstüne bastır → Kenara kaydır → Kapama ekseni dikey olacak şekilde yönlen → Kavra → Kaldır
- **Hata kontrolleri:** Nesne gripper'la birlikte hareket etmiyor, fazla dönüyor veya o\_max aşıldı.

### D. Duvara yaslayıp kaldırma

Örnek: çekmecedeki kart veya düz nesne. Çekmecede serbest kenar olmadığı için nesne, bir kenarı masada, diğer kenarı duvarda kalacak şekilde eğik konuma getirilir. Böylece altında parmak için boşluk oluşur.

- **Koşul:** Ulaşılabilir bir duvar var ve `h_w ≥ L·sin θ* + δ`
- **Kararlılık:** Nesne merdiven gibi duvara yaslanır. Masa sürtünmesi μ\_t, duvar sürtünmesi μ\_w ise kendi başına durması için `tan θ ≥ (1 − μ_t·μ_w) / (2·μ_t)` gerekir. Örneğin μ\_t = μ\_w = 0,5 ise θ ≥ yaklaşık 37°.
- **Kavrama boşluğu:** Masaya değen kenardan s uzaklıktaki noktada nesnenin altındaki dikey boşluk yaklaşık s·sin θ olur. Parmağın girebilmesi için `s·sin θ ≥ h_f + δ` gerekir.
- **Hedef açı:** `θ* = max(θ_kararlılık + pay, asin((h_f + δ)/s))`
- **Aşamalar:** Duvara it → Döndürüp yasla → Bırak ve kararlılığı doğrula → Plaka düzlemine dik kapanarak kavra → Kaldır
- **Hata kontrolleri:** Nesne kalkmıyor, geri düşüyor veya duvarda kayıyor. Döndürme primitifinin temas noktası, bastırma kuvveti ve itme yönü simülasyonda ayarlanır; bu fikir Zhou & Held (CoRL 2023) ve ED-PMP'deki duvarla kavrama çalışmalarına dayanır.

### E. Hazırlık: nesneyi boş alana taşıma

- **Koşul:** Nesne başka nesnelere değiyor ve c\_i < b\_f + δ
- **İşlem:** Nesneyi boş alana itip ardından A–D becerilerinden birini uygula.

Tabak gibi kenar altına parmak sokmak gereken durumlarda (kepçeleme), standart Panda parmakları kalın olduğu için bu yöntem kapsam dışında bırakılır.

## 3. Beceri seçimi

1. **Uygulanabilir beceriler:** `A(s) = { k | φ_k(s) = 1 }`
2. **Seçim:** `k* = argmax_{k ∈ A(s)} [ P̂(başarı | s, k) − λ·Maliyet_k ]`
3. **Başlangıç sıralaması:** Doğrudan sıkıştırma > Eksen boyunca çıkarma > Duvara yaslama > Kenara kaydırma. Daha az temas ve adım, daha az hata riski demektir.
4. **Uygulanabilir beceri yoksa:** Önce Hazırlık becerisi denenir; yine yoksa görev uygulanamaz olarak raporlanır.

VLM'in rolü de netleşir: ortam tipini ve kırılganlık gibi anlamsal bilgileri sağlar, ama **yalnızca uygulanabilir beceriler arasından** seçim yapar. Böylece fiziksel olarak imkansız bir plan üretemez.

Öğrenilmiş bir seçici için basit bir yol: her beceri simülasyonda farklı sahnelerde çalıştırılır ve sahne özelliklerinden başarıyı tahmin eden bir lojistik regresyon eğitilir. Bu model, VLM seçicisiyle karşılaştırılacak temel yöntem olur.

## 4. Projeye etkisi

Bu formülasyon katkıyı kenara itmeyle sınırlı olmaktan çıkarıp **bağlama göre beceri seçimi + kapalı döngü** haline getirir. Dönem projesi için önerilen kapsam:

| Sahne | Beklenen beceri |
| --- | --- |
| Masada pipet veya kalem | A. Doğrudan sıkıştırma |
| Kenarı yüksek tabak | A. Doğrudan sıkıştırma |
| Kalemlikte kalem | B. Eksen boyunca çıkarma |
| Açık masada kart veya kitap | C. Kenara kaydırma |
| Çekmecede kart | D. Duvara yaslayıp kaldırma |

Robosuite'te çekmece için duvarlı bir kutu, kalemlik için içi boş bir silindir yeterlidir.

Formüllerdeki pay değerleri (δ, δ\_s) ve sürtünme katsayıları yalnızca başlangıç önerisidir; simülasyonda ölçülüp güncellenmelidir.
