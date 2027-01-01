# π0.5-DROID ile karşılaştırma (2027-01-02)

Hazır, genel bir robot modeli (π0.5-DROID, açık ağırlık, eklem konumu çıktısı) bizim nesnelerde ne yapıyor? Aynı nesneler, aynı yerleşimler, aynı başarı ölçütü (nesne 2 s havada).

## Kurulum
- `~/musa_work/vla/`: `checkpoints/pi05_droid_jointpos` (12,4 GB), `openpi` (215abfb, kendi Python ortamı), `sim-evals` (3a6b0e8, sahneler ve Robotiq'li Franka), `client_pkgs` (msgpack).
- `tools/run_pi05_server.sh`: model sunucusu, 8000 numaralı kapı, yaklaşık 9 GB ekran belleği. `isaac/droid_robot.py`: robot, kameralar, 15 Hz; 15'lik parçanın ilk 8 hareketi uygulanıyor.
- **Özgünden fark:** `sim-evals` Isaac Sim 5.0 ve Isaac Lab kullanıyor. Diske sığmadığı için sahneler ve robot ayarları Isaac Sim 6.2'ye taşındı.
- `sim-evals` başarı ölçütü vermiyor. Buradaki ölçüt: nesne kabın içinde, tutucu 1 s açık.

| Kurulum kontrolü (`isaac/droid_check.py`) | başarı |
|---|---|
| küp → kase | 5/5 |
| konserve → kupa | 4/5 |
| muz → kutu | 4/5 |

## Sonuç
`tools/run_vla_pilot.sh` (π0.5), `tools/run_command_pilot.sh` (bizimki), `tools/summarize_vla.py`; ayrıntı `results/isaac/pi05/summary.txt`, yan yana videolar `results/isaac/pi05/clips/`.

| | π0.5-DROID | bizim sistem, aynı komut | bizim sistem, komutsuz (1 Ocak testi) |
|---|---|---|---|
| düz, 5 mm | 0/5 | 5/5 | 5/5 |
| tabak | 1/5 | 5/5 | 5/5 |
| kalem, "take the pen out of the mug" | 1/4 | 3/4 | 3/4 |
| küçük kumaş | 2/5 | 5/5 | 5/5 |
| **toplam** | **4/19** | **18/19** | 18/19 |
| kalem, "pick up the pen and hold it in the air" | 2/5 | 5/5 | 4/5 |

- Eşli fark: yalnız bizimki 15, yalnız π0.5 1 (McNemar p = 0,0005).
- **Geçersiz 1 bölüm** (kalem 1004202, ilk komut): kalem kupada sıkışıkken simülatör kolu savurdu, kalem 7 m'den yükseğe çıktı. İki sistemden de çıkarıldı (bizimki orada başarılıydı).
- π0.5 geçerli 4 kalemin hepsini 4 cm'nin üstüne çıkardı, yalnız birini 2 s tuttu. İlk komut "tut" demiyor; ikinci komut bu yüzden, ilk sonuçlar görüldükten sonra eklendi. Ana toplama girmiyor.
- π0.5 başarısız olduğu dört tabağın üçünde tutucuyu hiç kapatmadı; 5 mm'lik beş düz nesneden yalnız kutu 7 cm kalktı, tutulamadı.
- Bizim sistemin tek hatası plastik kalem, ilk komut: kupa maskesi çok küçük, hiç denemedi (komutsuz testteki hatanın aynısı). İkinci komutta maske yeterli çıktı.

## Dil komutu (`isaac/run_e2e.py --command`)
Komut VLM'in üç sorusunun başına ekleniyor (masada ne var, hedef hangisi, hangi beceri); komut yoksa sorular eskisiyle aynı. Beceriler dili anlamıyor: sistem her durumda nesneyi kaldırıp tutuyor. Masada tek nesne olduğu için komutun seçme yararı ölçülmedi.

## Bu karşılaştırma neyi göstermiyor
- Az bölüm: yerleşim başına tek deneme, grup başına 4-5 bölüm.
- **Özel sisteme karşı genel model:** becerilerimiz bu nesne türleri için geliştirildi, tabak, kalem ve kumaş nesneleri geliştirmede de kullanıldı. π0.5 bu nesnelerle eğitilmedi, uyarlanmadı.
- Nesneler serbest kenardan 3-9 cm içeride; bu düzen bizim kenara itme becerimize uygun.
- Robot farklı: π0.5 Robotiq 2F-85 ve kendi kameralarıyla, bizimki Panda eli ve stereo kamerayla.
- π0.5'e tanınanlar: kuvvet sınırı yok (bizde 120 N), bölüm başına 45 s. İki sistem de nesnenin adını komutta alıyor.
- π0.5 görüntüleri simülasyondan; gerçek görüntüde sonucu farklı olabilir.

## Sorunlar
- Kumaş simülasyonu, model sunucusu ve başka bir simülasyon açıkken 15 kez açılışta çöktü (robot başlatılırken, modelin ilk hareketinden önce). Tek başına ilk denemede açıldı; olası neden ekran belleği, kanıtlanmadı. Çöken açılışlar sonuç yazmadı.
- `isaac/skill_c.py`'de robot başlatma ayrı fonksiyona alındı (`_start_robot`); aynı 5 bölüm eski ve yeni kodla 5/5, adım farkı en çok 5.
