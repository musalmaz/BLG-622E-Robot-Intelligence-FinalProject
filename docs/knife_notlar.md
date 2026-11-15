# Bıçak nesnesi (`data/knife.png`'den esinlenen sahne)

Fotoğraf: tezgâh kenarında yatan, bıçak ucu/ağzı kenardan taşan şef bıçağı. Bu, projenin "ince nesneyi kenara it, taşan kısmından tut" görevinin gerçek hayat karşılığı; simülasyona bıçak olarak taşındı.

## Ne eklendi
- `tools/make_knife_asset.py`: FlatLab mesh formatında (manifest + extrude edilmiş poligon parçaları) **kodla üretilen** düz bıçak. `Knife1` şef bıçağı (çelik bıçak, bolster, siyah sap, 3 perçin), `Knife2` ince maket bıçağı. Çıktı `thinobj/env/assets/flatlab/Knife/`. Çelik ve sap için ince taneli doku var (stereo eşleştirme için). Telifli dış model yok.
- `thinobj/env/pools.py`: `KNIFE` havuzu (`override("knife")`).
- `thinobj/env/thin_lift.py`: `Knife` kategorisi `object_pool` boşken (hepsi) **havuza girmez**, yalnız adıyla seçilir (mevcut deneyler değişmesin diye). Bıçak için başlangıç yönü ayrıca örnekleniyor (aşağıda).
- `thinobj/config.py`: `env.thin.knife_yaw_limit_deg` (55).
- `tests/test_knife.py`.

Kullanım:
```
python run_oracle.py --shape box --thickness 2 3 control.overhang_mode=feedback \
    env.thin.object_style=flatlab "env.thin.object_pool=[Knife/Knife1,Knife/Knife2]"
PYTHONPATH=. python tools/preview_scene.py --assets Knife/Knife1 Knife/Knife2 --thickness 3
```

## Neyin gerçekçi OLMADIĞI
- Fizik hâlâ kutu: bıçak, FlatLab nesneleri gibi yalnız **görünüm**; çarpışma ve kütle ince bir dikdörtgen kutu. Uç sivri görünür ama çarpışma kutusu dikdörtgen.
- Ölçek: mevcut sisteme uyması için (itici başlangıcı kol menzilinde kalsın) kitapla aynı çevrel yarıçap kullanılıyor, yani bıçak ~11 cm uzunluğunda, ~2 cm genişlikte (gerçek şef bıçağının yaklaşık üçte biri).
- Düz kalınlık: sap ve bıçak aynı kalınlıkta (sap kalın değil); gerçek bıçak ucu ağıza doğru incelir.
- Bıçak kalınlığı 2–3 mm gerçekçi; 5/10 mm bıçak gerçekçi değil, yalnız sistem testi için.

## Sonuç (oracle algı, `overhang_mode=feedback`, 10 tohum/hücre)
| kalınlık | başarı |
|---|---|
| 2 mm | 10/10 |
| 3 mm | 10/10 |
| 5 mm | 8/10 |
| 10 mm | 6/10 |

Hatalar `com_past_edge` (itme sırasında ağırlık merkezi kenara geliyor), tek `fail:close`. `adaptive` ile de aynı tohumlarda benzer hata görüldü (5 mm: 3/6).

## Bilinen sınır: kenara paralel yatan bıçak
Uzun nesne kenara paralel (uzun eksen ±60–120° yaw) yatarsa itme-sonra-kavrama çalışmıyor (yaw aralığı başına 4 tohum, 3 mm: 60–90° → 1/4, 90–120° → 1/4; diğer aralıklar 4/4). Sebep: 2 cm genişlikte kenara paralel bir bıçakta ağırlık merkezi kenarın içinde kalırken en fazla ~8 mm taşma sağlanır; kavrama için hedef 14 mm. Bıçağı önce döndürmek (uçtan itme) gerekir; bu strateji kütüphanesinde yok. Bu yüzden bıçak için başlangıç yönü, uzun eksen itme yönünün ±55° içinde olacak şekilde örnekleniyor (kenara dik ya da fotoğraftaki gibi çapraz). Bu, görevin **kolaylaştırılmış** bir hâlidir; "her yönde bıçak" iddiası yapılmamalı. Örnek sayıları küçük (4–10).

## Yapılmadı
- Algı modları (gürültülü/SGBM/FFS) ve kapalı çevrim izleyici bıçakla denenmedi; segmentasyon U-Net'i bıçağı hiç görmedi (yeni sınıf).
- Kenara paralel yönler için strateji (döndürerek itme) yok.
