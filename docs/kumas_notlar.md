# Kumaş (beceri G) ve rapordan sonra eklenen diğer nesneler

Bütün sonuçlar MuJoCo simülasyonundandır.

## Beceri G: kumaşı sıkıştırıp toplama

- Açık el kumaşın üstüne iner ve eklem torklarından kestirilen dikey kuvvet 6 N artınca durur. Kumaş kalınlığı ya da sabit yükseklik kullanılmaz.
- El, hissedilen temasın biraz altına bastırırken parmaklar kapanır, kumaşı aralarında katlar ve kaldırır.
- **Başarı:** kumaşın en az %30'u havada, el 8 cm'nin üstünde, parmak açıklığı 15 mm'nin altında.
- **Algı:** gürültülü derinlik (stereo değil).
- **Sahne zorluğu** (`randomize`, `thinobj/env/cloth.py`): kalınlık 1,5-4 mm, parmak sürtünmesi 0,35-1,5, %40 katlı, kalanların %35'inde altta gizli sert kutu, algılanan konumda eksen başına 15 mm standart sapmalı sabit hata.

## Eğitim verisi (1. tur)

480 bölüm, rastgele tutuş parametreleri, tohumlar 810000+ (`tools/run_cloth_hard.sh`). Tekrar kararı simülatörün gerçek bilgisiyle verildi; bu sayılar sistem başarısı değildir.

- İlk denemede 392/480, en fazla 3 denemede 473/480 kaldırma.
- 121 başarısız deneme: 85 ıskalama, 17 kayma, 10 engellenme, 9 kısmi kaldırma (hata etiketi yok).
- 3-4 mm bastırma, merkeze 4 cm'den yakın: 52/53. 0-3 mm: 103/121.

İzleyiciler, 5 katlı çapraz doğrulama (bölüme göre ayrılmış):

| izleyici | yanlış alarm | yakalanan hata |
|---|---|---|
| kural: açıklık < 1,5 mm veya > 15 mm | 2/473 | 109/121 |
| GRU, en olası sınıf (iki eğitim) | 42-67/473 | 107-109/121 |
| GRU, P(hata) > 0,97 | 4/473 | 99/121 |

Planlanan 2. tur koşulmadı: model seçimli tutuşlar daha çok başarı üretirdi, eksik olan ise hata örneğiydi.

## Son karşılaştırma

100 yeni sahne, bütün koşullarda aynı (`tools/run_cloth_final.sh`, `tools/cloth_table.py`). Modeller yalnız 1. turla eğitildi. 0,97 eşiği ve 3,5 mm bastırma 1. tur verisinden seçildi.

| condition | success | 95 % CI | flat | fold | hidden | mean attempts | false alarms (1st pinch) | failures caught (1st pinch) |
|---|---|---|---|---|---|---|---|---|
| open_p2 | 82/100 | 73.3-88.3 | 35/42 | 30/35 | 17/23 | 1.00 | - | - |
| open_p35 | 89/100 | 81.4-93.7 | 40/42 | 32/35 | 17/23 | 1.00 | - | - |
| rule_repeat | 94/100 | 87.5-97.2 | 41/42 | 34/35 | 19/23 | 1.14 | 1/89 | 9/11 |
| gru_repeat | 93/100 | 86.3-96.6 | 41/42 | 34/35 | 18/23 | 1.14 | 0/89 | 9/11 |
| rule_learned | 97/100 | 91.5-99.0 | 41/42 | 33/35 | 23/23 | 1.12 | 1/89 | 9/11 |
| gru_learned | 97/100 | 91.5-99.0 | 41/42 | 33/35 | 23/23 | 1.11 | 0/89 | 9/11 |

| A | B | only A | only B | p |
|---|---|---|---|---|
| open_p2 | open_p35 | 2 | 9 | 0.0654 |
| open_p35 | rule_repeat | 0 | 5 | 0.0625 |
| open_p35 | gru_repeat | 0 | 4 | 0.125 |
| rule_repeat | gru_repeat | 1 | 0 | 1 |
| rule_repeat | rule_learned | 1 | 4 | 0.375 |
| gru_repeat | gru_learned | 1 | 5 | 0.219 |
| rule_learned | gru_learned | 0 | 0 | 1 |
| open_p35 | rule_learned | 0 | 8 | 0.00781 |
| open_p35 | gru_learned | 0 | 8 | 0.00781 |
| open_p2 | gru_learned | 1 | 16 | 0.000275 |

`open`: tek deneme, izleyici yok (2 / 3,5 mm). Diğerleri 3,5 mm, en fazla 3 deneme; `rule` / `gru`: izleyici; `repeat` / `learned`: alarmdan sonra aynı tutuş / öğrenilmiş kurtarma. p: iki yönlü kesin McNemar, çoklu karşılaştırma düzeltmesi yok.

- **Kapalı çevrim işe yarıyor:** öğrenilmiş kurtarmayla 97/100, aynı tutuşun tek denemesi 89/100 (8'e 0, p = 0,008).
- **İzleyiciler eşit:** öğrenilmiş kurtarmayla kural ve GRU aynı sahnelerde başarılı.
- **Öğrenilmiş kurtarma / aynı tutuşu tekrar:** 97'ye karşı 93-94; fark anlamlı değil (p = 0,22-0,38). Kazanç gizli kutulu sahnelerde (23/23'e karşı 18-19/23): aynı yere tekrar basmak yine kutuyu tutuyor. Bu ayrım sonradan yapıldı.
- **3,5 mm / 2 mm:** 89'a karşı 82, p = 0,065. Tek başına kesin değil, ama 1. tur verisiyle aynı yönde; varsayılan 3,5 mm yapıldı.
- **Kalan 3 hata** (iki `learned` koşulunda aynı): hepsinde son deneme alarm vermeden başarısız bitiyor, yani izleyici hatayı kaçırıyor.

**Sınırlar:** simülasyonda boş el yaklaşık 1,0 mm'ye kapanıyor, kumaş tutan el en az 1,2 mm'de kalıyor; açıklık ölçümünde gürültü yok. Kural bu yüzden gerçekte olacağından güçlü olabilir. Kumaş küçük (16,8 cm) ve düz ya da tek katlı; buruşuk giysi denenmedi.

Daha eski ölçümler (`results/cloth_first`, `results/cloth_hard_probe`) 2 mm bastırmayladır; `cloth_first` ayrıca eski temas ayarlarını kullanır. Son tabloyla doğrudan karşılaştırılmaz.

## Taranmış gerçek nesneler (Google Scanned Objects)

Kenara kaydırma, Faz 8 genelleme ayarı, 250 bölüm: 241/250 (%96,4; %95 GA 93,3-98,1). 3 mm en zoru: 43/50. Aynı ayarda önceki havuzlar %81,2-92,4, ama nesneler farklı olduğu için karşılaştırma eşleştirilmiş değildir (`tools/gso_table.py`).

## Bükülebilir levha

Kenara kaydırma, 2 ve 3 mm, sertlik başına 40 bölüm (`tools/run_bend_c.sh`):

| eklem sertliği (N m/rad) | 2 mm | 3 mm |
|---|---|---|
| rijit | 18/20 | 18/20 |
| 1e-1 | 18/20 | 19/20 |
| 1e-2 (kalın karton) | 18/20 | 17/20 |
| 1e-3 (ince karton) | 16/20 | 16/20 |
| 1e-4 (kâğıt) | 17/20 | 15/20 |

Yumuşadıkça hafif düşüş var; 20 bölümlük hücreler küçük farkları ayırt edemez. Kalınlık gerçek kâğıttan fazladır (2-3 mm).

## Duvara yaslama (D), kalın nesne

Simülatör pozuyla (algı yok), kalınlık başına 24 deneme (`tools/wall_lean_thick.py`): 5, 10 ve 15 mm'de devrilme yok; 20 mm'de 24/24 devrildi, 8/24 kaldırıldı. İnce nesneler için D kapsam dışı kalıyor.
