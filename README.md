<div align="center">

<img src="assets/icon.png" width="120" alt="DevSweep logo">

# DevSweep

**Yazılımcı bilgisayarları için akıllı disk temizleyici.**<br>
*Silecek bir şey bulamıyorsan muhtemelen halının altına bakmamışsındır.*
npm, Gradle ve pip önbelleklerini, Android emülatörlerini, eski IDE sürümlerini ve unutulmuş `node_modules` klasörlerini bulur. Neyin silineceğini **sen seçersin**.

[![Tests](https://github.com/kayaal34/devsweep/actions/workflows/tests.yml/badge.svg)](https://github.com/kayaal34/devsweep/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/kayaal34/devsweep)](https://github.com/kayaal34/devsweep/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

**[⬇ Windows için indir (.exe)](https://github.com/kayaal34/devsweep/releases/latest)** · [English](#english)

<img src="docs/screenshot.png" width="860" alt="DevSweep ekran görüntüsü">

</div>

---

## Neden?

Bir yazılımcının diski sessizce dolar:

- Her `npm install`, `pip install` ve `gradle build` bir önbellek bırakır.
- Her Android Studio güncellemesi eski sürümün klasörlerini yerinde bırakır.
- Denediğin her emülatör 5-10 GB yer kaplar.
- Yarım bıraktığın her proje 500 MB'lık bir `node_modules` ile kalır.

Klasik temizlik programları bunları tanımaz. **DevSweep tanır.** Yazarın bilgisayarında ilk taramada **33 GB** temizlenebilir alan ve 1 yıldır açılmamış 18 program buldu.

## Neleri bulur?

| Kategori | Örnekler |
|---|---|
| 📦 **Paket önbellekleri** | npm, Yarn, pnpm, Bun, pip, uv, Poetry, Conda, NuGet, Gradle, Maven, Cargo, Go, Composer, Flutter pub, Deno, CocoaPods |
| 📱 **Emülatör ve SDK'lar** | Android emülatörleri (AVD), sistem imajları, eski SDK platformları ve build-tools, Android Studio önbellekleri ve eski sürümleri, Xcode DerivedData, iOS simülatörleri |
| 🧑‍💻 **IDE ve editörler** | VS Code, Cursor, JetBrains (IntelliJ, PyCharm, WebStorm, Rider...), Visual Studio, Unity |
| 🧪 **Test ve AI araçları** | Playwright, Puppeteer ve Cypress tarayıcıları, Electron, node-gyp, Hugging Face, PyTorch ve Ollama modelleri |
| 🌐 **Tarayıcı ve uygulamalar** | Chrome, Edge, Brave, Discord, Slack, Teams, Spotify önbellekleri |
| 🗑 **Geçici dosyalar** | Temp klasörleri, çökme dökümleri, hata raporları |
| 🐳 **Docker** | Kullanılmayan imajlar, konteynerler ve build önbelleği (`docker system prune -a`, volume'lara dokunmaz) |
| 🗂 **Proje artıkları** | `node_modules`, `.next`, `.venv`, Rust/Maven `target`, Flutter/Gradle `build`, `.dart_tool`, `Pods`, .NET `bin/obj`... Her biri "en son X gün önce değişti" bilgisiyle listelenir |
| 📥 **Büyük ve eski dosyalar** | İndirilenler'de haftalardır duran `.exe`, `.msi`, `.iso`, `.zip` kurulum dosyaları ve 500 MB'tan büyük unutulmuş dosyalar |
| 💤 **Kullanılmayan programlar** | Kurulu tüm programlar, **en son ne zaman açıldıklarıyla** birlikte. "1+ yıl kullanılmayan" filtresiyle gereksizleri bulursun, tek tıkla programın kendi kaldırıcısını açarsın |
| ♻ **Geri Dönüşüm Kutusu** | Kutudaki dosyaların kapladığı alan, tek tıkla boşaltma |

## Özellikler

- 🔍 **Filtreler**: İsme veya klasöre göre arama; risk filtresi (Güvenli / Dikkat / Riskli); **"30 / 90 / 180 / 365+ gündür kullanılmayan"** filtresi; boyuta, tarihe veya isme göre sıralama.
- ✅ **Seçmeli temizlik**: Her öğenin yanında kutucuk var. "Görünenlerin hepsini seç" ile filtrelediğin her şeyi tek seferde seçebilirsin.
- 🎉 **Animasyonlu sonuç ekranı**: Boşaltılan alan sayaçla artar, konfeti düşer, disk çubuğu "önce → şimdi" diye ilerler.
- 🕘 **Geçmiş**: Şimdiye kadarki tüm temizlikler ve toplam boşaltılan alan.
- ⚙ **Ayarlar**: Dil (Türkçe / English), tema (sistem / koyu / açık), varsayılan silme şekli, neyin taranacağı, büyük dosya sınırı, ek proje klasörleri.
- 🙈 **Gizleme listesi**: "Bunu bir daha gösterme" dediğin öğeler sonraki taramalarda gizlenir. Ayarlar'dan geri alınabilir.
- ⬆ **Otomatik güncelleme**: Yeni sürüm GitHub'da yayınlanınca DevSweep onu arka planda indirir ve sen kapattığında kurar. İstersen "Yeniden başlat ve güncelle" ile hemen geçersin. Ayarlar'dan kapatılabilir.
- 🌍 **Türkçe ve İngilizce arayüz**: Sistem diline göre kendiliğinden seçilir, Ayarlar'dan değiştirilebilir.
- 💻 **Komut satırı**: Betiklerde ve zamanlanmış görevlerde kullanmak için `devsweep scan` ve `devsweep clean`.

<div align="center">
<img src="docs/result.png" width="420" alt="Temizlik sonrası animasyonlu sonuç ekranı">
<img src="docs/settings.png" width="380" alt="Ayarlar">
</div>

## Güvenlik önce gelir

DevSweep **senin onayın olmadan hiçbir şeyi silmez.**

- 🟢 **Güvenli**: Saf önbellek, kendiliğinden yeniden oluşur. Varsayılan olarak yalnızca bunlar seçilir.
- 🟡 **Dikkat**: Silinirse bir sonraki kullanımda yeniden indirilir (zaman alabilir).
- 🔴 **Riskli**: Veri içerebilir (emülatör içi veriler, AI modelleri). Asla otomatik seçilmez.

Bunlara ek olarak:

- Bir aracın **en güncel sürümü** (örneğin kullandığın Android Studio) otomatik olarak *Riskli* işaretlenir.
- Programlar dosya silinerek değil, **her programın kendi kaldırıcısıyla** kaldırılır. Sistem bileşenleri, sürücüler ve .NET / Visual C++ çalışma zamanları listede hiç gösterilmez.
- Proje artıkları yalnızca gerçekten projeye aitse listelenir. Örneğin `node_modules` sadece yanında `package.json` varsa, `venv` sadece içinde `pyvenv.cfg` varsa bulunur.
- **Symlink ve junction'ların içine asla girilmez.** Bir önbellek klasörü başka bir yeri gösteriyorsa, gösterdiği yer silinmez.
- Ana klasör, Belgeler, Windows ve Program Files gibi kök klasörler **korumalıdır**.
- Temp klasöründe son 24 saatte değişen dosyalar ve kullanımdaki dosyalar atlanır.
- Silmeden önce özet gösterilir. Açık programlar (Chrome, VS Code, Android Studio...) varsa seni uyarır.
- İstersen **Geri Dönüşüm Kutusu'na gönder** seçeneğiyle geri alınabilir şekilde silersin.
- Her temizlik bir kayıt dosyasına yazılır: `%LOCALAPPDATA%\DevSweep\logs`

## Kurulum

### Windows (önerilen)

1. [Releases](https://github.com/kayaal34/devsweep/releases/latest) sayfasından `DevSweep.exe` dosyasını indir (yaklaşık 20 MB).
2. Çift tıkla. Kurulum gerekmez; tek dosyadır, istediğin klasöre koyabilirsin.

### İlk açılışta seni neler bekliyor?

**1. Tarayıcı uyarısı.** Chrome veya Edge "Bu dosya yaygın olarak indirilmiyor" diyebilir. Yeni ve imzasız programlar için bu normal. **⋯ → Sakla** seçeneğine bas.

**2. "Windows bilgisayarınızı korudu" ekranı.** Mavi bir SmartScreen penceresi çıkarsa **Ek bilgi → Yine de çalıştır**'a bas. Bu uyarı, programın ücretli bir kod imzalama sertifikası olmadığı için çıkar; zararlı olduğu anlamına gelmez. Kaynak kodun tamamı bu depoda ve exe, GitHub Actions'ta bu koddan otomatik derlenir.

**3. İlk açılış 3-5 saniye sürebilir.** Tek dosyalık exe, açılırken kendini geçici klasöre açar. Sonraki açılışlar da benzer sürer.

**4. Hoş geldin turu.** DevSweep kendini 4 kısa sayfada tanıtır: ne yaptığı, 3 adımda nasıl temizlendiği, renklerin ne anlama geldiği. Son sayfada istersen **masaüstüne kısayol** ekler. Bu sırada arka planda tarama çoktan başlamıştır; hiçbir şey silinmez.

<div align="center"><img src="docs/welcome.png" width="420" alt="Hoş geldin ekranı"></div>

**5. Tarama sonucu.** 10-30 saniye içinde soldaki kategorilerde ne kadar yer açılabileceği görünür. Sadece **Güvenli** önbellekler önceden seçilidir. Her kategorinin başında "Bu nedir? / Silersen ne olur?" açıklaması vardır.

**6. Temizlik.** "Temizle"ye basınca önce silinecekler listesi gelir; onaylarsan silinir ve ne kadar yer açıldığını animasyonla gösterir.

> **Antivirüs uyarı verirse:** Python ile paketlenmiş bazı programları antivirüsler yanlışlıkla şüpheli görebilir. Endişen varsa kaynak koddan çalıştırabilir (aşağıya bak) ya da dosyayı [VirusTotal](https://www.virustotal.com)'e yükleyip kontrol edebilirsin.

### macOS / Linux / kaynak koddan

```bash
git clone https://github.com/kayaal34/devsweep.git
cd devsweep
pip install -r requirements.txt
python -m devsweep          # arayüzü açar
```

## Komut satırı

```bash
python -m devsweep scan                      # neler var? (hiçbir şey silmez)
python -m devsweep scan --json               # öğe kimlikleriyle JSON
python -m devsweep clean --safe --dry-run    # güvenli önbellekleri silseydim ne olurdu?
python -m devsweep clean --safe              # güvenli önbellekleri sil (onay sorar)
python -m devsweep clean --old-projects 60   # 60+ gündür dokunulmamış projelerin artıkları
python -m devsweep clean --id npm --id pip --trash -y
```

## Yeni bir temizlik hedefi eklemek

Tüm hedefler [`devsweep/rules.py`](devsweep/rules.py) dosyasında, okunabilir bir liste olarak duruyor:

```python
Rule("npm", "npm önbelleği", "pkg", SAFE,
     "npm'in indirilen paket kopyaları. Gerektiğinde yeniden indirilir.",
     windows=["{local}/npm-cache"],
     macos=["{home}/.npm/_cacache"], linux=["{home}/.npm/_cacache"]),
```

Eksik bir araç mı gördün? Bir satır ekleyip Pull Request açman yeterli. Proje artıkları için [`devsweep/projects.py`](devsweep/projects.py) dosyasına bak.

## Geliştirme

```bash
pip install -r requirements-dev.txt
pytest                                   # testler
python tools/icon_from_image.py          # ikonu assets/source/gemini-logo.jpg'den üret
pyinstaller devsweep.spec                # dist/DevSweep.exe
```

`v*` etiketi (örneğin `git tag v0.1.0 && git push --tags`) gönderildiğinde GitHub Actions `.exe` dosyasını derleyip Releases sayfasına koyar.

## Yol haritası

- [ ] Zamanlanmış otomatik tarama ve "diskin %90 doldu" bildirimi
- [ ] WSL disk imajı (`ext4.vhdx`) küçültme
- [x] İngilizce arayüz
- [ ] Daha fazla dil (çeviriler `devsweep/locale_en.py` örneğiyle eklenebilir)
- [ ] macOS ve Linux için hazır paketler

## Lisans

[MIT](LICENSE). Kullan, değiştir, paylaş.

Logo, Google Gemini ile üretildi.

---

<a name="english"></a>

## English

**DevSweep** is a disk cleaner built for developers. It finds what generic cleaners miss: package manager caches (npm, pnpm, pip, Gradle, Maven, Cargo, NuGet...), Android emulators and SDK images, leftover IDE versions (Android Studio, JetBrains), browser binaries for Playwright and Cypress, AI model caches, Docker leftovers, and `node_modules` / `.venv` / `target` / `build` folders in projects you have not touched for months. It also lists installed programs with **when you last opened them**, old installers in Downloads, and the Recycle Bin, with filters for search, risk and "not used for 30/90/180/365+ days".

- **You choose** what goes. Every item is tagged **Safe**, **Caution** or **Risky**, and only Safe items are pre-selected.
- The newest version of a tool is flagged as in use. Symlinks and junctions are never followed. System folders are protected.
- You can send items to the Recycle Bin instead of deleting them. Every run is logged.
- **Auto-update:** when a new release is published on GitHub, DevSweep downloads it in the background and installs it when you close the app (or right away with *Restart and update*). You can turn this off in Settings.

**Download:** grab `DevSweep.exe` from [Releases](https://github.com/kayaal34/devsweep/releases/latest), or run from source with `pip install -r requirements.txt && python -m devsweep`. A CLI is available too: `python -m devsweep scan`.

**Language:** the app speaks English and Turkish. It follows your Windows display language; you can switch it under **⚙ Settings → Language** (or run with `DEVSWEEP_LANG=en`). Translations live in `devsweep/locale_en.py`; new languages are welcome.
