# Isaac Sim notları: kenara kaydırma becerisi C (oracle)

Tarih: 2026-12-11. Makine: RTX 5070 Ti (16 GB), sürücü 580.196.07, Ubuntu 24.04, Core Ultra 7 265K, 64 GB RAM.

## Kurulum
- Isaac Sim 6.2.0.0, pip ile: `~/musa_work/isaacsim_env` (Python 3.12.3, venv).
  - `pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu130`
  - `pip install "isaacsim[all,extscache]==6.2.0.0" --extra-index-url https://pypi.nvidia.com`
- NVIDIA'nın test ettiği sürücü 595.58.03, ama 580 ile sorun çıkmadı; sürücü güncellenmedi.
- EULA: `OMNI_KIT_ACCEPT_EULA=YES` (betik kendisi ayarlıyor).
- Robot ve zemin varlıkları her açılışta NVIDIA'nın S3 sunucusundan geliyor; internet yoksa betik açılmaz
  (`Could not find assets root folder`). Bir kez DNS kesintisinde bu oldu.

## Kod
- `isaac/skill_c.py`: sahne + beceri C (itme, hizalanma, parmak sokma, kapatma, kaldırma, tutma), oracle nesne durumu.
- `isaac/run_skill_c.py`: N tohum koşturur, %95 Wilson aralığı, JSON. `--video yol_{seed}.mp4` her bölümü kaydeder,
  `--set anahtar=değer` `Cfg` alanlarını değiştirir.
- Çalıştırma: `~/musa_work/isaacsim_env/bin/python isaac/run_skill_c.py --n 30 --thickness 5`

## MuJoCo'dan ne aynı kaldı
- Sahne: masa üstü z = 0,8, masa 0,8 x 0,6 m, +y kenarı (y = 0,3) serbest. Panda tabanı (0, 0,72, 0,22), -y'ye bakar,
  aynı `home_q`. Nesne örnekleme aralıkları (`configs/oracle.yaml` + `ThinCfg`): yarı kenarlar 30 x 20 mm, ölçek 0,85-1,15,
  kütle 5-30 g, sürtünme 0,3-0,8, masa sürtünmesi 0,3, x -0,08..0,08, kenara uzaklık 3-9 cm, rastgele yaw.
- Primitifler ve parametreler aynı: 14 mm sabit taşırma hedefi, itme yüksekliği 9,9 mm, `pad_tcp_offset` 9 mm,
  25 adım kapatma, 12 cm kaldırma, 20 Hz denetim.
- Isaac'in `panda_hand` çerçevesi robosuite'in Panda uç işlevci çerçevesiyle aynı eksenlerde; `R_DOWN`, `R_MID`, `R_PINCH`
  değişmeden kullanıldı. TCP = el + 0,1034 m (parmak ucu 9 mm daha ileride, ölçüldü).
- Başarı ölçütü aynı: nesnenin alt yüzü masanın 4 cm üstünde 2 s.

## Ne değişti
- robosuite'in OSC denetleyicisi yerine PhysX Jacobian'ı ile sönümlü en küçük kareler (DLS) diferansiyel IK; eklem
  konum hedefi = ölçülen eklem + dq·dt (240 Hz fizik, 20 Hz denetim).
- Parmak kuvveti 20 N (robosuite'teki üst sınırla aynı).
- `move_safe`: itme başlangıcına inmeden önce 1 cm yukarıda hizalanma adımı eklendi (aşağıya bakın).
- Güvenlik katmanı (temas kuvveti sınırı) henüz yok.

## Hata ayıklama
1. İlk sürüm (2/5/10 mm, 30 tohum): 19/30, 23/30, 24/30. Baskın hata `push_unreachable`, her kalınlıkta aynı 6 tohumda.
   Neden: el yerçekiminden 1-4 mm sarkıyor; inişte son 1-2 cm yanal düzeltme parmak ucu masaya değerken yapılıyordu
   (uç masaya 0,3 mm girmiş, x'te 1,8 cm geride kalmış), sürtünme eli durduruyordu.
   Düzeltme: 1 cm yukarıda 6 mm toleransla hizalan, sonra dikey in.
2. Denenen ve geri alınan iki değişiklik (seçenek olarak duruyor, varsayılan kapalı):
   - Boş uzay (null-space) terimi `k_null=2`: el dönüşünü bozdu, 5 mm'de 0/30 (`align_timeout`).
   - Tümlevli eklem komutu `integrate=true` (sarkmayı giderir): takip hızlandı, itme 17-24 mm'ye taştı, 5 mm'de 5/30.

## Sonuç: MuJoCo faz 2 oracle ile karşılaştırma (kutu, 30 tohum, sabit 14 mm hedef)

| Kalınlık | Isaac Sim | MuJoCo (`results/faz2_fixed.json`) |
|---|---|---|
| 2 mm | 28/30 = %93 [79-98] | 29/30 |
| 5 mm | 29/30 = %97 [83-99] | 29/30 |
| 10 mm | 30/30 = %100 [89-100] | 27/30 |
| toplam | 87/90 | 85/90 |

- Fark anlamlı değil; güven aralıkları tamamen örtüşüyor. Tohumlar iki simülatörde aynı sahneyi üretmiyor
  (farklı rastgele sayı akışı), bu yüzden eşleştirilmiş test yapılamadı.
- Isaac'teki 3 hatanın üçü de `hold`: nesne kaldırıldıktan sonra kayıp düşüyor (kavrama aralığı 4,5-5,9 mm).
- Sonuçlar: `results/isaac/skill_c_oracle_box{2,5,10}mm.json`, log `results/isaac/run.log`.
  Video: `results/isaac/videos/skill_c_5mm_seed0.mp4` (git'e girmez, `.gitignore` mp4'leri dışlıyor).

## Sıradaki adımlar
- Disk şeklindeki nesne (MuJoCo'da 2 mm diskte itici üstten geçiyordu).
- FlatLab varlıkları (HuggingFace `Hwsss/FlatLab-Asset`, USD, CC-BY-4.0): hazır sahne veya benchmark kodu yok,
  yalnız 104 nesne. Nesneler bu sahneye referans olarak eklenecek.
- Algı (kamera), izleyici ve kurtarma.
