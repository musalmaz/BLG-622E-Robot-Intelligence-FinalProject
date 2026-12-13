# Devir notu: İnce nesne kavrama projesi (BLG622E)

Bu dosya, projeyi başka bir makinede (Isaac Sim kurulacak makine) sürdürecek Claude Code oturumu için yazıldı.
İlk dizüstü makinedeki oturumun hafızası buraya taşınmaz; gerekli bilgi bu dosyada ve `docs/` altında.
Son durum: 2026-12-11, commit `80aa7af` ve bu not.

## Proje
Simülasyondaki Franka Panda kolu, paralel çeneli tutucuyla masadaki ince nesneleri kavrıyor (kitap, kart, madeni para, kalem, tabak, kumaş vb.).
Simülasyon robosuite + MuJoCo ile yapıldı.
- Yol haritası: `Proje Yol Haritası İnce Nesne Kavrama.md`. Beceri formülasyonu: `İnce Nesne Kavrama Beceri Tabanlı Formülasyon.md`.
- Raporlar: `docs/report.md` (İngilizce, ders isterlerine göre; PDF `docs/report.pdf`) ve `docs/rapor.md` (Türkçe).
- Her fazın ayrıntıları: `docs/faz*_notlar.md`, `docs/kumas_notlar.md`, `docs/flatlab_notlar.md`.

## Bitenler (hepsi commitli ve pushlu)
- **Faz 0-8, kenara kaydırma becerisi C:** stereo algı (SGBM / Fast-FoundationStereo), hata izleyici (kural ve GRU) ve kurtarmalı kapalı çevrim.
  - Nihai sistem `configs/final.yaml`: SGBM + 20 mm taşırma + kural izleyici + kurtarma; planlayıcı yok.
  - Yeni tohumlarda %96.4. Ablasyonlarda tam sistem %98.6, açık çevrim %85.8.
  - VLM planlayıcı katkı yapmadı.
- **Faz 9, beceri kütüphanesi:**
  - A: doğrudan sıkıştırma. A2: tabağı alttan kaldırma. B: kalemlikten çekme. C: kenara kaydırma.
  - Sahneye göre beceri seçilir. Uçtan uca başarı %97.8, yalnız C ile %64.7.
- **Faz 10, dil komutlu sahneler:** hedef nesne + 3 dikkat dağıtıcı.
  - Doğru nesneyi bulma: sözlük tabanlı ayrıştırıcı %58.7, gemma3 %87, qwen2.5-vl %90.
  - VLM katkısı hedeflemede (dil anlama), beceri seçiminde değil.
- **Ek işler (`docs/kumas_notlar.md`):**
  - G, kumaşı sıkıştırarak toplama (MuJoCo flex): tek sıkıştırma 89/100, öğrenilmiş izleyici + kurtarmayla 97/100.
  - Google Scanned Objects havuzu: 241/250.
  - Bükülebilir levhalar: 36/40 (sert) ile 32/40 (kağıt gibi) arası.
  - D, duvara yaslama: yalnız 2 cm kalın nesnede çalışıyor (8/24).

## Sıradaki iş: Isaac Sim
**Güncel durum (2026-12-13): `docs/isaac_durum.md`** — I0-I4 ve beceriler A, A2, A2', B, G bitti; sıradaki işler ve açık kararlar orada.

**Ayrıntılı plan ve bölüm sayıları: `docs/isaac_yol_haritasi.md`** (C becerisi, sert nesneler, izleyici + kurtarma; hücre başına 50 bölüm, koşul başına 500).

Kullanıcı kararı (2026-12-08): projeyi Isaac Sim'e taşımak. Dizüstü makinenin 4 GB VRAM'i ve UHeM'deki A100/H200 GPU'ları buna uygun değil, bu yüzden bu makine kullanılacak.
1. **Makineyi kontrol et:** `nvidia-smi`, sürücü, VRAM, RAM, disk, Ubuntu sürümü. Bunları NVIDIA'nın güncel Isaac Sim gereksinimleriyle karşılaştır ve kullanıcıya raporla.
2. **Kurulum:** Isaac Sim, gerekirse Isaac Lab. Sürümü kullanıcıyla kararlaştır.
3. **FlatLab'i kontrol et:** https://flatlab-web.github.io/, varlıklar HuggingFace `Hwsss/FlatLab-Asset` (CC-BY-4.0, atıf gerekir).
   - Son bakışta GitHub deposunda (`Han-Wenshuo/FlatLab`) ortam kodu yoktu; varlıklar USD formatındaydı.
   - Kod yayımlandıysa raporda yazan hedef bu: FlatLab benchmark'ında yayımlanmış baselinelarla aynı sahne ve nesnelerde karşılaştırma.
   - Şimdiye kadar FlatLab'den yalnız başarı ölçütü (nesne 2 s boyunca masanın 4 cm üstünde) ve nesne varlıkları alındı; varlıklar MuJoCo'ya çevrildi.
4. **Önerilen ilk adım (Claude önerisi, kullanıcı henüz onaylamadı):** önce sert nesneyle kenara kaydırma becerisi C.
   - Isaac Sim'de Franka, masa ve ince kutu kur; önce oracle algıyla çalıştır.
   - Aynı başarı ölçütüyle MuJoCo sonuçlarıyla karşılaştır (açık çevrim %85.8, kapalı çevrim %98.6).
   - Algı, izleyici ve kurtarma bundan sonra gelir.

## Ortam (dizüstü makinedeki referans)
- conda ortamı `robosuite_env`: Python 3.10, mujoco 3.10.0, robosuite 1.5.2, torch 2.13 (cu130), numpy 1.26.
- Diğer paketler: scipy, opencv, scikit-learn, h5py, imageio, matplotlib, pyyaml, pytest. İsteğe bağlı: ollama (VLM'ler), pxr (USD dönüştürücüleri).
- Testler: `python -m pytest -q tests`. Betikler `PYTHONPATH=.` ile çalışır.
- **Git'te olmayanlar:** `data/` (eğitilmiş modeller ve veri setleri, yaklaşık 3 GB; örneğin kumaş modelleri `data/cloth_hard`) ve `third_party/Fast-FoundationStereo`.
  Isaac Sim işi için büyük olasılıkla gerekmezler. Gerekirse kullanıcı dizüstünden kopyalar.
- `results/cloth`, `results/cloth_v1`, `data/cloth`, `data/cloth_v1` ve `tools/run_cloth_{collect,eval,pipeline}.sh` geçersiz eski sürümler; kullanma.

## Çalışma kuralları (kullanıcı tercihleri)
- **Dil:** loglar ve terminal çıktıları İngilizce, yeni kod İngilizce, `docs/` Türkçe. Kullanıcıyla Türkçe konuşulur.
- **Commit:** yalnız kullanıcı isteyince commitle ("commit at"); `main` dalına. Kullanıcı her adımın sonunda sonucu ve commiti bekler.
- **Ölçüm:** sonuçları ölçüme dayandır. Kullanıcı bazen "VLM en iyisi" diye düşünebilir; ölçüm aksini gösteriyorsa bunu açıkça söyle.
- **Bıçak nesnesi:** kullanıcı gerçekçi bulmuyor; üzerinde durma, yeni iş açma.
- **Uzun koşular:**
  - Bitişi satır sayısıyla doğrula.
  - Bellek sızıntısı olan süreçler (MuJoCo flex, Ollama) için süreci sınırla ve yeniden başlatma döngüsü kullan.
  - `pkill -f` kendi kabuğunu da öldürebilir. `conda run` stdin iletmez.
- **Gizlilik:** kullanıcının e-posta adresi ve kişisel bilgileri dış servislere gönderilmez.
