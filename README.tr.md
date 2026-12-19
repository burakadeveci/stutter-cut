# stutter-cut

[![CI](https://github.com/burakadeveci/stutter-cut/actions/workflows/ci.yml/badge.svg)](https://github.com/burakadeveci/stutter-cut/actions/workflows/ci.yml)

*[English](README.md)*

Ders ve ekran kayıtlarındaki takılmaları, baştan alınan cümleleri, tekrarları ve uzun boşlukları temizleyen bir [Claude Code](https://claude.com/claude-code) skill'i. Zaman çizelgesinde tek tek gezmen gerekmez.

Sen şunu dersin:

> `D:\Dersler\hafta-07.mp4` videosundaki takılmaları ve uzun boşlukları kes

Claude da sırayla şunları yapar:

1. **Yazıya döker.** Konuşmayı [faster-whisper](https://github.com/SYSTRAN/faster-whisper) ile, kelime zamanlarıyla birlikte senin bilgisayarında yazıya çevirir. Ses hiçbir sunucuya gitmez.
2. **Adayları bulur:** baştan alınan cümleler, yarım bırakılan denemeler, Whisper'ın atladığı mırıldanmalar, birkaç denemeyi içinde saklayan kelimeler, art arda tekrarlar ve uzun beklemeler.
3. **Belirsiz yerleri tek tek yeniden dinletir.** İçeriğini tanımadığı hiçbir şeyi kesmez.
4. **Her kesimi gerçek sessizliğin içine oturtur.** Bunun için sesi 20 ms çözünürlükte okur. Whisper'ın zamanları 0,3–0,7 sn kayabiliyor; bu bir kelimeyi kırpmaya yeter.
5. **Listeyi sana gösterir ve onayını bekler.** Listede ne atılacağı, ne kalacağı, ekranın nerede atlayacağı ve videonun yeni süresi yazar.
6. **ffmpeg ile keser ve her birleşimi doğrular.** Yeni dosyanın adı `<ad>_cut.mp4` olur, orijinale dokunulmaz. Doğrulamada süreye, ses-görüntü uyumuna, kırpılmış kelime olup olmadığına, birleşimde kalan sessizliğe ve karelere bakılır.

Ölçümü betikler yapar, kararı Claude verir, onayı sen verirsin. Bir tekrarın takılma mı yoksa vurgu mu olduğunu ayırmak muhakeme ister. Bu yüzden bu iş sadece bir betik değil, bir skill.

## Gereksinimler

- [Claude Code](https://claude.com/claude-code)
- Python 3.10+
- `pip install -r requirements.txt` (faster-whisper, imageio-ffmpeg, numpy). imageio-ffmpeg kendi ffmpeg'ini getirir; sistemde ffmpeg kurulu olması gerekmez.
- Yazıya dökerken yaklaşık **5 GB boş RAM**. Whisper *medium* modeli için ~1,5 GB disk; model ilk kullanımda Hugging Face'ten bir kez iner.
- Ekran kartı gerekmez. Orta seviye bir dizüstü işlemcisinde 16 dakikalık bir ders 7–11 dakikada yazıya dökülür. Kodlama gerçek zamanın ~2,5 katı hızla gider.

## Kurulum

Depoyu Claude Code'un skill klasörüne klonla:

```powershell
# Windows (PowerShell)
git clone https://github.com/burakadeveci/stutter-cut.git "$env:USERPROFILE\.claude\skills\stutter-cut"
python -m pip install -r "$env:USERPROFILE\.claude\skills\stutter-cut\requirements.txt"
```

```bash
# macOS / Linux
git clone https://github.com/burakadeveci/stutter-cut.git ~/.claude/skills/stutter-cut
cd ~/.claude/skills/stutter-cut
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

macOS ve Linux'ta paketler skill klasörünün içindeki bir sanal ortama (`.venv`) kurulur. Çünkü çoğu Linux dağıtımı ve Homebrew'un Python'u düz `pip install` komutunu reddeder (`externally-managed-environment`). Bu ortam varsa skill onu kullanır.

Sonra yeni bir Claude Code oturumu aç. Skill kendiliğinden tanınır.

## Kullanım

İstediğin dilde sorman yeterli:

- "`C:\Videolar\hafta3.mp4` ders videomu temizle, büyük takılmaları ve uzun boşlukları kes."
- "`sunum.mkv`'de 2:00–2:30 arası baştan alma var, buna benzeyenleri bul."
- "Remove the stutters and repeated takes from `lecture.mp4`"

Sonunda eline şunlar geçer:

- Orijinalin yanında `<ad>_cut.mp4`. Sonraki turlar `_cut_v2.mp4`, `_cut_v3.mp4`… olarak yazılır.
- Her birleşimin yeni videodaki zamanını veren bir rapor. O noktaları dinleyip kontrol edebilirsin.
- "5:10'da hâlâ takılma var" diye dönersen Claude o zamanı orijinale çevirir. Yeniden keserken hep orijinali kullanır, kesilmiş dosyayı bir daha kesmez.

Varsayılanlar şunlar; değişmesini istersen söylemen yeterli:

- büyük ve orta boy takılmalar kesilir, küçükler bırakılır;
- düz kesim yapılır, geçiş efekti eklenmez;
- her birleşimde ~1 sn sessizlik kalır.

## Betikler

Betikleri elle de çalıştırabilirsin. Hepsi `transcribe.py`'nin yazdığı çalışma klasörünü alır.

| Betik | Ne yapar |
|---|---|
| `check_env.py` | ffmpeg (+libx264), faster-whisper ve model önbelleğini kontrol eder |
| `transcribe.py` | Sesi ayırır, dili 5 pencereden oylayarak bulur, kaldığı yerden devam edebilen parçalarla yazıya döker |
| `candidates.py` | Takılma adaylarını listeler: baştan almalar, sessizlikler, atlanmış ve gizli konuşma, art arda tekrarlar, uzun beklemeler |
| `snippet.py` | Kısa aralıkları tek başına yeniden yazar: düz geçiş ve dolgu sözcüğü istemli geçiş |
| `strip.py` | Bir aralığın kelime zamanlarını ve 20 ms'lik ses şeridini gösterir |
| `snap.py` | Kesimleri sessizliğin içine oturtur, karelere hizalar, `plan.json` yazar |
| `framediff.py` | Her kesimde ekranın değişip değişmediğini söyler (kaydırma, slayt) |
| `cut.py` | Yeni dosyayı kodlar: H.264 CRF 20, birleşimlerde 10 ms ses yumuşatması |
| `verify.py` | Süreyi, ses-görüntü uyumunu, her birleşimin sesini ve sessizliğini kontrol eder, kare tablosu çıkarır |
| `map_time.py` | Kesilmiş bir sürümdeki zamanları orijinale çevirir |

## Durum ve sınırlar

- **Denendiği kayıtlar:** Windows 11'de, İngilizce dört ders ekran kaydı. Kayıtlar OBS ile, 1080p60 alınmış; köşede kamera kutusu var. Her biri 15–28 dakika.
- **Linux'ta kısa deneme yapıldı** (CachyOS, Python 3.14): bütün betikler, yazıya dökmeden doğrulamaya kadar, üretilmiş kısa kliplerde çalıştırıldı (10, 25 ve 29,97 fps; `.mkv` ve `.mp4`). Orada henüz gerçek bir ders kesilmedi.
- **Otomatik kontrol:** Her gönderimde CI gereksinimleri kurar ve konuşma modeli gerektirmeyen kısa bir deneme (`tests/smoke.py`) çalıştırır: Windows, macOS ve Linux'ta, Python 3.10 ve 3.14 ile.
- **Henüz denenmedi:**
  - Başka diller. 16 dil için dolgu istemi var; dil algılama ve akışın geri kalanı dilden bağımsız. Ama gerçek bir kayıtta denenmediler.
  - Konuşma modeliyle macOS. Orada yalnızca modelsiz kısa deneme çalıştı.
  - Birden fazla konuşmacı, konuşmanın altında müzik, gürültü kapısı olmayan gürültülü ortamlar.
- **Boşluksuz yazılan diller** (Japonca, Çince, Tayca): tekrarlanan ifadeleri bulma güvenilir değil. Sessizlik ve gizli konuşma tespiti yine çalışır.
- **Yeniden kodlama:** Kesimlerin tam kareye oturması için çıktı yeniden kodlanır. Dosya boyutu kabaca orijinal kadar olur.
- **Tek ses kanalı:** Çıktıya yalnızca ilk ses kanalı girer. Ek ses kanalları, altyazılar ve bölümler aktarılmaz.

Sorun bildirimlerine ve katkılara açığız; özellikle başka dillerden deneyimler çok işe yarar. Ayrıntılar [CONTRIBUTING.md](CONTRIBUTING.md) dosyasında (İngilizce).

## Gizlilik

Konuşma tanıma tamamen senin bilgisayarında çalışır. Ağa tek çıkış, modelin Hugging Face'ten bir kez inmesidir; telemetri kapalı. Claude dökümün metnini, zamanları ve birkaç kareyi görür. Bu, Claude Code'da üzerinde çalıştığın her dosya için de geçerli.

## Lisans

[MIT](LICENSE)
