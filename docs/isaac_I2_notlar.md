# Isaac Sim I2 notu: oracle algı, açık çevrim (izleyici/kurtarma yok), FlatLab nesneleri

Tarih: 2026-12-11. Yol haritası: `docs/isaac_yol_haritasi.md` I2. MuJoCo burada çalıştırılmadı; referanslar `docs/faz8_notlar.md`.

## Koşul
- Beceri C (`isaac/skill_c.py`): it -> hizalan -> sok -> sık -> kaldır -> tut. Nesne durumu simülatörden (oracle).
- Taşırma hedefi `grip_20` (`configs/final.yaml`): min(20 mm, merkezden uca - 2 mm). İzleyici ve kurtarma yok, tek deneme.
- Güvenlik katmanı açık (40 N / 80 N). 2 havuz x 5 kalınlık x 20 tohum (0-19) = 200 bölüm.
  - kutu: FlatLab görülen havuzu (Book1-4, Magazine1-5, Photo_Album1-3); disk: FlatLab Disk1-6.
- Komut: `isaac/run_skill_c.py --n 20 --pool {seen,disk} --thickness T`. Sonuçlar `results/isaac/i2/`, log `results/isaac/i2/run.log`.

## Sonuç (v1: PhysX varsayılan sürtünme birleştirme = ortalama)
| | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm | toplam |
|---|---|---|---|---|---|---|
| kutu (FlatLab görülen) | 16/20 | 17/20 | 19/20 | 19/20 | 20/20 | **91/100** |
| disk (FlatLab Disk) | 13/20 | 15/20 | 9/20 | 12/20 | 14/20 | **63/100** |

- MuJoCo karşılığı (oracle algı, izleyici yok, `grip_20`, düz kutu/disk, 500 bölüm): **500/500**.
  Nesneler farklı (MuJoCo'da prosedürel kutu/silindir), doğrudan karşılaştırma değil.
- Güvenlik: hiç tetiklenmedi. En büyük robot-masa kuvveti 27,7 N, robot-diğer ~0 N.
- Hız: gerçek zamanın 3,7 katı, bölüm başına 9,1 s.

## Hatalar (46)
- `fail:close` 28, `fail:insert` 10, `fail:hold` 8.
- **Disk2: 20/20 başarısız.** Disk2 (ve Disk3) düz değil, yüzey kavisli/eğik (I3 notuna bakın); dışbükey zarf çarpışması
  gerçek şekle uymuyor. Disk2 hariç diskler: 63/80.
- **Disklerde itme sonrası taşma hedefi aşıyor:** taşma ortancası 20,6 mm ama %10'u 27 mm'nin üstünde (38 mm'ye kadar);
  kutularda %90'lık dilim 20,8 mm. Taşma çok büyüyünce disk kenardan düşüyor, parmaklar boş kapanıyor (aralık 0,2 mm).
- Magazine5: 6 hata, 5'i `hold` (kavrandı, kaldırırken kaydı).

## Olası neden ve sonraki adım
PhysX iki yüzeyin sürtünmesini varsayılan olarak **ortalama** ile birleştiriyor; MuJoCo **büyük olanı** alıyor.
Masa 0,3, nesne 0,3-0,8 olduğundan Isaac'te nesne-masa sürtünmesi MuJoCo'dakinden düşük, disk itmeden sonra daha çok kayıyor.
Yol haritası bu riski adıyla söylüyor ("sürtünme birleştirme modu"). v2: nesne malzemesine `frictionCombineMode = max`
verilip I2 aynı tohumlarla yeniden koşulacak.

## v2: sürtünme birleştirme = max (aynı tohumlar; `results/isaac/i2_v2/`)
| | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm | toplam |
|---|---|---|---|---|---|---|
| kutu | 10/20 | 17/20 | 19/20 | 19/20 | 20/20 | **85/100** (v1 91) |
| disk | 14/20 | 14/20 | 13/20 | 11/20 | 13/20 | **65/100** (v1 63) |

- Toplam 150/200, v1 154/200: **iyileşme yok.** Diskte itme sonrası kayma azaldı (5 mm: 9 -> 13), ama 2 mm kutuda
  `fail:hold` arttı (kaldırırken nesne masaya sürtünerek parmaktan kayıyor). Hata türleri: close 24, hold 18, insert 5,
  pusher_passed_object 3.
- MuJoCo kuralına (max) daha sadık, sonuç olarak daha iyi değil. **Varsayılan şu an `max`** (`Cfg.friction_combine`); karar kullanıcıda.
- Not: disk 5-10 mm hücreleri koşarken güvenlik kuvvet ölçümü değişti (yalnız normal bileşen, 2 adım süreklilik; I4 notu).
  I2'de güvenlik hiç tetiklenmediği için sonuçlar etkilenmez.
